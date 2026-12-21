<script setup lang="ts">
import { reactive, ref } from 'vue'
import { CircleAlert, X } from '@lucide/vue'

import { generateTripPlan, getApiErrorMessage } from './api/plans'
import AppFooter from './components/AppFooter.vue'
import AppHeader from './components/AppHeader.vue'
import EmptyState from './components/EmptyState.vue'
import HeroSection from './components/HeroSection.vue'
import PlanOverview from './components/PlanOverview.vue'
import PlanSkeleton from './components/PlanSkeleton.vue'
import PlanTimeline from './components/PlanTimeline.vue'
import PlannerForm from './components/PlannerForm.vue'
import QuickLookupPlaceholder from './components/QuickLookupPlaceholder.vue'
import RevisionPanel from './components/RevisionPanel.vue'
import type { PlanFormState, PlanRequest, TripPlan } from './types/plan'

const DEFAULT_FORM: PlanFormState = {
  city: '合肥',
  days: 2,
  budget: 500,
  preference: '学生穷游',
}

const form = reactive<PlanFormState>({ ...DEFAULT_FORM })
const plan = ref<TripPlan | null>(null)
const isGenerating = ref(false)
const isRevising = ref(false)
const errorMessage = ref('')
const revisionNotice = ref('')
const revisionError = ref('')
const resultAnchor = ref<HTMLElement | null>(null)

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

/** 移动端把结果区滚动到视口内，避免用户点完按钮后停在表单处找不到结果。 */
function scrollToResults(): void {
  if (!window.matchMedia('(max-width: 1023px)').matches) return
  window.setTimeout(() => {
    resultAnchor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, 120)
}

async function handleGenerate(payload: PlanRequest): Promise<void> {
  if (isGenerating.value || isRevising.value) return
  errorMessage.value = ''
  isGenerating.value = true
  scrollToResults()
  try {
    // 本地 Mock 接口通常 100ms 内返回；保留最短 550ms，让加载骨架屏可被感知。
    const [result] = await Promise.all([generateTripPlan(payload), wait(550)])
    plan.value = result
    form.city = result.city
    form.days = result.days
    form.budget = result.budget
    revisionNotice.value = ''
    revisionError.value = ''
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isGenerating.value = false
  }
}

function handleQuickPreset(): void {
  if (isGenerating.value || isRevising.value) return
  Object.assign(form, { city: '合肥', days: 2, budget: 500, preference: '学生穷游' })
  void handleGenerate({ ...form })
}

function handleReset(): void {
  if (isGenerating.value || isRevising.value) return
  Object.assign(form, DEFAULT_FORM)
  errorMessage.value = ''
}

function describeChanges(previous: TripPlan, updated: TripPlan): string[] {
  const changes: string[] = []
  for (const day of updated.daily_plans) {
    const oldDay = previous.daily_plans.find((item) => item.day_index === day.day_index)
    for (const period of day.periods) {
      const oldPeriod = oldDay?.periods.find((item) => item.period === period.period)
      if (
        oldPeriod &&
        (oldPeriod.spot_name !== period.spot_name || oldPeriod.title !== period.title)
      ) {
        changes.push(`第 ${day.day_index} 天${period.period} → ${period.spot_name}`)
      }
    }
  }
  return changes
}

async function handleRevise(instruction: string): Promise<void> {
  if (!plan.value || isGenerating.value || isRevising.value) return
  const previous = plan.value
  revisionError.value = ''
  revisionNotice.value = ''
  isRevising.value = true
  try {
    const [updated] = await Promise.all([
      generateTripPlan({
        city: previous.city,
        days: previous.days,
        budget: previous.budget,
        preference: instruction,
        current_plan: previous,
      }),
      wait(450),
    ])
    const changes = describeChanges(previous, updated)
    plan.value = updated
    revisionNotice.value =
      changes.length > 0
        ? `已按「${instruction}」更新：${changes.join('；')}。方案编号保持不变，花费已同步重算。`
        : '已收到修改要求并返回最新行程；本次没有替换具体时段，可以看看总览里的说明，或换个说法再试。'
    form.city = updated.city
    form.days = updated.days
    form.budget = updated.budget
  } catch (error) {
    revisionError.value = getApiErrorMessage(error)
  } finally {
    isRevising.value = false
  }
}
</script>

<template>
  <div id="top" class="flex min-h-screen flex-col">
    <AppHeader />
    <HeroSection />

    <main class="mx-auto w-full max-w-6xl flex-1 px-4 pb-16 sm:px-6 lg:px-8">
      <div class="grid items-start gap-6 lg:grid-cols-[350px_minmax(0,1fr)] xl:grid-cols-[372px_minmax(0,1fr)]">
        <aside class="sidebar-sticky">
          <PlannerForm
            :form="form"
            :loading="isGenerating || isRevising"
            @submit="handleGenerate"
            @quick="handleQuickPreset"
            @reset="handleReset"
          />
        </aside>

        <section
          ref="resultAnchor"
          class="min-w-0 scroll-mt-24 space-y-6"
          aria-label="行程规划结果"
        >
          <div
            v-if="errorMessage"
            role="alert"
            class="flex items-start gap-3 rounded-2xl border border-coral-200 bg-coral-50 px-4 py-3.5 text-sm text-coral-600"
          >
            <CircleAlert class="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <p class="font-semibold">行程没有生成成功</p>
              <p class="mt-1 leading-relaxed">{{ errorMessage }}</p>
            </div>
            <button
              type="button"
              class="rounded-lg p-1 transition hover:bg-white/70"
              aria-label="关闭错误提示"
              @click="errorMessage = ''"
            >
              <X class="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          <Transition name="swap" mode="out-in">
            <PlanSkeleton v-if="isGenerating" key="skeleton" :city="form.city || '合肥'" />

            <div v-else-if="plan" key="plan" class="space-y-6">
              <PlanOverview :plan="plan" />
              <RevisionPanel
                :loading="isRevising"
                :notice="revisionNotice"
                :error="revisionError"
                @revise="handleRevise"
              />
              <PlanTimeline :key="plan.updated_at" :plan="plan" />
            </div>

            <EmptyState v-else key="empty" @quick-start="handleQuickPreset" />
          </Transition>

          <QuickLookupPlaceholder />
        </section>
      </div>
    </main>

    <AppFooter />
  </div>
</template>
