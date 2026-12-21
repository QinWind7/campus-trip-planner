"""轻量 Agent 调度：识别意图 → 拆解需求 → 调用 RAG 工具 → LLM 生成结构化结果。

职责：
- 场景 1（生成方案）：拆解为景点/美食/交通/避坑/预算检索，调用工具召回知识库片段，由 LLM 生成 TripPlan；
- 场景 2（景点美食速查）：调用 query_spots_and_food，由 LLM 基于片段生成带引用的 GuideResponse；
- 场景 3（局部迭代）：调用 revise_trip_plan 定位目标时段，RAG 检索替代方案，由 LLM 只返回被修改的时段，
  再与原行程合并（未修改的天/时段原样保留，plan_id 不变）；
- 统一入口 /api/v1/agent/chat 自动判断上述三种意图；
- 每一步都写入 agent_trace（步骤、工具、输入摘要、检索片段），并打印到控制台日志。
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from app.agent import tools as agent_tools
from app.agent.prompts import (
    build_guide_messages,
    build_plan_messages,
    build_revision_messages,
)
from app.core.config import (
    CityInfo,
    Settings,
    find_city_in_text,
    get_settings,
    resolve_city,
    supported_city_names,
)
from app.core.errors import (
    CityNotSupportedError,
    LLMNotConfiguredError,
)
from app.core.llm import LLMClient
from app.rag.service import get_rag_service
from app.schemas import (
    AgentChatRequest,
    AgentChatResponse,
    AgentTraceStep,
    DayPlan,
    GuideDraft,
    GuideQueryRequest,
    GuideResponse,
    GuideSource,
    PeriodName,
    PeriodPlan,
    PlanDraft,
    PlanRequest,
    RevisionBatchDraft,
    TraceSnippet,
    TripPlan,
)

logger = logging.getLogger(__name__)

DEFAULT_PREFERENCE = "学生穷游"
PERIOD_ORDER: tuple[PeriodName, ...] = ("上午", "下午", "晚上")

_CN_DAY_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}

# ---------------------------------------------------------------------------
# 文本 / 片段小工具
# ---------------------------------------------------------------------------


def _collapse(text: str, limit: int | None = None) -> str:
    cleaned = " ".join((text or "").split())
    if limit is not None and len(cleaned) > limit:
        return cleaned[: max(1, limit - 1)].rstrip() + "…"
    return cleaned


def _readable_excerpt(text: str) -> str:
    """把知识库表格片段转成适合前端展示的紧凑文字（去掉 Markdown 竖线与分隔行）。"""
    cleaned = re.sub(r"\|\s*:?-{2,}:?\s*(?=\|)", " ", text or "")
    cleaned = cleaned.replace("|", " · ")
    cleaned = re.sub(r"(?:·\s*){2,}", "· ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" ·")


def _fmt_money(value: float) -> str:
    number = float(value)
    if abs(number - round(number)) < 1e-6:
        return str(int(round(number)))
    return f"{number:.1f}"


def _safe_input(data: dict[str, Any]) -> dict[str, Any]:
    """轨迹里的输入摘要：压缩长字符串、去掉大对象，避免把整份行程塞进 trace。"""
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, str):
            cleaned[key] = _collapse(value, 160)
        elif isinstance(value, (int, float, bool)) or value is None:
            cleaned[key] = value
        elif isinstance(value, (list, tuple)):
            cleaned[key] = list(value)[:10]
            cleaned[key] = [
                _collapse(item, 80) if isinstance(item, str) else item
                for item in cleaned[key]
            ]
        elif isinstance(value, dict):
            cleaned[key] = {k: _collapse(str(v), 80) if isinstance(v, str) else v for k, v in list(value.items())[:10]}
        else:
            cleaned[key] = _collapse(str(value), 120)
    return cleaned


def _snippet_from_hit(hit: dict[str, Any]) -> TraceSnippet | None:
    content = _collapse(str(hit.get("content", "")))
    source_doc = _collapse(str(hit.get("source_doc", "")))
    section = _collapse(str(hit.get("section", "")))
    if not content or not source_doc or not section:
        return None
    try:
        score = max(0.0, float(hit.get("score", 0.0)))
    except (TypeError, ValueError):
        score = 0.0
    return TraceSnippet(
        source_doc=source_doc,
        section=section,
        score=round(score, 4),
        excerpt=_collapse(_readable_excerpt(content), 140),
    )


def _snippets_from_hits(hits: Sequence[dict[str, Any]], limit: int = 4) -> list[TraceSnippet]:
    snippets: list[TraceSnippet] = []
    for hit in hits:
        snippet = _snippet_from_hit(hit)
        if snippet is not None:
            snippets.append(snippet)
        if len(snippets) >= limit:
            break
    return snippets


def _merge_hits(*groups: Sequence[dict[str, Any]], limit: int = 9) -> list[dict[str, Any]]:
    """按顺序合并多组检索结果并按 (章节, 内容前缀) 去重。"""
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for group in groups:
        for hit in group:
            key = (str(hit.get("source_doc", "")), str(hit.get("section", "")), str(hit.get("content", ""))[:60])
            if key in seen:
                continue
            seen.add(key)
            merged.append(hit)
            if len(merged) >= limit:
                return merged
    return merged


def _unique_docs(hits: Sequence[dict[str, Any]], fallback: str) -> list[str]:
    docs: list[str] = []
    for hit in hits:
        doc = str(hit.get("source_doc", "")).strip()
        if doc and doc not in docs:
            docs.append(doc)
    if not docs and fallback:
        docs.append(fallback)
    return docs


class TraceRecorder:
    """按顺序记录 Agent 步骤，自动编号。"""

    def __init__(self) -> None:
        self.steps: list[AgentTraceStep] = []

    def add(
        self,
        action: str,
        detail: str,
        *,
        tool: str | None = None,
        input: dict[str, Any] | None = None,
        hits: Sequence[dict[str, Any]] | None = None,
    ) -> AgentTraceStep:
        step = AgentTraceStep(
            step=len(self.steps) + 1,
            action=action,
            tool=tool,
            detail=_collapse(detail) or action,
            input=_safe_input(input or {}),
            snippets=_snippets_from_hits(hits or []),
        )
        self.steps.append(step)
        logger.info(
            "Agent 轨迹 step=%d action=%s%s detail=%s",
            step.step,
            action,
            f" tool={tool}" if tool else "",
            step.detail,
        )
        return step


# ---------------------------------------------------------------------------
# 章节标题归一化：保证 source_section 一定来自知识库真实章节
# ---------------------------------------------------------------------------

_SECTION_PREFIX_RE = re.compile(r"^\s*[一二三四五六七八九十]+\s*[、.．]\s*")


def _bare_section(title: str) -> str:
    return _SECTION_PREFIX_RE.sub("", title or "").strip()


def _match_section(raw: Any, allowed: Sequence[str]) -> str | None:
    text = _collapse(str(raw or "")).strip("《》「」『』“”\"' ")
    if not text or not allowed:
        return None
    for section in allowed:
        if text == section:
            return section
    bare_text = _bare_section(text)
    if bare_text:
        for section in allowed:
            if bare_text == _bare_section(section) or bare_text in section or _bare_section(section) in bare_text:
                return section
    best_section: str | None = None
    best_score = 0.0
    text_chars = set(text)
    for section in allowed:
        section_chars = set(section)
        score = len(text_chars & section_chars) / max(1, len(section_chars))
        if score > best_score:
            best_score = score
            best_section = section
    return best_section if best_score >= 0.35 else None


def _normalize_citation(
    raw_doc: Any,
    raw_section: Any,
    *,
    source_doc: str,
    allowed_sections: Sequence[str],
    fallback_section: str,
) -> tuple[str, str]:
    """把模型给的来源归一化为真实存在的 (source_doc, source_section)。"""
    section = _match_section(raw_section, allowed_sections)
    if section is None:
        section = _match_section(fallback_section, allowed_sections)
    if section is None:
        section = allowed_sections[0] if allowed_sections else fallback_section
    doc = source_doc
    raw_doc_text = _collapse(str(raw_doc or ""))
    if raw_doc_text and raw_doc_text.endswith(".md") and raw_doc_text != source_doc:
        # 单城市检索只可能来自该城市自己的文档，模型写错文档名时纠正回真实来源
        logger.debug("模型给出的来源文档 %s 与城市文档 %s 不一致，已纠正。", raw_doc_text, source_doc)
    return doc, section


# ---------------------------------------------------------------------------
# 意图识别与参数抽取（/api/v1/agent/chat）
# ---------------------------------------------------------------------------

_DAY_MENTION_RE = re.compile(r"第\s*[1-7一二两三四五六七]\s*天|(?:day|d)\s*[1-7]\b", re.IGNORECASE)
_QUESTION_RE = re.compile(r"[?？]|吗|呢|多少|哪些|哪个|有什么|有哪些|怎么|如何|能不能|可以吗|是否|求推荐|推荐一下")
_REVISE_VERB_RE = re.compile(
    r"换成|换到|换个|换一|换家|换点|换成|改成|改为|改到|改掉|改一下|改得|调整|修改|替换|"
    r"去掉|删掉|删除|不要|不想去|不去|别去|加上|增加|加入|加一个|多加|少去|减少|缩减|压缩|"
    r"优化|迭代|重排|轻松一点|便宜一点|省钱一点|省一点|改改|改下"
)
_REGENERATE_RE = re.compile(r"重新规划|重新生成|重新做|再来一份|再来一版|另做一份|换一份行程|新的行程")
_PLAN_CMD_RE = re.compile(
    r"规划|安排|生成|做一份|制定|设计|帮我做|给我做|行程|计划|攻略|穷游|预算|怎么玩|玩几天|"
    r"玩\s*[1-7一二两三四五六七]\s*天"
)
_GUIDE_HINT_RE = re.compile(
    r"景点|美食|小吃|好吃|门票|票价|优惠|免费|预约|闭馆|开放时间|交通|地铁|公交|共享单车|"
    r"住宿|住哪|人均|避坑|注意|学生证|速查|查询|查一下|有哪些|有什么|推荐"
)
_FACT_QUESTION_RE = re.compile(
    r"有什么|有哪些|哪些|推荐|多少|好吃|怎么去|怎么坐|怎么走|如何到达|避坑|门票|票价|"
    r"优惠|免费|开放时间|预约|人均|住哪|住宿|吗|呢|[?？]"
)


def detect_chat_intent(message: str, has_current_plan: bool) -> str:
    """根据消息与是否携带 current_plan 判断场景意图。"""
    text = message.strip()
    asks_question = bool(_QUESTION_RE.search(text))
    if has_current_plan:
        if _REGENERATE_RE.search(text):
            return "generate_plan"
        if _REVISE_VERB_RE.search(text):
            return "revise_plan"
        if _DAY_MENTION_RE.search(text) and not asks_question:
            return "revise_plan"
        if asks_question or _GUIDE_HINT_RE.search(text):
            return "query_guide"
        return "revise_plan"
    if _PLAN_CMD_RE.search(text) and not _FACT_QUESTION_RE.search(text):
        return "generate_plan"
    if _DAY_MENTION_RE.search(text) and not asks_question:
        return "generate_plan"
    if asks_question or _GUIDE_HINT_RE.search(text):
        return "query_guide"
    if _PLAN_CMD_RE.search(text):
        return "generate_plan"
    return "generate_plan"


def _extract_days(text: str, explicit: int | None, fallback: int = 2) -> int:
    if explicit is not None:
        return max(1, min(int(explicit), 7))
    match = re.search(r"([1-7一二两三四五六七])\s*天", text)
    if match:
        raw = match.group(1)
        value = int(raw) if raw.isdigit() else _CN_DAY_NUM.get(raw, fallback)
        return max(1, min(value, 7))
    return fallback


def _extract_budget(text: str, explicit: float | None, fallback: float = 500.0) -> float:
    if explicit is not None:
        return float(explicit)
    patterns = (
        r"预算\s*(?:大概|约|在)?\s*(\d{2,6})",
        r"(?:不超过|控制在|大概|大约|人均)?\s*(\d{2,6})\s*(?:元|块|rmb|RMB)",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            value = float(match.group(1))
            if value > 0:
                return value
    return fallback


# ---------------------------------------------------------------------------
# 校验函数（供 LLMClient.chat_json 使用）
# ---------------------------------------------------------------------------


def _plan_draft_validator(days: int):
    def _validate(data: dict[str, Any]) -> PlanDraft:
        draft = PlanDraft.model_validate(data)
        if len(draft.daily_plans) != days:
            raise ValueError(
                f"daily_plans 数量必须正好等于行程天数 {days}，实际为 {len(draft.daily_plans)}"
            )
        expected = set(PERIOD_ORDER)
        for position, day in enumerate(draft.daily_plans, start=1):
            if len(day.periods) != 3:
                raise ValueError(f"第 {position} 天必须正好 3 个时段（上午、下午、晚上），实际为 {len(day.periods)}")
            names = [p.period for p in day.periods]
            if set(names) != expected:
                raise ValueError(f"第 {position} 天 periods 必须覆盖上午、下午、晚上各一次，实际为 {names}")
        return draft

    return _validate


def _revision_draft_validator(*, days: int, targets: Sequence[dict[str, Any]]):
    target_set = {(int(t["day_index"]), str(t["period"])) for t in targets}

    def _validate(data: dict[str, Any]) -> RevisionBatchDraft:
        draft = RevisionBatchDraft.model_validate(data)
        seen: set[tuple[int, str]] = set()
        for slot in draft.slots:
            if slot.day_index < 1 or slot.day_index > days:
                raise ValueError(f"slot 的 day_index={slot.day_index} 超出原行程天数范围 1-{days}")
            key = (slot.day_index, slot.period)
            if key in seen:
                raise ValueError(f"slots 中时段重复：第 {slot.day_index} 天{slot.period}")
            seen.add(key)
        if target_set:
            if seen != target_set:
                expected_text = "、".join(f"第 {d} 天{p}" for d, p in sorted(target_set))
                actual_text = "、".join(f"第 {d} 天{p}" for d, p in sorted(seen))
                raise ValueError(
                    f"slots 必须且只能覆盖这些时段：{expected_text}；实际输出为：{actual_text}。"
                    "未列出的时段由系统保留，请不要输出。"
                )
        elif len(seen) > 3:
            raise ValueError(f"未指定具体时段时最多修改 3 个时段，实际为 {len(seen)} 个")
        return draft

    return _validate


# ---------------------------------------------------------------------------
# Agent 调度器
# ---------------------------------------------------------------------------


class AgentPlanner:
    """轻量行程规划 Agent：意图识别 → 工具调用 → LLM 生成 → 校验合并。"""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        llm: LLMClient | None = None,
        rag_service: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._llm_instance = llm
        self._rag = rag_service

    # ------------------------------------------------------------------ 依赖
    @property
    def rag(self):
        if self._rag is None:
            self._rag = get_rag_service(self.settings)
        return self._rag

    def _llm(self) -> LLMClient:
        if self._llm_instance is not None:
            return self._llm_instance
        if not self.settings.llm_api_key:
            logger.warning("未配置 LLM_API_KEY，拒绝调用大模型相关接口。")
            raise LLMNotConfiguredError()
        extra_body: dict[str, Any] | None = None
        if self.settings.llm_enable_thinking is not None:
            # 兼容 DashScope 等思考型模型：显式关闭/开启思考，可显著降低结构化输出延迟
            extra_body = {"enable_thinking": self.settings.llm_enable_thinking}
        self._llm_instance = LLMClient(
            api_key=self.settings.llm_api_key,
            base_url=self.settings.llm_base_url,
            model=self.settings.llm_model,
            timeout=self.settings.llm_timeout,
            extra_body=extra_body,
        )
        return self._llm_instance

    def _sections_for(self, city: str) -> list[str]:
        try:
            sections = self.rag.sections_for_city(city)
        except Exception as exc:  # noqa: BLE001 - 章节列表失败不阻塞主流程，后面会回退到命中片段章节
            logger.warning("读取城市章节列表失败（city=%s）：%s", city, exc)
            return []
        return list(sections or [])

    # ------------------------------------------------------------------ 场景 1
    def generate_plan(
        self,
        *,
        city: str,
        days: int,
        budget: float,
        preference: str = DEFAULT_PREFERENCE,
    ) -> TripPlan:
        """场景 1：RAG 检索 + LLM 生成完整学生穷游行程。"""
        llm = self._llm()
        info = resolve_city(city)
        days = max(1, min(int(days), 7))
        budget = float(budget)
        preference_text = _collapse(preference or DEFAULT_PREFERENCE, 300) or DEFAULT_PREFERENCE

        trace = TraceRecorder()
        trace.add(
            "intent",
            f"识别意图：生成行程（{info.name} · {days} 天 · 预算 {_fmt_money(budget)} 元）",
            input={"intent": "generate_plan", "city": info.name, "days": days, "budget": budget},
        )
        trace.add(
            "decompose",
            f"拆解需求：围绕「{_collapse(preference_text, 40)}」分别检索平价景点与学生优惠、平价美食、市内交通、避坑与预算",
            input={"preference": preference_text, "aspects": ["景点优惠", "美食人均", "市内交通", "避坑", "预算"]},
        )

        spot_result = agent_tools.call_tool(
            "query_spots_and_food",
            city=info.name,
            query=f"{preference_text} 平价景点 学生优惠 免费 美食 人均",
            top_k=4,
        )
        trace.add("tool", spot_result.detail, tool=spot_result.tool, input=spot_result.input, hits=spot_result.hits)

        transport_result = agent_tools.call_tool(
            "search_city_guide",
            city=info.name,
            query="交通 地铁 公交 共享单车 步行 机场 火车站 到市区",
            top_k=2,
        )
        trace.add(
            "tool",
            transport_result.detail,
            tool=transport_result.tool,
            input=transport_result.input,
            hits=transport_result.hits,
        )

        pitfall_result = agent_tools.call_tool(
            "search_city_guide",
            city=info.name,
            query=f"避坑 提示 预约 闭馆 注意事项 学生证 住宿 {days} 天预算",
            top_k=2,
        )
        trace.add(
            "tool",
            pitfall_result.detail,
            tool=pitfall_result.tool,
            input=pitfall_result.input,
            hits=pitfall_result.hits,
        )

        hits = _merge_hits(spot_result.hits, transport_result.hits, pitfall_result.hits, limit=9)
        if not hits:
            logger.warning("RAG 未命中任何片段（city=%s），仍继续生成但来源只能回退到城市文档。", info.name)
        sections = self._sections_for(info.name)
        fallback_section = str(hits[0]["section"]) if hits else (sections[0] if sections else "城市概览")

        messages = build_plan_messages(
            city=info.name,
            days=days,
            budget=budget,
            preference=preference_text,
            references=hits,
        )
        trace.add(
            "llm",
            f"调用大模型（{llm.model}）生成 {days} 天结构化行程，要求逐时段标注知识库来源",
            input={"model": llm.model, "references": len(hits), "temperature": 0.4},
        )
        logger.info("场景 1 生成行程：city=%s days=%d budget=%s references=%d", info.name, days, budget, len(hits))
        draft = llm.chat_json(
            messages,
            validator=_plan_draft_validator(days),
            temperature=0.4,
            max_tokens=6000,
        )

        daily_plans: list[DayPlan] = []
        for position, day_draft in enumerate(draft.daily_plans, start=1):
            by_period = {p.period: p for p in day_draft.periods}
            periods: list[PeriodPlan] = []
            for period_name in PERIOD_ORDER:
                item = by_period[period_name]
                doc, section = _normalize_citation(
                    item.source_doc,
                    item.source_section,
                    source_doc=info.source_doc,
                    allowed_sections=sections,
                    fallback_section=fallback_section,
                )
                periods.append(
                    PeriodPlan(
                        period=item.period,
                        title=item.title,
                        spot_name=item.spot_name,
                        category=item.category,
                        transport=item.transport,
                        estimated_cost=round(float(item.estimated_cost), 2),
                        student_tip=item.student_tip,
                        pitfall_tip=item.pitfall_tip,
                        source_doc=doc,
                        source_section=section,
                    )
                )
            day_cost = round(sum(period.estimated_cost for period in periods), 2)
            daily_plans.append(
                DayPlan(
                    day_index=position,
                    date_label=f"第 {position} 天",
                    theme=day_draft.theme,
                    periods=periods,
                    day_estimated_cost=day_cost,
                )
            )

        total_cost = round(sum(day.day_estimated_cost for day in daily_plans), 2)
        sources = _unique_docs(hits, info.source_doc)
        plan_id = f"plan-{uuid.uuid4().hex[:10]}"
        trace.add(
            "validate",
            f"校验结构化结果：{days} 天 × 3 时段，来源字段完整；总预估花费 {_fmt_money(total_cost)} 元"
            f"（预算 {_fmt_money(budget)} 元；{'预算内' if total_cost <= budget else '超出预算'}）",
            input={"days": days, "total_estimated_cost": total_cost, "budget": budget, "sources": sources},
        )
        trace.add(
            "complete",
            f"生成完成：方案编号 {plan_id}，共 {len(daily_plans)} 天、{len(hits)} 个知识片段支撑",
            input={"plan_id": plan_id, "sources": sources},
        )

        plan = TripPlan(
            plan_id=plan_id,
            city=info.name,
            days=days,
            budget=budget,
            total_estimated_cost=total_cost,
            summary=_collapse(draft.summary),
            daily_plans=daily_plans,
            sources=sources,
            updated_at=datetime.now(timezone.utc),
            agent_trace=list(trace.steps),
        )
        logger.info(
            "行程生成成功：plan_id=%s city=%s days=%d total=%s budget=%s sources=%s",
            plan.plan_id,
            plan.city,
            plan.days,
            plan.total_estimated_cost,
            plan.budget,
            plan.sources,
        )
        return plan

    # ------------------------------------------------------------------ 场景 2
    def guide_query(self, city: str, query: str) -> GuideResponse:
        """场景 2：景点美食速查，返回回答 + 要点 + 知识库引用来源。"""
        llm = self._llm()
        info = resolve_city(city)
        clean_query = _collapse(query, 300)
        if not clean_query:
            raise ValueError("查询内容不能为空")

        trace = TraceRecorder()
        trace.add(
            "intent",
            f"识别意图：查询景点美食（{info.name} · 「{clean_query[:40]}」）",
            input={"intent": "query_guide", "city": info.name, "query": clean_query},
        )
        trace.add(
            "decompose",
            "拆解需求：从知识库召回与问题最相关的景点、美食、学生优惠与避坑片段",
            input={"query": clean_query, "top_k": 4},
        )

        result = agent_tools.call_tool(
            "query_spots_and_food",
            city=info.name,
            query=clean_query,
            top_k=4,
        )
        trace.add("tool", result.detail, tool=result.tool, input=result.input, hits=result.hits)
        hits = result.hits
        if not hits:
            result = agent_tools.call_tool("search_city_guide", city=info.name, query=clean_query, top_k=4)
            trace.add("tool", result.detail, tool=result.tool, input=result.input, hits=result.hits)
            hits = result.hits

        messages = build_guide_messages(city=info.name, query=clean_query, references=hits)
        trace.add(
            "llm",
            f"调用大模型（{llm.model}）基于 {len(hits)} 个知识片段组织回答与要点",
            input={"model": llm.model, "references": len(hits), "temperature": 0.2},
        )
        logger.info("场景 2 速查：city=%s query=%r references=%d", info.name, clean_query[:40], len(hits))
        draft = llm.chat_json(
            messages,
            validator=GuideDraft.model_validate,
            temperature=0.2,
            max_tokens=1800,
        )

        sources = _unique_docs(hits, info.source_doc)
        citations: list[GuideSource] = []
        seen_citations: set[tuple[str, str]] = set()
        for hit in hits:
            content = _collapse(str(hit.get("content", "")))
            source_doc = _collapse(str(hit.get("source_doc", ""))) or info.source_doc
            section = _collapse(str(hit.get("section", ""))) or "城市概览"
            key = (source_doc, section)
            if not content or key in seen_citations:
                continue
            seen_citations.add(key)
            try:
                score = max(0.0, float(hit.get("score", 0.0)))
            except (TypeError, ValueError):
                score = 0.0
            citations.append(
                GuideSource(
                    source_doc=source_doc,
                    section=section,
                    score=round(score, 4),
                    excerpt=_collapse(_readable_excerpt(content), 160),
                )
            )
        trace.add(
            "validate",
            f"校验速查结果：回答 {len(draft.answer)} 字、{len(draft.highlights)} 条要点、引用 {len(citations)} 个知识片段（{'、'.join(sources)}）",
            input={"sources": sources, "citations": len(citations)},
        )
        trace.add(
            "complete",
            f"速查完成：共引用 {len(sources)} 个来源文档、{len(citations)} 个片段",
            input={"sources": sources},
        )

        response = GuideResponse(
            city=info.name,
            query=clean_query,
            answer=_collapse(draft.answer),
            highlights=[_collapse(item, 160) for item in draft.highlights if _collapse(item)],
            sources=sources,
            citations=citations,
            agent_trace=list(trace.steps),
        )
        logger.info(
            "速查成功：city=%s sources=%s highlights=%d",
            response.city,
            response.sources,
            len(response.highlights),
        )
        return response

    # ------------------------------------------------------------------ 场景 3
    def _revise(self, current_plan: TripPlan, instruction: str) -> tuple[TripPlan, list[str]]:
        """局部迭代：只替换目标时段，其余天/时段原样保留，plan_id 不变。"""
        llm = self._llm()
        info: CityInfo = resolve_city(current_plan.city)
        clean_instruction = _collapse(instruction, 300)
        if not clean_instruction:
            raise ValueError("修改要求不能为空")
        original_total = float(current_plan.total_estimated_cost)

        trace = TraceRecorder()
        trace.add(
            "intent",
            f"识别意图：迭代修改已有行程（{info.name} · 方案 {current_plan.plan_id} · 「{clean_instruction[:40]}」）",
            input={
                "intent": "revise_plan",
                "city": info.name,
                "plan_id": current_plan.plan_id,
                "instruction": clean_instruction,
            },
        )
        trace.add(
            "decompose",
            "拆解需求：解析修改要求定位目标时段 → 检索可替代的知识库片段 → 只重写目标时段 → 合并回原行程",
            input={"instruction": clean_instruction, "days": current_plan.days},
        )

        plan_result = agent_tools.call_tool("revise_trip_plan", current_plan=current_plan, instruction=clean_instruction)
        trace.add("tool", plan_result.detail, tool=plan_result.tool, input=plan_result.input)
        targets: list[dict[str, Any]] = list(plan_result.data.get("targets") or [])

        rag_result = agent_tools.call_tool(
            "search_city_guide",
            city=info.name,
            query=f"{clean_instruction} 景点 美食 免费 学生优惠 室内 替代方案",
            top_k=4,
        )
        trace.add("tool", rag_result.detail, tool=rag_result.tool, input=rag_result.input, hits=rag_result.hits)
        hits = rag_result.hits
        sections = self._sections_for(info.name)
        fallback_section = str(hits[0]["section"]) if hits else (
            sections[0] if sections else current_plan.daily_plans[0].periods[0].source_section
        )

        messages = build_revision_messages(
            city=info.name,
            days=current_plan.days,
            budget=float(current_plan.budget),
            current_total=original_total,
            current_summary=_collapse(current_plan.summary, 400),
            plan_digest=_plan_digest(current_plan),
            instruction=clean_instruction,
            targets=targets,
            references=hits,
        )
        target_desc = (
            "、".join(f"第 {t['day_index']} 天{t['period']}" for t in targets) if targets else "由模型判断（最多 3 处）"
        )
        trace.add(
            "llm",
            f"调用大模型（{llm.model}）只重写目标时段（{target_desc}）并更新总览",
            input={"model": llm.model, "references": len(hits), "targets": targets, "temperature": 0.2},
        )
        logger.info(
            "场景 3 迭代：plan_id=%s instruction=%r targets=%s references=%d",
            current_plan.plan_id,
            clean_instruction[:40],
            targets,
            len(hits),
        )
        draft = llm.chat_json(
            messages,
            validator=_revision_draft_validator(days=current_plan.days, targets=targets),
            temperature=0.2,
            max_tokens=3000,
        )

        slot_map = {(slot.day_index, slot.period): slot for slot in draft.slots}
        merged_days: list[DayPlan] = []
        changes: list[str] = []
        touched: set[tuple[int, str]] = set()
        for day in current_plan.daily_plans:
            new_periods: list[PeriodPlan] = []
            for period_plan in day.periods:
                key = (day.day_index, period_plan.period)
                slot = slot_map.get(key)
                if slot is None:
                    new_periods.append(period_plan.model_copy(deep=True))
                    continue
                touched.add(key)
                doc, section = _normalize_citation(
                    slot.source_doc,
                    slot.source_section,
                    source_doc=info.source_doc,
                    allowed_sections=sections,
                    fallback_section=fallback_section,
                )
                replacement = PeriodPlan(
                    period=period_plan.period,
                    title=slot.title,
                    spot_name=slot.spot_name,
                    category=slot.category,
                    transport=slot.transport,
                    estimated_cost=round(float(slot.estimated_cost), 2),
                    student_tip=slot.student_tip,
                    pitfall_tip=slot.pitfall_tip,
                    source_doc=doc,
                    source_section=section,
                )
                new_periods.append(replacement)
                note = _collapse(slot.change_note, 80)
                changes.append(
                    f"第 {day.day_index} 天{period_plan.period}：{period_plan.spot_name} → {replacement.spot_name}"
                    + (f"（{note}）" if note else "")
                )
            merged_days.append(
                DayPlan(
                    day_index=day.day_index,
                    date_label=day.date_label,
                    theme=day.theme,
                    periods=new_periods,
                    day_estimated_cost=round(sum(p.estimated_cost for p in new_periods), 2),
                )
            )

        # 兜底：模型返回的时段若因原行程结构异常未能匹配，至少保证有变化或明确失败
        if not touched:
            logger.error("迭代未匹配到任何可替换时段：plan_id=%s targets=%s", current_plan.plan_id, targets)
            raise ValueError("修改要求未能匹配到行程中的有效时段，请换一种说法（例如「把第二天下午换成室内免费景点」）。")

        total_cost = round(sum(day.day_estimated_cost for day in merged_days), 2)
        delta = total_cost - original_total
        if abs(delta) < 1e-6:
            delta_text = "总花费与原来持平"
        elif delta > 0:
            delta_text = f"总花费比原方案多 {_fmt_money(delta)} 元"
        else:
            delta_text = f"总花费比原方案少 {_fmt_money(abs(delta))} 元"
        untouched_days = [d.day_index for d in current_plan.daily_plans if not any(k[0] == d.day_index for k in touched)]
        keep_text = f"未修改的天数（第 {'、'.join(map(str, untouched_days))} 天）与其余时段原样保留" if untouched_days else "未涉及的时段原样保留"
        trace.add(
            "validate",
            f"局部合并：已替换 {len(touched)} 个时段（{'；'.join(changes)}）；{keep_text}；"
            f"总预估花费 {_fmt_money(total_cost)} 元（{delta_text}）；方案编号保持不变",
            input={
                "plan_id": current_plan.plan_id,
                "changed_slots": [f"{d}-{p}" for d, p in sorted(touched)],
                "total_estimated_cost": total_cost,
                "original_total": original_total,
            },
        )
        trace.add(
            "complete",
            f"迭代完成：方案编号 {current_plan.plan_id} 保持不变，共修改 {len(changes)} 个时段",
            input={"plan_id": current_plan.plan_id, "changes": len(changes)},
        )

        sources = list(current_plan.sources)
        for doc in _unique_docs(hits, info.source_doc):
            if doc not in sources:
                sources.append(doc)
        summary = _collapse(draft.summary, 3000) or current_plan.summary
        revised = TripPlan(
            plan_id=current_plan.plan_id,
            city=current_plan.city,
            days=current_plan.days,
            budget=current_plan.budget,
            total_estimated_cost=total_cost,
            summary=summary,
            daily_plans=merged_days,
            sources=sources or [info.source_doc],
            updated_at=datetime.now(timezone.utc),
            agent_trace=list(trace.steps),
        )
        logger.info(
            "迭代成功：plan_id=%s changed=%d total=%s→%s",
            revised.plan_id,
            len(changes),
            original_total,
            total_cost,
        )
        return revised, changes

    def revise_plan(self, current_plan: TripPlan, instruction: str) -> TripPlan:
        """场景 3 对外入口：返回迭代后的行程。"""
        plan, _ = self._revise(current_plan, instruction)
        return plan

    # ------------------------------------------------------------------ 统一入口
    def create_plan(self, payload: PlanRequest) -> TripPlan:
        """/api/v1/plan：无 current_plan → 场景 1；带 current_plan + instruction → 场景 3。"""
        if payload.current_plan is not None:
            instruction = payload.instruction
            if not instruction and payload.preference and payload.preference != DEFAULT_PREFERENCE:
                # 兼容 MVP-0 前端：曾把修改要求放在 preference 字段里
                instruction = payload.preference
            if instruction:
                logger.info(
                    "请求进入场景 3（局部迭代）：plan_id=%s instruction=%r",
                    payload.current_plan.plan_id,
                    instruction[:40],
                )
                return self.revise_plan(payload.current_plan, instruction)
            logger.info("请求携带 current_plan 但未提供修改要求，按原参数重新生成完整行程。")
        logger.info(
            "请求进入场景 1（生成行程）：city=%s days=%s budget=%s preference=%r",
            payload.city,
            payload.days,
            payload.budget,
            payload.preference,
        )
        return self.generate_plan(
            city=payload.city,
            days=payload.days,
            budget=payload.budget,
            preference=payload.preference,
        )

    def query_guide(self, payload: GuideQueryRequest) -> GuideResponse:
        """/api/v1/guide/query：场景 2 景点美食速查。"""
        logger.info("请求进入场景 2（景点美食速查）：city=%s query=%r", payload.city, payload.query[:60])
        return self.guide_query(payload.city, payload.query)

    # ------------------------------------------------------------------ chat
    def _clarify_city(self, intent: str) -> AgentChatResponse:
        names = "、".join(supported_city_names())
        reply = f"想查哪个城市呢？目前知识库收录了 {len(supported_city_names())} 个城市：{names}。可以告诉我城市名，例如「合肥有什么免费景点」。"
        trace = [
            AgentTraceStep(
                step=1,
                action="intent",
                detail=f"识别意图：{intent}，但消息中没有出现已收录城市，先向用户确认城市。",
                input={"intent": intent, "city_found": None},
            )
        ]
        logger.info("chat 未识别到城市，返回澄清提示。")
        return AgentChatResponse(intent=intent, reply=reply, sources=[], agent_trace=trace)

    def chat(self, payload: AgentChatRequest) -> AgentChatResponse:
        """/api/v1/agent/chat：自动判断场景 1 / 2 / 3 并分发。"""
        text = _collapse(payload.message, 500)
        has_plan = payload.current_plan is not None
        intent = detect_chat_intent(text, has_plan)
        logger.info("Agent 对话：intent=%s has_plan=%s message=%r", intent, has_plan, text[:80])

        raw_city = (payload.city or "").strip() or None
        if raw_city is None:
            found = find_city_in_text(text)
            if found is not None:
                raw_city = found.name
            elif payload.current_plan is not None:
                raw_city = payload.current_plan.city
        if not raw_city:
            # 没有大模型 key 时也优先返回配置错误，方便前端统一提示
            self._llm()
            return self._clarify_city(intent)

        if intent == "revise_plan" and payload.current_plan is not None:
            revised, changes = self._revise(payload.current_plan, text)
            change_text = "；".join(changes)
            reply = (
                f"已按「{text}」更新行程：{change_text}。"
                f"未涉及的天数和时段保持原样，方案编号 {revised.plan_id} 不变，总预估 {_fmt_money(revised.total_estimated_cost)} 元。"
            )
            return AgentChatResponse(
                intent="revise_plan",
                reply=reply,
                plan=revised,
                sources=revised.sources,
                agent_trace=revised.agent_trace,
            )

        if intent == "query_guide":
            info = resolve_city(raw_city)
            guide = self.guide_query(info.name, text)
            return AgentChatResponse(
                intent="query_guide",
                reply=guide.answer,
                guide=guide,
                sources=guide.sources,
                agent_trace=guide.agent_trace,
            )

        # 生成行程
        info = resolve_city(raw_city)
        days = _extract_days(
            text,
            payload.days,
            fallback=payload.current_plan.days if payload.current_plan is not None else 2,
        )
        budget = _extract_budget(
            text,
            payload.budget,
            fallback=float(payload.current_plan.budget) if payload.current_plan is not None else 500.0,
        )
        preference = payload.preference or f"学生穷游；用户需求原话：{text}"
        plan = self.generate_plan(city=info.name, days=days, budget=budget, preference=preference)
        budget_text = "在预算内" if plan.total_estimated_cost <= plan.budget else "略超预算，可参考行程里的省钱提示"
        reply = (
            f"已为你在{plan.city}生成 {plan.days} 天学生穷游行程：预估总花费 "
            f"{_fmt_money(plan.total_estimated_cost)} 元（预算 {_fmt_money(plan.budget)} 元，{budget_text}）。"
            f"{plan.summary}"
        )
        return AgentChatResponse(
            intent="generate_plan",
            reply=reply,
            plan=plan,
            sources=plan.sources,
            agent_trace=plan.agent_trace,
        )


def _plan_digest(plan: TripPlan) -> str:
    """把原行程压缩成紧凑文本，供迭代修改时放进提示词（节省 token）。"""
    lines: list[str] = []
    for day in plan.daily_plans:
        lines.append(f"第 {day.day_index} 天｜主题：{day.theme}｜当日预估 {_fmt_money(day.day_estimated_cost)} 元")
        for period in day.periods:
            lines.append(
                f"  - {period.period}｜{period.title}｜景点：{period.spot_name}（{period.category}）｜"
                f"交通：{_collapse(period.transport, 80)}｜花费：{_fmt_money(period.estimated_cost)} 元"
            )
    return "\n".join(lines)


def get_agent() -> AgentPlanner:
    """FastAPI 依赖：按当前环境变量构造 Agent（测试可用 dependency_overrides 替换）。"""
    return AgentPlanner(get_settings())


__all__ = [
    "AgentPlanner",
    "DEFAULT_PREFERENCE",
    "detect_chat_intent",
    "get_agent",
]
