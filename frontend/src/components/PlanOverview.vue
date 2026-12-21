<script setup lang="ts">
import { computed } from 'vue'
import {
  CalendarDays,
  Clock,
  FileText,
  Info,
  Lightbulb,
  MapPin,
  Sparkles,
  Wallet,
} from '@lucide/vue'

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
    '学生证随身带，优先免费景点，自带水杯，住宿选地铁口青旅。',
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

const planCode = computed(() =>
  props.plan.plan_id.replace(/^plan[-_]?/i, 'PLAN-').toUpperCase(),
)

const sourceLabel = computed(() => props.plan.sources.join('、'))

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}
</script>

<template>
  <section
    class="overview-pattern relative overflow-hidden rounded-[28px] bg-forest-900 p-5 text-cream shadow-lift sm:p-7 lg:p-8"
    aria-labelledby="plan-overview-heading"
  >
    <div class="pointer-events-none absolute -right-16 -top-20 h-56 w-56 rounded-full bg-sun-400/15 blur-2xl"></div>
    <div class="pointer-events-none absolute -bottom-24 -left-10 h-56 w-56 rounded-full bg-forest-400/20 blur-3xl"></div>

    <div class="relative">
      <div class="flex flex-wrap items-center justify-between gap-2.5">
        <span
          class="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-semibold tracking-wide text-cream/90"
        >
          <Sparkles class="h-3.5 w-3.5 text-sun-300" aria-hidden="true" />
          行程总览
        </span>
        <span
          class="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[10px] tracking-wider text-cream/55"
          :title="plan.plan_id"
        >
          {{ planCode }}
        </span>
      </div>

      <h2 id="plan-overview-heading" class="mt-4 font-serif text-2xl font-bold tracking-tight sm:text-[28px]">
        {{ plan.city }} · {{ plan.days }} 天学生穷游
      </h2>
      <p class="mt-2.5 max-w-3xl text-sm leading-relaxed text-cream/75">
        {{ summaryParts.body }}
      </p>

      <dl class="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div class="rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-3.5">
          <dt class="flex items-center gap-1.5 text-xs text-cream/60">
            <MapPin class="h-3.5 w-3.5" aria-hidden="true" />
            目的地
          </dt>
          <dd class="mt-1.5 text-xl font-bold tracking-tight sm:text-2xl">{{ plan.city }}</dd>
        </div>
        <div class="rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-3.5">
          <dt class="flex items-center gap-1.5 text-xs text-cream/60">
            <CalendarDays class="h-3.5 w-3.5" aria-hidden="true" />
            行程天数
          </dt>
          <dd class="mt-1.5 text-xl font-bold tracking-tight sm:text-2xl">
            {{ plan.days }} <span class="text-sm font-medium text-cream/65">天</span>
          </dd>
        </div>
        <div class="rounded-2xl border border-white/10 bg-white/[0.07] px-4 py-3.5">
          <dt class="flex items-center gap-1.5 text-xs text-cream/60">
            <Wallet class="h-3.5 w-3.5" aria-hidden="true" />
            总预算
          </dt>
          <dd class="mt-1.5 text-xl font-bold tabular-nums tracking-tight sm:text-2xl">
            <span class="text-sm font-medium text-cream/65">¥</span>{{ money(plan.budget) }}
          </dd>
        </div>
        <div class="rounded-2xl border border-sun-300/25 bg-sun-300/[0.12] px-4 py-3.5">
          <dt class="flex items-center gap-1.5 text-xs text-sun-100/80">
            <Sparkles class="h-3.5 w-3.5" aria-hidden="true" />
            预估花费
          </dt>
          <dd class="mt-1.5 text-xl font-bold tabular-nums tracking-tight text-sun-200 sm:text-2xl">
            <span class="text-sm font-medium text-sun-200/75">¥</span>{{ money(plan.total_estimated_cost) }}
          </dd>
        </div>
      </dl>

      <div class="mt-5">
        <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5 text-xs text-cream/70">
          <span>
            行程内花费占预算
            <strong class="font-semibold text-cream">{{ percent }}%</strong>
          </span>
          <span class="inline-flex items-center gap-1 text-[11px] text-cream/50">
            <Info class="h-3.5 w-3.5" aria-hidden="true" />
            仅统计餐饮、市内交通与门票
          </span>
        </div>
        <div class="mt-2.5 h-2 overflow-hidden rounded-full bg-white/10">
          <div
            class="h-full rounded-full transition-[width] duration-700 ease-out"
            :class="isOverBudget ? 'bg-coral-400' : 'bg-sun-300'"
            :style="{ width: barWidth }"
          ></div>
        </div>
      </div>

      <div class="mt-5 flex flex-col gap-3 rounded-2xl border border-white/10 bg-white/[0.07] p-4 sm:flex-row sm:items-start sm:gap-3.5">
        <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-sun-300 text-forest-900">
          <Lightbulb class="h-5 w-5" aria-hidden="true" />
        </span>
        <div class="min-w-0">
          <p class="text-sm font-semibold text-sun-200">省钱提示</p>
          <p class="mt-1 text-sm leading-relaxed text-cream/80">{{ savingTip }}</p>
        </div>
      </div>

      <div class="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 text-[11px] text-cream/50">
        <span class="inline-flex items-center gap-1.5">
          <FileText class="h-3.5 w-3.5" aria-hidden="true" />
          来源：{{ sourceLabel }} · 知识库 RAG 引用
        </span>
        <span class="inline-flex items-center gap-1.5">
          <Clock class="h-3.5 w-3.5" aria-hidden="true" />
          更新于 {{ updatedLabel }}
        </span>
      </div>
    </div>
  </section>
</template>
