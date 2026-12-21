<script setup lang="ts">
import { AlertTriangle, Bus, GraduationCap } from '@lucide/vue'

import type { DayPlan, PeriodName } from '../types/plan'

const props = withDefaults(
  defineProps<{
    day: DayPlan
    index: number
    /** 最近一次迭代中被修改的时段，格式 `${day_index}-${period}` */
    modifiedSlots?: string[]
  }>(),
  { modifiedSlots: () => [] },
)

function isModified(dayIndex: number, period: PeriodName): boolean {
  return props.modifiedSlots.includes(`${dayIndex}-${period}`)
}

const SECTION_PREFIX = /^[一二三四五六七八九十]+\s*[、.．]\s*/

/** 「二、平价景点与学生优惠（含票价、预约方式）」→「平价景点与学生优惠」 */
function shortSection(section: string): string {
  const bare = (section || '').replace(SECTION_PREFIX, '').replace(/（.*$/, '').trim()
  return bare || section
}

const PERIOD_STYLE: Record<PeriodName, string> = {
  上午: 'bg-amber-50 text-amber-700',
  下午: 'bg-brand-50 text-brand-700',
  晚上: 'bg-slate-100 text-slate-600',
}

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}

const dayNumberLabel = String(props.day.day_index).padStart(2, '0')
</script>

<template>
  <article
    class="card animate-rise overflow-hidden"
    :style="{ animationDelay: `${index * 60}ms` }"
    :aria-label="`第 ${day.day_index} 天行程`"
  >
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-canvas/70 px-4 py-3 sm:px-5">
      <div class="flex min-w-0 items-center gap-3">
        <span
          class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-xs font-bold tabular-nums text-white"
        >
          D{{ dayNumberLabel }}
        </span>
        <div class="min-w-0">
          <h3 class="truncate text-sm font-semibold text-ink sm:text-[15px]">{{ day.theme }}</h3>
          <p class="mt-0.5 text-[11px] text-ink-faint">{{ day.date_label }} · {{ day.periods.length }} 个时段</p>
        </div>
      </div>
      <span class="shrink-0 text-xs text-ink-faint">
        当日预估
        <strong class="ml-1 text-sm font-semibold tabular-nums text-ink">¥{{ money(day.day_estimated_cost) }}</strong>
      </span>
    </header>

    <ol class="divide-y divide-line px-4 sm:px-5">
      <li
        v-for="item in day.periods"
        :key="item.period"
        class="py-4 transition-colors"
        :class="isModified(day.day_index, item.period) ? 'rounded-lg bg-brand-50/40 -mx-2 px-2' : ''"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="pill" :class="PERIOD_STYLE[item.period]">{{ item.period }}</span>
              <span v-if="isModified(day.day_index, item.period)" class="pill bg-brand-600 text-white">已修改</span>
              <h4 class="text-[15px] font-semibold leading-snug text-ink">{{ item.title }}</h4>
            </div>
            <p class="mt-1 text-[13px] text-ink-soft">
              {{ item.spot_name }} <span class="text-ink-faint">·</span> {{ item.category }}
            </p>
          </div>
          <span class="shrink-0 text-sm font-semibold tabular-nums text-ink">¥{{ money(item.estimated_cost) }}</span>
        </div>

        <p class="mt-2 flex items-start gap-1.5 text-xs leading-relaxed text-ink-soft">
          <Bus class="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-faint" aria-hidden="true" />
          <span>{{ item.transport }}</span>
        </p>

        <div class="mt-2 space-y-1 text-xs leading-relaxed text-ink-soft">
          <p class="flex items-start gap-1.5">
            <GraduationCap class="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-600" aria-hidden="true" />
            <span><span class="font-medium text-ink">学生优惠：</span>{{ item.student_tip }}</span>
          </p>
          <p class="flex items-start gap-1.5">
            <AlertTriangle class="mt-0.5 h-3.5 w-3.5 shrink-0 text-warn-600" aria-hidden="true" />
            <span><span class="font-medium text-ink">避坑：</span>{{ item.pitfall_tip }}</span>
          </p>
        </div>

        <p class="mt-2 text-[11px] text-ink-faint" :title="`${item.source_doc} · ${item.source_section}`">
          来源：{{ item.source_doc }} · {{ shortSection(item.source_section) }}
        </p>
      </li>
    </ol>
  </article>
</template>
