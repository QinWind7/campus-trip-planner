"""pytest 公共夹具：离线 RAG、FastAPI 测试客户端、可编排的假 LLM。"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.agent.planner import AgentPlanner, get_agent
from app.core.config import get_settings
from app.core.db import init_db, reset_engine
from app.core.llm import LLMClient
from app.core.security import reset_rate_limiter
from app.main import app
from app.rag.service import reset_rag_cache

# 单元测试用 SQLite 内存库替代 MySQL，避免污染本地 campus_trip 数据
TEST_DATABASE_URL = "sqlite+pysqlite:///:memory:"

FakeChat = Callable[[list[dict[str, str]], dict[str, Any] | None], str]


@pytest.fixture(autouse=True)
def _isolate_runtime(monkeypatch: pytest.MonkeyPatch):
    """测试默认走离线本地混合检索 + SQLite 内存库，且每个用例前后清理依赖覆盖与缓存。"""
    monkeypatch.delenv("EMBEDDING_API_KEY", raising=False)
    monkeypatch.setenv("MYSQL_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "10000")
    monkeypatch.setenv("APP_API_KEY", "")
    reset_rag_cache()
    reset_rate_limiter()
    reset_engine()
    init_db()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
    reset_rag_cache()
    reset_rate_limiter()
    reset_engine()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ---------------------------------------------------------------------------
# 假 LLM：按系统提示词判断当前场景，返回通过校验的 JSON；不发任何网络请求
# ---------------------------------------------------------------------------

_REF_RE = re.compile(r"来源文档：(.+?)\s*｜\s*章节：(.+)")
_SECTION_LINE_RE = re.compile(r"章节：(.+)")
_DAYS_RE = re.compile(r"天数：(\d+)\s*天")
_GUIDE_DAYS_RE = re.compile(r"每天必须恰好 3 个时段")
_TARGETS_RE = re.compile(r"必须且只能修改以下时段：(.+?)。")
_TARGET_ITEM_RE = re.compile(r"第\s*(\d+)\s*天(上午|下午|晚上)")


def _first_reference(user_content: str) -> tuple[str, str]:
    match = _REF_RE.search(user_content)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "hefei.md", "二、平价景点与学生优惠（含票价、预约方式）"


def _all_sections(user_content: str) -> list[str]:
    return [section.strip() for section in _SECTION_LINE_RE.findall(user_content)] or [
        "二、平价景点与学生优惠（含票价、预约方式）"
    ]


def _period(period: str, spot: str, doc: str, section: str, cost: float) -> dict[str, Any]:
    return {
        "period": period,
        "title": f"测试时段·{spot}",
        "spot_name": spot,
        "category": "测试分类/学生优惠",
        "transport": "地铁 1 号线到测试站，步行 5 分钟",
        "estimated_cost": cost,
        "student_tip": "学生证可享优惠，优先免费开放时段",
        "pitfall_tip": "周一闭馆，需提前在官方公众号预约",
        "source_doc": doc,
        "source_section": section,
    }


def fake_plan_payload(user_content: str) -> dict[str, Any]:
    days_match = _DAYS_RE.search(user_content)
    days = int(days_match.group(1)) if days_match else 2
    doc, _ = _first_reference(user_content)
    sections = _all_sections(user_content)
    daily_plans = []
    for day_index in range(1, days + 1):
        periods = []
        for offset, period_name in enumerate(("上午", "下午", "晚上")):
            section = sections[(day_index * 3 + offset) % len(sections)]
            periods.append(
                _period(period_name, f"测试景点{day_index}-{period_name}", doc, section, 20.0 + day_index * 10 + offset)
            )
        daily_plans.append(
            {"day_index": day_index, "date_label": f"第 {day_index} 天", "theme": f"第 {day_index} 天测试主题", "periods": periods}
        )
    return {"summary": f"这是为测试生成的 {days} 天合肥学生穷游行程，全部景点来自知识库参考资料，花费控制在预算内。", "daily_plans": daily_plans}


def fake_guide_payload() -> dict[str, Any]:
    return {
        "answer": "合肥的免费景点有安徽博物院新馆、天鹅湖公园和逍遥津公园；学生美食推荐官亭路小吃街，人均约 20-30 元，凭学生证部分景点可享半价。",
        "highlights": [
            "安徽博物院新馆免费，需提前在官方公众号实名预约",
            "天鹅湖公园、逍遥津公园均免费开放，适合傍晚散步",
            "官亭路小吃街人均 20-30 元，17:00 后摊位最全",
            "李鸿章故居学生半价，周一闭馆注意避开",
        ],
    }


def fake_revision_payload(user_content: str) -> dict[str, Any]:
    doc, _ = _first_reference(user_content)
    sections = _all_sections(user_content)
    targets = _TARGET_ITEM_RE.findall(_TARGETS_RE.search(user_content).group(1)) if _TARGETS_RE.search(user_content) else []
    if not targets:
        targets = [("1", "下午")]
    slots = []
    for day_text, period in targets:
        slots.append(
            {
                "day_index": int(day_text),
                "period": period,
                "title": "测试替换时段·安徽省地质博物馆",
                "spot_name": "安徽省地质博物馆",
                "category": "博物馆/免费",
                "transport": "地铁 3 号线到国防科技大学站，步行约 8 分钟",
                "estimated_cost": 0.0,
                "student_tip": "免费开放，凭身份证入馆",
                "pitfall_tip": "周一闭馆，16:00 后停止入场",
                "source_doc": doc,
                "source_section": sections[-1],
                "change_note": "替换为室内免费博物馆",
            }
        )
    return {"summary": "已把指定时段替换为室内免费的安徽省地质博物馆，其余行程保持原样，总花费略有变化。", "slots": slots}


def default_fake_chat(messages: list[dict[str, str]], response_format: dict[str, Any] | None = None) -> str:
    system = messages[0]["content"] if messages else ""
    user_content = messages[-1]["content"] if messages else ""
    if "知识库速查模块" in system:
        return json.dumps(fake_guide_payload(), ensure_ascii=False)
    if "行程修订 Agent" in system:
        return json.dumps(fake_revision_payload(user_content), ensure_ascii=False)
    return json.dumps(fake_plan_payload(user_content), ensure_ascii=False)


def make_fake_llm(chat_fn: FakeChat | None = None, responses: Sequence[str] | None = None) -> tuple[LLMClient, list[list[dict[str, str]]]]:
    """构造假 LLM 客户端；responses 不为空时按顺序返回（用于测试修复重试）。"""
    calls: list[list[dict[str, str]]] = []
    queue = list(responses or [])

    def _chat(messages: list[dict[str, str]], response_format: dict[str, Any] | None = None) -> str:
        calls.append(messages)
        if queue:
            return queue.pop(0)
        return (chat_fn or default_fake_chat)(messages, response_format)

    llm = LLMClient(api_key="test-key", base_url="http://fake.local/v1", model="fake-model", chat_fn=_chat)
    return llm, calls


def install_fake_agent(chat_fn: FakeChat | None = None, responses: Sequence[str] | None = None) -> LLMClient:
    """把路由依赖替换为使用假 LLM 的 AgentPlanner，并返回该假 LLM。"""
    llm, _ = make_fake_llm(chat_fn=chat_fn, responses=responses)
    settings = get_settings()
    app.dependency_overrides[get_agent] = lambda: AgentPlanner(settings, llm=llm)
    return llm
