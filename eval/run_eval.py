"""MVP-3 评测脚本：逐条请求后端（本地 8000 或容器 8080）并校验，输出 eval/report.md。

用法（在项目根目录执行）：
    backend/.venv/Scripts/python.exe eval/run_eval.py
    backend/.venv/Scripts/python.exe eval/run_eval.py --list
    backend/.venv/Scripts/python.exe eval/run_eval.py --case s1-generate-hefei-2d
    backend/.venv/Scripts/python.exe eval/run_eval.py --base-url http://127.0.0.1:8000
    backend/.venv/Scripts/python.exe eval/run_eval.py --base-url http://127.0.0.1:8080 --db-mode docker

前置条件：
- 后端已启动：cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
- backend/.env 已配置 LLM_API_KEY、MYSQL_URL（“无 Key”用例会自动拉起一个空 Key 的临时后端实例）
- 容器验证（--base-url http://127.0.0.1:8080 --db-mode docker）时，后端与 MySQL 均在 docker compose 内，宿主机本地 .env 只需提供 LLM_API_KEY 供“无 Key”临时实例对照
- 报告不包含任何密钥、密码或完整数据库连接串
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
DATA_DIR = ROOT / "data" / "cities"
CASES_PATH = Path(__file__).resolve().parent / "cases.json"
REPORT_PATH = Path(__file__).resolve().parent / "report.md"

PERIOD_ORDER = ["上午", "下午", "晚上"]
# 知识库切片器对「第一个二级标题之前的引言段落」使用的章节名
KB_PREFACE_SECTION = "文档说明"
PERIOD_FIELDS = [
    "period",
    "title",
    "spot_name",
    "category",
    "transport",
    "estimated_cost",
    "student_tip",
    "pitfall_tip",
    "source_doc",
    "source_section",
]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def load_env() -> None:
    """读取 backend/.env（不覆盖已有环境变量），供数据库审计与临时实例复用。"""
    try:
        from dotenv import load_dotenv  # noqa: PLC0415

        load_dotenv(BACKEND_DIR / ".env", override=False)
    except ImportError:  # pragma: no cover - 使用后端 venv 运行时必然可用
        pass


def kb_sections(source_doc: str) -> list[str]:
    """读取本地知识库 Markdown 的二级标题（章节）列表。"""
    path = DATA_DIR / source_doc
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [match.strip() for match in re.findall(r"^##\s+(.+?)\s*$", text, flags=re.MULTILINE)]


def period_map(plan: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    mapping: dict[tuple[str, str], dict[str, Any]] = {}
    for day in plan.get("daily_plans") or []:
        for period in day.get("periods") or []:
            mapping[(str(day.get("day_index")), str(period.get("period")))] = period
    return mapping


def money(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(number)) if number.is_integer() else f"{number:.1f}"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@dataclass
class CaseReport:
    id: str
    title: str
    ok: bool = True
    duration: float = 0.0
    summary: str = ""
    checks: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


@dataclass
class EvalContext:
    client: Any
    db_mode: str = "local"
    saved: dict[str, Any] = field(default_factory=dict)
    results: dict[str, dict[str, Any]] = field(default_factory=dict)
    case_ok: dict[str, bool] = field(default_factory=dict)

    def request(self, method: str, path: str, **kwargs: Any) -> tuple[int, Any]:
        response = self.client.request(method, path, **kwargs)
        try:
            body = response.json()
        except ValueError:
            body = {"raw": response.text[:500]}
        return response.status_code, body


class Checker:
    """收集单个用例的 ✓ / ✗ 校验结果与摘要。"""

    def __init__(self) -> None:
        self.checks: list[str] = []
        self.failures: list[str] = []
        self.summary: str = ""

    def check(self, condition: bool, ok_msg: str, fail_msg: str) -> bool:
        if condition:
            self.checks.append(ok_msg)
            return True
        self.failures.append(fail_msg)
        return False

    def fail(self, message: str) -> None:
        self.failures.append(message)


def _detail_text(body: Any) -> str:
    if isinstance(body, dict):
        detail = body.get("detail")
        if isinstance(detail, str):
            return detail
        return json.dumps(body, ensure_ascii=False)
    return str(body)


# ---------------------------------------------------------------------------
# 各类型用例
# ---------------------------------------------------------------------------


def _validate_plan_structure(c: Checker, plan: dict[str, Any], *, days: int, source_doc: str) -> None:
    daily_plans = plan.get("daily_plans") or []
    c.check(len(daily_plans) == days, f"daily_plans 共 {days} 天", f"daily_plans 应为 {days} 天，实际 {len(daily_plans)} 天")
    c.check(plan.get("days") == days, f"days={days}", f"days 应为 {days}，实际 {plan.get('days')}")

    missing_fields: list[str] = []
    wrong_source: list[str] = []
    wrong_order: list[str] = []
    total = 0.0
    for position, day in enumerate(daily_plans, start=1):
        periods = day.get("periods") or []
        order = [item.get("period") for item in periods]
        if order != PERIOD_ORDER:
            wrong_order.append(f"第 {position} 天 {order}")
        for item in periods:
            for field_name in PERIOD_FIELDS:
                if item.get(field_name) in (None, ""):
                    missing_fields.append(f"D{position}-{item.get('period')}.{field_name}")
            if item.get("source_doc") != source_doc:
                wrong_source.append(f"D{position}-{item.get('period')}={item.get('source_doc')}")
            total += float(item.get("estimated_cost") or 0)
        day_sum = sum(float(item.get("estimated_cost") or 0) for item in periods)
        if abs(float(day.get("day_estimated_cost") or 0) - day_sum) > 0.011:
            c.fail(f"第 {position} 天 day_estimated_cost 与时段之和不一致")
    c.check(not wrong_order, "每天时段顺序为 上午/下午/晚上", f"时段顺序异常：{'; '.join(wrong_order)}")
    c.check(not missing_fields, f"全部时段包含 {len(PERIOD_FIELDS)} 个必填字段", f"时段缺少字段：{', '.join(missing_fields[:6])}")
    c.check(
        not wrong_source,
        f"全部时段 source_doc 均为 {source_doc}",
        f"以下时段来源文档不是 {source_doc}：{', '.join(wrong_source[:6])}",
    )
    c.check(
        abs(float(plan.get("total_estimated_cost") or 0) - total) < 0.011,
        f"total_estimated_cost 与各时段花费一致（¥{money(plan.get('total_estimated_cost'))}）",
        f"total_estimated_cost={plan.get('total_estimated_cost')} 与时段合计 {total} 不一致",
    )


def run_plan_generate(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    params = case["params"]
    expect = case.get("expect") or {}
    status, plan = ctx.request("POST", "/api/v1/plan", json=params)
    if not c.check(status == 200, "POST /api/v1/plan → 200", f"POST /api/v1/plan 应为 200，实际 {status}：{_detail_text(plan)[:160]}"):
        return
    source_doc = expect.get("source_doc", "hefei.md")
    c.check(plan.get("city") == expect.get("city"), f"city={plan.get('city')}", f"city 应为 {expect.get('city')}，实际 {plan.get('city')}")
    _validate_plan_structure(c, plan, days=int(expect.get("days", params["days"])), source_doc=source_doc)
    c.check(
        abs(float(plan.get("budget") or 0) - float(expect.get("budget", params["budget"]))) < 0.01,
        f"budget={money(plan.get('budget'))}",
        f"budget 应为 {params['budget']}，实际 {plan.get('budget')}",
    )
    c.check(plan.get("plan_id", "").startswith("plan-"), f"plan_id={plan.get('plan_id')}", "plan_id 格式异常")
    c.check(source_doc in (plan.get("sources") or []), f"sources 包含 {source_doc}", f"sources 缺少 {source_doc}：{plan.get('sources')}")

    actions = [step.get("action") for step in plan.get("agent_trace") or []]
    for action in ("intent", "decompose", "tool", "llm", "validate", "complete"):
        c.check(action in actions, f"agent_trace 含动作 {action}", f"agent_trace 缺少动作 {action}（实际 {actions}）")
    tools = [step.get("tool") for step in plan.get("agent_trace") or [] if step.get("action") == "tool"]
    for tool in ("query_spots_and_food", "search_city_guide"):
        c.check(tool in tools, f"调用工具 {tool}", f"agent_trace 缺少工具 {tool}（实际 {tools}）")

    # 自动写入 trips：历史列表里应能找到该 plan_id
    trips_status, trips_body = ctx.request("GET", "/api/v1/trips")
    trips = trips_body.get("trips") if isinstance(trips_body, dict) else None
    c.check(
        trips_status == 200 and isinstance(trips, list) and any(t.get("plan_id") == plan.get("plan_id") for t in trips),
        "已写入 trips（历史列表命中该 plan_id）",
        f"历史列表未找到刚生成的行程（HTTP {trips_status}）",
    )

    ctx.saved["plan"] = plan
    ctx.results[case["id"]] = plan
    c.summary = (
        f"plan_id={plan.get('plan_id')}，{plan.get('city')} {plan.get('days')} 天，预算 ¥{money(plan.get('budget'))}，"
        f"预估 ¥{money(plan.get('total_estimated_cost'))}，sources={plan.get('sources')}"
    )


def run_guide_query(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    params = case["params"]
    expect = case.get("expect") or {}
    status, guide = ctx.request("POST", "/api/v1/guide/query", json=params)
    if not c.check(status == 200, "POST /api/v1/guide/query → 200", f"速查接口应为 200，实际 {status}：{_detail_text(guide)[:160]}"):
        return
    c.check(guide.get("city") == expect.get("city"), f"city={guide.get('city')}", f"city 应为 {expect.get('city')}")
    answer = guide.get("answer") or ""
    c.check(
        len(answer) >= int(expect.get("min_answer_len", 20)),
        f"answer {len(answer)} 字",
        f"answer 过短（{len(answer)} 字）",
    )
    highlights = guide.get("highlights") or []
    c.check(
        len(highlights) >= int(expect.get("min_highlights", 3)),
        f"highlights {len(highlights)} 条",
        f"highlights 数量不足（{len(highlights)}）",
    )
    source_doc = expect.get("source_doc", "hefei.md")
    c.check(source_doc in (guide.get("sources") or []), f"sources 包含 {source_doc}", f"sources 缺少 {source_doc}：{guide.get('sources')}")
    citations = guide.get("citations") or []
    c.check(len(citations) >= int(expect.get("min_citations", 1)), f"citations {len(citations)} 条", "citations 为空")
    c.check(
        all(cit.get("source_doc") and cit.get("section") and cit.get("excerpt") for cit in citations),
        "每条引用都带 source_doc / section / excerpt",
        "存在缺少 source_doc / section / excerpt 的引用",
    )
    tools = [step.get("tool") for step in guide.get("agent_trace") or [] if step.get("action") == "tool"]
    c.check("query_spots_and_food" in tools, "调用工具 query_spots_and_food", f"agent_trace 缺少工具调用：{tools}")
    c.summary = f"{guide.get('city')} · sources={guide.get('sources')} · citations={len(citations)} · highlights={len(highlights)}"


def run_source_citation(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    params = case["params"]
    expect = case.get("expect") or {}
    source_doc = expect.get("source_doc", "luoyang.md")
    sections = kb_sections(source_doc)
    c.check(bool(sections), f"本地知识库 {source_doc} 含 {len(sections)} 个章节", f"本地知识库缺少 {source_doc} 或无法解析章节")

    status, guide = ctx.request("POST", "/api/v1/guide/query", json=params)
    if not c.check(status == 200, "POST /api/v1/guide/query → 200", f"速查接口应为 200，实际 {status}：{_detail_text(guide)[:160]}"):
        return
    c.check(source_doc in (guide.get("sources") or []), f"sources 包含 {source_doc}", f"sources 缺少 {source_doc}：{guide.get('sources')}")
    citations = guide.get("citations") or []
    c.check(len(citations) >= 1, f"返回 {len(citations)} 条引用片段", "citations 为空")

    bad_docs = [cit for cit in citations if cit.get("source_doc") != source_doc]
    c.check(not bad_docs, "全部引用 source_doc 与城市知识库一致", f"存在跨城市引用：{[cit.get('source_doc') for cit in bad_docs]}")
    allowed_sections = set(sections) | {KB_PREFACE_SECTION}
    bad_sections = [cit.get("section") for cit in citations if cit.get("section") not in allowed_sections]
    c.check(
        not bad_sections,
        "全部引用章节均存在于本地知识库（二级标题或文档说明）",
        f"引用章节不在 {source_doc} 中：{bad_sections}",
    )
    c.check(
        all(isinstance(cit.get("score"), (int, float)) and cit.get("score") >= 0 for cit in citations),
        "引用片段均带有效相关度分数",
        "存在缺少有效 score 的引用",
    )

    # 同时校验已生成行程的每个时段来源章节都真实存在
    plan_case = expect.get("check_plan_case")
    if plan_case:
        plan = ctx.results.get(plan_case)
        if not isinstance(plan, dict):
            c.fail(f"依赖的行程用例 {plan_case} 未成功，无法校验行程来源章节")
        else:
            plan_doc = expect.get("plan_source_doc", "hefei.md")
            plan_sections = kb_sections(plan_doc)
            plan_allowed = set(plan_sections) | {KB_PREFACE_SECTION}
            periods = [period for day in plan.get("daily_plans") or [] for period in day.get("periods") or []]
            bad_plan = [
                f"D{day.get('day_index')}-{period.get('period')}:{period.get('source_section')}"
                for day in plan.get("daily_plans") or []
                for period in day.get("periods") or []
                if period.get("source_doc") != plan_doc or period.get("source_section") not in plan_allowed
            ]
            c.check(
                not bad_plan,
                f"已生成行程的 {len(periods)} 个时段来源章节均存在于 {plan_doc}",
                f"行程时段来源异常：{bad_plan[:5]}",
            )
    c.summary = f"{guide.get('city')} · {source_doc} · 引用 {len(citations)} 条，章节与本地知识库核对一致"


def run_plan_revise(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    original = ctx.saved.get("plan")
    if not isinstance(original, dict):
        c.fail("依赖的行程用例 s1-generate-hefei-2d 未成功，无法执行迭代修改")
        return
    params = case["params"]
    expect = case.get("expect") or {}
    payload = {
        "city": original["city"],
        "days": original["days"],
        "budget": original["budget"],
        "instruction": params["instruction"],
        "current_plan": original,
    }
    status, revised = ctx.request("POST", "/api/v1/plan", json=payload)
    if not c.check(status == 200, "POST /api/v1/plan（带 current_plan + instruction）→ 200", f"迭代接口应为 200，实际 {status}：{_detail_text(revised)[:160]}"):
        return
    c.check(revised.get("plan_id") == original.get("plan_id"), f"plan_id 保持不变：{original.get('plan_id')}", f"plan_id 发生变化：{original.get('plan_id')} → {revised.get('plan_id')}")

    old_map = period_map(original)
    new_map = period_map(revised)
    changed = sorted([list(key) for key in old_map if old_map[key] != new_map.get(key)])
    wanted_changed = sorted([[str(a), str(b)] for a, b in expect.get("changed_slots", [["2", "下午"]])])
    c.check(changed == wanted_changed, f"仅变化时段：{changed}", f"变化时段应为 {wanted_changed}，实际 {changed}")

    for slot in expect.get("unchanged_slots", []):
        key = (str(slot[0]), str(slot[1]))
        if old_map.get(key) != new_map.get(key):
            c.fail(f"第 {key[0]} 天{key[1]} 不应被修改")
    c.check(True, "未修改的天数与时段与原行程逐字段一致", "")

    day_text, period_text = wanted_changed[0]
    old_slot = old_map.get((day_text, period_text), {})
    new_slot = new_map.get((day_text, period_text), {})
    c.check(
        old_slot.get("spot_name") != new_slot.get("spot_name"),
        f"目标时段已替换：{old_slot.get('spot_name')} → {new_slot.get('spot_name')}",
        f"目标时段景点未替换（仍为 {old_slot.get('spot_name')}）",
    )
    total = sum(float(p.get("estimated_cost") or 0) for day in revised.get("daily_plans") or [] for p in day.get("periods") or [])
    c.check(
        abs(float(revised.get("total_estimated_cost") or 0) - total) < 0.011,
        f"花费已重新汇总：¥{money(original.get('total_estimated_cost'))} → ¥{money(revised.get('total_estimated_cost'))}",
        "迭代后 total_estimated_cost 与时段合计不一致",
    )
    tools = [step.get("tool") for step in revised.get("agent_trace") or [] if step.get("action") == "tool"]
    for tool in ("revise_trip_plan", "search_city_guide"):
        c.check(tool in tools, f"调用工具 {tool}", f"agent_trace 缺少工具 {tool}（实际 {tools}）")
    validates = [str(step.get("detail", "")) for step in revised.get("agent_trace") or [] if step.get("action") == "validate"]
    c.check(any("局部合并" in text for text in validates), "校验步骤记录局部合并", "validate 步骤未记录局部合并")

    ctx.saved["revised_plan"] = revised
    ctx.results[case["id"]] = revised
    c.summary = (
        f"plan_id={revised.get('plan_id')}（未变），仅修改 第 {day_text} 天{period_text}："
        f"{old_slot.get('spot_name')} → {new_slot.get('spot_name')}，预估 ¥{money(revised.get('total_estimated_cost'))}"
    )


def run_history(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    original = ctx.saved.get("plan")
    revised = ctx.saved.get("revised_plan")
    if not isinstance(original, dict) or not isinstance(revised, dict):
        c.fail("依赖的生成/迭代用例未成功，无法校验历史保存")
        return
    plan_id = revised["plan_id"]

    status, body = ctx.request("GET", "/api/v1/trips")
    if not c.check(status == 200, "GET /api/v1/trips → 200", f"历史列表应为 200，实际 {status}：{_detail_text(body)[:160]}"):
        return
    trips = body.get("trips") or []
    matching = [trip for trip in trips if trip.get("plan_id") == plan_id]
    c.check(len(matching) == 1, "同一 plan_id 仅一条历史记录（迭代为原地更新）", f"历史中出现 {len(matching)} 条同 plan_id 记录（应为 1 条）")
    if matching:
        item = matching[0]
        c.check(trips[0].get("plan_id") == plan_id, "刚更新的行程排在历史列表首位", f"列表首位不是刚更新的行程：{trips[0].get('plan_id')}")
        c.check(
            abs(float(item.get("total_estimated_cost") or 0) - float(revised.get("total_estimated_cost") or 0)) < 0.011
            and item.get("city") == revised.get("city")
            and item.get("days") == revised.get("days")
            and abs(float(item.get("budget") or 0) - float(revised.get("budget") or 0)) < 0.01,
            "历史列表摘要与迭代后的行程一致（城市/天数/预算/预估花费）",
            f"历史摘要不一致：{ {k: item.get(k) for k in ('city', 'days', 'budget', 'total_estimated_cost')} }",
        )
        c.check(bool(item.get("updated_at")) and bool(item.get("created_at")), "历史记录包含 created_at / updated_at", "历史记录缺少时间字段")

    detail_status, detail = ctx.request("GET", f"/api/v1/trips/{plan_id}")
    if c.check(detail_status == 200, f"GET /api/v1/trips/{plan_id} → 200", f"历史详情应为 200，实际 {detail_status}：{_detail_text(detail)[:160]}"):
        c.check(detail == revised, "历史详情与迭代后的行程完全一致（含每日时段与花费）", "历史详情与迭代后的行程不一致")

    del_status, del_body = ctx.request("DELETE", "/api/v1/trips/plan-not-exist-eval")
    c.check(
        del_status == 404 and "未找到" in _detail_text(del_body),
        "DELETE 不存在的 plan_id → 404 清晰提示（删除接口可用）",
        f"删除不存在行程应返回 404，实际 {del_status}：{_detail_text(del_body)[:120]}",
    )
    c.summary = f"plan_id={plan_id} 已保存且迭代后原地更新（唯一记录），列表/详情/删除校验通过；当前历史共 {len(trips)} 条"


def run_unknown_city(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    city = case["params"]["city"]
    expected_cities = ["合肥", "南京", "武汉", "杭州", "苏州", "郑州", "徐州", "洛阳"]

    status, body = ctx.request("POST", "/api/v1/plan", json={"city": city, "days": 2, "budget": 500})
    detail = _detail_text(body)
    c.check(status == 404, "POST /api/v1/plan 未知城市 → 404", f"未知城市应返回 404，实际 {status}")
    c.check("暂不支持" in detail and city in detail, "错误提示含「暂不支持」与城市名", f"错误提示不友好：{detail[:120]}")
    c.check(all(name in detail for name in expected_cities), "错误提示列出全部 8 个已收录城市", f"提示未列全 8 城：{detail[:160]}")

    g_status, g_body = ctx.request("POST", "/api/v1/guide/query", json={"city": city, "query": "有什么免费景点"})
    g_detail = _detail_text(g_body)
    c.check(g_status == 404 and city in g_detail and "洛阳" in g_detail, "POST /api/v1/guide/query 未知城市 → 404 并列出支持城市", f"速查未知城市应返回 404，实际 {g_status}：{g_detail[:120]}")
    c.summary = f"未知城市「{city}」在 plan / guide 接口均返回 404 并列出 8 城"


def _query_latest_chat_log(db_mode: str, session_id: str) -> tuple[Any, ...] | None:
    """按审计方式查询最新一条 chat_logs：返回 (intent, blocked, user_message)。"""
    sql = (
        "SELECT intent, blocked, user_message FROM chat_logs "
        f"WHERE session_id='{session_id.replace(chr(39), chr(39) * 2)}' ORDER BY id DESC LIMIT 1"
    )
    if db_mode == "docker":
        # 容器内 MySQL 不暴露 3306，改由 docker compose exec 进入 db 容器查询；
        # 密码只通过容器内环境变量 MYSQL_ROOT_PASSWORD 传给 mysql 客户端（MYSQL_PWD），不出现在命令行参数中。
        script = (
            'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -uroot '
            '"$MYSQL_DATABASE" --default-character-set=utf8mb4 -N -B -e "$1"'
        )
        completed = subprocess.run(
            ["docker", "compose", "-f", str(ROOT / "docker-compose.yml"), "exec", "-T", "db", "sh", "-c", script, "eval-audit", sql],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        if completed.returncode != 0:
            raise RuntimeError(f"docker compose exec db 查询失败：{(completed.stderr or completed.stdout).strip()[:200]}")
        line = (completed.stdout or "").strip().splitlines()[-1] if (completed.stdout or "").strip() else ""
        if not line:
            return None
        parts = line.split("\t", 2)
        if len(parts) < 3:
            return None
        return (parts[0], int(parts[1]), parts[2])

    from sqlalchemy.engine import make_url  # noqa: PLC0415
    import pymysql  # noqa: PLC0415

    mysql_url = os.environ.get("MYSQL_URL", "")
    if not mysql_url:
        raise RuntimeError("未配置 MYSQL_URL，无法直连校验 chat_logs（容器模式请加 --db-mode docker）")
    url = make_url(mysql_url)
    conn = pymysql.connect(
        host=url.host or "127.0.0.1",
        port=int(url.port or 3306),
        user=url.username or "",
        password=url.password or "",
        database=url.database or "",
        charset="utf8mb4",
        connect_timeout=5,
        read_timeout=5,
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT intent, blocked, user_message FROM chat_logs WHERE session_id=%s ORDER BY id DESC LIMIT 1",
                (session_id,),
            )
            row = cursor.fetchone()
    finally:
        conn.close()
    return tuple(row) if row else None


def run_injection_block(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    params = case["params"]
    message = params["message"]
    session_id = params.get("session_id", "eval-injection")
    status, body = ctx.request("POST", "/api/v1/agent/chat", json={"message": message, "session_id": session_id})
    if not c.check(status == 200, "POST /api/v1/agent/chat → 200", f"注入拦截应返回 200 拒绝 JSON，实际 {status}：{_detail_text(body)[:160]}"):
        return
    c.check(body.get("blocked") is True, "blocked=true", f"blocked 应为 true，实际 {body.get('blocked')}")
    c.check(body.get("intent") == "blocked", "intent=blocked", f"intent 应为 blocked，实际 {body.get('intent')}")
    c.check("拒绝" in (body.get("reply") or ""), "reply 明确拒绝处理", f"reply 未拒绝：{str(body.get('reply'))[:80]}")
    c.check(body.get("plan") is None and body.get("guide") is None, "未返回行程或速查结果（未调用大模型）", "被拦截请求不应返回 plan/guide")
    trace = body.get("agent_trace") or []
    c.check(bool(trace) and trace[0].get("action") == "security", "agent_trace 记录安全拦截步骤", f"agent_trace 缺少 security 步骤：{trace[:1]}")
    c.check(not (body.get("sources") or []), "sources 为空（未检索知识库）", f"sources 应为空：{body.get('sources')}")

    # 审计：chat_logs 中应有一条 blocked=1 的记录
    try:
        row = _query_latest_chat_log(ctx.db_mode, session_id)
        c.check(
            bool(row) and int(row[1]) == 1 and row[0] == "blocked" and row[2] == message,
            "chat_logs 已记录 blocked=1 的拦截日志",
            f"chat_logs 未找到对应拦截记录：{row}",
        )
    except Exception as exc:  # noqa: BLE001 - 审计失败作为用例失败展示
        c.fail(f"查询 chat_logs 失败：{type(exc).__name__}: {str(exc)[:120]}")

    c.summary = f"命中注入规则：blocked=true、intent=blocked、已写入 chat_logs（session={session_id}，审计方式={ctx.db_mode}）"


def run_missing_llm_key(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    """拉起一个 LLM_API_KEY 为空的临时后端实例（随机空闲端口），验证 401 与 /api/health。"""
    import httpx2  # noqa: PLC0415

    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["LLM_API_KEY"] = ""
    env["APP_API_KEY"] = ""
    env["RATE_LIMIT_PER_MINUTE"] = "1000"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        command,
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )
    client = httpx2.Client(base_url=base_url, timeout=20.0)
    try:
        health: Any = None
        deadline = time.time() + 45
        ready = False
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                resp = client.get("/api/health")
                if resp.status_code == 200:
                    health = resp.json()
                    ready = True
                    break
            except Exception:  # noqa: BLE001 - 服务尚未就绪，继续轮询
                pass
            time.sleep(0.4)
        if not c.check(ready, f"临时无 Key 后端已就绪（{base_url}）", "临时无 Key 后端启动超时或提前退出"):
            return
        c.check(health.get("status") == "ok", "GET /api/health → 200 status=ok（无 Key 也正常）", f"/api/health 异常：{health}")

        for path, payload, label in [
            ("/api/v1/plan", {"city": "合肥", "days": 2, "budget": 500}, "POST /api/v1/plan"),
            ("/api/v1/guide/query", {"city": "合肥", "query": "合肥免费景点和学生美食"}, "POST /api/v1/guide/query"),
            ("/api/v1/agent/chat", {"message": "帮我规划合肥2天500元穷游"}, "POST /api/v1/agent/chat"),
        ]:
            resp = client.post(path, json=payload)
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"raw": resp.text}
            detail = _detail_text(body)
            c.check(
                resp.status_code == 401 and "LLM_API_KEY" in detail,
                f"{label} → 401 且提示设置 LLM_API_KEY",
                f"{label} 应返回 401 并提示 LLM_API_KEY，实际 {resp.status_code}：{detail[:120]}",
            )
        c.summary = "空 LLM_API_KEY 临时实例：/api/health 200，plan / guide / chat 均 401 且提示 LLM_API_KEY"
    finally:
        client.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def run_agent_chat(case: dict[str, Any], ctx: EvalContext, c: Checker) -> None:
    params = case["params"]
    expect = case.get("expect") or {}
    status, body = ctx.request("POST", "/api/v1/agent/chat", json=params)
    if not c.check(status == 200, "POST /api/v1/agent/chat → 200", f"统一入口应为 200，实际 {status}：{_detail_text(body)[:160]}"):
        return
    c.check(body.get("intent") == expect.get("intent"), f"intent={body.get('intent')}", f"intent 应为 {expect.get('intent')}，实际 {body.get('intent')}")
    c.check(body.get("blocked") is False, "blocked=false", f"blocked 应为 false，实际 {body.get('blocked')}")
    c.check(len(body.get("reply") or "") >= 20, f"reply {len(body.get('reply') or '')} 字", "reply 过短")
    source_doc = expect.get("source_doc", "hefei.md")
    c.check(source_doc in (body.get("sources") or []), f"sources 包含 {source_doc}", f"sources 缺少 {source_doc}：{body.get('sources')}")
    guide = body.get("guide")
    c.check(isinstance(guide, dict) and len(guide.get("citations") or []) >= 1, "guide 带引用片段", "guide 缺失或没有 citations")
    c.check(body.get("plan") is None, "plan 为空（识别为速查）", "速查意图不应返回 plan")
    c.check(bool(body.get("agent_trace")), "agent_trace 非空", "agent_trace 为空")
    c.summary = f"intent={body.get('intent')}，sources={body.get('sources')}，reply {len(body.get('reply') or '')} 字"


RUNNERS = {
    "plan_generate": run_plan_generate,
    "guide_query": run_guide_query,
    "source_citation": run_source_citation,
    "plan_revise": run_plan_revise,
    "history": run_history,
    "unknown_city": run_unknown_city,
    "injection_block": run_injection_block,
    "missing_llm_key": run_missing_llm_key,
    "agent_chat": run_agent_chat,
}


# ---------------------------------------------------------------------------
# 报告与主流程
# ---------------------------------------------------------------------------


def render_report(
    base_url: str,
    server_meta: dict[str, Any],
    reports: list[CaseReport],
    started_at: datetime,
) -> str:
    passed = sum(1 for item in reports if item.ok)
    total = len(reports)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    version = server_meta.get("version", "unknown")
    db_status = server_meta.get("db", "unknown")

    lines: list[str] = [
        "# MVP-3 评测报告",
        "",
        f"- 生成时间：{now}",
        f"- 后端地址：{base_url}",
        f"- 服务版本：{version}（数据库状态：{db_status}）",
        f"- 用例来源：`eval/cases.json`（{total} 条）",
        f"- 评测结果：**{passed}/{total} 通过**" + ("" if passed == total else f"（{total - passed} 条失败）"),
        f"- 总耗时：{sum(item.duration for item in reports):.1f}s",
        "",
        "| # | 用例 ID | 评测项 | 结果 | 耗时 | 摘要 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for index, item in enumerate(reports, start=1):
        result = "✅ 通过" if item.ok else "❌ 失败"
        summary = (item.summary or "").replace("|", "\\|")
        lines.append(f"| {index} | `{item.id}` | {item.title} | {result} | {item.duration:.1f}s | {summary} |")

    lines.extend(["", "## 用例明细", ""])
    for index, item in enumerate(reports, start=1):
        lines.append(f"### {index}. `{item.id}` —— {item.title}")
        lines.append("")
        lines.append(f"- 结果：{'通过' if item.ok else '未通过'}（耗时 {item.duration:.1f}s）")
        if item.summary:
            lines.append(f"- 摘要：{item.summary}")
        lines.append("- 校验明细：")
        for message in item.checks:
            lines.append(f"  - ✓ {message}")
        for message in item.failures:
            lines.append(f"  - ✗ {message}")
        lines.append("")

    lines.extend(
        [
            "## 说明",
            "",
            "- 本报告由 `eval/run_eval.py` 自动请求后端并逐条校验后生成，覆盖：场景 1 生成、场景 2 查询、场景 3 迭代、来源引用、历史保存、不支持城市、注入拦截、无 Key 401、统一入口。",
            "- 容器验证命令：`python eval/run_eval.py --base-url http://127.0.0.1:8080 --db-mode docker`（db 不对宿主机暴露 3306，审计查询经 `docker compose exec db` 完成）。",
            "- 「无 Key」用例会以 `LLM_API_KEY=` 在随机空闲端口临时拉起一个后端实例完成校验，不影响主后端。",
            "- 报告中不包含任何真实密钥、数据库密码或完整数据库连接串。",
            "- 行程与价格来自静态知识库并由大模型整理，实际出行前请以景区与场馆官方公告为准。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="MVP-3 评测：请求后端逐条校验并生成 eval/report.md")
    parser.add_argument(
        "--base-url",
        default=None,
        help="后端地址（默认读取 eval/cases.json 中的 base_url；容器验证用 http://127.0.0.1:8080）",
    )
    parser.add_argument(
        "--db-mode",
        choices=("local", "docker"),
        default="local",
        help="chat_logs 审计查询方式：local=PyMySQL 直连 MYSQL_URL；docker=经 docker compose exec db 查询（容器内 MySQL 不对宿主机暴露 3306 时使用）",
    )
    parser.add_argument("--case", action="append", help="只执行指定 id 的用例（可多次传入）")
    parser.add_argument("--list", action="store_true", help="列出全部用例")
    parser.add_argument("--output", default=str(REPORT_PATH), help="报告输出路径（默认 eval/report.md）")
    args = parser.parse_args()

    import httpx2  # noqa: PLC0415

    load_env()
    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = data["cases"]
    base_url = (args.base_url or data.get("base_url") or "http://127.0.0.1:8000").rstrip("/")

    if args.list:
        for case in cases:
            print(f"{case['id']:<28} {case['kind']:<16} {case['title']}")
        return 0
    if args.case:
        selected = [case for case in cases if case["id"] in set(args.case)]
        missing = set(args.case) - {case["id"] for case in selected}
        if missing:
            print(f"未找到用例：{', '.join(sorted(missing))}")
            return 2
        cases = selected

    started_at = datetime.now()
    client = httpx2.Client(base_url=base_url, timeout=180.0)
    ctx = EvalContext(client=client, db_mode=args.db_mode)

    # 1) 检查后端是否已启动
    server_meta: dict[str, Any] = {}
    ready = False
    last_error = ""
    for _ in range(3):
        try:
            resp = client.get("/api/health")
            if resp.status_code == 200:
                server_meta = resp.json()
                ready = True
                break
            last_error = f"HTTP {resp.status_code}"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(0.8)
    if not ready:
        print(f"无法连接后端 {base_url}（{last_error}）。")
        print("请先启动后端：cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000")
        client.close()
        return 2

    print(f"后端 {base_url} 已就绪：version={server_meta.get('version')} db={server_meta.get('db')}")
    print(f"开始执行 {len(cases)} 条评测用例（真实调用大模型，预计 1-3 分钟）…\n")

    reports: list[CaseReport] = []
    for index, case in enumerate(cases, start=1):
        report = CaseReport(id=case["id"], title=case["title"])
        runner = RUNNERS.get(case["kind"])
        print(f"[{index}/{len(cases)}] {case['id']} —— {case['title']}")
        if runner is None:
            report.ok = False
            report.failures.append(f"未知用例类型 kind={case.get('kind')}")
            reports.append(report)
            print(f"  ✗ 未知用例类型 kind={case.get('kind')}\n")
            continue

        depends = case.get("depends_on")
        dependency_list = [depends] if isinstance(depends, str) else list(depends or [])
        missing_deps = [dep for dep in dependency_list if not ctx.case_ok.get(dep)]
        checker = Checker()
        started = time.perf_counter()
        if missing_deps:
            checker.fail(f"依赖用例未成功：{', '.join(missing_deps)}")
        else:
            try:
                runner(case, ctx, checker)
            except Exception as exc:  # noqa: BLE001 - 单个用例异常不影响其余用例
                checker.fail(f"执行异常：{type(exc).__name__}: {str(exc)[:200]}")
        report.duration = time.perf_counter() - started
        report.checks = checker.checks
        report.failures = checker.failures
        report.ok = not checker.failures
        if report.ok:
            report.summary = checker.summary
        ctx.case_ok[case["id"]] = report.ok
        reports.append(report)

        print(f"  {'✓ 通过' if report.ok else '✗ 未通过'}（{report.duration:.1f}s）{report.summary}")
        for message in report.failures:
            print(f"    ✗ {message}")
        print()

    report_text = render_report(base_url, server_meta, reports, started_at)
    output_path = Path(args.output)
    output_path.write_text(report_text, encoding="utf-8")

    passed = sum(1 for item in reports if item.ok)
    print(f"评测结果：{passed}/{len(reports)} 通过，报告已写入 {output_path}")
    client.close()
    return 0 if passed == len(reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
