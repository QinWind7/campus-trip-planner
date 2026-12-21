<script setup lang="ts">
import { computed } from 'vue'

import type { TripPlan } from '../types/plan'
import DayTimeline from './DayTimeline.vue'

const props = withDefaults(
  defineProps<{
    plan: TripPlan
    modifiedSlots?: string[]
  }>(),
  { modifiedSlots: () => [] },
)

const periodCount = computed(() =>
  props.plan.daily_plans.reduce((total, day) => total + day.periods.length, 0),
)
</script>

<template>
  <section aria-labelledby="daily-plan-heading">
    <div class="mb-4 flex flex-wrap items-end justify-between gap-2 px-1">
      <div>
        <p class="eyebrow text-forest-500">Day by Day</p>
        <h2 id="daily-plan-heading" class="mt-1 font-serif text-2xl font-bold text-ink">
          每日行程时间轴
        </h2>
      </div>
      <p class="text-xs text-ink-faint">
        共 {{ plan.days }} 天 · {{ periodCount }} 个时段 · 地铁 + 步行为主
      </p>
    </div>

    <div class="space-y-5">
      <DayTimeline
        v-for="(day, index) in plan.daily_plans"
        :key="day.day_index"
        :day="day"
        :index="index"
        :modified-slots="modifiedSlots"
      />
    </div>
  </section>
</template>
