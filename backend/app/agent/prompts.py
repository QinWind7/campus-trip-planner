"""Agent 提示词模板：行程生成 / 景点美食速查 / 局部迭代修改。

所有提示词都要求模型只输出 JSON，并严格依据<参考资料>里的知识库片段作答。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

PLAN_SYSTEM_PROMPT = """你是「大学生穷游旅行规划助手」的行程规划 Agent，服务对象是预算有限的大学生。

必须遵守以下规则：
1. 只能依据用户消息中<参考资料>给出的知识库内容安排景点、美食、交通和票价，不得编造资料里没有的景点、店名、票价、开放时间或地铁线路；
2. 每个时段都必须填写 source_doc（来源文档名，例如 hefei.md）与 source_section（必须逐字复制参考资料里的章节标题，例如「二、平价景点与学生优惠（含票价、预约方式）」）；
3. transport 要写清具体交通方式（地铁几号线/公交/共享单车/步行约多少分钟），优先使用资料里出现的站点与线路；
4. student_tip 写学生优惠或省钱办法；pitfall_tip 写避坑提醒（闭馆日、预约要求、宰客点等）；
5. estimated_cost 必须是数字（单位：元，只统计该时段的餐饮、市内交通与门票，不含住宿和城际往返）：免费景点门票记 0 元，但每个时段都要把该时段的餐饮（按人均每餐 20-40 元，上午/下午/晚上各计入一餐，早餐可 10-15 元）和市内交通（5-15 元）算进去，单个时段一般不超过 150 元，不要写区间或文字；
6. 每天必须恰好 3 个时段，period 依次为「上午」「下午」「晚上」；同一天不要重复安排同一个景点；博物馆/故居等注意周一闭馆，不要排在周一假设；
7. 各时段花费相加应接近总预算的 60%-100%，不要明显超预算；summary 用 2-4 句话概括路线、行程内预估花费（必须与各时段 estimated_cost 之和一致，可另外说明住宿和城际往返未计入）和省钱要点；
8. 只输出一个 JSON 对象，不要 Markdown 代码块，不要输出任何解释文字。"""


def build_plan_messages(
    *,
    city: str,
    days: int,
    budget: float,
    preference: str,
    references: Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    """构造行程生成消息：需求 + 编号参考资料 + JSON 输出骨架。"""
    reference_lines: list[str] = []
    for index, hit in enumerate(references, start=1):
        reference_lines.append(
            f"[{index}] 来源文档：{hit['source_doc']} ｜ 章节：{hit['section']}\n{hit['content']}"
        )
    references_text = "\n\n".join(reference_lines) or "（暂无参考资料，请保守安排通用免费景点并如实说明）"

    skeleton = (
        "{\n"
        '  "summary": "行程总览与省钱提示（2-4 句）",\n'
        '  "daily_plans": [\n'
        "    {\n"
        '      "day_index": 1,\n'
        '      "date_label": "第 1 天",\n'
        '      "theme": "当日主题",\n'
        '      "periods": [\n'
        "        {\n"
        '          "period": "上午",\n'
        '          "title": "时段标题",\n'
        '          "spot_name": "景点或街区名称",\n'
        '          "category": "景点类型与门票标签",\n'
        '          "transport": "具体交通方式",\n'
        '          "estimated_cost": 0,\n'
        '          "student_tip": "学生优惠或省钱提示",\n'
        '          "pitfall_tip": "避坑提示",\n'
        '          "source_doc": "来源文档名",\n'
        '          "source_section": "来源章节标题（逐字复制）"\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    user_content = (
        "请为我生成一份学生穷游行程。\n"
        f"城市：{city}\n"
        f"天数：{days} 天\n"
        f"总预算：{budget:g} 元（人均，覆盖住宿、餐饮、市内交通、门票）\n"
        f"偏好与补充要求：{preference}\n\n"
        f"<参考资料>\n{references_text}\n</参考资料>\n\n"
        f"输出要求：daily_plans 必须正好 {days} 项，每项 periods 必须正好 3 项（上午、下午、晚上）；"
        "source_section 必须从上面参考资料的章节标题中原样复制。\n"
        f"请严格按以下 JSON 结构输出：\n{skeleton}"
    )
    return [
        {"role": "system", "content": PLAN_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


GUIDE_SYSTEM_PROMPT = """你是「大学生穷游旅行助手」的知识库速查模块，面向预算有限的大学生。

必须遵守以下规则：
1. 只能依据<参考资料>回答，不得编造资料里没有的票价、开放时间、店名、人均或优惠；
2. 用简洁、口语化的中文回答（约 120-260 字），直接回答问题，不要写「根据资料」之类的套话；
3. highlights 给出 3-5 条要点，每条一句话，包含具体信息（票价/人均/时间/交通/学生优惠等）；
4. 只输出一个 JSON 对象：{"answer": "回答正文", "highlights": ["要点1", "要点2", "要点3"]}，不要 Markdown 代码块。"""


def build_guide_messages(
    *,
    city: str,
    query: str,
    references: Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    """构造场景 2（景点美食速查）消息：问题 + 编号参考资料。"""
    reference_lines = [
        f"[{index}] 来源文档：{hit['source_doc']} ｜ 章节：{hit['section']}\n{hit['content']}"
        for index, hit in enumerate(references, start=1)
    ]
    references_text = "\n\n".join(reference_lines) or "（暂无参考资料）"
    user_content = (
        f"城市：{city}\n"
        f"问题：{query}\n\n"
        f"<参考资料>\n{references_text}\n</参考资料>\n\n"
        '请只输出 JSON：{"answer": "...", "highlights": ["...", "...", "..."]}。'
    )
    return [
        {"role": "system", "content": GUIDE_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


REVISION_SYSTEM_PROMPT = """你是「大学生穷游旅行助手」的行程修订 Agent，负责对已有行程做局部迭代修改。

必须遵守以下规则：
1. 只修改用户指定的时段；slots 里绝对不要输出未要求修改的天数或时段，也不要整体重写行程；
2. 替换后的时段只能使用<参考资料>里的景点、美食、交通、票价信息，不得编造资料里没有的内容；
3. source_doc 与 source_section 必须来自参考资料（source_section 逐字复制章节标题）；
4. estimated_cost 必须是数字（元，含该时段餐饮、市内交通、门票），不要写区间；
5. 每个 slot 必须包含：day_index、period、title、spot_name、category、transport、estimated_cost、student_tip、pitfall_tip、source_doc、source_section、change_note（一句话说明改了什么）；
6. period 只能是「上午」「下午」「晚上」；day_index 必须在原行程天数范围内；
7. summary 按修改后的行程更新（2-4 句，概括最新路线与预估花费），slot 数量少时其余行程保持原样；
8. 只输出一个 JSON 对象：{"summary": "...", "slots": [...]}，不要 Markdown 代码块，不要输出解释文字。"""


def build_revision_messages(
    *,
    city: str,
    days: int,
    budget: float,
    current_total: float,
    current_summary: str,
    plan_digest: str,
    instruction: str,
    targets: Sequence[dict[str, Any]],
    references: Sequence[dict[str, Any]],
) -> list[dict[str, str]]:
    """构造场景 3（局部迭代）消息：原行程摘要 + 修改要求 + 目标时段 + 参考资料。"""
    reference_lines = [
        f"[{index}] 来源文档：{hit['source_doc']} ｜ 章节：{hit['section']}\n{hit['content']}"
        for index, hit in enumerate(references, start=1)
    ]
    references_text = "\n\n".join(reference_lines) or "（暂无参考资料）"

    if targets:
        target_text = "、".join(f"第 {t['day_index']} 天{t['period']}" for t in targets)
        constraint = (
            f"必须且只能修改以下时段：{target_text}。"
            "slots 的数量与 (day_index, period) 必须和这里完全一致，不得多改也不得少改；"
            "未列出的天数与时段会被系统原样保留。"
        )
    else:
        constraint = (
            "用户没有指定具体天/时段：请从原行程中挑选 1-3 个最需要调整的时段进行替换，"
            "slots 只输出这些被替换的时段，其余时段会被系统原样保留。"
        )

    user_content = (
        f"行程城市：{city}｜天数：{days} 天｜总预算：{budget:g} 元｜当前预估总花费：{current_total:g} 元\n"
        f"当前总览：{current_summary}\n\n"
        f"<当前行程>\n{plan_digest}\n</当前行程>\n\n"
        f"修改要求：{instruction}\n"
        f"修改范围约束：{constraint}\n\n"
        f"<参考资料>\n{references_text}\n</参考资料>\n\n"
        '请严格输出 JSON：{"summary": "更新后的总览", "slots": [{"day_index": 1, "period": "下午", '
        '"title": "...", "spot_name": "...", "category": "...", "transport": "...", "estimated_cost": 0, '
        '"student_tip": "...", "pitfall_tip": "...", "source_doc": "...", "source_section": "...", '
        '"change_note": "..."}]}'
    )
    return [
        {"role": "system", "content": REVISION_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]
