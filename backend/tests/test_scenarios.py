"""MVP-1 三个 P0 场景接口测试（离线、可重复，不依赖真实大模型）。

覆盖：
1. 场景 1：合肥 2 天学生穷游生成，结果来自 hefei.md 知识库并带来源标签；
2. 场景 2：查询「合肥免费景点和学生美食」返回回答、要点与引用来源；
3. 场景 3：迭代「第二天下午换成室内免费景点」只改 Day2 下午，Day1 与其余时段保持不变、plan_id 不变；
4. 安全与错误：缺少 LLM_API_KEY 时接口返回 401，/api/health 仍正常；未知城市给出友好提示。
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.agent.planner import get_agent
from app.main import app
from tests.conftest import install_fake_agent, make_fake_llm

PERIOD_ORDER = ["上午", "下午", "晚上"]


def _generate_plan(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/plan",
        json={"city": "合肥", "days": 2, "budget": 500, "preference": "学生穷游"},
    )
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# 场景 1
# ---------------------------------------------------------------------------


def test_scenario1_generate_plan_with_hefei_kb_sources(client: TestClient) -> None:
    install_fake_agent()
    plan = _generate_plan(client)

    assert plan["city"] == "合肥"
    assert plan["days"] == 2
    assert len(plan["daily_plans"]) == 2
    assert "hefei.md" in plan["sources"]
    assert plan["plan_id"].startswith("plan-")

    expected_total = 0.0
    for day_index, day in enumerate(plan["daily_plans"], start=1):
        assert day["day_index"] == day_index
        assert [period["period"] for period in day["periods"]] == PERIOD_ORDER
        day_total = 0.0
        for period in day["periods"]:
            for field in (
                "title",
                "spot_name",
                "category",
                "transport",
                "student_tip",
                "pitfall_tip",
                "source_doc",
                "source_section",
            ):
                assert period[field], f"period 缺少字段 {field}"
            assert period["source_doc"] == "hefei.md"
            assert isinstance(period["estimated_cost"], (int, float))
            day_total += period["estimated_cost"]
        assert day["day_estimated_cost"] == pytest.approx(day_total)
        expected_total += day_total
    assert plan["total_estimated_cost"] == pytest.approx(expected_total)

    actions = [step["action"] for step in plan["agent_trace"]]
    assert actions[0] == "intent"
    assert "decompose" in actions
    tools = [step["tool"] for step in plan["agent_trace"] if step["action"] == "tool"]
    assert "query_spots_and_food" in tools
    assert "search_city_guide" in tools
    assert "llm" in actions
    # 工具步骤带有检索片段摘要，方便前端展示 Agent 轨迹
    assert any(step["snippets"] for step in plan["agent_trace"] if step["action"] == "tool")


def test_generate_plan_for_other_city_uses_its_own_doc(client: TestClient) -> None:
    install_fake_agent()
    response = client.post(
        "/api/v1/plan",
        json={"city": "南京", "days": 3, "budget": 800, "preference": "学生穷游 想去免费博物馆"},
    )
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["city"] == "南京"
    assert plan["days"] == 3
    assert len(plan["daily_plans"]) == 3
    assert plan["sources"] == ["nanjing.md"]
    assert {period["source_doc"] for day in plan["daily_plans"] for period in day["periods"]} == {"nanjing.md"}


# ---------------------------------------------------------------------------
# 场景 2
# ---------------------------------------------------------------------------


def test_scenario2_guide_query_returns_answer_and_citations(client: TestClient) -> None:
    install_fake_agent()
    response = client.post(
        "/api/v1/guide/query",
        json={"city": "合肥", "query": "合肥免费景点和学生美食"},
    )
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["city"] == "合肥"
    assert data["query"] == "合肥免费景点和学生美食"
    assert len(data["answer"]) >= 10
    assert len(data["highlights"]) >= 3
    assert "hefei.md" in data["sources"]
    assert len(data["citations"]) >= 1
    for citation in data["citations"]:
        assert citation["source_doc"] == "hefei.md"
        assert citation["section"]
        assert citation["excerpt"]
        assert citation["score"] >= 0

    trace_tools = [step["tool"] for step in data["agent_trace"] if step["action"] == "tool"]
    assert "query_spots_and_food" in trace_tools
    assert all(step["step"] == index for index, step in enumerate(data["agent_trace"], start=1))


# ---------------------------------------------------------------------------
# 场景 3
# ---------------------------------------------------------------------------


def test_scenario3_revision_only_changes_target_period(client: TestClient) -> None:
    install_fake_agent()
    original = _generate_plan(client)

    response = client.post(
        "/api/v1/plan",
        json={
            "city": "合肥",
            "days": 2,
            "budget": 500,
            "instruction": "第二天下午换成室内免费景点",
            "current_plan": original,
        },
    )
    assert response.status_code == 200, response.text
    revised = response.json()

    # plan_id 不变
    assert revised["plan_id"] == original["plan_id"]
    assert revised["days"] == original["days"]
    assert revised["budget"] == original["budget"]

    def period_map(plan: dict) -> dict[tuple[int, str], dict]:
        return {(day["day_index"], period["period"]): period for day in plan["daily_plans"] for period in day["periods"]}

    old_map = period_map(original)
    new_map = period_map(revised)
    assert set(old_map) == set(new_map)

    changed = [key for key in old_map if old_map[key] != new_map[key]]
    assert changed == [(2, "下午")], f"只有第二天下午应该变化，实际变化：{changed}"

    # Day1 三个时段、Day2 上午/晚上 完全保留
    for key in [(1, "上午"), (1, "下午"), (1, "晚上"), (2, "上午"), (2, "晚上")]:
        assert new_map[key] == old_map[key]
    # 目标时段确实替换为室内免费景点
    target = new_map[(2, "下午")]
    assert target["spot_name"] == "安徽省地质博物馆"
    assert target["source_doc"] == "hefei.md"
    assert target["estimated_cost"] == 0.0

    # 花费按修改后的时段重新汇总
    for day in revised["daily_plans"]:
        assert day["day_estimated_cost"] == pytest.approx(sum(p["estimated_cost"] for p in day["periods"]))
    assert revised["total_estimated_cost"] == pytest.approx(
        sum(day["day_estimated_cost"] for day in revised["daily_plans"])
    )

    trace = revised["agent_trace"]
    assert any(step["tool"] == "revise_trip_plan" for step in trace)
    assert any(step["action"] == "validate" and "局部合并" in step["detail"] for step in trace)
    assert any("方案编号保持不变" in step["detail"] for step in trace if step["action"] == "validate")


def test_revision_legacy_preference_as_instruction(client: TestClient) -> None:
    """兼容 MVP-0 前端把修改要求放在 preference 字段的旧格式。"""
    install_fake_agent()
    original = _generate_plan(client)
    response = client.post(
        "/api/v1/plan",
        json={
            "city": "合肥",
            "days": 2,
            "budget": 500,
            "preference": "第二天下午换成室内免费景点",
            "current_plan": original,
        },
    )
    assert response.status_code == 200, response.text
    revised = response.json()
    assert revised["plan_id"] == original["plan_id"]
    day2_afternoon = next(
        period
        for day in revised["daily_plans"]
        if day["day_index"] == 2
        for period in day["periods"]
        if period["period"] == "下午"
    )
    assert day2_afternoon["spot_name"] == "安徽省地质博物馆"


def test_revision_retries_once_when_llm_returns_invalid_slots(client: TestClient) -> None:
    """模型输出了错误的时段（多改了时段）→ 自动修复重试一次后成功。"""
    install_fake_agent()
    original = _generate_plan(client)

    valid_revision = {
        "summary": "已按要求替换第二天下午为室内免费博物馆，其余行程原样保留。",
        "slots": [
            {
                "day_index": 2,
                "period": "下午",
                "title": "替换后的室内免费博物馆",
                "spot_name": "安徽省地质博物馆",
                "category": "博物馆/免费",
                "transport": "地铁 3 号线到国防科技大学站，步行约 8 分钟",
                "estimated_cost": 0.0,
                "student_tip": "免费开放，凭身份证入馆",
                "pitfall_tip": "周一闭馆，16:00 后停止入场",
                "source_doc": "hefei.md",
                "source_section": "二、平价景点与学生优惠（含票价、预约方式）",
                "change_note": "替换为室内免费博物馆",
            }
        ],
    }
    wrong_revision = {
        "summary": "错误地修改了第二天上午和下午，需要被校验拦截并重试。",
        "slots": [
            {**valid_revision["slots"][0], "day_index": 2, "period": "上午"},
            valid_revision["slots"][0],
        ],
    }
    install_fake_agent(responses=[json.dumps(wrong_revision, ensure_ascii=False), json.dumps(valid_revision, ensure_ascii=False)])

    response = client.post(
        "/api/v1/plan",
        json={
            "city": "合肥",
            "days": 2,
            "budget": 500,
            "instruction": "第二天下午换成室内免费景点",
            "current_plan": original,
        },
    )
    assert response.status_code == 200, response.text
    revised = response.json()
    day2 = next(day for day in revised["daily_plans"] if day["day_index"] == 2)
    day2_morning = next(period for period in day2["periods"] if period["period"] == "上午")
    day2_afternoon = next(period for period in day2["periods"] if period["period"] == "下午")
    original_day2 = next(day for day in original["daily_plans"] if day["day_index"] == 2)
    original_morning = next(period for period in original_day2["periods"] if period["period"] == "上午")
    assert day2_morning == original_morning
    assert day2_afternoon["spot_name"] == "安徽省地质博物馆"


# ---------------------------------------------------------------------------
# 安全与错误处理
# ---------------------------------------------------------------------------


def test_missing_llm_key_returns_401_while_health_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    app.dependency_overrides.pop(get_agent, None)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    plan = client.post("/api/v1/plan", json={"city": "合肥", "days": 2, "budget": 500})
    assert plan.status_code == 401
    assert "LLM_API_KEY" in plan.json()["detail"]

    guide = client.post("/api/v1/guide/query", json={"city": "合肥", "query": "合肥免费景点和学生美食"})
    assert guide.status_code == 401
    assert "LLM_API_KEY" in guide.json()["detail"]

    chat = client.post("/api/v1/agent/chat", json={"message": "合肥2天500元穷游"})
    assert chat.status_code == 401


def test_unknown_city_returns_friendly_supported_list(client: TestClient) -> None:
    install_fake_agent()
    response = client.post("/api/v1/plan", json={"city": "拉萨", "days": 2, "budget": 500})
    assert response.status_code == 404
    detail = response.json()["detail"]
    assert "暂不支持" in detail
    assert "拉萨" in detail
    for city in ("合肥", "南京", "武汉", "杭州", "苏州", "郑州", "徐州", "洛阳"):
        assert city in detail

    guide = client.post("/api/v1/guide/query", json={"city": "拉萨", "query": "有什么免费景点"})
    assert guide.status_code == 404
    assert "合肥" in guide.json()["detail"]


def test_cities_and_health_endpoints(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["db"] == "ok"
    response = client.get("/api/v1/cities")
    assert response.status_code == 200
    cities = response.json()["cities"]
    assert len(cities) == 8
    assert {city["name"] for city in cities} == {"合肥", "南京", "武汉", "杭州", "苏州", "郑州", "徐州", "洛阳"}
    assert all(city["source_doc"].endswith(".md") for city in cities)


# ---------------------------------------------------------------------------
# 统一 Agent 入口
# ---------------------------------------------------------------------------


def test_agent_chat_auto_detects_three_intents(client: TestClient) -> None:
    install_fake_agent()

    guide_resp = client.post("/api/v1/agent/chat", json={"message": "合肥有什么免费景点和学生美食"})
    assert guide_resp.status_code == 200, guide_resp.text
    guide_data = guide_resp.json()
    assert guide_data["intent"] == "query_guide"
    assert guide_data["guide"] is not None
    assert guide_data["plan"] is None
    assert "hefei.md" in guide_data["sources"]
    assert guide_data["agent_trace"]

    plan_resp = client.post("/api/v1/agent/chat", json={"message": "帮我规划合肥2天500元穷游"})
    assert plan_resp.status_code == 200, plan_resp.text
    plan_data = plan_resp.json()
    assert plan_data["intent"] == "generate_plan"
    assert plan_data["plan"] is not None
    assert plan_data["guide"] is None
    assert plan_data["plan"]["days"] == 2
    assert plan_data["plan"]["budget"] == 500
    assert "hefei.md" in plan_data["sources"]

    original_plan = plan_data["plan"]
    revise_resp = client.post(
        "/api/v1/agent/chat",
        json={"message": "把第二天下午换成室内免费景点", "current_plan": original_plan},
    )
    assert revise_resp.status_code == 200, revise_resp.text
    revise_data = revise_resp.json()
    assert revise_data["intent"] == "revise_plan"
    assert revise_data["plan"] is not None
    assert revise_data["plan"]["plan_id"] == original_plan["plan_id"]
    day2_afternoon = next(
        period
        for day in revise_data["plan"]["daily_plans"]
        if day["day_index"] == 2
        for period in day["periods"]
        if period["period"] == "下午"
    )
    assert day2_afternoon["spot_name"] == "安徽省地质博物馆"
    assert "方案编号" in revise_data["reply"]


def test_agent_chat_without_city_asks_for_city(client: TestClient) -> None:
    install_fake_agent()
    response = client.post("/api/v1/agent/chat", json={"message": "有什么免费景点推荐"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["intent"] == "query_guide"
    assert "合肥" in data["reply"] and "洛阳" in data["reply"]
    assert data["plan"] is None and data["guide"] is None


def test_llm_repair_retry_recovers_from_invalid_json(client: TestClient) -> None:
    """第一次返回非 JSON，第二次按修复指令返回合法 JSON → 接口仍成功。"""
    from tests.conftest import fake_plan_payload

    install_fake_agent(responses=["这不是 JSON，抱歉", json.dumps(fake_plan_payload("天数：2 天"), ensure_ascii=False)])
    response = client.post("/api/v1/plan", json={"city": "合肥", "days": 2, "budget": 500})
    assert response.status_code == 200, response.text
    assert len(response.json()["daily_plans"]) == 2


def test_llm_output_error_maps_to_502(client: TestClient) -> None:
    install_fake_agent(responses=["完全不是 JSON", "仍然不是 JSON"])
    response = client.post("/api/v1/plan", json={"city": "合肥", "days": 2, "budget": 500})
    assert response.status_code == 502
    assert "JSON" in response.json()["detail"]
