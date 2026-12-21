"""API 路由：健康检查与行程规划。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas import PlanRequest, TripPlan
from app.services.knowledge_base import (
    CityNotSupportedError,
    KnowledgeBaseError,
    KnowledgeBaseRepository,
)
from app.services.planner import MockKnowledgePlanner

logger = logging.getLogger(__name__)

router = APIRouter()

_repository = KnowledgeBaseRepository()
_planner = MockKnowledgePlanner(_repository)


def get_planner() -> MockKnowledgePlanner:
    """FastAPI 依赖：后续可在这里切换为 RAG / Agent 实现。"""
    return _planner


@router.get("/health", tags=["system"], summary="健康检查")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/v1/plan",
    response_model=TripPlan,
    tags=["planner"],
    summary="生成或修改学生穷游行程",
)
def create_plan(
    payload: PlanRequest,
    planner: MockKnowledgePlanner = Depends(get_planner),
) -> TripPlan:
    """生成行程；当请求携带 current_plan 时，按 preference 中的修改要求迭代行程。"""
    try:
        return planner.create_plan(payload)
    except CityNotSupportedError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except KnowledgeBaseError as exc:
        logger.exception("城市知识库读取或解析失败")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="城市知识库读取失败，请检查 data/cities 目录与文档格式。",
        ) from exc
