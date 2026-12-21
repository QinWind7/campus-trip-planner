"""基于静态城市知识库的 Mock 行程规划器。

设计要点：
- 核心行程、备选替换素材和预算口径全部来自 data/cities/hefei.md；
- 不接入大模型，但通过 PlannerService 协议把接口层与实现解耦；
- 修改行程复用 POST /api/v1/plan + current_plan，Mock 规则会解析
  “第几天 / 时段 / 室内、免费、公园、夜景”等意图，从知识库备选素材中替换。
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import cast

from app.schemas import DayPlan, PeriodName, PeriodPlan, PlanRequest, TripPlan
from app.services.knowledge_base import (
    AlternativeSlot,
    CityKnowledge,
    CityNotSupportedError,
    CoreSlot,
    KnowledgeBaseError,
    KnowledgeBaseRepository,
    VALID_PERIODS,
    normalize_city,
)

_CN_DIGITS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}

_DAY_CN_PATTERN = re.compile(r"第\s*([0-9]+|[一二三四五六七八九十]+)\s*天")
_DAY_EN_PATTERN = re.compile(r"(?:day|d)\s*([0-9]+)", re.IGNORECASE)
_PERIOD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("上午", re.compile(r"上午|早上|早晨|清晨")),
    ("下午", re.compile(r"下午|午后")),
    ("晚上", re.compile(r"晚上|傍晚|夜里|夜间|夜晚|晚餐|晚饭|夜宵")),
)
_BASE_PREFERENCES = {"学生穷游", "学生党穷游", "穷游"}

# 3 天及以上为“弹性加游”：优先按下面的顺序挑选尚未出现的知识库备选。
_EXTRA_MORNING_ORDER = (
    "大蜀山国家森林公园",
    "安徽省地质博物馆",
    "包公园",
    "骆岗公园",
    "长江180艺术街区",
    "安徽省美术馆",
)
_EXTRA_AFTERNOON_ORDER = (
    "包公园",
    "安徽省地质博物馆",
    "骆岗公园",
    "天鹅湖公园",
    "长江180艺术街区",
    "安徽省美术馆",
    "大蜀山国家森林公园",
)
_EXTRA_EVENING_ORDER = ("天鹅湖公园", "淮河路步行街", "罍街", "官亭路小吃街")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _money(value: float) -> str:
    rounded = round(float(value), 1)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:.1f}"


def _cn_to_int(raw: str) -> int | None:
    text = raw.strip()
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        if (left and left not in _CN_DIGITS) or (right and right not in _CN_DIGITS):
            return None
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(text) == 1 and text in _CN_DIGITS:
        return _CN_DIGITS[text]
    return None


def _meta_number(meta: dict[str, str], key: str) -> float:
    raw = meta.get(key, "")
    try:
        value = float(raw)
    except ValueError as exc:
        raise KnowledgeBaseError(f"知识库 meta.{key} 不是数字：{raw!r}") from exc
    if value < 0:
        raise KnowledgeBaseError(f"知识库 meta.{key} 不能为负数")
    return value


class MockKnowledgePlanner:
    """PlannerService 的 MVP-0 实现：读知识库 + 规则编排。"""

    def __init__(self, repository: KnowledgeBaseRepository | None = None) -> None:
        self._repo = repository or KnowledgeBaseRepository()

    # ------------------------------------------------------------------ 入口
    def create_plan(self, request: PlanRequest) -> TripPlan:
        knowledge = self._repo.get(request.city)
        if (
            request.current_plan is not None
            and request.preference not in _BASE_PREFERENCES
            and self._can_iterate(request, knowledge)
        ):
            return self._iterate(request, knowledge)
        return self._generate(request, knowledge)

    @staticmethod
    def _can_iterate(request: PlanRequest, knowledge: CityKnowledge) -> bool:
        current = request.current_plan
        if current is None:
            return False
        try:
            current_slug, _ = normalize_city(current.city)
        except CityNotSupportedError:
            return False
        return (
            current_slug == knowledge.city
            and current.days == request.days
            and len(current.daily_plans) == request.days
        )

    # ------------------------------------------------------------------ 生成
    def _generate(self, request: PlanRequest, knowledge: CityKnowledge) -> TripPlan:
        daily_plans: list[DayPlan] = []
        for day_index in range(1, request.days + 1):
            if day_index <= 2:
                slots = sorted(
                    (slot for slot in knowledge.core if slot.day == day_index),
                    key=lambda slot: VALID_PERIODS.index(slot.period),
                )
                periods = [self._period_from_core(slot, knowledge) for slot in slots]
                theme = slots[0].theme
            else:
                periods, theme = self._build_extra_day(knowledge, prior_days=daily_plans)
            day_cost = round(sum(period.estimated_cost for period in periods), 2)
            daily_plans.append(
                DayPlan(
                    day_index=day_index,
                    date_label=f"第 {day_index} 天",
                    theme=theme,
                    periods=periods,
                    day_estimated_cost=day_cost,
                )
            )

        total = round(sum(day.day_estimated_cost for day in daily_plans), 2)
        revision_note: str | None = None
        if request.current_plan is not None:
            if self._can_iterate(request, knowledge):
                revision_note = "已按基础偏好重新生成行程。"
            else:
                revision_note = "行程天数或城市已变化，已为你重新生成基础行程。"

        summary = self._compose_summary(knowledge, request, total, revision_note=revision_note)
        return TripPlan(
            plan_id=f"plan_{uuid.uuid4().hex[:10]}",
            city=knowledge.display_name,
            days=request.days,
            budget=float(request.budget),
            total_estimated_cost=total,
            summary=summary,
            daily_plans=daily_plans,
            sources=[knowledge.source_doc],
            updated_at=_now(),
        )

    def _build_extra_day(
        self, knowledge: CityKnowledge, prior_days: list[DayPlan]
    ) -> tuple[list[PeriodPlan], str]:
        used_spots = {period.spot_name for day in prior_days for period in day.periods}
        periods: list[PeriodPlan] = []
        for period_name in VALID_PERIODS:
            alternative = self._pick_extra_alternative(knowledge, period_name, used_spots)
            if alternative is None:
                raise KnowledgeBaseError(f"知识库缺少可用于{period_name}的备选素材")
            periods.append(self._period_from_alternative(alternative, period_name, knowledge))
            used_spots.add(alternative.spot_name)
        theme = knowledge.meta.get("theme_extra", "城市漫游 · 自由探索")
        return periods, theme

    @staticmethod
    def _pick_extra_alternative(
        knowledge: CityKnowledge, period_name: str, used_spots: set[str]
    ) -> AlternativeSlot | None:
        preferred_map = {
            "上午": _EXTRA_MORNING_ORDER,
            "下午": _EXTRA_AFTERNOON_ORDER,
            "晚上": _EXTRA_EVENING_ORDER,
        }
        preferred_order = preferred_map.get(period_name, ())
        by_spot: dict[str, AlternativeSlot] = {}
        for alternative in knowledge.alternatives:
            if period_name in alternative.periods:
                by_spot.setdefault(alternative.spot_name, alternative)

        for spot_name in preferred_order:
            candidate = by_spot.get(spot_name)
            if candidate is not None and candidate.spot_name not in used_spots:
                return candidate
        # 备选素材用完时允许复用，保证 4 天以上也能生成完整行程。
        for spot_name in preferred_order:
            candidate = by_spot.get(spot_name)
            if candidate is not None:
                return candidate
        for alternative in knowledge.alternatives:
            if period_name in alternative.periods:
                return alternative
        return None

    @staticmethod
    def _period_from_core(slot: CoreSlot, knowledge: CityKnowledge) -> PeriodPlan:
        return PeriodPlan(
            period=cast(PeriodName, slot.period),
            title=slot.title,
            spot_name=slot.spot_name,
            category=slot.category,
            transport=slot.transport,
            estimated_cost=slot.estimated_cost,
            student_tip=slot.student_tip,
            pitfall_tip=slot.pitfall_tip,
            source_doc=knowledge.source_doc,
        )

    @staticmethod
    def _period_from_alternative(
        alternative: AlternativeSlot, period_name: str, knowledge: CityKnowledge
    ) -> PeriodPlan:
        return PeriodPlan(
            period=cast(PeriodName, period_name),
            title=alternative.title,
            spot_name=alternative.spot_name,
            category=alternative.category,
            transport=alternative.transport,
            estimated_cost=alternative.estimated_cost,
            student_tip=alternative.student_tip,
            pitfall_tip=alternative.pitfall_tip,
            source_doc=knowledge.source_doc,
        )

    # ------------------------------------------------------------------ 迭代
    def _iterate(self, request: PlanRequest, knowledge: CityKnowledge) -> TripPlan:
        current = request.current_plan
        if current is None:  # pragma: no cover - 由 create_plan 保证
            raise KnowledgeBaseError("缺少 current_plan，无法修改行程")

        plan = current.model_copy(deep=True)
        instruction = self._clean_instruction(request.preference)
        plan.city = knowledge.display_name
        plan.budget = float(request.budget)
        plan.days = request.days
        plan.sources = [knowledge.source_doc]
        plan.updated_at = _now()

        target_day, was_clamped = self._parse_target_day(instruction, len(plan.daily_plans))
        day_plan = next((day for day in plan.daily_plans if day.day_index == target_day), None)
        if day_plan is None:
            day_plan = plan.daily_plans[target_day - 1]
            target_day = day_plan.day_index
        clamp_prefix = (
            f"当前行程共 {len(plan.daily_plans)} 天，已定位到第 {target_day} 天。"
            if was_clamped
            else ""
        )

        target_period = self._parse_target_period(instruction)
        target_index = next(
            (index for index, period in enumerate(day_plan.periods) if period.period == target_period),
            None,
        )
        if target_index is None:
            target_index = len(day_plan.periods) - 1
            target_period = str(day_plan.periods[target_index].period)
            clamp_prefix += f"该日没有独立的{target_period}安排，已调整最后一个时段。"

        target = day_plan.periods[target_index]
        replacement, matched_preference = self._select_replacement(
            plan=plan,
            target_day=target_day,
            target_period=target_period,
            target_spot=target.spot_name,
            instruction=instruction,
            knowledge=knowledge,
        )

        if replacement is None:
            note = (
                f"{clamp_prefix}第 {target_day} 天{target_period}目前没有更合适的备选，"
                "本次未改动时段；可以换个时段或偏好再试。"
            )
        elif replacement.spot_name == target.spot_name:
            note = (
                f"{clamp_prefix}第 {target_day} 天{target_period}已经是「{target.title}」，"
                "本次未改动时段；可以换个时段或偏好再试。"
            )
        else:
            day_plan.periods[target_index] = self._period_from_alternative(
                replacement, target_period, knowledge
            )
            day_plan.day_estimated_cost = round(
                sum(period.estimated_cost for period in day_plan.periods), 2
            )
            short_instruction = instruction[:60] + ("…" if len(instruction) > 60 else "")
            if matched_preference:
                note = (
                    f"{clamp_prefix}已按「{short_instruction}」调整：第 {target_day} 天{target_period}"
                    f"改为「{replacement.title}」（{replacement.spot_name}；费用口径：{replacement.cost_note}）。"
                )
            else:
                note = (
                    f"{clamp_prefix}已按你的要求调整第 {target_day} 天{target_period}："
                    f"换成免费备选「{replacement.title}」（{replacement.spot_name}；"
                    f"费用口径：{replacement.cost_note}）。当前 Mock 规则尚未识别更细的偏好，"
                    "接入大模型后可支持更自由的自然语言修改。"
                )

        plan.total_estimated_cost = round(
            sum(day.day_estimated_cost for day in plan.daily_plans), 2
        )
        plan.summary = self._compose_summary(
            knowledge, request, plan.total_estimated_cost, revision_note=note
        )
        return plan

    @staticmethod
    def _clean_instruction(preference: str) -> str:
        text = " ".join(preference.split())
        # 避免用户输入中的“省钱提示：”干扰前端对 summary 的展示拆分。
        return text.replace("省钱提示：", "省钱提示:").strip()

    @staticmethod
    def _parse_target_day(instruction: str, total_days: int) -> tuple[int, bool]:
        parsed: int | None = None
        match = _DAY_CN_PATTERN.search(instruction)
        if match:
            parsed = _cn_to_int(match.group(1))
        if parsed is None:
            match_en = _DAY_EN_PATTERN.search(instruction)
            if match_en:
                parsed = int(match_en.group(1))

        if parsed is None:
            parsed = 2 if total_days >= 2 else 1
            return max(1, min(parsed, total_days)), False

        clamped = False
        if parsed < 1:
            parsed = 1
            clamped = True
        elif parsed > total_days:
            parsed = total_days
            clamped = True
        return parsed, clamped

    @staticmethod
    def _parse_target_period(instruction: str) -> str:
        best_period: str | None = None
        best_position: int | None = None
        for period_name, pattern in _PERIOD_PATTERNS:
            match = pattern.search(instruction)
            if match and (best_position is None or match.start() < best_position):
                best_period = period_name
                best_position = match.start()
        if best_period is not None:
            return best_period
        if any(token in instruction for token in ("夜市", "夜宵", "夜景", "晚餐", "晚饭")):
            return "晚上"
        return "下午"

    @staticmethod
    def _select_replacement(
        plan: TripPlan,
        target_day: int,
        target_period: str,
        target_spot: str,
        instruction: str,
        knowledge: CityKnowledge,
    ) -> tuple[AlternativeSlot | None, bool]:
        """返回 (备选素材, 是否命中用户明确偏好)。

        若最高分备选就是当前景点，会优先换一个同样命中偏好的其他备选；
        只有没有其他命中项时才视为“已经是该景点”，返回原景点表示无需改动。
        """
        used_elsewhere = {
            period.spot_name
            for day in plan.daily_plans
            for period in day.periods
            if not (day.day_index == target_day and period.period == target_period)
        }
        candidates = [
            alternative
            for alternative in knowledge.alternatives
            if target_period in alternative.periods
            and alternative.spot_name not in used_elsewhere
        ]
        if not candidates:
            return None, False

        haystack = instruction.lower()
        scored: list[tuple[int, int, AlternativeSlot]] = []
        for order, alternative in enumerate(candidates):
            score = sum(
                1 for keyword in alternative.keywords if keyword and keyword.lower() in haystack
            )
            scored.append((score, order, alternative))

        best_score = max(item[0] for item in scored)
        if best_score <= 0:
            # 没有任何关键词命中时，默认换成该时段第一个与当前不同的免费备选。
            for alternative in candidates:
                if alternative.spot_name != target_spot:
                    return alternative, False
            return candidates[0], False

        other_matches = [
            item for item in scored if item[0] > 0 and item[2].spot_name != target_spot
        ]
        if other_matches:
            best = max(other_matches, key=lambda item: (item[0], -item[1]))
            return best[2], True

        # 命中的只有当前景点本身，例如“换成合柴1972”而下午已经是合柴1972。
        best = max(scored, key=lambda item: (item[0], -item[1]))
        return best[2], True

    # ------------------------------------------------------------------ 汇总
    def _compose_summary(
        self,
        knowledge: CityKnowledge,
        request: PlanRequest,
        total: float,
        revision_note: str | None = None,
    ) -> str:
        meta = knowledge.meta
        city = knowledge.display_name
        days = request.days
        budget = float(request.budget)
        total = round(float(total), 2)
        not_included = meta.get("not_included", "不含出发地往返大交通与住宿")
        budget_tip = meta.get("budget_tip", "优先免费景点，学生证随身带，自带水杯。")
        lodging_per_night = _meta_number(meta, "lodging_per_night")
        intercity_reserve = _meta_number(meta, "intercity_reserve")

        parts: list[str] = []
        if revision_note:
            parts.append(revision_note)
        parts.append(
            f"{city} {days} 天学生穷游，市内人均预估 {_money(total)} 元"
            f"（含餐饮、市内交通与门票，{not_included}）。"
        )
        if days > 2:
            parts.append("第 3 天起为基于备选素材的弹性加游，接入 RAG 后会按天数重新检索编排。")

        nights = max(days - 1, 0)
        lodging = nights * lodging_per_night
        all_in = total + lodging + intercity_reserve
        if nights > 0:
            parts.append(
                f"按 {nights} 晚青旅约 {_money(lodging)} 元、城际往返预留 "
                f"{_money(intercity_reserve)} 元估算，全程参考约 {_money(all_in)} 元，"
            )
        else:
            parts.append(
                f"按城际往返预留 {_money(intercity_reserve)} 元估算，全程参考约 {_money(all_in)} 元，"
            )
        if all_in <= budget:
            parts.append(f"比 {_money(budget)} 元预算低 {_money(budget - all_in)} 元，仍在预算内。")
        else:
            parts.append(
                f"超出 {_money(budget)} 元预算 {_money(all_in - budget)} 元，"
                "建议缩短天数或把付费项目换成免费备选。"
            )
        parts.append(f"省钱提示：{budget_tip}")
        return "".join(parts)
