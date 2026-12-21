import axios, { AxiosError } from 'axios'

import type { PlanRequest, TripPlan } from '../types/plan'

const apiClient = axios.create({
  baseURL: '/api',
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json',
  },
})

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
        return '请求超时了，请检查后端服务后重试。'
      }
      return '无法连接到行程服务。请确认后端已在 http://127.0.0.1:8000 启动，然后重试。'
    }
    const { status, data } = axiosError.response
    const detail = data?.detail
    if (typeof detail === 'string' && detail.trim()) return detail
    if (Array.isArray(detail) && detail.length > 0) return formatValidationIssues(detail)
    if (status === 422) return '请求参数有误，请检查目的地、天数和预算。'
    if (status >= 500) return '行程服务暂时开小差了，请稍后重试。'
    return `请求失败（HTTP ${status}），请稍后重试。`
  }
  if (error instanceof Error && error.message) {
    return `生成行程时出错：${error.message}`
  }
  return '生成行程时出现未知错误，请稍后重试。'
}

/** 生成新行程，或携带 current_plan 迭代已有行程。 */
export async function generateTripPlan(payload: PlanRequest): Promise<TripPlan> {
  const { data } = await apiClient.post<TripPlan>('/v1/plan', payload)
  return data
}

export async function fetchHealth(): Promise<{ status: string }> {
  const { data } = await apiClient.get<{ status: string }>('/health')
  return data
}
