"""API 路由：健康检查、城市列表与三个 P0 场景接口。

- GET  /api/health          健康检查（无 LLM_API_KEY 时也正常返回）；
- GET  /api/v1/cities       已收录城市列表；
- POST /api/v1/plan         场景 1 生成行程 / 场景 3 局部迭代；
- POST /api/v1/guide/query  场景 2 景点美食速查；
- POST /api/v1/agent/chat   统一 Agent 入口，自动识别场景 1 / 2 / 3。

业务异常统一映射：未配置 LLM_API_KEY → 401；未知城市 → 404；LLM 调用/解析失败 → 502；知识库错误 → 500。
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.agent.planner import AgentPlanner, get_agent
from app.core.config import CITY_LIST, get_settings
from app.core.errors import (
    CityNotSupportedError,
    EmbeddingError,
    KnowledgeBaseError,
    LLMCallError,
    LLMNotConfiguredError,
    LLMOutputError,
)
from app.schemas import (
    AgentChatRequest,
    AgentChatResponse,
    CityItem,
    CityListResponse,
    GuideQueryRequest,
    GuideResponse,
    PlanRequest,
    TripPlan,
)

logger = logging.getLogger(__name__)

router = APIRouter()


def _http_error(exc: Exception) -> HTTPException:
    """把业务异常翻译成带中文 detail 的 HTTPException，并在控制台记录日志。"""
    if isinstance(exc, LLMNotConfiguredError):
        logger.warning("拒绝请求（401）：%s", exc)
        return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    if isinstance(exc, CityNotSupportedError):
        logger.info("城市不支持（404）：%s", exc)
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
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


@router.get("/health", tags=["system"], summary="健康检查")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/v1/cities", response_model=CityListResponse, tags=["system"], summary="已收录城市列表")
def list_cities() -> CityListResponse:
    return CityListResponse(
        cities=[CityItem(slug=city.slug, name=city.name, source_doc=city.source_doc) for city in CITY_LIST]
    )


@router.get("/v1/meta", tags=["system"], summary="服务配置摘要（不含密钥）")
def service_meta() -> dict[str, object]:
    settings = get_settings()
    return {
        "version": settings.app_version,
        "llm_configured": bool(settings.llm_api_key),
        "llm_model": settings.llm_model if settings.llm_api_key else "",
        "embedding_configured": bool(settings.embedding_api_key),
        "embedding_model": settings.embedding_model if settings.embedding_api_key else "",
        "cities": [city.name for city in CITY_LIST],
    }


@router.post(
    "/v1/plan",
    response_model=TripPlan,
    tags=["planner"],
    summary="生成或迭代学生穷游行程（场景 1 / 场景 3）",
)
def create_plan(payload: PlanRequest, planner: AgentPlanner = Depends(get_agent)) -> TripPlan:
    """不带 current_plan：RAG + LLM 生成完整行程；带 current_plan 且带 instruction：只调整相关时段。"""
    logger.info(
        "POST /api/v1/plan city=%s days=%s budget=%s has_current_plan=%s instruction=%r",
        payload.city,
        payload.days,
        payload.budget,
        payload.current_plan is not None,
        (payload.instruction or "")[:60],
    )
    try:
        return planner.create_plan(payload)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc


@router.post(
    "/v1/guide/query",
    response_model=GuideResponse,
    tags=["guide"],
    summary="景点美食速查（场景 2）",
)
def query_guide(payload: GuideQueryRequest, planner: AgentPlanner = Depends(get_agent)) -> GuideResponse:
    """返回回答、要点与知识库引用来源（sources / citations）。"""
    logger.info("POST /api/v1/guide/query city=%s query=%r", payload.city, payload.query[:60])
    try:
        return planner.query_guide(payload)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc


@router.post(
    "/v1/agent/chat",
    response_model=AgentChatResponse,
    tags=["agent"],
    summary="统一 Agent 对话入口（自动判断场景 1 / 2 / 3）",
)
def agent_chat(payload: AgentChatRequest, planner: AgentPlanner = Depends(get_agent)) -> AgentChatResponse:
    """根据自然语言消息自动判断生成行程 / 速查 / 迭代修改，并返回 agent_trace。"""
    logger.info(
        "POST /api/v1/agent/chat message=%r has_current_plan=%s days=%s budget=%s",
        payload.message[:80],
        payload.current_plan is not None,
        payload.days,
        payload.budget,
    )
    try:
        return planner.chat(payload)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一映射为 HTTP 错误
        raise _http_error(exc) from exc
