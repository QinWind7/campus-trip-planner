<script setup lang="ts">
import { ref, watch } from 'vue'
import { CircleAlert, Eye, RefreshCw, Trash2, Wand2, X } from '@lucide/vue'

import type { TripSummary } from '../types/plan'

const props = withDefaults(
  defineProps<{
    open: boolean
    trips: TripSummary[]
    loading?: boolean
    error?: string
    busyId?: string | null
    activePlanId?: string | null
  }>(),
  { loading: false, error: '', busyId: null, activePlanId: null },
)

const emit = defineEmits<{
  (event: 'close'): void
  (event: 'refresh'): void
  (event: 'view', planId: string): void
  (event: 'revise', planId: string): void
  (event: 'delete', planId: string): void
}>()

/** 删除采用「再点一次确认」，避免误删，也不弹出浏览器原生 confirm 阻塞操作 */
const confirmId = ref<string | null>(null)

watch(
  () => props.open,
  (open) => {
    if (!open) confirmId.value = null
  },
)

watch(
  () => props.busyId,
  (busy) => {
    if (!busy) confirmId.value = null
  },
)

watch(
  () => props.trips,
  (trips) => {
    if (confirmId.value && !trips.some((trip) => trip.plan_id === confirmId.value)) confirmId.value = null
  },
  { deep: true },
)

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

function askDelete(planId: string): void {
  if (props.busyId) return
  confirmId.value = planId
}

function confirmDelete(planId: string): void {
  if (props.busyId) return
  emit('delete', planId)
}
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer">
      <div v-if="open" class="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="历史行程">
        <div class="absolute inset-0 bg-slate-900/30" @click="emit('close')"></div>

        <aside class="relative flex h-full w-full max-w-md flex-col bg-white shadow-pop">
          <header class="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
            <div class="min-w-0">
              <h2 class="text-base font-semibold text-ink">历史行程</h2>
              <p class="mt-0.5 text-xs text-ink-faint">共 {{ trips.length }} 条 · 按最近更新排序</p>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <button type="button" class="btn-ghost !p-2" :disabled="loading" aria-label="刷新历史行程" @click="emit('refresh')">
                <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" aria-hidden="true" />
              </button>
              <button type="button" class="btn-ghost !p-2" aria-label="关闭历史行程" @click="emit('close')">
                <X class="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </header>

          <div class="flex-1 overflow-y-auto px-5 py-4">
            <div
              v-if="error"
              role="alert"
              class="mb-3 flex items-start gap-2 rounded-xl border border-danger-200 bg-danger-50 px-3 py-2.5 text-xs leading-relaxed text-danger-700"
            >
              <CircleAlert class="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <div class="min-w-0 flex-1">
                <p class="font-medium">历史行程加载失败</p>
                <p class="mt-0.5">{{ error }}</p>
              </div>
              <button type="button" class="btn-ghost !px-2 !py-1 text-danger-700" @click="emit('refresh')">重试</button>
            </div>

            <div v-if="loading && trips.length === 0" class="space-y-3" role="status" aria-label="正在加载历史行程">
              <div v-for="item in 3" :key="item" class="rounded-xl border border-line p-3.5">
                <div class="skeleton h-4 w-32"></div>
                <div class="skeleton mt-2 h-3 w-44"></div>
                <div class="skeleton mt-3 h-3 w-full"></div>
                <div class="skeleton mt-2 h-3 w-3/4"></div>
              </div>
            </div>

            <div
              v-else-if="trips.length === 0 && !error"
              class="rounded-xl border border-dashed border-line bg-canvas px-4 py-10 text-center"
            >
              <p class="text-sm font-medium text-ink">还没有保存的行程</p>
              <p class="mt-1 text-xs leading-relaxed text-ink-soft">
                生成或修改行程后会自动保存到这里，可随时查看、继续修改或删除。
              </p>
            </div>

            <ul v-else class="space-y-3">
              <li
                v-for="trip in trips"
                :key="trip.plan_id"
                class="rounded-xl border p-3.5 transition"
                :class="trip.plan_id === activePlanId ? 'border-brand-200 bg-brand-50/40' : 'border-line bg-white'"
              >
                <div class="flex items-start justify-between gap-2">
                  <div class="min-w-0">
                    <p class="text-sm font-semibold text-ink">
                      {{ trip.city }} · {{ trip.days }} 天
                      <span class="ml-1 text-xs font-normal text-ink-faint">预算 ¥{{ money(trip.budget) }}</span>
                    </p>
                    <p class="mt-0.5 text-xs text-ink-faint">
                      预估 ¥{{ money(trip.total_estimated_cost) }} · {{ formatTime(trip.updated_at) }} 更新
                    </p>
                  </div>
                  <span v-if="trip.plan_id === activePlanId" class="pill shrink-0 bg-brand-100 text-brand-700">当前</span>
                </div>

                <p class="mt-2 line-clamp-2 text-xs leading-relaxed text-ink-soft">{{ trip.summary }}</p>

                <div class="mt-3 flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    class="btn-secondary"
                    :disabled="busyId === trip.plan_id"
                    @click="emit('view', trip.plan_id)"
                  >
                    <Eye class="h-3.5 w-3.5" aria-hidden="true" />
                    查看
                  </button>
                  <button
                    type="button"
                    class="btn-secondary"
                    :disabled="busyId === trip.plan_id"
                    @click="emit('revise', trip.plan_id)"
                  >
                    <Wand2 class="h-3.5 w-3.5" aria-hidden="true" />
                    继续修改
                  </button>

                  <template v-if="confirmId === trip.plan_id">
                    <button
                      type="button"
                      class="ml-auto inline-flex items-center gap-1 rounded-lg bg-danger-600 px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-danger-700 disabled:cursor-not-allowed disabled:opacity-60"
                      :disabled="busyId === trip.plan_id"
                      @click="confirmDelete(trip.plan_id)"
                    >
                      <Trash2 class="h-3.5 w-3.5" aria-hidden="true" />
                      {{ busyId === trip.plan_id ? '删除中…' : '确认删除' }}
                    </button>
                    <button
                      type="button"
                      class="btn-ghost"
                      :disabled="busyId === trip.plan_id"
                      @click="confirmId = null"
                    >
                      取消
                    </button>
                  </template>
                  <button
                    v-else
                    type="button"
                    class="btn-ghost ml-auto text-danger-600 hover:bg-danger-50 hover:text-danger-700"
                    :disabled="busyId === trip.plan_id"
                    @click="askDelete(trip.plan_id)"
                  >
                    <Trash2 class="h-3.5 w-3.5" aria-hidden="true" />
                    删除
                  </button>
                </div>
              </li>
            </ul>
          </div>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>
