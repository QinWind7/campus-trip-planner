"""执行 eval/cases.json 的 MVP-1 验收用例（进程内启动 FastAPI 应用，真实调用大模型）。

用法：
    cd backend
    .venv/Scripts/python.exe ../eval/run_cases.py            # 执行全部 8 条
    .venv/Scripts/python.exe ../eval/run_cases.py --case plan-hefei-2d
    .venv/Scripts/python.exe ../eval/run_cases.py --list

说明：
- 用例在 backend 目录下运行，复用 backend/.env 中的 LLM 配置；
- "$ref:<case-id>" 会替换为该用例的响应 JSON（例如把生成好的行程传给迭代用例）；
- env 字段只在该用例执行期间生效，执行完立即恢复。
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
CASES_PATH = Path(__file__).resolve().parent / "cases.json"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _period_map(plan: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    mapping: dict[tuple[str, str], dict[str, Any]] = {}
    for day in plan.get("daily_plans") or []:
        for period in day.get("periods") or []:
            mapping[(str(day.get("day_index")), str(period.get("period")))] = period
    return mapping


def _get_case(case_id: str) -> dict[str, Any]:  # pragma: no cover - CLI 辅助
    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    for case in data["cases"]:
        if case["id"] == case_id:
            return case
    raise KeyError(case_id)


def _resolve_refs(value: Any, results: dict[str, Any]) -> Any:
    if isinstance(value, str) and value.startswith("$ref:"):
        ref_id = value[len("$ref:") :]
        if ref_id not in results:
            raise AssertionError(f"引用 {ref_id} 尚未执行或执行失败")
        return copy.deepcopy(results[ref_id])
    if isinstance(value, dict):
        return {key: _resolve_refs(item, results) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_refs(item, results) for item in value]
    return value


def _check_detail(body: dict[str, Any], substrings: list[str]) -> list[str]:
    detail = body.get("detail")
    text = json.dumps(detail, ensure_ascii=False) if not isinstance(detail, str) else detail
    return [f"detail 缺少「{part}」" for part in substrings if part not in text]


def _check_single_response(
    case: dict[str, Any],
    body: dict[str, Any],
    status: int,
    results: dict[str, Any],
) -> tuple[list[str], list[str]]:
    """返回 (失败原因列表, 检查说明列表)。"""
    expect = case.get("expect") or {}
    failures: list[str] = []
    notes: list[str] = []

    expected_status = expect.get("status", 200)
    if status != expected_status:
        detail = body.get("detail") if isinstance(body, dict) else body
        return [f"HTTP 状态应为 {expected_status}，实际 {status}（{detail}）"], notes

    if "detail_contains" in expect:
        for part in _check_detail(body, expect["detail_contains"]):
            failures.append(part)
        notes.append(f"detail 包含：{'、'.join(expect['detail_contains'])}")

    if expected_status != 200:
        return failures, notes

    for key in ("city", "days", "budget", "intent"):
        if key in expect and body.get(key) != expect[key]:
            failures.append(f"{key} 应为 {expect[key]!r}，实际为 {body.get(key)!r}")

    if "json_equals" in expect and body != expect["json_equals"]:
        failures.append(f"响应应为 {expect['json_equals']!r}，实际为 {body!r}")

    # ---- 行程类检查 ----
    plan = body.get("plan") if isinstance(body.get("plan"), dict) else body
    if "daily_plans" in plan:
        daily_plans = plan["daily_plans"]
        if "periods_per_day" in expect:
            for day in daily_plans:
                if len(day.get("periods") or []) != expect["periods_per_day"]:
                    failures.append(f"第 {day.get('day_index')} 天时段数应为 {expect['periods_per_day']}")
                else:
                    order = [p.get("period") for p in day["periods"]]
                    if order != ["上午", "下午", "晚上"]:
                        failures.append(f"第 {day.get('day_index')} 天时段顺序应为 上午/下午/晚上，实际 {order}")
        if "days" in expect and len(daily_plans) != expect["days"]:
            failures.append(f"daily_plans 数量应为 {expect['days']}，实际 {len(daily_plans)}")

        if "all_periods_have_fields" in expect:
            missing: list[str] = []
            for day in daily_plans:
                for period in day.get("periods") or []:
                    for field in expect["all_periods_have_fields"]:
                        if field not in period or period[field] in ("", None):
                            missing.append(f"day{day.get('day_index')}-{period.get('period')}.{field}")
            if missing:
                failures.append(f"时段缺少字段：{', '.join(missing[:6])}")
            else:
                notes.append(f"全部时段均包含 {len(expect['all_periods_have_fields'])} 个字段")

        doc = expect.get("all_period_fields_from_doc")
        if doc:
            bad = [
                f"day{day.get('day_index')}-{period.get('period')}"
                for day in daily_plans
                for period in day.get("periods") or []
                if period.get("source_doc") != doc or not period.get("source_section")
            ]
            if bad:
                failures.append(f"以下时段来源文档不是 {doc} 或缺少 source_section：{', '.join(bad)}")
            else:
                notes.append(f"全部时段来源文档均为 {doc} 且带 source_section")

        if "sources_include" in expect:
            for doc_name in expect["sources_include"]:
                if doc_name not in (plan.get("sources") or []):
                    failures.append(f"sources 缺少 {doc_name}（实际 {plan.get('sources')}）")

        if "trace_has_actions" in expect:
            actions = [step.get("action") for step in plan.get("agent_trace") or []]
            for action in expect["trace_has_actions"]:
                if action not in actions:
                    failures.append(f"agent_trace 缺少动作 {action}（实际 {actions}）")
        if "trace_tools_include" in expect:
            tools = [step.get("tool") for step in plan.get("agent_trace") or [] if step.get("action") == "tool"]
            for tool in expect["trace_tools_include"]:
                if tool not in tools:
                    failures.append(f"agent_trace 缺少工具调用 {tool}（实际 {tools}）")
        if "trace_validate_contains" in expect:
            validates = [
                str(step.get("detail", ""))
                for step in plan.get("agent_trace") or []
                if step.get("action") == "validate"
            ]
            if not any(expect["trace_validate_contains"] in text for text in validates):
                failures.append(f"validate 步骤未包含「{expect['trace_validate_contains']}」")

        # ---- 迭代类检查 ----
        if "plan_id_unchanged_from" in expect:
            source = results.get(expect["plan_id_unchanged_from"])
            if not isinstance(source, dict):
                failures.append(f"无法比较 plan_id：{expect['plan_id_unchanged_from']} 未成功返回")
            elif source.get("plan_id") != plan.get("plan_id"):
                failures.append(
                    f"plan_id 应保持不变（{source.get('plan_id')}），实际为 {plan.get('plan_id')}"
                )
            else:
                notes.append(f"plan_id 保持不变：{plan.get('plan_id')}")
        if "changed_slots" in expect or "unchanged_slots" in expect:
            source = results.get(expect.get("plan_id_unchanged_from", "plan-hefei-2d"))
            old_map = _period_map(source)
            new_map = _period_map(plan)
            changed = sorted([list(key) for key in old_map if old_map[key] != new_map.get(key)])
            if "changed_slots" in expect:
                wanted = sorted([[str(a), str(b)] for a, b in expect["changed_slots"]])
                if changed != wanted:
                    failures.append(f"变化的时段应为 {wanted}，实际为 {changed}")
                else:
                    notes.append(f"仅变化 {changed}")
            if "unchanged_slots" in expect:
                for day_text, period_text in expect["unchanged_slots"]:
                    key = (str(day_text), str(period_text))
                    if old_map.get(key) != new_map.get(key):
                        failures.append(f"第 {day_text} 天{period_text} 不应被修改")
                notes.append("未指定时段全部保持原样")
        if "replaced_slot_not_same_spot" in expect:
            source = results.get(expect.get("plan_id_unchanged_from", "plan-hefei-2d"))
            day_text, period_text = [str(part) for part in expect["replaced_slot_not_same_spot"]]
            old_spot = _period_map(source).get((day_text, period_text), {}).get("spot_name")
            new_period = _period_map(plan).get((day_text, period_text), {})
            if old_spot == new_period.get("spot_name"):
                failures.append(f"第 {day_text} 天{period_text} 景点未替换（仍为 {old_spot}）")
            else:
                notes.append(f"第 {day_text} 天{period_text}：{old_spot} → {new_period.get('spot_name')}")

    # ---- 速查类检查 ----
    guide = body.get("guide") if isinstance(body.get("guide"), dict) else body
    if "answer" in guide:
        if "answer_min_length" in expect and len(guide.get("answer") or "") < expect["answer_min_length"]:
            failures.append(f"answer 长度不足 {expect['answer_min_length']}（实际 {len(guide.get('answer') or '')}）")
        if "highlights_min" in expect and len(guide.get("highlights") or []) < expect["highlights_min"]:
            failures.append(f"highlights 数量不足 {expect['highlights_min']}")
        if "citations_min" in expect and len(guide.get("citations") or []) < expect["citations_min"]:
            failures.append(f"citations 数量不足 {expect['citations_min']}")
        if "citations_from_doc" in expect:
            bad = [c for c in guide.get("citations") or [] if c.get("source_doc") != expect["citations_from_doc"]]
            if bad:
                failures.append(f"citations 来源应为 {expect['citations_from_doc']}")
        if "sources_include" in expect:
            for doc_name in expect["sources_include"]:
                if doc_name not in (guide.get("sources") or []):
                    failures.append(f"sources 缺少 {doc_name}（实际 {guide.get('sources')}）")
        if "trace_tools_include" in expect:
            tools = [step.get("tool") for step in guide.get("agent_trace") or [] if step.get("action") == "tool"]
            for tool in expect["trace_tools_include"]:
                if tool not in tools:
                    failures.append(f"agent_trace 缺少工具调用 {tool}（实际 {tools}）")

    # ---- Agent 统一入口检查 ----
    if "has_guide" in expect:
        if bool(body.get("guide")) != expect["has_guide"]:
            failures.append(f"guide 存在性应为 {expect['has_guide']}")
    if "no_plan" in expect:
        if (body.get("plan") is not None) == expect["no_plan"]:
            failures.append(f"plan 应为空（no_plan={expect['no_plan']}）")
    if "reply_min_length" in expect and len(body.get("reply") or "") < expect["reply_min_length"]:
        failures.append(f"reply 长度不足 {expect['reply_min_length']}")
    if "sources_include" in expect and "reply" in body:
        for doc_name in expect["sources_include"]:
            if doc_name not in (body.get("sources") or []):
                failures.append(f"sources 缺少 {doc_name}（实际 {body.get('sources')}）")

    return failures, notes


def run_case(client: Any, case: dict[str, Any], results: dict[str, Any]) -> tuple[bool, list[str]]:
    env_backup: dict[str, str | None] = {}
    for key, value in (case.get("env") or {}).items():
        env_backup[key] = os.environ.get(key)
        os.environ[key] = str(value)
    started = time.time()
    messages: list[str] = []
    ok = True
    try:
        steps = case.get("steps") or [case]
        last_body: dict[str, Any] | None = None
        for step in steps:
            method = step.get("method", case.get("method", "POST"))
            path = step.get("path", case.get("path"))
            payload = _resolve_refs(step.get("request", case.get("request")), results)
            if method == "GET":
                response = client.get(path)
            else:
                response = client.post(path, json=payload)
            try:
                body = response.json()
            except ValueError:
                body = {"raw": response.text}
            last_body = body
            step_case = {**case, **step, "expect": {**(case.get("expect") or {}), **(step.get("expect") or {})}}
            failures, notes = _check_single_response(step_case, body, response.status_code, results)
            if failures:
                ok = False
                messages.extend(f"✗ {method} {path}: {item}" for item in failures)
            else:
                summary = f"{method} {path} → {response.status_code}"
                if notes:
                    summary += f"（{'；'.join(notes)}）"
                messages.append(f"✓ {summary}")
        if last_body is not None:
            results[case["id"]] = last_body
    except Exception as exc:  # noqa: BLE001 - 验收脚本需要把失败原因打印出来
        ok = False
        messages.append(f"✗ 执行异常：{type(exc).__name__}: {exc}")
    finally:
        for key, original in env_backup.items():
            if original is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original
    elapsed = time.time() - started
    messages.append(f"耗时 {elapsed:.1f}s")
    return ok, messages


def _summarize_payload(case: dict[str, Any], body: dict[str, Any] | None) -> str:
    if not isinstance(body, dict) or body is None:
        return ""
    if "plan" in body and isinstance(body["plan"], dict):
        body = body["plan"]
    if "daily_plans" in body:
        total = body.get("total_estimated_cost")
        return f"plan_id={body.get('plan_id')}，{body.get('city')} {body.get('days')} 天，预估 {total} 元，sources={body.get('sources')}"
    if "answer" in body:
        return f"answer={str(body.get('answer', ''))[:60]}… sources={body.get('sources')} citations={len(body.get('citations') or [])}"
    if "intent" in body:
        return f"intent={body.get('intent')} sources={body.get('sources')}"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="执行 eval/cases.json 验收用例")
    parser.add_argument("--case", action="append", help="只执行指定 id 的用例（可多次传入）")
    parser.add_argument("--list", action="store_true", help="列出全部用例")
    args = parser.parse_args()

    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases = data["cases"]
    if args.list:
        for case in cases:
            print(f"{case['id']:<32} {case['title']}")
        return 0
    if args.case:
        selected = [case for case in cases if case["id"] in set(args.case)]
        missing = set(args.case) - {case["id"] for case in selected}
        if missing:
            print(f"未找到用例：{', '.join(sorted(missing))}")
            return 2
        cases = selected

    os.chdir(BACKEND_DIR)
    os.environ.setdefault("LLM_ENABLE_THINKING", "false")
    from fastapi.testclient import TestClient  # noqa: PLC0415 - 延迟导入，先设置工作目录与环境变量

    from app.main import app  # noqa: PLC0415
    from app.rag.service import reset_rag_cache  # noqa: PLC0415

    client = TestClient(app)
    results: dict[str, Any] = {}
    failed = 0
    for index, case in enumerate(cases, start=1):
        reset_rag_cache()
        print(f"\n[{index}/{len(cases)}] {case['id']} —— {case['title']}")
        ok, messages = run_case(client, case, results)
        for line in messages:
            print(f"  {line}")
        summary = _summarize_payload(case, results.get(case["id"]))
        if summary:
            print(f"  ℹ {summary}")
        if not ok:
            failed += 1
            results.pop(case["id"], None)
    print(f"\n验收结果：{len(cases) - failed}/{len(cases)} 通过" + (f"，{failed} 条失败" if failed else "，全部通过 🎉"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
