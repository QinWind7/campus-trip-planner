<script setup lang="ts">
import type { Component } from 'vue'
import {
  AlertTriangle,
  Bus,
  FileText,
  GraduationCap,
  MapPin,
  Moon,
  Sparkles,
  Sun,
  Sunrise,
} from '@lucide/vue'

import type { DayPlan, PeriodName } from '../types/plan'
import TipRow from './TipRow.vue'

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

interface PeriodVisual {
  icon: Component
  iconWrap: string
  pill: string
  line: string
}

const periodMeta: Record<PeriodName, PeriodVisual> = {
  上午: {
    icon: Sunrise,
    iconWrap: 'bg-sun-100 text-sun-700 ring-sun-100',
    pill: 'bg-sun-100 text-sun-700',
    line: 'bg-forest-200',
  },
  下午: {
    icon: Sun,
    iconWrap: 'bg-forest-100 text-forest-700 ring-forest-100',
    pill: 'bg-forest-100 text-forest-700',
    line: 'bg-forest-200',
  },
  晚上: {
    icon: Moon,
    iconWrap: 'bg-[#e9edf7] text-[#4d5d90] ring-[#e9edf7]',
    pill: 'bg-[#e9edf7] text-[#4d5d90]',
    line: 'bg-forest-200',
  },
}

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}

const dayNumberLabel = `${String(props.day.day_index).padStart(2, '0')}`
</script>

<template>
  <article
    class="animate-rise rounded-[26px] border border-forest-100/90 bg-white/75 p-4 shadow-card backdrop-blur-sm sm:p-6"
    :style="{ animationDelay: `${index * 90}ms` }"
  >
    <header class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex min-w-0 items-center gap-3">
        <div
          class="flex h-11 w-11 shrink-0 flex-col items-center justify-center rounded-2xl bg-forest-800 text-cream"
        >
          <span class="text-[9px] font-bold uppercase tracking-[0.16em] text-sun-300">Day</span>
          <span class="text-sm font-bold leading-none">{{ dayNumberLabel }}</span>
        </div>
        <div class="min-w-0">
          <h3 class="font-serif text-lg font-bold leading-snug text-ink sm:text-xl">
            {{ day.theme }}
          </h3>
          <p class="mt-1 text-xs text-ink-faint">
            {{ day.date_label }} · {{ day.periods.length }} 个时段
          </p>
        </div>
      </div>

      <div
        class="inline-flex items-baseline gap-1.5 rounded-full border border-forest-100 bg-forest-50 px-3.5 py-1.5"
      >
        <span class="text-[11px] font-medium text-ink-faint">当日预估</span>
        <span class="text-base font-bold tabular-nums text-forest-800">
          ¥{{ money(day.day_estimated_cost) }}
        </span>
      </div>
    </header>

    <ol class="mt-6">
      <li
        v-for="(item, periodIndex) in day.periods"
        :key="item.period"
        class="relative flex gap-3 pb-5 last:pb-0 sm:gap-4"
      >
        <div class="relative flex w-9 shrink-0 justify-center sm:w-10">
          <span
            class="relative z-10 flex h-9 w-9 items-center justify-center rounded-full ring-4 sm:h-10 sm:w-10"
            :class="periodMeta[item.period].iconWrap"
          >
            <component
              :is="periodMeta[item.period].icon"
              class="h-4 w-4 sm:h-[18px] sm:w-[18px]"
              aria-hidden="true"
            />
          </span>
          <span
            v-if="periodIndex < day.periods.length - 1"
            class="absolute bottom-[-20px] top-9 w-px sm:top-10"
            :class="periodMeta[item.period].line"
            aria-hidden="true"
          ></span>
        </div>

        <div
          class="min-w-0 flex-1 rounded-2xl border bg-cream p-4 transition duration-300 hover:shadow-card sm:p-5"
          :class="
            isModified(day.day_index, item.period)
              ? 'border-sun-300 ring-2 ring-sun-200/60'
              : 'border-forest-100/80 hover:border-forest-200'
          "
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0 flex-1 basis-[220px]">
              <div class="flex flex-wrap items-center gap-1.5">
                <span
                  class="inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-semibold"
                  :class="periodMeta[item.period].pill"
                >
                  {{ item.period }}
                </span>
                <span
                  v-if="isModified(day.day_index, item.period)"
                  class="inline-flex items-center gap-1 rounded-full bg-sun-300 px-2.5 py-1 text-[11px] font-bold text-forest-900"
                >
                  <Sparkles class="h-3 w-3" aria-hidden="true" />
                  已修改
                </span>
              </div>
              <h4 class="mt-2 text-[15px] font-bold leading-snug text-ink sm:text-base">
                {{ item.title }}
              </h4>
              <p class="mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[13px] text-ink-soft">
                <span class="inline-flex items-center gap-1 font-medium text-ink">
                  <MapPin class="h-3.5 w-3.5 text-forest-600" aria-hidden="true" />
                  {{ item.spot_name }}
                </span>
                <span class="text-ink-faint/70" aria-hidden="true">·</span>
                <span>{{ item.category }}</span>
              </p>
            </div>

            <div class="flex shrink-0 items-center gap-1.5 rounded-xl bg-forest-800 px-3 py-2 text-cream">
              <span class="text-[10px] font-medium text-cream/65">预估</span>
              <span class="text-base font-bold tabular-nums text-sun-300">
                ¥{{ money(item.estimated_cost) }}
              </span>
            </div>
          </div>

          <div class="mt-4 space-y-2">
            <TipRow :icon="Bus" label="交通" :text="item.transport" tone="neutral" />
            <TipRow
              :icon="GraduationCap"
              label="学生优惠 / 省钱提示"
              :text="item.student_tip"
              tone="green"
            />
            <TipRow :icon="AlertTriangle" label="避坑提示" :text="item.pitfall_tip" tone="amber" />
          </div>

          <div
            class="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-dashed border-forest-100 pt-3"
          >
            <span
              class="inline-flex max-w-full items-center gap-1.5 rounded-full bg-forest-50 px-2.5 py-1 text-[11px] font-medium text-forest-700"
              :title="`${item.source_doc} · ${item.source_section}`"
            >
              <FileText class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span class="truncate">
                来源 · {{ item.source_doc }} · {{ shortSection(item.source_section) }}
              </span>
            </span>
            <span class="text-[11px] text-ink-faint">费用含餐饮、交通与门票</span>
          </div>
        </div>
      </li>
    </ol>
  </article>
</template>
