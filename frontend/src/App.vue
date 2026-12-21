<script setup lang="ts">
import { reactive, ref } from 'vue'
import { CircleAlert, X } from '@lucide/vue'

import { generateTripPlan, getApiErrorMessage } from './api/plans'
import AgentTracePanel from './components/AgentTracePanel.vue'
import AppFooter from './components/AppFooter.vue'
import AppHeader from './components/AppHeader.vue'
import EmptyState from './components/EmptyState.vue'
import HeroSection from './components/HeroSection.vue'
import PlanOverview from './components/PlanOverview.vue'
import PlanSkeleton from './components/PlanSkeleton.vue'
import PlanTimeline from './components/PlanTimeline.vue'
import PlannerForm from './components/PlannerForm.vue'
import QuickLookupCard from './components/QuickLookupCard.vue'
import RevisionPanel from './components/RevisionPanel.vue'
import { DEFAULT_CITY } from './constants/cities'
import type { DayPlan, PlanFormState, PlanRequest, PeriodPlan, TripPlan } from './types/plan'

const DEFAULT_FORM: PlanFormState = {
  city: DEFAULT_CITY,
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
/** 最近一次迭代中被修改的时段，格式 `${day_index}-${period}`，用于在卡片上显示「已修改」 */
const modifiedSlots = ref<string[]>([])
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
    // 大模型生成通常需要 10-30 秒；保留最短 550ms，让加载骨架屏可被感知。
    const [result] = await Promise.all([generateTripPlan(payload), wait(550)])
    plan.value = result
    modifiedSlots.value = []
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

interface PeriodChangeSummary {
  keys: string[]
  changes: string[]
}

function collectPeriodChanges(previous: TripPlan, updated: TripPlan): PeriodChangeSummary {
  const keys: string[] = []
  const changes: string[] = []
  for (const day of updated.daily_plans) {
    const oldDay: DayPlan | undefined = previous.daily_plans.find((item) => item.day_index === day.day_index)
    for (const period of day.periods) {
      const oldPeriod: PeriodPlan | undefined = oldDay?.periods.find((item) => item.period === period.period)
      if (!oldPeriod) continue
      const changed =
        oldPeriod.spot_name !== period.spot_name ||
        oldPeriod.title !== period.title ||
        oldPeriod.transport !== period.transport ||
        oldPeriod.estimated_cost !== period.estimated_cost ||
        oldPeriod.student_tip !== period.student_tip
      if (!changed) continue
      keys.push(`${day.day_index}-${period.period}`)
      changes.push(`第 ${day.day_index} 天${period.period}：${oldPeriod.spot_name} → ${period.spot_name}`)
    }
  }
  return { keys, changes }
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
        preference: '学生穷游',
        instruction,
        current_plan: previous,
      }),
      wait(450),
    ])
    const { keys, changes } = collectPeriodChanges(previous, updated)
    plan.value = updated
    modifiedSlots.value = keys
    revisionNotice.value =
      changes.length > 0
        ? `已按「${instruction}」修改：${changes.join('；')}。其余天数与时段保持不变，方案编号 ${updated.plan_id} 未变，花费已同步重算。`
        : '已收到修改要求并返回最新行程；本次没有替换具体时段，可以换个更明确的说法（例如「第二天下午换成室内免费景点」）再试。'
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
              <PlanTimeline :key="plan.updated_at" :plan="plan" :modified-slots="modifiedSlots" />
              <AgentTracePanel
                :steps="plan.agent_trace"
                :subtitle="`意图识别 → RAG 检索 ${plan.sources.join('、')} → 大模型生成 → 校验合并`"
              />
            </div>

            <EmptyState v-else key="empty" @quick-start="handleQuickPreset" />
          </Transition>

          <QuickLookupCard :city="form.city" />
        </section>
      </div>
    </main>

    <AppFooter />
  </div>
</template>
