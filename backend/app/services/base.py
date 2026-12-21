"""服务层接口。

后续接入 RAG / Agent 时，只需要提供新的 PlannerService 实现并在路由层切换，
不改变前端依赖的 /api/v1/plan 契约。
"""

from __future__ import annotations

from typing import Protocol

from app.schemas import PlanRequest, TripPlan


class PlannerService(Protocol):
    """行程规划器接口。"""

    def create_plan(self, request: PlanRequest) -> TripPlan:
        """根据请求生成或迭代一份结构化行程。"""
        ...
