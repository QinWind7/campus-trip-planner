<script setup lang="ts">
import { computed } from 'vue'
import { CalendarDays, Info, Lightbulb, MapPin, Wallet } from '@lucide/vue'

import type { TripPlan } from '../types/plan'

const props = defineProps<{
  plan: TripPlan
}>()

const SUMMARY_MARKER = '省钱提示：'

const summaryParts = computed(() => {
  const summary = props.plan.summary || ''
  const index = summary.indexOf(SUMMARY_MARKER)
  if (index === -1) return { body: summary, tip: '' }
  return {
    body: summary.slice(0, index).trim(),
    tip: summary.slice(index + SUMMARY_MARKER.length).trim(),
  }
})

const savingTip = computed(
  () =>
    summaryParts.value.tip ||
    summaryParts.value.body ||
    '学生证随身带，优先免费景点，住宿选地铁口青旅。',
)

const percent = computed(() => {
  const budget = Number(props.plan.budget)
  if (!Number.isFinite(budget) || budget <= 0) return 0
  return Math.round((Number(props.plan.total_estimated_cost) / budget) * 100)
})

const barWidth = computed(() => `${Math.min(100, Math.max(0, percent.value))}%`)

const isOverBudget = computed(
  () => Number(props.plan.total_estimated_cost) > Number(props.plan.budget),
)

const updatedLabel = computed(() => {
  const date = new Date(props.plan.updated_at)
  if (Number.isNaN(date.getTime())) return props.plan.updated_at
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
})

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}
</script>

<template>
  <section class="card p-4 sm:p-5" aria-labelledby="plan-overview-heading">
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div class="min-w-0">
        <p class="text-xs font-medium text-brand-600">行程总览</p>
        <h2 id="plan-overview-heading" class="mt-0.5 text-lg font-semibold tracking-tight text-ink sm:text-xl">
          {{ plan.city }} · {{ plan.days }} 天学生穷游
        </h2>
      </div>
      <span
        class="max-w-full truncate rounded-md bg-canvas px-2 py-1 font-mono text-[11px] text-ink-faint"
        :title="`方案编号：${plan.plan_id}`"
      >
        {{ plan.plan_id }}
      </span>
    </div>

    <dl class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div class="rounded-xl border border-line bg-canvas px-3.5 py-3">
        <dt class="flex items-center gap-1.5 text-xs text-ink-faint">
          <MapPin class="h-3.5 w-3.5" aria-hidden="true" />
          城市
        </dt>
        <dd class="mt-1.5 text-lg font-semibold text-ink">{{ plan.city }}</dd>
      </div>
      <div class="rounded-xl border border-line bg-canvas px-3.5 py-3">
        <dt class="flex items-center gap-1.5 text-xs text-ink-faint">
          <CalendarDays class="h-3.5 w-3.5" aria-hidden="true" />
          天数
        </dt>
        <dd class="mt-1.5 text-lg font-semibold text-ink">
          {{ plan.days }} <span class="text-sm font-medium text-ink-soft">天</span>
        </dd>
      </div>
      <div class="rounded-xl border border-line bg-canvas px-3.5 py-3">
        <dt class="flex items-center gap-1.5 text-xs text-ink-faint">
          <Wallet class="h-3.5 w-3.5" aria-hidden="true" />
          预算
        </dt>
        <dd class="mt-1.5 text-lg font-semibold tabular-nums text-ink">
          <span class="text-sm font-medium text-ink-soft">¥</span>{{ money(plan.budget) }}
        </dd>
      </div>
      <div class="rounded-xl border border-brand-100 bg-brand-50/70 px-3.5 py-3">
        <dt class="flex items-center gap-1.5 text-xs text-brand-700">
          <Wallet class="h-3.5 w-3.5" aria-hidden="true" />
          预估花费
        </dt>
        <dd class="mt-1.5 text-lg font-semibold tabular-nums text-brand-700">
          <span class="text-sm font-medium">¥</span>{{ money(plan.total_estimated_cost) }}
        </dd>
      </div>
    </dl>

    <div class="mt-3">
      <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-ink-faint">
        <span>
          预估花费占预算
          <strong class="font-semibold text-ink-soft">{{ percent }}%</strong>
        </span>
        <span class="inline-flex items-center gap-1">
          <Info class="h-3.5 w-3.5" aria-hidden="true" />
          仅统计餐饮、市内交通与门票
        </span>
      </div>
      <div class="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100">
        <div
          class="h-full rounded-full transition-[width] duration-500 ease-out"
          :class="isOverBudget ? 'bg-danger-500' : 'bg-brand-500'"
          :style="{ width: barWidth }"
        ></div>
      </div>
    </div>

    <div class="mt-4 flex items-start gap-2.5 rounded-xl bg-brand-50/70 px-3.5 py-3">
      <Lightbulb class="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
      <p class="min-w-0 text-sm leading-relaxed text-ink-soft">
        <span class="font-semibold text-ink">省钱提示：</span>{{ savingTip }}
      </p>
    </div>

    <div class="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-[11px] text-ink-faint">
      <span>来源：{{ plan.sources.join('、') }}</span>
      <span>更新于 {{ updatedLabel }}</span>
    </div>
  </section>
</template>
