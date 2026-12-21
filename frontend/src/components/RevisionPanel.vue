<script setup lang="ts">
import { ref, watch } from 'vue'
import { CheckCircle2, CircleAlert, Loader2, RefreshCw, SlidersHorizontal } from '@lucide/vue'

import type { TripPlan } from '../types/plan'

const props = withDefaults(
  defineProps<{
    plan: TripPlan
    loading: boolean
    notice?: string
    error?: string
  }>(),
  { notice: '', error: '' },
)

const emit = defineEmits<{
  (event: 'revise', instruction: string): void
}>()

const instruction = ref('')
const localError = ref('')
const inputRef = ref<HTMLInputElement | null>(null)

const suggestions = [
  '第二天下午换成室内免费景点',
  '第二天晚上换成免费看夜景',
  '第一天下午换成免费公园',
]

watch(
  () => props.notice,
  (value) => {
    if (value) {
      instruction.value = ''
      localError.value = ''
    }
  },
)

function fillSuggestion(text: string): void {
  if (props.loading) return
  instruction.value = text
  localError.value = ''
  inputRef.value?.focus()
}

function handleSubmit(): void {
  if (props.loading) return
  const text = instruction.value.trim()
  if (!text) {
    localError.value = '先告诉我你想怎么改，例如：第二天下午换成室内免费景点。'
    inputRef.value?.focus()
    return
  }
  localError.value = ''
  emit('revise', text)
}

function money(value: number): string {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '0'
  return Number.isInteger(amount) ? String(amount) : amount.toFixed(1)
}
</script>

<template>
  <section class="card p-4 sm:p-5" aria-labelledby="revise-heading">
    <div class="flex items-start gap-3">
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
        <SlidersHorizontal class="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <div class="min-w-0">
        <h2 id="revise-heading" class="text-base font-semibold text-ink">行程修改</h2>
        <p class="mt-0.5 text-xs leading-relaxed text-ink-soft">
          说清楚“第几天、哪个时段、想换成什么”，只替换相关时段，其余行程保持原样并重新计算花费。
        </p>
        <p class="mt-1 text-[11px] text-ink-faint">
          当前方案：{{ plan.city }} · {{ plan.days }} 天 · 预估 ¥{{ money(plan.total_estimated_cost) }}
        </p>
      </div>
    </div>

    <form class="mt-4" novalidate @submit.prevent="handleSubmit">
      <div class="flex flex-col gap-2 sm:flex-row">
        <input
          ref="inputRef"
          v-model="instruction"
          type="text"
          maxlength="100"
          :disabled="loading"
          class="field-input flex-1"
          placeholder="例如：第二天下午换成室内免费景点"
          aria-label="修改要求"
          autocomplete="off"
        />
        <button type="submit" class="btn-primary shrink-0 sm:min-w-[108px]" :disabled="loading">
          <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
          <RefreshCw v-else class="h-4 w-4" aria-hidden="true" />
          {{ loading ? '修改中…' : '修改行程' }}
        </button>
      </div>

      <p
        v-if="localError"
        role="alert"
        class="mt-2 flex items-center gap-1.5 text-xs font-medium text-danger-600"
      >
        <CircleAlert class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {{ localError }}
      </p>

      <div class="mt-3 flex flex-wrap items-center gap-1.5">
        <span class="text-[11px] font-medium text-ink-faint">试试：</span>
        <button
          v-for="suggestion in suggestions"
          :key="suggestion"
          type="button"
          class="chip !px-2.5 !py-1 text-[11px]"
          :disabled="loading"
          @click="fillSuggestion(suggestion)"
        >
          {{ suggestion }}
        </button>
      </div>
    </form>

    <p v-if="loading" class="mt-3 flex items-center gap-2 text-xs font-medium text-brand-700" role="status">
      <Loader2 class="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
      正在按你的想法局部调整行程，其余时段保持不变，花费同步重算…
    </p>

    <p
      v-if="error"
      role="alert"
      class="mt-3 flex items-start gap-2 rounded-xl border border-danger-200 bg-danger-50 px-3 py-2.5 text-xs leading-relaxed text-danger-700"
    >
      <CircleAlert class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span><strong class="font-semibold">修改没有成功：</strong>{{ error }}</span>
    </p>

    <div
      v-if="notice"
      class="mt-3 flex items-start gap-2 rounded-xl border border-success-200 bg-success-50 px-3 py-2.5 text-xs leading-relaxed text-success-700"
      role="status"
      aria-live="polite"
    >
      <CheckCircle2 class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span><strong class="font-semibold">已更新：</strong>{{ notice }}</span>
    </div>
  </section>
</template>
