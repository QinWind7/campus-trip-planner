"""API 请求与响应的 Pydantic v2 数据模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PeriodName = Literal["上午", "下午", "晚上"]


class PeriodPlan(BaseModel):
    """单个时段的行程卡片。"""

    period: PeriodName = Field(description="时段：上午 / 下午 / 晚上")
    title: str = Field(min_length=1, description="时段标题")
    spot_name: str = Field(min_length=1, description="景点或街区名称")
    category: str = Field(min_length=1, description="景点类型与门票标签")
    transport: str = Field(min_length=1, description="交通方式")
    estimated_cost: float = Field(ge=0, description="该时段预估花费（餐饮 + 市内交通 + 门票）")
    student_tip: str = Field(min_length=1, description="学生优惠或省钱提示")
    pitfall_tip: str = Field(min_length=1, description="避坑提示")
    source_doc: str = Field(min_length=1, description="来源知识库文档")


class DayPlan(BaseModel):
    """一天的行程。"""

    day_index: int = Field(ge=1, description="第几天，从 1 开始")
    date_label: str = Field(min_length=1, description="日期标签，例如：第 1 天")
    theme: str = Field(min_length=1, description="当日主题")
    periods: list[PeriodPlan] = Field(min_length=1, description="按上午、下午、晚上排列的时段")
    day_estimated_cost: float = Field(ge=0, description="当日预估花费")


class TripPlan(BaseModel):
    """结构化穷游行程。"""

    plan_id: str = Field(min_length=1, description="方案编号；修改行程时保持不变")
    city: str = Field(min_length=1, description="目的地城市")
    days: int = Field(ge=1, le=7, description="行程天数")
    budget: float = Field(gt=0, description="总预算")
    total_estimated_cost: float = Field(ge=0, description="行程内预估总花费")
    summary: str = Field(min_length=1, description="行程总览与省钱提示")
    daily_plans: list[DayPlan] = Field(min_length=1, description="每日行程")
    sources: list[str] = Field(min_length=1, description="引用的知识库文档")
    updated_at: datetime = Field(description="最近更新时间（ISO 8601）")


class PlanRequest(BaseModel):
    """POST /api/v1/plan 请求体。"""

    model_config = ConfigDict(extra="ignore")

    city: str = Field(default="合肥", min_length=1, max_length=20, description="目的地城市")
    days: int = Field(default=2, ge=1, le=7, description="天数，1-7 天")
    budget: float = Field(default=500, gt=0, le=1_000_000, description="总预算（元）")
    preference: str = Field(default="学生穷游", max_length=200, description="偏好或修改要求")
    current_plan: TripPlan | None = Field(default=None, description="已有行程；传入时进入迭代修改")

    @field_validator("city")
    @classmethod
    def _strip_city(cls, value: str) -> str:
        city = value.strip()
        if not city:
            raise ValueError("目的地不能为空")
        return city

    @field_validator("preference", mode="before")
    @classmethod
    def _normalize_preference(cls, value: object) -> str:
        if value is None:
            return "学生穷游"
        text = " ".join(str(value).split())
        return text or "学生穷游"
