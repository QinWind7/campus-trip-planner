<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { CircleAlert, CircleCheck, Map, Search, SlidersHorizontal, Sparkles, X } from '@lucide/vue'

import { deleteTrip, fetchTrip, fetchTrips, generateTripPlan, getApiErrorMessage } from './api/plans'
import AgentTracePanel from './components/AgentTracePanel.vue'
import AppFooter from './components/AppFooter.vue'
import AppHeader from './components/AppHeader.vue'
import EmptyState from './components/EmptyState.vue'
import HistoryDrawer from './components/HistoryDrawer.vue'
import PlanOverview from './components/PlanOverview.vue'
import PlanSkeleton from './components/PlanSkeleton.vue'
import PlanTimeline from './components/PlanTimeline.vue'
import PlannerForm from './components/PlannerForm.vue'
import QuickLookupCard from './components/QuickLookupCard.vue'
import RevisionPanel from './components/RevisionPanel.vue'
import { DEFAULT_CITY, HEFEI_QUICK_PRESET, normalizeCity } from './constants/cities'
import type {
  DayPlan,
  PeriodPlan,
  PlanFormState,
  PlanRequest,
  QuickPreset,
  TripPlan,
  TripSummary,
} from './types/plan'

const TABS = [
  { key: 'plan' as const, label: '行程总览', icon: Map },
  { key: 'guide' as const, label: '景点美食速查', icon: Search },
  { key: 'revise' as const, label: '行程修改', icon: SlidersHorizontal },
]
type TabKey = (typeof TABS)[number]['key']

const DEFAULT_FORM: PlanFormState = {
  city: DEFAULT_CITY,
  days: 2,
  budget: 500,
  preference: '学生穷游',
}

const form = reactive<PlanFormState>({ ...DEFAULT_FORM })
const activeTab = ref<TabKey>('plan')

const plan = ref<TripPlan | null>(null)
const isGenerating = ref(false)
const isRevising = ref(false)
const errorMessage = ref('')

/** 迭代修改后的「已更新」提示与本次被修改的时段（`${day_index}-${period}`） */
const revisionNotice = ref('')
const revisionError = ref('')
const modifiedSlots = ref<string[]>([])

/* ------------------------------ 历史行程抽屉 ------------------------------ */
const historyOpen = ref(false)
const historyTrips = ref<TripSummary[]>([])
const historyLoading = ref(false)
const historyError = ref('')
const historyBusyId = ref<string | null>(null)

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

function syncFormFromPlan(value: TripPlan): void {
  form.city = normalizeCity(value.city)
  form.days = value.days
  form.budget = value.budget
}

/* ------------------------------ 生成 / 重置 ------------------------------ */

async function handleGenerate(payload: PlanRequest): Promise<void> {
  if (isGenerating.value || isRevising.value) return
  errorMessage.value = ''
  revisionNotice.value = ''
  revisionError.value = ''
  modifiedSlots.value = []
  isGenerating.value = true
  activeTab.value = 'plan'
  try {
    // 大模型生成通常需要 10-30 秒；保留最短 500ms，让骨架屏可被感知。
    const [result] = await Promise.all([generateTripPlan(payload), wait(500)])
    plan.value = result
    syncFormFromPlan(result)
    void loadHistory()
  } catch (error) {
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    isGenerating.value = false
  }
}

function handleQuickPreset(preset: QuickPreset): void {
  if (isGenerating.value || isRevising.value) return
  Object.assign(form, {
    city: preset.city,
    days: preset.days,
    budget: preset.budget,
    preference: preset.preference,
  })
  void handleGenerate({
    city: preset.city,
    days: preset.days,
    budget: preset.budget,
    preference: preset.preference,
  })
}

function handleReset(): void {
  if (isGenerating.value || isRevising.value) return
  Object.assign(form, DEFAULT_FORM)
  errorMessage.value = ''
}

/* ------------------------------ 局部修改 ------------------------------ */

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
        oldPeriod.student_tip !== period.student_tip ||
        oldPeriod.pitfall_tip !== period.pitfall_tip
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
      wait(400),
    ])
    const { keys, changes } = collectPeriodChanges(previous, updated)
    plan.value = updated
    modifiedSlots.value = keys
    revisionNotice.value =
      changes.length > 0
        ? `已按「${instruction}」修改：${changes.join('；')}；其余天数和时段保持不变，花费已重新计算。`
        : '行程已更新；本次没有替换具体时段，可以换个更明确说法（如「第二天下午换成室内免费景点」）再试。'
    revisionError.value = ''
    syncFormFromPlan(updated)
    activeTab.value = 'plan'
    void loadHistory()
  } catch (error) {
    revisionError.value = getApiErrorMessage(error)
  } finally {
    isRevising.value = false
  }
}

/* ------------------------------ 历史行程 ------------------------------ */

async function loadHistory(): Promise<void> {
  if (historyLoading.value) return
  historyLoading.value = true
  historyError.value = ''
  try {
    const result = await fetchTrips()
    historyTrips.value = result.trips
  } catch (error) {
    historyError.value = getApiErrorMessage(error)
  } finally {
    historyLoading.value = false
  }
}

function openHistory(): void {
  historyOpen.value = true
  void loadHistory()
}

function closeHistory(): void {
  historyOpen.value = false
}

async function handleViewTrip(planId: string): Promise<void> {
  if (historyBusyId.value) return
  historyBusyId.value = planId
  historyError.value = ''
  try {
    const full = await fetchTrip(planId)
    plan.value = full
    modifiedSlots.value = []
    revisionNotice.value = ''
    revisionError.value = ''
    errorMessage.value = ''
    syncFormFromPlan(full)
    activeTab.value = 'plan'
    historyOpen.value = false
  } catch (error) {
    historyError.value = getApiErrorMessage(error)
  } finally {
    historyBusyId.value = null
  }
}

async function handleReviseTrip(planId: string): Promise<void> {
  if (historyBusyId.value) return
  historyBusyId.value = planId
  historyError.value = ''
  try {
    const full = await fetchTrip(planId)
    plan.value = full
    modifiedSlots.value = []
    revisionNotice.value = ''
    revisionError.value = ''
    errorMessage.value = ''
    syncFormFromPlan(full)
    activeTab.value = 'revise'
    historyOpen.value = false
  } catch (error) {
    historyError.value = getApiErrorMessage(error)
  } finally {
    historyBusyId.value = null
  }
}

async function handleDeleteTrip(planId: string): Promise<void> {
  if (historyBusyId.value) return
  historyBusyId.value = planId
  historyError.value = ''
  try {
    await deleteTrip(planId)
    if (plan.value?.plan_id === planId) {
      plan.value = null
      modifiedSlots.value = []
      revisionNotice.value = ''
      revisionError.value = ''
    }
    await loadHistory()
  } catch (error) {
    historyError.value = getApiErrorMessage(error)
  } finally {
    historyBusyId.value = null
  }
}

/* ------------------------------ 生命周期 ------------------------------ */

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && historyOpen.value) closeHistory()
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
  void loadHistory()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <div id="top" class="flex min-h-screen flex-col bg-canvas">
    <AppHeader :history-count="historyTrips.length" @open-history="openHistory" />

    <main class="mx-auto w-full max-w-5xl flex-1 px-4 pb-10 pt-5 sm:px-6">
      <PlannerForm
        :form="form"
        :loading="isGenerating || isRevising"
        @submit="handleGenerate"
        @quick="handleQuickPreset"
        @reset="handleReset"
      />

      <div
        v-if="errorMessage"
        role="alert"
        class="mt-4 flex items-start gap-2.5 rounded-xl border border-danger-200 bg-danger-50 px-3.5 py-3 text-sm text-danger-700"
      >
        <CircleAlert class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div class="min-w-0 flex-1">
          <p class="font-medium">请求没有成功</p>
          <p class="mt-0.5 text-xs leading-relaxed">{{ errorMessage }}</p>
        </div>
        <button
          type="button"
          class="rounded-md p-1 transition hover:bg-white/60"
          aria-label="关闭错误提示"
          @click="errorMessage = ''"
        >
          <X class="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <section class="mt-5" aria-label="规划结果">
        <div
          class="flex w-full items-center gap-1 rounded-xl border border-line bg-slate-100/70 p-1 sm:w-fit"
          role="tablist"
          aria-label="结果视图"
        >
          <button
            v-for="tab in TABS"
            :key="tab.key"
            type="button"
            role="tab"
            class="tab-btn flex-1 whitespace-nowrap sm:flex-none"
            :class="{ 'tab-btn-active': activeTab === tab.key }"
            :aria-selected="activeTab === tab.key"
            @click="activeTab = tab.key"
          >
            <component :is="tab.icon" class="h-4 w-4" aria-hidden="true" />
            {{ tab.label }}
          </button>
        </div>

        <!-- Tab 1：行程总览与时间轴 -->
        <div v-show="activeTab === 'plan'" class="mt-4 space-y-4" role="tabpanel" aria-label="行程总览与时间轴">
          <div
            v-if="revisionNotice"
            role="status"
            class="flex items-start gap-2 rounded-xl border border-success-200 bg-success-50 px-3.5 py-2.5 text-xs leading-relaxed text-success-700"
          >
            <CircleCheck class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p class="min-w-0 flex-1"><strong class="font-semibold">已更新：</strong>{{ revisionNotice }}</p>
            <button
              type="button"
              class="rounded-md p-0.5 transition hover:bg-white/60"
              aria-label="关闭更新提示"
              @click="revisionNotice = ''"
            >
              <X class="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>

          <PlanSkeleton v-if="isGenerating" :city="form.city || '合肥'" />

          <template v-else-if="plan">
            <PlanOverview :plan="plan" />
            <PlanTimeline :key="`${plan.plan_id}-${plan.updated_at}`" :plan="plan" :modified-slots="modifiedSlots" />
            <AgentTracePanel
              :steps="plan.agent_trace"
              :subtitle="`意图识别 → RAG 检索 ${plan.sources.join('、')} → 大模型生成 → 校验合并`"
            />
          </template>

          <EmptyState v-else @quick-start="handleQuickPreset(HEFEI_QUICK_PRESET)" />
        </div>

        <!-- Tab 2：景点美食速查 -->
        <div v-show="activeTab === 'guide'" class="mt-4" role="tabpanel" aria-label="景点美食速查">
          <QuickLookupCard :city="form.city" />
        </div>

        <!-- Tab 3：行程修改 -->
        <div v-show="activeTab === 'revise'" class="mt-4" role="tabpanel" aria-label="行程修改">
          <RevisionPanel
            v-if="plan"
            :plan="plan"
            :loading="isRevising"
            :notice="revisionNotice"
            :error="revisionError"
            @revise="handleRevise"
          />
          <div v-else class="card flex flex-col items-center px-6 py-10 text-center">
            <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
              <Sparkles class="h-5 w-5" aria-hidden="true" />
            </span>
            <p class="mt-3 text-sm font-medium text-ink">还没有可修改的行程</p>
            <p class="mt-1 max-w-sm text-xs leading-relaxed text-ink-soft">
              先生成一份行程（或在右上角「历史行程」里打开已保存的方案），再回到这里告诉我想怎么改。
            </p>
            <button type="button" class="btn-primary mt-4" @click="handleQuickPreset(HEFEI_QUICK_PRESET)">
              <Sparkles class="h-4 w-4" aria-hidden="true" />
              先生成合肥 2 天学生穷游
            </button>
          </div>
        </div>
      </section>
    </main>

    <AppFooter />

    <HistoryDrawer
      :open="historyOpen"
      :trips="historyTrips"
      :loading="historyLoading"
      :error="historyError"
      :busy-id="historyBusyId"
      :active-plan-id="plan?.plan_id ?? null"
      @close="closeHistory"
      @refresh="loadHistory"
      @view="handleViewTrip"
      @revise="handleReviseTrip"
      @delete="handleDeleteTrip"
    />
  </div>
</template>
