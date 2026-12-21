export type PeriodName = '上午' | '下午' | '晚上'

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
}

export interface PlanRequest {
  city: string
  days: number
  budget: number
  preference: string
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
