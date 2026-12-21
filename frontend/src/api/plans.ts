import axios, { AxiosError } from 'axios'

import type {
  AgentChatRequest,
  AgentChatResponse,
  CityListResponse,
  GuideQueryRequest,
  GuideResponse,
  PlanRequest,
  TripPlan,
} from '../types/plan'

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

/** 大模型生成行程 / 速查 / Agent 对话可能耗时较长，单独给足超时时间 */
const LLM_TIMEOUT = 120000

interface ValidationIssue {
  msg?: string
  loc?: Array<string | number>
}

interface ApiErrorBody {
  detail?: string | ValidationIssue[]
}

function formatValidationIssues(issues: ValidationIssue[]): string {
  const first = issues[0]
  if (!first) return '请求参数有误，请检查后重试。'
  const field = first.loc?.filter((part) => part !== 'body').join('.')
  const message = first.msg ?? '参数不正确'
  return field ? `请求参数有误（${field}）：${message}` : `请求参数有误：${message}`
}

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<ApiErrorBody>
    if (!axiosError.response) {
      if (axiosError.code === 'ECONNABORTED') {
        return '请求超时了，大模型生成较慢或后端未响应，请稍后重试。'
      }
      return '无法连接到行程服务。请确认后端已在 http://127.0.0.1:8000 启动，然后重试。'
    }
    const { status, data } = axiosError.response
    const detail = data?.detail
    if (typeof detail === 'string' && detail.trim()) return detail
    if (Array.isArray(detail) && detail.length > 0) return formatValidationIssues(detail)
    if (status === 401) return '未配置大模型密钥：请在后端 backend/.env 中设置 LLM_API_KEY 后重试。'
    if (status === 404) return '暂不支持该目的地或内容，请从已收录的 8 个城市中选择。'
    if (status === 422) return '请求参数有误，请检查目的地、天数和预算。'
    if (status === 502) return '大模型服务暂时不可用，请稍后重试。'
    if (status >= 500) return '行程服务暂时开小差了，请稍后重试。'
    return `请求失败（HTTP ${status}），请稍后重试。`
  }
  if (error instanceof Error && error.message) {
    return `请求出错：${error.message}`
  }
  return '请求出现未知错误，请稍后重试。'
}

/** 场景 1 / 场景 3：生成新行程，或携带 current_plan + instruction 迭代已有行程。 */
export async function generateTripPlan(payload: PlanRequest): Promise<TripPlan> {
  const { data } = await apiClient.post<TripPlan>('/v1/plan', payload, { timeout: LLM_TIMEOUT })
  return data
}

/** 场景 2：景点美食速查，返回回答、要点与引用来源。 */
export async function queryGuide(payload: GuideQueryRequest): Promise<GuideResponse> {
  const { data } = await apiClient.post<GuideResponse>('/v1/guide/query', payload, { timeout: LLM_TIMEOUT })
  return data
}

/** 统一 Agent 入口：自动识别生成 / 速查 / 迭代。 */
export async function agentChat(payload: AgentChatRequest): Promise<AgentChatResponse> {
  const { data } = await apiClient.post<AgentChatResponse>('/v1/agent/chat', payload, { timeout: LLM_TIMEOUT })
  return data
}

/** 获取后端已收录城市列表。 */
export async function fetchCities(): Promise<CityListResponse> {
  const { data } = await apiClient.get<CityListResponse>('/v1/cities')
  return data
}

export async function fetchHealth(): Promise<{ status: string }> {
  const { data } = await apiClient.get<{ status: string }>('/health')
  return data
}
