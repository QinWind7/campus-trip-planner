"""RAG 对外检索服务：search_city_guide(city, query, top_k=4)。

- 负责解析城市、加载并按需缓存索引、返回统一的片段字典；
- 同一进程内按“配置 + 知识库指纹”缓存，文档或 Embedding 配置变化时自动重建。
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from typing import Any

from app.core.config import CityInfo, Settings, get_settings
from app.rag.loader import CityGuideLoader, DocumentChunk
from app.rag.vector_store import LocalHybridStore, Retriever, SearchHit, build_vector_store

logger = logging.getLogger(__name__)


def _diversify_hits(hits: list[SearchHit], top_k: int) -> list[SearchHit]:
    """章节多样性重排：优先让不同章节各出一条，同名章节的后续片段按分数补位。

    知识库每个章节会被切成多个片段，若同一章节占满 top_k，模型就看不到其他章节
    （例如问「免费景点和美食」却只拿到两段景点表格）。先按分数取每个章节的第一条，
    再按原分数顺序补齐剩余名额，既保留相关性又保证覆盖面。
    """
    if top_k <= 0 or len(hits) <= 1:
        return hits[:top_k]
    picked: list[SearchHit] = []
    seen_sections: set[tuple[str, str]] = set()
    remaining: list[SearchHit] = []
    for hit in hits:
        key = (hit.source_doc, hit.section)
        if key in seen_sections:
            remaining.append(hit)
            continue
        seen_sections.add(key)
        picked.append(hit)
        if len(picked) >= top_k:
            return picked
    for hit in remaining:
        if len(picked) >= top_k:
            break
        picked.append(hit)
    order = {id(hit): index for index, hit in enumerate(hits)}
    picked.sort(key=lambda hit: order.get(id(hit), len(hits)))
    return picked[:top_k]


class RAGService:
    """城市知识库检索服务。"""

    def __init__(
        self,
        loader: CityGuideLoader | None = None,
        settings: Settings | None = None,
        store: Retriever | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.loader = loader or CityGuideLoader(self.settings.city_data_dir)
        self._all_chunks = self.loader.load_all()
        if store is None:
            self.store: Retriever = build_vector_store(self._all_chunks, self.settings)
        else:
            self.store = store
            logger.info("RAG 检索模式：外部注入（%s，%d 个片段）", getattr(store, "mode", "custom"), len(self._all_chunks))

    @property
    def mode(self) -> str:
        return getattr(self.store, "mode", "custom")

    @property
    def chunks(self) -> Sequence[DocumentChunk]:
        return self._all_chunks

    def search_city_guide(self, city: str, query: str, top_k: int = 4) -> list[dict[str, Any]]:
        info, chunks = self.loader.load_city(city)
        clean_query = " ".join((query or "").split())
        if not clean_query:
            raise ValueError("查询内容不能为空")
        limit = max(1, min(int(top_k), 10))
        raw_hits = self.store.search(info.slug, clean_query, top_k=max(limit, min(10, limit * 3)))
        hits = _diversify_hits(raw_hits, limit)
        logger.info(
            "RAG 检索：city=%s source=%s mode=%s top_k=%d query=%r hits=%d scores=%s",
            info.name,
            info.source_doc,
            self.mode,
            limit,
            clean_query[:60],
            len(hits),
            [round(hit.score, 3) for hit in hits],
        )
        return [hit.to_dict() for hit in hits]
    def sections_for_city(self, city: str) -> list[str]:
        info, chunks = self.loader.load_city(city)
        seen: list[str] = []
        for chunk in chunks:
            if chunk.section not in seen:
                seen.append(chunk.section)
        return seen

    def info_for_city(self, city: str) -> CityInfo:
        info, _ = self.loader.load_city(city)
        return info


_service_lock = threading.Lock()
_service_cache: dict[tuple[Any, ...], RAGService] = {}


def _cache_key(settings: Settings, loader: CityGuideLoader) -> tuple[Any, ...]:
    return (
        str(settings.city_data_dir),
        str(settings.chroma_dir),
        settings.embedding_api_key,
        settings.embedding_base_url,
        settings.embedding_model,
        loader.fingerprint(),
    )


def get_rag_service(settings: Settings | None = None, *, force_rebuild: bool = False) -> RAGService:
    """获取进程级缓存的 RAGService；配置或知识库变化时自动重建。"""
    current = settings or get_settings()
    loader = CityGuideLoader(current.city_data_dir)
    key = _cache_key(current, loader)
    with _service_lock:
        if not force_rebuild and key in _service_cache:
            return _service_cache[key]
        service = RAGService(loader=loader, settings=current)
        _service_cache.clear()
        _service_cache[key] = service
        return service


def search_city_guide(city: str, query: str, top_k: int = 4) -> list[dict[str, Any]]:
    """模块级快捷函数，供 Agent 工具与外部脚本直接调用。"""
    return get_rag_service().search_city_guide(city, query, top_k=top_k)


def reset_rag_cache() -> None:
    """测试 / 热更新时清空缓存。"""
    with _service_lock:
        _service_cache.clear()


__all__ = [
    "LocalHybridStore",
    "RAGService",
    "get_rag_service",
    "reset_rag_cache",
    "search_city_guide",
]
