"""静态城市知识库读取层。

MVP-0 的 Mock 行程并非硬编码：核心行程与备选替换素材都来自
data/cities/<city>.md 中带有 planner 注释标记的 Markdown 表格。
下一步接入 RAG 时，可以保留知识文件，同时把本模块替换为向量检索。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.config import CITY_DATA_DIR

CITY_SLUGS: dict[str, str] = {
    "合肥": "hefei",
    "合肥市": "hefei",
    "hefei": "hefei",
}

VALID_PERIODS = ("上午", "下午", "晚上")
PERIOD_ORDER = {period: index for index, period in enumerate(VALID_PERIODS)}

_REQUIRED_CORE_COLUMNS = {
    "day",
    "period",
    "theme",
    "title",
    "spot_name",
    "category",
    "transport",
    "estimated_cost",
    "student_tip",
    "pitfall_tip",
}
_REQUIRED_ALT_COLUMNS = {
    "id",
    "keywords",
    "periods",
    "title",
    "spot_name",
    "category",
    "transport",
    "estimated_cost",
    "student_tip",
    "pitfall_tip",
    "cost_note",
}
_REQUIRED_META_KEYS = {
    "city",
    "display_name",
    "not_included",
    "budget_tip",
    "lodging_per_night",
    "intercity_reserve",
}
_SEPARATOR_CELL = re.compile(r"^:?-{3,}:?$")


class KnowledgeBaseError(RuntimeError):
    """知识库文件缺失或格式不正确。"""


class CityNotSupportedError(LookupError):
    """请求的城市尚未收录到静态知识库。"""


@dataclass(frozen=True)
class CoreSlot:
    day: int
    period: str
    theme: str
    title: str
    spot_name: str
    category: str
    transport: str
    estimated_cost: float
    student_tip: str
    pitfall_tip: str


@dataclass(frozen=True)
class AlternativeSlot:
    id: str
    keywords: tuple[str, ...]
    periods: tuple[str, ...]
    title: str
    spot_name: str
    category: str
    transport: str
    estimated_cost: float
    student_tip: str
    pitfall_tip: str
    cost_note: str


@dataclass(frozen=True)
class CityKnowledge:
    city: str
    display_name: str
    slug: str
    source_doc: str
    relative_path: str
    meta: dict[str, str]
    core: tuple[CoreSlot, ...]
    alternatives: tuple[AlternativeSlot, ...]


def normalize_city(raw_city: str) -> tuple[str, str]:
    """把用户输入的城市名归一化为 (slug, 标准显示名)。"""
    cleaned = re.sub(r"\s+", "", raw_city or "").lower()
    slug = CITY_SLUGS.get(cleaned) or CITY_SLUGS.get(cleaned.removesuffix("市"))
    if slug is None:
        raise CityNotSupportedError(
            f"当前静态知识库仅收录「合肥」，暂不支持「{raw_city.strip() or '空'}」。"
            "其他城市将在后续版本开放。"
        )
    display_name = "合肥"
    return slug, display_name


def _extract_table_rows(content: str, start_marker: str, end_marker: str) -> list[dict[str, str]]:
    """提取两个注释标记之间的第一张 Markdown 表格。"""
    lines = content.splitlines()
    in_block = False
    block_lines: list[tuple[int, str]] = []

    for line_number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped == start_marker:
            in_block = True
            continue
        if stripped == end_marker:
            if not in_block:
                raise KnowledgeBaseError(f"知识库标记顺序错误：{end_marker} 出现在 {start_marker} 之前")
            break
        if in_block and stripped.startswith("|"):
            block_lines.append((line_number, stripped))

    if not in_block:
        raise KnowledgeBaseError(f"知识库缺少起始标记：{start_marker}")
    if not block_lines:
        raise KnowledgeBaseError(f"知识库标记 {start_marker} 与 {end_marker} 之间没有表格")

    def split_row(line_number: int, value: str) -> list[str]:
        cells = [cell.strip() for cell in value.strip().strip("|").split("|")]
        return cells

    header_line_no, header_raw = block_lines[0]
    headers = split_row(header_line_no, header_raw)
    rows: list[dict[str, str]] = []

    for line_number, raw in block_lines[1:]:
        cells = split_row(line_number, raw)
        if all(_SEPARATOR_CELL.match(cell.replace(" ", "")) for cell in cells):
            continue
        if len(cells) != len(headers):
            raise KnowledgeBaseError(
                f"知识库表格列数不一致（第 {line_number} 行）：期望 {len(headers)} 列，实际 {len(cells)} 列"
            )
        rows.append(dict(zip(headers, cells, strict=True)))

    if not rows:
        raise KnowledgeBaseError(f"知识库表格为空：{start_marker}")
    return rows


def _require_columns(table_name: str, rows: list[dict[str, str]], required: set[str]) -> None:
    present = set(rows[0].keys())
    missing = sorted(required - present)
    if missing:
        raise KnowledgeBaseError(f"{table_name} 缺少列：{', '.join(missing)}")


def _parse_cost(raw: str, context: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise KnowledgeBaseError(f"{context} 的 estimated_cost 不是数字：{raw!r}") from exc
    if value < 0:
        raise KnowledgeBaseError(f"{context} 的 estimated_cost 不能为负数")
    return value


def _split_tuple(raw: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def parse_city_knowledge(path: Path) -> CityKnowledge:
    """读取并校验一份城市知识库 Markdown。"""
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise KnowledgeBaseError(f"无法读取城市知识库：{path}") from exc

    meta_rows = _extract_table_rows(content, "<!-- planner:meta:start -->", "<!-- planner:meta:end -->")
    _require_columns("meta 表", meta_rows, {"key", "value"})
    meta = {row["key"]: row["value"] for row in meta_rows}
    missing_meta = sorted(_REQUIRED_META_KEYS - set(meta))
    if missing_meta:
        raise KnowledgeBaseError(f"meta 表缺少字段：{', '.join(missing_meta)}")

    core_rows = _extract_table_rows(content, "<!-- planner:core:start -->", "<!-- planner:core:end -->")
    _require_columns("core 行程表", core_rows, _REQUIRED_CORE_COLUMNS)
    core: list[CoreSlot] = []
    for row in core_rows:
        try:
            day = int(row["day"])
        except ValueError as exc:
            raise KnowledgeBaseError(f"core 行程表的 day 不是整数：{row['day']!r}") from exc
        period = row["period"]
        if period not in PERIOD_ORDER:
            raise KnowledgeBaseError(f"core 行程表包含非法时段：{period!r}")
        core.append(
            CoreSlot(
                day=day,
                period=period,
                theme=row["theme"],
                title=row["title"],
                spot_name=row["spot_name"],
                category=row["category"],
                transport=row["transport"],
                estimated_cost=_parse_cost(row["estimated_cost"], f"core 第 {day} 天{period}"),
                student_tip=row["student_tip"],
                pitfall_tip=row["pitfall_tip"],
            )
        )

    for day in (1, 2):
        day_periods = {slot.period for slot in core if slot.day == day}
        if day_periods != set(VALID_PERIODS):
            raise KnowledgeBaseError(f"core 行程表第 {day} 天必须完整包含上午、下午、晚上三个时段")

    alt_rows = _extract_table_rows(
        content, "<!-- planner:alternatives:start -->", "<!-- planner:alternatives:end -->"
    )
    _require_columns("alternatives 备选表", alt_rows, _REQUIRED_ALT_COLUMNS)
    alternatives: list[AlternativeSlot] = []
    seen_ids: set[str] = set()
    for row in alt_rows:
        alt_id = row["id"]
        if alt_id in seen_ids:
            raise KnowledgeBaseError(f"alternatives 备选表 id 重复：{alt_id}")
        seen_ids.add(alt_id)
        periods = _split_tuple(row["periods"])
        if not periods or any(period not in PERIOD_ORDER for period in periods):
            raise KnowledgeBaseError(f"备选 {alt_id} 的 periods 非法：{row['periods']!r}")
        alternatives.append(
            AlternativeSlot(
                id=alt_id,
                keywords=_split_tuple(row["keywords"]),
                periods=periods,
                title=row["title"],
                spot_name=row["spot_name"],
                category=row["category"],
                transport=row["transport"],
                estimated_cost=_parse_cost(row["estimated_cost"], f"备选 {alt_id}"),
                student_tip=row["student_tip"],
                pitfall_tip=row["pitfall_tip"],
                cost_note=row["cost_note"],
            )
        )

    try:
        slug = normalize_city(meta["city"])[0]
    except CityNotSupportedError as exc:
        raise KnowledgeBaseError(f"meta.city 未在 CITY_SLUGS 中登记：{meta['city']!r}") from exc

    try:
        project_root = CITY_DATA_DIR.parents[1]
        relative_path = path.resolve().relative_to(project_root.resolve()).as_posix()
    except ValueError:
        relative_path = path.name

    return CityKnowledge(
        city=slug,
        display_name=meta["display_name"],
        slug=slug,
        source_doc=path.name,
        relative_path=relative_path,
        meta=meta,
        core=tuple(core),
        alternatives=tuple(alternatives),
    )


class KnowledgeBaseRepository:
    """按城市读取并缓存知识库；MVP-0 仅收录合肥。"""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir or CITY_DATA_DIR
        self._cache: dict[str, CityKnowledge] = {}

    def get(self, raw_city: str) -> CityKnowledge:
        slug, _ = normalize_city(raw_city)
        if slug in self._cache:
            return self._cache[slug]

        path = self._data_dir / f"{slug}.md"
        if not path.is_file():
            raise KnowledgeBaseError(f"缺少城市知识库文件：{path}")
        knowledge = parse_city_knowledge(path)
        self._cache[slug] = knowledge
        return knowledge
