"""Agent 工具层：把 RAG 检索与行程迭代能力注册为可调用、可追踪的工具。

注册的三个工具（与 P0 场景一一对应）：
1. search_city_guide(city, query)      —— 通用知识库检索（RAG）；
2. query_spots_and_food(city, query)   —— 景点 / 美食 / 学生优惠专题检索；
3. revise_trip_plan(current_plan, instruction) —— 解析修改要求，定位到要调整的天数与时段。

每个工具返回统一的 ToolResult，planner 据此写入 agent_trace（含检索片段摘要）。
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.rag.service import get_rag_service
from app.schemas import PeriodName, TripPlan

logger = logging.getLogger(__name__)


@dataclass
class ToolResult:
    """一次工具调用的结构化结果。"""

    tool: str
    detail: str
    input: dict[str, Any] = field(default_factory=dict)
    data: Any = None
    hits: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSpec:
    """工具元信息（名称、用途、实现）。"""

    name: str
    description: str
    func: Callable[..., ToolResult]


# ---------------------------------------------------------------------------
# 工具 1：search_city_guide
# ---------------------------------------------------------------------------


def search_city_guide(city: str, query: str, top_k: int = 4) -> ToolResult:
    """通用知识库检索：按城市 + 自然语言查询召回最相关的知识片段。"""
    clean_query = " ".join((query or "").split())
    service = get_rag_service()
    info = service.info_for_city(city)
    hits = service.search_city_guide(info.name, clean_query, top_k=top_k)
    detail = f"检索知识库「{clean_query[:40]}」→ 命中 {len(hits)} 个片段（{info.source_doc}）"
    return ToolResult(
        tool="search_city_guide",
        detail=detail,
        input={"city": info.name, "query": clean_query[:120], "top_k": top_k},
        data={"city": info.name, "source_doc": info.source_doc, "mode": service.mode, "hits": hits},
        hits=hits,
    )


# ---------------------------------------------------------------------------
# 工具 2：query_spots_and_food
# ---------------------------------------------------------------------------

_SPOTS_FOOD_KEYWORDS = "景点 美食 学生优惠 门票 人均 免费"


def query_spots_and_food(city: str, query: str, top_k: int = 5) -> ToolResult:
    """景点 / 美食专题检索：在用户问题后补充专题关键词，提高景点、美食、优惠章节的召回。"""
    clean_query = " ".join((query or "").split())
    expanded_query = f"{clean_query} {_SPOTS_FOOD_KEYWORDS}".strip()
    service = get_rag_service()
    info = service.info_for_city(city)
    raw_hits = service.search_city_guide(info.name, expanded_query, top_k=top_k)
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for hit in raw_hits:
        key = (str(hit.get("section", "")), str(hit.get("content", ""))[:48])
        if key in seen:
            continue
        seen.add(key)
        hits.append(hit)
    detail = f"查询景点美食「{clean_query[:40]}」→ 命中 {len(hits)} 个片段（{info.source_doc}）"
    return ToolResult(
        tool="query_spots_and_food",
        detail=detail,
        input={"city": info.name, "query": clean_query[:120], "top_k": top_k},
        data={
            "city": info.name,
            "source_doc": info.source_doc,
            "mode": service.mode,
            "expanded_query": expanded_query[:160],
            "hits": hits,
        },
        hits=hits,
    )


# ---------------------------------------------------------------------------
# 工具 3：revise_trip_plan
# ---------------------------------------------------------------------------

_CN_DAY = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}

_DAY_PATTERNS = (
    re.compile(r"第\s*([1-7一二两三四五六七])\s*天"),
    re.compile(r"(?:day|d)\s*([1-7])", re.IGNORECASE),
)
_LAST_DAY_RE = re.compile(r"(最后一天|末尾一天|末日|收官那天)")
_FIRST_DAY_RE = re.compile(r"(第一天|首日|头一天)")

_PERIOD_PATTERNS: tuple[tuple[PeriodName, re.Pattern[str]], ...] = (
    ("上午", re.compile(r"(上午|早上|早晨|清晨|早间|一早)")),
    ("下午", re.compile(r"(下午|午后|中午)")),
    ("晚上", re.compile(r"(晚上|夜晚|夜间|傍晚|晚饭|晚餐|夜景|夜宵|夜里)")),
)

_CLAUSE_SPLIT_RE = re.compile(r"[，,；;。]|以及|还有|并且|然后|再把|再|和|及|与")
_PERIODS_ORDER: tuple[PeriodName, ...] = ("上午", "下午", "晚上")


def _parse_day(clause: str, total_days: int) -> int | None:
    if _LAST_DAY_RE.search(clause):
        return total_days
    if _FIRST_DAY_RE.search(clause):
        return 1
    for pattern in _DAY_PATTERNS:
        match = pattern.search(clause)
        if match:
            raw = match.group(1)
            return int(raw) if raw.isdigit() else _CN_DAY.get(raw)
    return None


def _parse_periods(clause: str) -> list[PeriodName]:
    found: list[PeriodName] = []
    for name, pattern in _PERIOD_PATTERNS:
        if pattern.search(clause) and name not in found:
            found.append(name)
    # 同一句里既说“下午”又说“晚上”时按时间顺序输出
    return [name for name in _PERIODS_ORDER if name in found]


def parse_revision_targets(instruction: str, total_days: int) -> tuple[list[dict[str, Any]], list[str]]:
    """从自然语言修改要求里解析出要调整的 (day_index, period) 列表。

    返回 (targets, notes)：
    - 明确到“第 X 天 + 时段” → 只调整该时段；
    - 只说了“第 X 天” → 调整该天三个时段；
    - 只说了“下午” → 调整所有天的下午（会沿用前文出现过的“第 X 天”）；
    - 什么都没说清 → 返回空列表，交给大模型判断（最多改 3 个时段）。
    """
    text = " ".join((instruction or "").split())
    targets: list[dict[str, Any]] = []
    notes: list[str] = []
    seen: set[tuple[int, PeriodName]] = set()
    carried_day: int | None = None
    dropped_days: set[int] = set()

    def add(day: int, period: PeriodName) -> None:
        if (day, period) in seen:
            return
        seen.add((day, period))
        targets.append({"day_index": day, "period": period})

    for clause in _CLAUSE_SPLIT_RE.split(text):
        clause = clause.strip()
        if not clause:
            continue
        day = _parse_day(clause, total_days)
        periods = _parse_periods(clause)
        if day is not None:
            if day < 1 or day > total_days:
                dropped_days.add(day)
                continue
            carried_day = day
        effective_day = day if day is not None else carried_day
        if periods:
            if effective_day is not None:
                for period in periods:
                    add(effective_day, period)
            else:
                for period in periods:
                    for d in range(1, total_days + 1):
                        add(d, period)
        elif day is not None:
            for period in _PERIODS_ORDER:
                add(day, period)

    if dropped_days:
        notes.append(
            f"行程只有 {total_days} 天，已忽略不存在的天数：{'、'.join(f'第 {d} 天' for d in sorted(dropped_days))}"
        )
    return targets, notes


def revise_trip_plan(current_plan: TripPlan, instruction: str) -> ToolResult:
    """解析修改要求，定位到 current_plan 中需要调整的天数与时段。"""
    clean_instruction = " ".join((instruction or "").split())
    targets, notes = parse_revision_targets(clean_instruction, current_plan.days)
    if targets:
        located = "、".join(f"第 {t['day_index']} 天{t['period']}" for t in targets[:8])
        detail = f"解析修改要求「{clean_instruction[:40]}」→ 定位到 {located}"
        if len(targets) > 8:
            detail += f" 等 {len(targets)} 个时段"
    else:
        detail = f"解析修改要求「{clean_instruction[:40]}」→ 未指定具体天/时段，交由模型判断需调整的时段（最多 3 处）"
    if notes:
        detail = f"{detail}（{'；'.join(notes)}）"
    return ToolResult(
        tool="revise_trip_plan",
        detail=detail,
        input={"instruction": clean_instruction[:160], "days": current_plan.days},
        data={
            "city": current_plan.city,
            "days": current_plan.days,
            "plan_id": current_plan.plan_id,
            "targets": targets,
            "notes": notes,
        },
        hits=[],
    )


# ---------------------------------------------------------------------------
# 注册表与统一调用入口
# ---------------------------------------------------------------------------

TOOLS: dict[str, ToolSpec] = {
    "search_city_guide": ToolSpec(
        name="search_city_guide",
        description="按城市与问题检索城市穷游知识库，返回带来源文档与章节的知识片段。",
        func=search_city_guide,
    ),
    "query_spots_and_food": ToolSpec(
        name="query_spots_and_food",
        description="查询城市平价景点、学生优惠与美食人均，返回带来源的知识片段。",
        func=query_spots_and_food,
    ),
    "revise_trip_plan": ToolSpec(
        name="revise_trip_plan",
        description="解析自然语言修改要求，在已有行程中定位需要调整的天数与时段。",
        func=revise_trip_plan,
    ),
}


def call_tool(name: str, **kwargs: Any) -> ToolResult:
    """统一工具调用入口：打日志并执行注册的工具函数。"""
    spec = TOOLS.get(name)
    if spec is None:
        raise ValueError(f"未注册的工具：{name}")
    log_input = {
        key: (value if key != "current_plan" else f"<TripPlan {getattr(value, 'plan_id', '?')}>")
        for key, value in kwargs.items()
    }
    logger.info("Agent 调用工具：%s input=%s", name, log_input)
    result = spec.func(**kwargs)
    logger.info("Agent 工具返回：%s detail=%s", name, result.detail)
    return result


__all__ = [
    "TOOLS",
    "ToolResult",
    "ToolSpec",
    "call_tool",
    "parse_revision_targets",
    "query_spots_and_food",
    "revise_trip_plan",
    "search_city_guide",
]
