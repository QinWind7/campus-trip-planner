"""API 路由（MVP-3）：健康检查、三场景、统一 Agent 入口、历史行程与安全基础。

- GET    /api/health            健康检查（含数据库状态；不校验 API Key、不限流）；
- GET    /api/v1/cities         已收录城市列表；
- GET    /api/v1/meta           服务配置摘要（不含任何密钥）；
- POST   /api/v1/plan           场景 1 生成行程 / 场景 3 局部迭代（结果写入 trips，迭代原地更新）；
- POST   /api/v1/guide/query    场景 2 景点美食速查；
- POST   /api/v1/agent/chat     统一 Agent 入口（自动识别场景 1/2/3；注入检测拦截时 blocked=true 并记入 chat_logs）；
- GET    /api/v1/trips          历史行程列表（按更新时间倒序）；
- GET    /api/v1/trips/{id}     历史行程详情；
- DELETE /api/v1/trips/{id}     删除历史行程。

业务异常统一映射：缺 LLM_API_KEY → 401；X-API-Key 错误 → 401；未知城市/行程 → 404；
注入检测 → 聊天返回 blocked=true（计划/速查接口返回 400）；限流 → 429；LLM 失败 → 502；数据库异常 → 503。
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from app.agent.planner import AgentPlanner, get_agent
from app.core import repository
from app.core.config import CITY_LIST, Settings, get_settings
from app.core.db import check_database
from app.core.errors import (
    CityNotSupportedError,
    DatabaseUnavailableError,
    EmbeddingError,
    InjectionBlockedError,
    KnowledgeBaseError,
    LLMCallError,
    LLMNotConfiguredError,
    LLMOutputError,
)
from app.core.security import detect_injection, rate_limit, require_api_key
from app.schemas import (
    AgentChatRequest,
    AgentChatResponse,
    AgentTraceStep,
    CityItem,
    CityListResponse,
    GuideQueryRequest,
    GuideResponse,
    PlanRequest,
    TripDeleteResponse,
    TripListResponse,
    TripPlan,
)

logger = logging.getLogger(__name__)

router = APIRouter()

# 业务接口公共依赖：先限流（防刷），再校验 X-API-Key（配置了 APP_API_KEY 才生效）
_BUSINESS_GUARDS = [Depends(rate_limit), Depends(require_api_key)]

BLOCKED_REPLY = (
    "检测到疑似提示词注入或越权指令，已拒绝处理。我只能帮你规划大学生穷游行程、"
    "速查景点美食与优惠信息，或修改已有行程；请直接描述你的旅行需求。"
)


def _http_error(exc: Exception) -> HTTPException:
    """把业务异常翻译成带中文 detail 的 HTTPException，并在控制台/文件记录日志。"""
    if isinstance(exc, LLMNotConfiguredError):
        logger.warning("拒绝请求（401）：%s", exc)
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    if isinstance(exc, CityNotSupportedError):
        logger.info("城市不支持（404）：%s", exc)
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, DatabaseUnavailableError):
        logger.error("数据库不可用（503）：%s", exc)
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    if isinstance(exc, (LLMCallError, LLMOutputError)):
        logger.error("大模型调用失败（502）：%s", exc)
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    if isinstance(exc, KnowledgeBaseError):
        logger.exception("城市知识库读取或解析失败（500）")
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="城市知识库读取失败，请检查 data/cities 目录与文档格式。",
        )
    if isinstance(exc, EmbeddingError):
        logger.error("向量检索失败（500）：%s", exc)
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="向量检索暂时不可用，请稍后重试。",
        )
    if isinstance(exc, ValueError):
        logger.warning("请求内容无法处理（422）：%s", exc)
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    logger.exception("未预期的服务端错误（500）")
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="行程服务暂时不可用，请稍后重试。",
    )


def _blocked_chat_response(rule: str) -> AgentChatResponse:
    """注入拦截响应：不调用大模型与知识库，返回 blocked=true 与安全轨迹。"""
    return AgentChatResponse(
        intent="blocked",
        blocked=True,
        reply=BLOCKED_REPLY,
        sources=[],
        agent_trace=[
            AgentTraceStep(
                step=1,
                action="security",
                detail=f"安全拦截：命中规则「{rule}」，未调用大模型与知识库。",
                input={"blocked": True, "rule": rule},
            )
        ],
    )


def _reject_injection(text: str, *, session_id: str, intent: str) -> None:
    """对 /plan、/guide/query 做注入检测：命中则记入 chat_logs 并返回 400。"""
    rule = detect_injection(text)
    if rule is None:
        return
    error = InjectionBlockedError(rule)
    repository.save_chat_log_safe(
        session_id=session_id,
        intent=intent,
        user_message=text[:500],
        reply={"detail": str(error), "blocked": True},
        blocked=True,
    )
    logger.warning("安全拦截：path=%s intent=%s rule=%s", session_id, intent, rule)
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


# ---------------------------------------------------------------------------
# 系统接口
# ---------------------------------------------------------------------------


@router.get("/health", tags=["system"], summary="健康检查（不校验 API Key，不限流）")
def health_check(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    if not (settings.mysql_url or "").strip():
        db_status = "not_configured"
    else:
        try:
            check_database(settings)
            db_status = "ok"
        except DatabaseUnavailableError:
            db_status = "unavailable"
    return {"status": "ok", "db": db_status, "version": settings.app_version}


@router.get("/v1/cities", response_model=CityListResponse, tags=["system"], summary="已收录城市列表")
def list_cities() -> CityListResponse:
    return CityListResponse(
        cities=[CityItem(slug=city.slug, name=city.name, source_doc=city.source_doc) for city in CITY_LIST]
    )


@router.get("/v1/meta", tags=["system"], summary="服务配置摘要（不含密钥）")
def service_meta(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    return {
        "version": settings.app_version,
        "llm_configured": bool(settings.llm_api_key),
        "llm_model": settings.llm_model if settings.llm_api_key else "",
        "embedding_configured": bool(settings.embedding_api_key),
        "embedding_model": settings.embedding_model if settings.embedding_api_key else "",
        "db_configured": bool(settings.mysql_url),
        "api_key_required": bool(settings.app_api_key),
        "rate_limit_per_minute": settings.rate_limit_per_minute,
        "cities": [city.name for city in CITY_LIST],
    }


# ---------------------------------------------------------------------------
# P0 场景接口
# ---------------------------------------------------------------------------


@router.post(
    "/v1/plan",
    response_model=TripPlan,
    tags=["planner"],
    dependencies=_BUSINESS_GUARDS,
    summary="生成或迭代学生穷游行程（场景 1 / 场景 3，自动写入 MySQL）",
)
def create_plan(payload: PlanRequest, planner: AgentPlanner = Depends(get_agent)) -> TripPlan:
    """不带 current_plan：RAG + LLM 生成并保存；带 current_plan + instruction：局部迭代并更新同一条记录。"""
    started = time.perf_counter()
    is_revision = payload.current_plan is not None
    logger.info(
        "POST /api/v1/plan city=%s days=%s budget=%s has_current_plan=%s instruction=%r",
        payload.city,
        payload.days,
        payload.budget,
        is_revision,
        (payload.instruction or "")[:60],
    )
    injection_text = " ".join(part for part in (payload.instruction, payload.preference) if part)
    if is_revision and not payload.instruction:
        injection_text = payload.preference or ""
    _reject_injection(
        injection_text,
        session_id="api-plan",
        intent="revise_plan" if is_revision else "generate_plan",
    )
    try:
        plan = planner.create_plan(payload)
        revised = is_revision and plan.plan_id == payload.current_plan.plan_id  # type: ignore[union-attr]
        action = repository.save_trip(plan, preference=None if revised else payload.preference)
        elapsed = (time.perf_counter() - started) * 1000
        logger.info(
            "行程接口完成：plan_id=%s action=%s intent=%s kb_hit=%s elapsed=%.0fms",
            plan.plan_id,
            action,
            "revise_plan" if revised else "generate_plan",
            bool(plan.sources),
            elapsed,
        )
        return plan
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc


@router.post(
    "/v1/guide/query",
    response_model=GuideResponse,
    tags=["guide"],
    dependencies=_BUSINESS_GUARDS,
    summary="景点美食速查（场景 2，带知识库引用来源）",
)
def query_guide(payload: GuideQueryRequest, planner: AgentPlanner = Depends(get_agent)) -> GuideResponse:
    started = time.perf_counter()
    logger.info("POST /api/v1/guide/query city=%s query=%r", payload.city, payload.query[:60])
    _reject_injection(payload.query, session_id="api-guide", intent="query_guide")
    try:
        guide = planner.query_guide(payload)
        elapsed = (time.perf_counter() - started) * 1000
        logger.info(
            "速查接口完成：city=%s intent=query_guide kb_hit=%s sources=%s citations=%d elapsed=%.0fms",
            guide.city,
            bool(guide.citations),
            guide.sources,
            len(guide.citations),
            elapsed,
        )
        return guide
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc


@router.post(
    "/v1/agent/chat",
    response_model=AgentChatResponse,
    tags=["agent"],
    dependencies=_BUSINESS_GUARDS,
    summary="统一 Agent 对话入口（自动识别场景 1 / 2 / 3；命中注入检测返回 blocked=true）",
)
def agent_chat(
    payload: AgentChatRequest,
    planner: AgentPlanner = Depends(get_agent),
) -> AgentChatResponse:
    started = time.perf_counter()
    session_id = (payload.session_id or "anonymous").strip() or "anonymous"
    logger.info(
        "POST /api/v1/agent/chat session=%s message=%r has_current_plan=%s",
        session_id,
        payload.message[:80],
        payload.current_plan is not None,
    )

    # 1) 提示词注入检测：命中即拒绝并记入 chat_logs（blocked=true），不调用大模型
    rule = detect_injection(payload.message)
    if rule is not None:
        blocked = _blocked_chat_response(rule)
        repository.save_chat_log_safe(
            session_id=session_id,
            intent="blocked",
            user_message=payload.message,
            reply=blocked.model_dump(mode="json"),
            blocked=True,
        )
        logger.warning(
            "POST /api/v1/agent/chat blocked=true intent=blocked rule=%s kb_hit=false elapsed=%.0fms",
            rule,
            (time.perf_counter() - started) * 1000,
        )
        return blocked

    # 2) 正常分发到 Agent（意图识别 → 工具 → RAG → LLM）
    try:
        response = planner.chat(payload)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc

    # 3) 若产生了行程（生成 / 迭代），写入或更新 trips
    if response.plan is not None:
        try:
            preference = None if response.intent == "revise_plan" else (payload.preference or "学生穷游")
            repository.save_trip(response.plan, preference=preference)
        except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
            raise _http_error(exc) from exc

    # 4) 记录对话日志（失败不影响响应）
    repository.save_chat_log_safe(
        session_id=session_id,
        intent=response.intent,
        user_message=payload.message,
        reply=response.model_dump(mode="json"),
        blocked=bool(response.blocked),
    )
    kb_hit = bool(response.sources) or bool(response.guide and response.guide.citations)
    elapsed = (time.perf_counter() - started) * 1000
    logger.info(
        "POST /api/v1/agent/chat session=%s intent=%s blocked=%s kb_hit=%s sources=%s elapsed=%.0fms",
        session_id,
        response.intent,
        response.blocked,
        kb_hit,
        response.sources,
        elapsed,
    )
    return response


# ---------------------------------------------------------------------------
# 历史行程（MySQL 持久化）
# ---------------------------------------------------------------------------


@router.get(
    "/v1/trips",
    response_model=TripListResponse,
    tags=["trips"],
    dependencies=_BUSINESS_GUARDS,
    summary="历史行程列表（按更新时间倒序）",
)
def list_trip_history(limit: int = Query(default=50, ge=1, le=200)) -> TripListResponse:
    try:
        trips = repository.list_trips(limit=limit)
    except Exception as exc:  # noqa: BLE001
        raise _http_error(exc) from exc
    logger.info("GET /api/v1/trips -> %d 条", len(trips))
    return TripListResponse(trips=trips)


@router.get(
    "/v1/trips/{plan_id}",
    response_model=TripPlan,
    tags=["trips"],
    dependencies=_BUSINESS_GUARDS,
    summary="历史行程详情",
)
def get_trip_history(plan_id: str = Path(min_length=1, max_length=64)) -> TripPlan:
    try:
        plan = repository.get_trip(plan_id)
    except Exception as exc:  # noqa: BLE001
        raise _http_error(exc) from exc
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"未找到历史行程（plan_id={plan_id}），可能已被删除，请刷新历史列表。",
        )
    logger.info("GET /api/v1/trips/%s -> 命中", plan_id)
    return plan


@router.delete(
    "/v1/trips/{plan_id}",
    response_model=TripDeleteResponse,
    tags=["trips"],
    dependencies=_BUSINESS_GUARDS,
    summary="删除历史行程",
)
def delete_trip_history(plan_id: str = Path(min_length=1, max_length=64)) -> TripDeleteResponse:
    try:
        deleted = repository.delete_trip(plan_id)
    except Exception as exc:  # noqa: BLE001
        raise _http_error(exc) from exc
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"未找到要删除的历史行程（plan_id={plan_id}），可能已被删除。",
        )
    logger.info("DELETE /api/v1/trips/%s -> 已删除", plan_id)
    return TripDeleteResponse(deleted=True, plan_id=plan_id)


__all__: list[str] = ["router"]