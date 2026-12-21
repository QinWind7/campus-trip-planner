export type PeriodName = '上午' | '下午' | '晚上'

export type IntentName = 'generate_plan' | 'query_guide' | 'revise_plan'

/** Agent 调用轨迹里的一条知识库检索片段摘要 */
export interface TraceSnippet {
  source_doc: string
  section: string
  score: number
  excerpt: string
}

/** Agent 调用轨迹的一步 */
export interface AgentTraceStep {
  step: number
  action: string
  tool?: string | null
  detail: string
  input?: Record<string, unknown>
  snippets: TraceSnippet[]
}

export interface PeriodPlan {
  period: PeriodName
  title: string
  spot_name: string
  category: string
  transport: string
  estimated_cost: number
  student_tip: string
  pitfall_tip: string
  source_doc: string
  source_section: string
}

export interface DayPlan {
  day_index: number
  date_label: string
  theme: string
  periods: PeriodPlan[]
  day_estimated_cost: number
}

export interface TripPlan {
  plan_id: string
  city: string
  days: number
  budget: number
  total_estimated_cost: number
  summary: string
  daily_plans: DayPlan[]
  sources: string[]
  updated_at: string
  agent_trace: AgentTraceStep[]
}

export interface PlanRequest {
  city: string
  days: number
  budget: number
  preference: string
  /** 场景 3 的修改要求：携带 current_plan 时传 */
  instruction?: string
  current_plan?: TripPlan | null
}

export interface PlanFormState {
  city: string
  days: number
  budget: number
  preference: string
}

export interface QuickPreset {
  label: string
  city: string
  days: number
  budget: number
  preference: string
}

/* ------------------------------ 场景 2：景点美食速查 ------------------------------ */

export interface GuideQueryRequest {
  city: string
  query: string
}

export interface GuideSource {
  source_doc: string
  section: string
  score: number
  excerpt: string
}

export interface GuideResponse {
  city: string
  query: string
  answer: string
  highlights: string[]
  sources: string[]
  citations: GuideSource[]
  agent_trace: AgentTraceStep[]
}

/* ------------------------------ 统一 Agent 入口 ------------------------------ */

export interface AgentChatRequest {
  message: string
  city?: string
  days?: number
  budget?: number
  preference?: string
  current_plan?: TripPlan | null
}

export interface AgentChatResponse {
  intent: IntentName
  reply: string
  plan?: TripPlan | null
  guide?: GuideResponse | null
  sources: string[]
  agent_trace: AgentTraceStep[]
}

/* ------------------------------ 城市列表 ------------------------------ */

export interface CityItem {
  slug: string
  name: string
  source_doc: string
}

export interface CityListResponse {
  cities: CityItem[]
}
