"""检索存储层：优先 ChromaDB 持久化向量检索，不可用时自动降级本地混合检索。

模式选择：
1. 配置了 EMBEDDING_API_KEY 且 chromadb 可用 → EmbeddingClient + ChromaDB 持久化集合；
   向量服务调用失败、模型名不匹配或 Chroma 初始化失败时，记录告警并降级；
2. 未配置 EMBEDDING_API_KEY → 本地 BM25 + 字符 n-gram 余弦 + 章节标题命中混合检索，
   完全离线、零额外依赖，保证开箱可跑。

两种实现都实现相同的 `search(city_slug, query, top_k)` 接口。
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx2 as httpx

from app.core.config import Settings
from app.core.errors import EmbeddingError
from app.rag.loader import DocumentChunk

logger = logging.getLogger(__name__)

_ASCII_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")


@dataclass(frozen=True)
class SearchHit:
    """一次检索命中的片段。"""

    content: str
    source_doc: str
    section: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "source_doc": self.source_doc,
            "section": self.section,
            "score": round(float(self.score), 4),
        }


class Retriever(Protocol):
    mode: str

    def search(self, city_slug: str, query: str, top_k: int = 4) -> list[SearchHit]: ...


# ---------------------------------------------------------------------------
# 本地混合检索：BM25 + 字符 n-gram 余弦 + 章节标题命中
# ---------------------------------------------------------------------------


def _cjk_bigrams(text: str) -> list[str]:
    """中文按 2 元字符切分；不使用 3-gram，避免「免费景点」被切成「费景点」这类跨词噪声。"""
    grams: list[str] = []
    for run in _CJK_RUN.findall(text):
        length = len(run)
        if length < 2:
            continue
        grams.extend(run[i : i + 2] for i in range(length - 1))
    return grams


def tokenize_for_search(text: str) -> list[str]:
    """面向中文的轻量分词：英文/数字按词，中文按 2 元字符 n-gram。"""
    lowered = (text or "").lower()
    tokens: list[str] = _ASCII_TOKEN.findall(lowered)
    for run in _CJK_RUN.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def _ngram_counter(text: str) -> tuple[Counter[str], float]:
    grams = _cjk_bigrams((text or "").lower())
    grams.extend(_ASCII_TOKEN.findall((text or "").lower()))
    counter = Counter(grams)
    norm = math.sqrt(sum(value * value for value in counter.values()))
    return counter, norm


class LocalHybridStore:
    """本地 BM25 + 字符 n-gram 混合检索（按城市隔离检索范围）。"""

    mode = "local"

    def __init__(self, chunks: Sequence[DocumentChunk], *, k1: float = 1.5, b: float = 0.75) -> None:
        self._chunks = list(chunks)
        self._k1 = k1
        self._b = b
        self._by_city: dict[str, list[int]] = defaultdict(list)
        self._doc_tokens: list[Counter[str]] = []
        self._doc_lens: list[int] = []
        self._df: dict[str, Counter[str]] = defaultdict(Counter)
        self._avgdl: dict[str, float] = {}
        self._section_tokens: list[set[str]] = []
        self._section_union: dict[str, set[str]] = defaultdict(set)
        self._ngrams: list[Counter[str]] = []
        self._ngram_norms: list[float] = []

        for idx, chunk in enumerate(self._chunks):
            indexed_text = f"{chunk.city} {chunk.section}\n{chunk.content}"
            tokens = tokenize_for_search(indexed_text)
            counts = Counter(tokens)
            self._doc_tokens.append(counts)
            self._doc_lens.append(len(tokens))
            section_tokens = set(tokenize_for_search(chunk.section))
            self._section_tokens.append(section_tokens)
            self._section_union[chunk.city_slug].update(section_tokens)
            ngram_counter, ngram_norm = _ngram_counter(indexed_text)
            self._ngrams.append(ngram_counter)
            self._ngram_norms.append(ngram_norm)
            self._by_city[chunk.city_slug].append(idx)
            for token in counts:
                self._df[chunk.city_slug][token] += 1

        for slug, indexes in self._by_city.items():
            if indexes:
                self._avgdl[slug] = sum(self._doc_lens[i] for i in indexes) / len(indexes)

    def search(self, city_slug: str, query: str, top_k: int = 4) -> list[SearchHit]:
        indexes = self._by_city.get(city_slug)
        if not indexes or top_k <= 0:
            return []

        q_tokens = tokenize_for_search(query)
        if not q_tokens:
            q_tokens = list((query or "").lower())
        q_unique = set(q_tokens)
        q_ngrams, q_norm = _ngram_counter(query)
        n_docs = len(indexes)
        avgdl = self._avgdl.get(city_slug) or 1.0
        df = self._df[city_slug]

        def idf(token: str) -> float:
            doc_freq = df.get(token, 0)
            return math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))

        # 只统计城市语料里真实出现过的查询词，避免未登录字词稀释 BM25
        q_idf = {token: idf(token) for token in q_unique if df.get(token, 0) > 0}
        # 章节标题命中：以「查询词中出现在任意章节标题里的词」为分母，避免高频词拉低区分度
        section_denom = len(q_unique & self._section_union.get(city_slug, set()))

        bm25_raw: dict[int, float] = {}
        cosine_raw: dict[int, float] = {}
        section_cov: dict[int, float] = {}
        for idx in indexes:
            tf = self._doc_tokens[idx]
            dl = float(self._doc_lens[idx])
            score = 0.0
            for token, token_idf in q_idf.items():
                freq = tf.get(token, 0)
                if not freq:
                    continue
                denom = freq + self._k1 * (1.0 - self._b + self._b * dl / avgdl)
                score += token_idf * (freq * (self._k1 + 1.0) / denom)
            bm25_raw[idx] = score

            ngram_dot = sum(value * self._ngrams[idx].get(gram, 0) for gram, value in q_ngrams.items())
            denominator = q_norm * self._ngram_norms[idx]
            cosine_raw[idx] = max(0.0, min(1.0, (ngram_dot / denominator) if denominator > 0 else 0.0))

            if section_denom > 0:
                section_cov[idx] = len(q_unique & self._section_tokens[idx]) / section_denom
            else:
                section_cov[idx] = 0.0

        max_bm25 = max(bm25_raw.values()) if bm25_raw else 0.0
        max_cosine = max(cosine_raw.values()) if cosine_raw else 0.0
        ranked: list[tuple[float, int]] = []
        for idx in indexes:
            bm25_norm = (bm25_raw[idx] / max_bm25) if max_bm25 > 0 else 0.0
            cosine_norm = (cosine_raw[idx] / max_cosine) if max_cosine > 0 else 0.0
            score = 0.40 * bm25_norm + 0.20 * cosine_norm + 0.40 * section_cov[idx]
            ranked.append((score, idx))

        ranked.sort(key=lambda item: (-item[0], item[1]))
        hits: list[SearchHit] = []
        for score, idx in ranked[:top_k]:
            chunk = self._chunks[idx]
            hits.append(
                SearchHit(
                    content=chunk.content,
                    source_doc=chunk.source_doc,
                    section=chunk.section,
                    score=round(score, 4),
                )
            )
        return hits


# ---------------------------------------------------------------------------
# Embedding 客户端 + ChromaDB 持久化向量检索
# ---------------------------------------------------------------------------


class EmbeddingClient:
    """OpenAI 兼容 /embeddings 客户端（DashScope、OpenAI 等均适用）。"""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: float = 30.0,
        batch_size: int = 10,
        post_fn: Callable[[str, dict[str, str], dict[str, Any]], Any] | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = (base_url or "").rstrip("/")
        self.model = model
        self.timeout = timeout
        self.batch_size = max(1, batch_size)
        self._post_fn = post_fn

    def _post(self, url: str, headers: dict[str, str], payload: dict[str, Any]) -> Any:
        if self._post_fn is not None:
            return self._post_fn(url, headers, payload)
        return httpx.post(url, headers=headers, json=payload, timeout=self.timeout)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        vectors: list[list[float]] = []
        expected_dim: int | None = None

        for start in range(0, len(texts), self.batch_size):
            batch = [text[:4000] for text in texts[start : start + self.batch_size]]
            payload = {"model": self.model, "input": batch}
            try:
                response = self._post(url, headers, payload)
            except httpx.TimeoutException as exc:
                raise EmbeddingError(f"Embedding 请求超时（model={self.model}）") from exc
            except httpx.HTTPError as exc:
                raise EmbeddingError(f"无法连接 Embedding 服务：{exc}") from exc

            status_code = getattr(response, "status_code", 500)
            if status_code >= 400:
                try:
                    body = response.json()
                    message = str((body.get("error") or {}).get("message") or body)[:200]
                except Exception:  # noqa: BLE001 - 错误信息解析失败时退回文本
                    message = str(getattr(response, "text", ""))[:200]
                raise EmbeddingError(
                    f"Embedding 服务返回 HTTP {status_code}（model={self.model}）：{message}"
                )

            try:
                body = response.json()
                items = list(body["data"])
                if len(items) != len(batch):
                    raise ValueError(f"返回条数 {len(items)} 与请求条数 {len(batch)} 不一致")
                if all(isinstance(item, dict) and "index" in item for item in items):
                    items.sort(key=lambda item: item["index"])
                for item in items:
                    vector = [float(value) for value in item["embedding"]]
                    if not vector:
                        raise ValueError("返回了空向量")
                    if expected_dim is None:
                        expected_dim = len(vector)
                    elif len(vector) != expected_dim:
                        raise ValueError("不同批次的向量维度不一致")
                    vectors.append(vector)
            except (ValueError, KeyError, TypeError) as exc:
                raise EmbeddingError(f"Embedding 响应格式异常：{exc}") from exc

        logger.info("Embedding 完成：model=%s count=%d dim=%s", self.model, len(vectors), expected_dim)
        return vectors


class ChromaVectorStore:
    """ChromaDB PersistentClient 持久化向量检索。"""

    mode = "chroma"

    def __init__(
        self,
        chunks: Sequence[DocumentChunk],
        embedder: EmbeddingClient,
        persist_dir: Path | str,
        collection_prefix: str = "city_guides",
    ) -> None:
        os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
        import chromadb  # 延迟导入：未配置 Embedding 时无需加载 chromadb
        from chromadb.config import Settings as ChromaSettings

        self._chunks = list(chunks)
        self._embedder = embedder
        self._persist_dir = Path(persist_dir)

        digest_source = "\n".join(
            [embedder.model, *(f"{chunk.id}|{chunk.section}|{chunk.content}" for chunk in chunks)]
        )
        digest = hashlib.sha1(digest_source.encode("utf-8")).hexdigest()[:12]
        self.collection_name = f"{collection_prefix}_{digest}"

        self._persist_dir.mkdir(parents=True, exist_ok=True)
        try:
            client = chromadb.PersistentClient(
                path=str(self._persist_dir),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        except TypeError:
            client = chromadb.PersistentClient(path=str(self._persist_dir))

        try:
            collection = client.get_or_create_collection(
                name=self.collection_name,
                configuration={"hnsw": {"space": "cosine"}},
            )
        except Exception as exc:  # noqa: BLE001 - 兼容不同 chromadb 版本的配置参数
            logger.debug("Chroma 新配置参数不可用（%s），回退 metadata 配置。", exc)
            collection = client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )

        existing_count = collection.count()
        if existing_count != len(self._chunks):
            logger.info(
                "Chroma 集合 %s 需要重建：已有 %d 条，目标 %d 条。",
                self.collection_name,
                existing_count,
                len(self._chunks),
            )
            if existing_count > 0:
                existing = collection.get()
                existing_ids = list(existing.get("ids") or [])
                if existing_ids:
                    collection.delete(ids=existing_ids)

            inputs = [f"{chunk.city} {chunk.section}\n{chunk.content}" for chunk in self._chunks]
            vectors = embedder.embed(inputs)
            if len(vectors) != len(self._chunks):
                raise EmbeddingError("向量数量与知识片段数量不一致")
            for start in range(0, len(self._chunks), 64):
                batch_chunks = self._chunks[start : start + 64]
                collection.add(
                    ids=[chunk.id for chunk in batch_chunks],
                    embeddings=vectors[start : start + 64],
                    documents=[chunk.content for chunk in batch_chunks],
                    metadatas=[
                        {
                            "city": chunk.city,
                            "city_slug": chunk.city_slug,
                            "source_doc": chunk.source_doc,
                            "section": chunk.section,
                            "chunk_index": chunk.index,
                        }
                        for chunk in batch_chunks
                    ],
                )
        else:
            logger.info("复用 Chroma 持久化集合 %s（%d 条）。", self.collection_name, existing_count)

        self._collection = collection

    def search(self, city_slug: str, query: str, top_k: int = 4) -> list[SearchHit]:
        if top_k <= 0:
            return []
        query_vector = self._embedder.embed([query])[0]
        result = self._collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            where={"city_slug": city_slug},
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        hits: list[SearchHit] = []
        for idx, _chunk_id in enumerate(ids):
            metadata = metadatas[idx] or {}
            distance = float(distances[idx]) if idx < len(distances) and distances[idx] is not None else 1.0
            score = max(0.0, min(1.0, 1.0 - distance))
            hits.append(
                SearchHit(
                    content=str(documents[idx]),
                    source_doc=str(metadata.get("source_doc", "")),
                    section=str(metadata.get("section", "")),
                    score=round(score, 4),
                )
            )
        return hits


def build_vector_store(chunks: Sequence[DocumentChunk], settings: Settings) -> Retriever:
    """按配置创建检索引擎；任何向量链路问题都自动降级为本地混合检索。"""
    if settings.embedding_api_key and settings.embedding_model:
        try:
            embedder = EmbeddingClient(
                api_key=settings.embedding_api_key,
                base_url=settings.embedding_base_url,
                model=settings.embedding_model,
                timeout=settings.embedding_timeout,
            )
            store = ChromaVectorStore(chunks, embedder, settings.chroma_dir)
            logger.info(
                "RAG 检索模式：ChromaDB 持久化向量检索（collection=%s，mode=%s，%d 个片段）",
                store.collection_name,
                store.mode,
                len(chunks),
            )
            return store
        except Exception as exc:  # noqa: BLE001 - 向量链路失败统一降级
            logger.warning(
                "ChromaDB / Embedding 不可用（%s: %s），自动降级为本地 BM25 + 字符 n-gram 混合检索。",
                type(exc).__name__,
                exc,
            )
    else:
        logger.info("未配置 EMBEDDING_API_KEY，使用本地 BM25 + 字符 n-gram 混合检索（离线可用）。")
    return LocalHybridStore(chunks)
