"""城市知识库加载与切分。

读取 data/cities/<slug>.md，按二级标题（##）切分章节，再按段落 / 表格行切成
适合检索的 chunk，并保留 city、section、source_doc 等元数据。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.config import CITY_DATA_DIR, CITY_LIST, CityInfo, resolve_city
from app.core.errors import KnowledgeBaseError

logger = logging.getLogger(__name__)

DEFAULT_MAX_CHARS = 760
REQUIRED_SECTIONS = (
    "城市概览",
    "平价景点与学生优惠",
    "平价美食与人均参考",
    "交通方式",
    "避坑提示",
    "预算参考",
)

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$")
_SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*")


@dataclass(frozen=True)
class DocumentChunk:
    """知识库中的一个检索片段。"""

    id: str
    city: str
    city_slug: str
    source_doc: str
    section: str
    content: str
    index: int


def _clean_lines(raw: str) -> list[str]:
    text = _HTML_COMMENT.sub("", raw.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff"))
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.rstrip()
        content = stripped.strip()
        if content.startswith("<!--") and content.endswith("-->"):
            continue
        if content in {"---", "***", "___"}:
            continue
        if stripped.startswith(">"):
            stripped = stripped.lstrip(">").strip()
        lines.append(stripped)
    return lines


def _extract_sections(text: str) -> list[tuple[str, str]]:
    """按二级标题切分，返回 [(section_title, section_text), ...]。"""
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    current_title: str | None = None
    current_lines: list[str] = preamble

    for raw_line in _clean_lines(text):
        if raw_line.startswith("## "):
            title = raw_line[3:].strip()
            if title:
                current_title = title
                current_lines = []
                sections.append((title, current_lines))
                continue
        if raw_line.startswith("# "):
            # 一级标题仅作为文档名，不进入正文片段
            continue
        current_lines.append(raw_line)

    result: list[tuple[str, str]] = []
    preface_text = "\n".join(preamble).strip()
    if preface_text:
        result.append(("文档说明", preface_text))
    for title, lines in sections:
        body = "\n".join(lines).strip()
        if body:
            result.append((title, body))
    return result


def _is_table_block(block: str) -> bool:
    lines = [line for line in block.splitlines() if line.strip()]
    return len(lines) >= 3 and all(line.strip().startswith("|") for line in lines)


def _split_table(block: str, max_chars: int) -> list[str]:
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    header = lines[:2]
    rows = lines[2:]
    units: list[str] = []
    current = list(header)
    current_len = sum(len(line) for line in current) + len(current)
    for row in rows:
        row_len = len(row) + 1
        if len(current) > len(header) and current_len + row_len > max_chars:
            units.append("\n".join(current))
            current = list(header)
            current_len = sum(len(line) for line in current) + len(current)
        current.append(row)
        current_len += row_len
    if len(current) > len(header) or not units:
        units.append("\n".join(current))
    return units


def _split_long_block(block: str, max_chars: int) -> list[str]:
    """把超长段落按行、再按句子拆成不超过 max_chars 的单元。"""
    pieces: list[str] = []
    for line in block.splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) <= max_chars:
            pieces.append(line)
            continue
        current = ""
        for sentence in _SENTENCE_SPLIT.split(line):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) > max_chars:
                if current:
                    pieces.append(current)
                    current = ""
                for start in range(0, len(sentence), max_chars):
                    pieces.append(sentence[start : start + max_chars])
                continue
            if current and len(current) + len(sentence) > max_chars:
                pieces.append(current)
                current = sentence
            else:
                current = f"{current}{sentence}" if current else sentence
        if current:
            pieces.append(current)
    return pieces


def _chunk_section(section: str, body: str, max_chars: int) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", body) if block.strip()]
    units: list[str] = []
    for block in blocks:
        if _is_table_block(block):
            units.extend(_split_table(block, max_chars))
        elif len(block) > max_chars:
            units.extend(_split_long_block(block, max_chars))
        else:
            units.append(block)

    chunks: list[str] = []
    current = ""
    for unit in units:
        if not unit:
            continue
        if not current:
            current = unit
            continue
        if len(current) + len(unit) + 2 <= max_chars:
            current = f"{current}\n\n{unit}"
        else:
            chunks.append(current)
            current = unit
    if current:
        chunks.append(current)
    return chunks


def split_markdown(
    text: str,
    info: CityInfo,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    start_index: int = 0,
) -> list[DocumentChunk]:
    """把一份城市 Markdown 切分为带元数据的 chunk 列表。"""
    chunks: list[DocumentChunk] = []
    running_index = start_index
    for section_order, (section, body) in enumerate(_extract_sections(text)):
        for chunk_order, content in enumerate(_chunk_section(section, body, max_chars)):
            if len(content.strip()) < 8:
                continue
            chunks.append(
                DocumentChunk(
                    id=f"{info.slug}:{section_order}:{chunk_order}",
                    city=info.name,
                    city_slug=info.slug,
                    source_doc=info.source_doc,
                    section=section,
                    content=content.strip(),
                    index=running_index,
                )
            )
            running_index += 1
    return chunks


class CityGuideLoader:
    """从 data/cities 目录读取并切分所有已收录城市文档。"""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = Path(data_dir or CITY_DATA_DIR)

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    def load_city(self, raw_city: str) -> tuple[CityInfo, list[DocumentChunk]]:
        info = resolve_city(raw_city)
        path = self._data_dir / info.source_doc
        if not path.is_file():
            raise KnowledgeBaseError(f"缺少城市知识库文件：data/cities/{info.source_doc}")
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise KnowledgeBaseError(f"无法读取城市知识库文件：data/cities/{info.source_doc}") from exc
        chunks = split_markdown(text, info)
        if not chunks:
            raise KnowledgeBaseError(f"城市知识库内容为空：data/cities/{info.source_doc}")
        return info, chunks

    def load_all(self) -> list[DocumentChunk]:
        all_chunks: list[DocumentChunk] = []
        for info in CITY_LIST:
            _, chunks = self.load_city(info.name)
            all_chunks.extend(chunks)
        logger.info(
            "知识库加载完成：%d 个城市，%d 个片段（%s）",
            len(CITY_LIST),
            len(all_chunks),
            ", ".join(f"{info.source_doc}" for info in CITY_LIST),
        )
        return all_chunks

    def list_cities(self) -> list[CityInfo]:
        return list(CITY_LIST)

    def fingerprint(self) -> str:
        """基于文档大小与修改时间生成指纹，文档更新后自动重建索引。"""
        parts: list[str] = []
        for info in CITY_LIST:
            path = self._data_dir / info.source_doc
            if path.is_file():
                stat = path.stat()
                parts.append(f"{info.source_doc}:{stat.st_size}:{int(stat.st_mtime)}")
            else:
                parts.append(f"{info.source_doc}:missing")
        return "|".join(parts)
