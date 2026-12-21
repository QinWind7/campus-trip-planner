"""后端接口测试：健康检查、默认行程、行程迭代、参数校验。"""

from __future__ import annotations

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

DEFAULT_PAYLOAD = {
    "city": "合肥",
    "days": 2,
    "budget": 500,
    "preference": "学生穷游",
}


def create_default_plan() -> dict:
    response = client.post("/api/v1/plan", json=DEFAULT_PAYLOAD)
    assert response.status_code == 200, response.text
    return response.json()


def test_health_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_default_plan_is_structured_and_within_budget() -> None:
    plan = create_default_plan()

    assert plan["plan_id"].startswith("plan_")
    assert plan["city"] == "合肥"
    assert plan["days"] == 2
    assert plan["budget"] == 500
    assert plan["sources"] == ["hefei.md"]
    assert plan["updated_at"]

    assert len(plan["daily_plans"]) == 2
    for day_index, day in enumerate(plan["daily_plans"], start=1):
        assert day["day_index"] == day_index
        assert day["date_label"] == f"第 {day_index} 天"
        assert [period["period"] for period in day["periods"]] == ["上午", "下午", "晚上"]
        assert day["day_estimated_cost"] == sum(period["estimated_cost"] for period in day["periods"])
        for period in day["periods"]:
            assert period["source_doc"] == "hefei.md"
            for key in (
                "title",
                "spot_name",
                "category",
                "transport",
                "student_tip",
                "pitfall_tip",
            ):
                assert period[key]

    # 金额来自 data/cities/hefei.md 中的人工核对数据，而不是随意编造。
    assert [day["day_estimated_cost"] for day in plan["daily_plans"]] == [85, 85]
    assert plan["total_estimated_cost"] == 170
    assert plan["total_estimated_cost"] == sum(
        day["day_estimated_cost"] for day in plan["daily_plans"]
    )
    assert plan["total_estimated_cost"] <= plan["budget"]

    # 默认行程的核心景点来自知识库。
    spots = [period["spot_name"] for day in plan["daily_plans"] for period in day["periods"]]
    assert spots == ["逍遥津公园", "李鸿章故居", "官亭路小吃街", "安徽博物院（蜀山馆/新馆）", "合柴1972", "罍街"]
    assert "省钱提示：" in plan["summary"]
    assert "395 元" in plan["summary"]


def test_revise_second_afternoon_to_indoor_free_spot() -> None:
    base = create_default_plan()
    payload = {
        **DEFAULT_PAYLOAD,
        "preference": "第二天下午换成室内免费景点",
        "current_plan": deepcopy(base),
    }
    response = client.post("/api/v1/plan", json=payload)
    assert response.status_code == 200, response.text
    updated = response.json()

    assert updated["plan_id"] == base["plan_id"]
    assert updated["city"] == "合肥"
    assert updated["days"] == 2
    assert updated["budget"] == 500
    assert len(updated["daily_plans"]) == 2

    new_afternoon = updated["daily_plans"][1]["periods"][1]
    assert new_afternoon["period"] == "下午"
    assert new_afternoon["spot_name"] == "安徽省地质博物馆"
    assert new_afternoon["estimated_cost"] == 29
    assert new_afternoon["source_doc"] == "hefei.md"
    assert "室内免费" in new_afternoon["title"]

    # 只替换目标时段，其余时段保持原样；总额与当日小计同步重算。
    assert updated["daily_plans"][0] == base["daily_plans"][0]
    assert updated["daily_plans"][1]["periods"][0] == base["daily_plans"][1]["periods"][0]
    assert updated["daily_plans"][1]["periods"][2] == base["daily_plans"][1]["periods"][2]
    assert updated["daily_plans"][1]["day_estimated_cost"] == 83
    assert updated["total_estimated_cost"] == 168
    assert "安徽省地质博物馆" in updated["summary"]
    assert "省钱提示：" in updated["summary"]


def test_repeated_indoor_request_switches_to_another_indoor_free_spot() -> None:
    base = create_default_plan()
    first = client.post(
        "/api/v1/plan",
        json={**DEFAULT_PAYLOAD, "preference": "第二天下午换成室内免费景点", "current_plan": base},
    ).json()
    second = client.post(
        "/api/v1/plan",
        json={**DEFAULT_PAYLOAD, "preference": "第二天下午换成室内免费景点", "current_plan": first},
    ).json()

    assert second["plan_id"] == base["plan_id"]
    assert second["daily_plans"][1]["periods"][1]["spot_name"] == "安徽省美术馆"
    assert second["daily_plans"][1]["periods"][1]["estimated_cost"] == 40
    assert second["total_estimated_cost"] == 179


def test_revise_evening_to_free_night_view() -> None:
    base = create_default_plan()
    response = client.post(
        "/api/v1/plan",
        json={
            **DEFAULT_PAYLOAD,
            "preference": "第二天晚上换成免费看夜景",
            "current_plan": base,
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()

    evening = updated["daily_plans"][1]["periods"][2]
    assert evening["period"] == "晚上"
    assert evening["spot_name"] == "天鹅湖公园"
    assert evening["estimated_cost"] == 29
    assert updated["total_estimated_cost"] == 159
    assert updated["daily_plans"][1]["day_estimated_cost"] == 74


def test_unknown_preference_falls_back_gracefully() -> None:
    base = create_default_plan()
    response = client.post(
        "/api/v1/plan",
        json={**DEFAULT_PAYLOAD, "preference": "随便改改", "current_plan": base},
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["daily_plans"][1]["periods"][1]["spot_name"] != "合柴1972"
    assert "未改动时段" not in updated["summary"]
    assert "Mock 规则" in updated["summary"]


def test_three_day_plan_uses_extra_knowledge_material() -> None:
    base = create_default_plan()
    response = client.post(
        "/api/v1/plan",
        json={**DEFAULT_PAYLOAD, "days": 3, "budget": 700, "current_plan": base},
    )
    assert response.status_code == 200, response.text
    plan = response.json()

    assert plan["days"] == 3
    assert len(plan["daily_plans"]) == 3
    third_day = plan["daily_plans"][2]
    assert [period["period"] for period in third_day["periods"]] == ["上午", "下午", "晚上"]
    assert [period["spot_name"] for period in third_day["periods"]] == [
        "大蜀山国家森林公园",
        "包公园",
        "天鹅湖公园",
    ]
    assert third_day["day_estimated_cost"] == 87
    assert plan["total_estimated_cost"] == 257
    assert plan["plan_id"] != base["plan_id"]
    assert "仍在预算内" in plan["summary"]


def test_one_day_plan_has_no_lodging_reference() -> None:
    response = client.post("/api/v1/plan", json={"city": "合肥", "days": 1, "budget": 300})
    assert response.status_code == 200, response.text
    plan = response.json()
    assert len(plan["daily_plans"]) == 1
    assert plan["total_estimated_cost"] == 85
    assert "0 晚" not in plan["summary"]


def test_city_alias_is_normalized() -> None:
    response = client.post("/api/v1/plan", json={"city": "合肥市", "days": 2, "budget": 500})
    assert response.status_code == 200, response.text
    assert response.json()["city"] == "合肥"


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        ({"city": "北京", "days": 2, "budget": 500}, 404),
        ({"city": "   ", "days": 2, "budget": 500}, 422),
        ({"city": "合肥", "days": 0, "budget": 500}, 422),
        ({"city": "合肥", "days": 8, "budget": 500}, 422),
        ({"city": "合肥", "days": 2, "budget": 0}, 422),
        ({"city": "合肥", "days": 2, "budget": -10}, 422),
    ],
)
def test_invalid_requests(payload: dict, expected_status: int) -> None:
    response = client.post("/api/v1/plan", json=payload)
    assert response.status_code == expected_status, response.text


def test_unsupported_city_message_is_chinese() -> None:
    response = client.post("/api/v1/plan", json={"city": "上海", "days": 2, "budget": 500})
    assert response.status_code == 404
    assert "仅收录「合肥」" in response.json()["detail"]
