"""API 请求与响应的 Pydantic v2 数据模型（MVP-1）。

保留并扩展 MVP-0 的 TripPlan / DayPlan / PeriodPlan：
- PeriodPlan 新增 source_section，定位到知识库章节；
- TripPlan 新增 agent_trace，记录意图、工具调用与检索片段；
- 新增场景 2 速查模型与统一 Agent 入口模型；
- 所有金额字段带上下界，天数为 1-7，时段与意图用 Literal 约束。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PeriodName = Literal["上午", "下午", "晚上"]
IntentName = Literal["generate_plan", "query_guide", "revise_plan", "blocked"]


class TraceSnippet(BaseModel):
    """Agent 调用轨迹中的一条检索片段摘要。"""

    source_doc: str = Field(min_length=1, description="来源文档，例如 hefei.md")
    section: str = Field(min_length=1, description="来源章节标题")
    score: float = Field(ge=0, description="检索相关度分数")
    excerpt: str = Field(min_length=1, max_length=400, description="片段节选")


class AgentTraceStep(BaseModel):
    """Agent 调用轨迹的一步。"""

    step: int = Field(ge=1, description="步骤序号，从 1 开始")
    action: str = Field(min_length=1, description="动作：intent / decompose / tool / llm / validate 等")
    tool: str | None = Field(default=None, description="工具名，例如 search_city_guide")
    detail: str = Field(min_length=1, description="中文说明")
    input: dict[str, Any] = Field(default_factory=dict, description="输入摘要（不含密钥与完整行程）")
    snippets: list[TraceSnippet] = Field(default_factory=list, description="本次步骤涉及的检索片段")


class PeriodPlan(BaseModel):
    """单个时段的行程卡片。"""

    period: PeriodName = Field(description="时段：上午 / 下午 / 晚上")
    title: str = Field(min_length=1, max_length=200, description="时段标题")
    spot_name: str = Field(min_length=1, max_length=100, description="景点或街区名称")
    category: str = Field(min_length=1, max_length=100, description="景点类型与门票标签")
    transport: str = Field(min_length=1, max_length=600, description="交通方式")
    estimated_cost: float = Field(ge=0, le=5000, description="该时段预估花费（餐饮 + 市内交通 + 门票）")
    student_tip: str = Field(min_length=1, max_length=800, description="学生优惠或省钱提示")
    pitfall_tip: str = Field(min_length=1, max_length=800, description="避坑提示")
    source_doc: str = Field(min_length=1, max_length=100, description="来源知识库文档")
    source_section: str = Field(min_length=1, max_length=200, description="来源知识库章节标题")


class DayPlan(BaseModel):
    """一天的行程。"""

    day_index: int = Field(ge=1, le=7, description="第几天，从 1 开始")
    date_label: str = Field(min_length=1, max_length=40, description="日期标签，例如：第 1 天")
    theme: str = Field(min_length=1, max_length=120, description="当日主题")
    periods: list[PeriodPlan] = Field(min_length=3, max_length=3, description="按上午、下午、晚上排列的时段")
    day_estimated_cost: float = Field(ge=0, description="当日预估花费")


class TripPlan(BaseModel):
    """结构化穷游行程。"""

    plan_id: str = Field(min_length=1, description="方案编号；修改行程时保持不变")
    city: str = Field(min_length=1, description="目的地城市")
    days: int = Field(ge=1, le=7, description="行程天数")
    budget: float = Field(gt=0, description="总预算")
    total_estimated_cost: float = Field(ge=0, description="行程内预估总花费")
    summary: str = Field(min_length=1, description="行程总览与省钱提示")
    daily_plans: list[DayPlan] = Field(min_length=1, max_length=7, description="每日行程")
    sources: list[str] = Field(min_length=1, description="引用的知识库文档")
    updated_at: datetime = Field(description="最近更新时间（ISO 8601）")
    agent_trace: list[AgentTraceStep] = Field(default_factory=list, description="Agent 调用轨迹")


class PlanRequest(BaseModel):
    """POST /api/v1/plan 请求体。"""

    model_config = ConfigDict(extra="ignore")

    city: str = Field(default="合肥", min_length=1, max_length=20, description="目的地城市")
    days: int = Field(default=2, ge=1, le=7, description="天数，1-7 天")
    budget: float = Field(default=500, gt=0, le=1_000_000, description="总预算（元）")
    preference: str = Field(default="学生穷游", max_length=300, description="生成偏好")
    instruction: str | None = Field(
        default=None, max_length=300, description="场景 3 的修改要求；不传时兼容旧版把 preference 当修改要求"
    )
    current_plan: TripPlan | None = Field(default=None, description="已有行程；带修改要求时进入局部迭代")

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

    @field_validator("instruction", mode="before")
    @classmethod
    def _normalize_instruction(cls, value: object) -> str | None:
        if value is None:
            return None
        text = " ".join(str(value).split())
        return text or None


class GuideQueryRequest(BaseModel):
    """POST /api/v1/guide/query 请求体（场景 2）。"""

    model_config = ConfigDict(extra="ignore")

    city: str = Field(default="合肥", min_length=1, max_length=20, description="城市")
    query: str = Field(min_length=1, max_length=300, description="关于景点、美食、优惠、交通或避坑的问题")

    @field_validator("city")
    @classmethod
    def _strip_city(cls, value: str) -> str:
        city = value.strip()
        if not city:
            raise ValueError("目的地不能为空")
        return city

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str) -> str:
        text = " ".join(value.split())
        if not text:
            raise ValueError("查询内容不能为空")
        return text


class GuideSource(BaseModel):
    """速查回答引用的一条知识库来源。"""

    source_doc: str = Field(min_length=1, description="来源文档")
    section: str = Field(min_length=1, description="来源章节标题")
    score: float = Field(ge=0, description="检索相关度")
    excerpt: str = Field(min_length=1, max_length=400, description="引用片段节选")


class GuideResponse(BaseModel):
    """场景 2 响应：答案 + 要点 + 引用来源。"""

    city: str = Field(min_length=1)
    query: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    highlights: list[str] = Field(min_length=1)
    sources: list[str] = Field(min_length=1, description="引用文档名列表，例如 ['hefei.md']")
    citations: list[GuideSource] = Field(default_factory=list, description="引用片段列表")
    agent_trace: list[AgentTraceStep] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    """POST /api/v1/agent/chat 统一入口请求体。"""

    model_config = ConfigDict(extra="ignore")

    message: str = Field(min_length=1, max_length=500, description="用户自然语言消息")
    session_id: str | None = Field(default=None, max_length=64, description="可选：会话标识，用于 chat_logs 归组")
    city: str | None = Field(default=None, max_length=20, description="可选：显式指定城市")
    days: int | None = Field(default=None, ge=1, le=7, description="可选：显式指定天数")
    budget: float | None = Field(default=None, gt=0, le=1_000_000, description="可选：显式指定预算")
    preference: str | None = Field(default=None, max_length=300, description="可选：补充偏好")
    current_plan: TripPlan | None = Field(default=None, description="可选：已有行程，传入后可能进入场景 3")

    @field_validator("message")
    @classmethod
    def _strip_message(cls, value: str) -> str:
        text = " ".join(value.split())
        if not text:
            raise ValueError("消息不能为空")
        return text

    @field_validator("city")
    @classmethod
    def _strip_optional_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        city = value.strip()
        return city or None

    @field_validator("preference")
    @classmethod
    def _strip_optional_preference(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = " ".join(value.split())
        return text or None


class AgentChatResponse(BaseModel):
    """统一 Agent 入口响应：自动识别场景 1 / 2 / 3；命中注入检测时 blocked=true。"""

    intent: IntentName
    reply: str = Field(min_length=1)
    blocked: bool = Field(default=False, description="是否被安全检测拦截")
    plan: TripPlan | None = None
    guide: GuideResponse | None = None
    sources: list[str] = Field(default_factory=list)
    agent_trace: list[AgentTraceStep] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 历史行程（MySQL 持久化）
# --------------------------------------------------------------------------


class TripSummary(BaseModel):
    """历史行程列表项：只含抽屉列表需要的摘要字段。"""

    plan_id: str
    city: str
    days: int
    budget: float
    preference: str = "学生穷游"
    total_estimated_cost: float
    summary: str
    sources: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TripListResponse(BaseModel):
    trips: list[TripSummary] = Field(default_factory=list)


class TripDeleteResponse(BaseModel):
    deleted: bool
    plan_id: str


class CityItem(BaseModel):
    slug: str
    name: str
    source_doc: str


class CityListResponse(BaseModel):
    cities: list[CityItem]


# --------------------------------------------------------------------------
# LLM 结构化输出草稿模型：只用于校验大模型 JSON，校验失败会触发一次修复重试。
# --------------------------------------------------------------------------


class PeriodDraft(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    period: PeriodName
    title: str = Field(min_length=1, max_length=200)
    spot_name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=100)
    transport: str = Field(min_length=1, max_length=600)
    estimated_cost: float = Field(ge=0, le=5000)
    student_tip: str = Field(min_length=1, max_length=800)
    pitfall_tip: str = Field(min_length=1, max_length=800)
    source_doc: str = Field(min_length=1, max_length=100)
    source_section: str = Field(min_length=1, max_length=200)


class DayDraft(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    day_index: int | None = None
    date_label: str | None = None
    theme: str = Field(min_length=1, max_length=120)
    periods: list[PeriodDraft] = Field(min_length=1, max_length=5)


class PlanDraft(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    summary: str = Field(min_length=10, max_length=3000)
    daily_plans: list[DayDraft] = Field(min_length=1, max_length=7)


class GuideDraft(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    answer: str = Field(min_length=10, max_length=3000)
    highlights: list[str] = Field(min_length=1, max_length=8)

    @field_validator("highlights")
    @classmethod
    def _clean_highlights(cls, value: list[str]) -> list[str]:
        cleaned = [" ".join(str(item).split()) for item in value if str(item).strip()]
        if not cleaned:
            raise ValueError("highlights 不能为空，请给出 3-5 条要点")
        return cleaned[:6]


class RevisionDraft(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    spot_name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=100)
    transport: str = Field(min_length=1, max_length=600)
    estimated_cost: float = Field(ge=0, le=5000)
    student_tip: str = Field(min_length=1, max_length=800)
    pitfall_tip: str = Field(min_length=1, max_length=800)
    source_doc: str = Field(min_length=1, max_length=100)
    source_section: str = Field(min_length=1, max_length=200)
    change_note: str = Field(default="", max_length=300)


class RevisionSlotDraft(RevisionDraft):
    """迭代修改中某个时段的新内容草稿。"""

    day_index: int = Field(ge=1, le=7, description="要修改的天数序号")
    period: PeriodName = Field(description="要修改的时段：上午 / 下午 / 晚上")


class RevisionBatchDraft(BaseModel):
    """迭代修改的 LLM 输出草稿：只包含被修改的时段 + 更新后的总览。"""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    summary: str = Field(min_length=10, max_length=3000, description="更新后的行程总览")
    slots: list[RevisionSlotDraft] = Field(min_length=1, max_length=7, description="被修改的时段列表")
