<script setup lang="ts">
import { ref, watch } from 'vue'
import { CheckCircle2, CircleAlert, Loader2, RefreshCw, Wand2 } from '@lucide/vue'

const props = withDefaults(
  defineProps<{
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
</script>

<template>
  <section class="rounded-[26px] border border-sun-200/80 bg-sun-50/70 p-4 sm:p-6" aria-labelledby="revise-heading">
    <div class="flex flex-col gap-4 sm:flex-row sm:items-start">
      <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-forest-800 text-sun-300 shadow-sm">
        <Wand2 class="h-5 w-5" aria-hidden="true" />
      </span>

      <div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center gap-2">
          <h2 id="revise-heading" class="font-serif text-lg font-bold text-ink sm:text-xl">
            行程不合适？直接改
          </h2>
          <span class="rounded-full bg-white/75 px-2.5 py-0.5 text-[11px] font-semibold text-sun-700">
            行程迭代
          </span>
        </div>
        <p class="mt-1.5 text-sm leading-relaxed text-ink-soft">
          说清楚“第几天、哪个时段、想换成什么”，我会从城市知识库里挑一个合适的备选替换，其余时段保持不变，并重新计算花费。
        </p>

        <form class="mt-4" novalidate @submit.prevent="handleSubmit">
          <div class="flex flex-col gap-2.5 sm:flex-row">
            <input
              ref="inputRef"
              v-model="instruction"
              type="text"
              maxlength="100"
              :disabled="loading"
              class="field-input flex-1 border-sun-200 bg-white focus:border-sun-400 focus:ring-sun-100"
              placeholder="例如：第二天下午换成室内免费景点"
              aria-label="修改要求"
              autocomplete="off"
            />
            <button
              type="submit"
              class="btn-primary shrink-0 bg-forest-800 hover:bg-forest-900 sm:min-w-[122px]"
              :disabled="loading"
            >
              <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
              <RefreshCw v-else class="h-4 w-4" aria-hidden="true" />
              {{ loading ? '修改中…' : '修改行程' }}
            </button>
          </div>

          <p
            v-if="localError"
            role="alert"
            class="mt-2 flex items-center gap-1.5 text-xs font-medium text-coral-600"
          >
            <CircleAlert class="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {{ localError }}
          </p>

          <div class="mt-3 flex flex-wrap items-center gap-2">
            <span class="text-[11px] font-medium text-ink-faint">试试：</span>
            <button
              v-for="suggestion in suggestions"
              :key="suggestion"
              type="button"
              class="rounded-full border border-sun-200 bg-white/80 px-3 py-1.5 text-[11px] font-medium text-ink-soft transition hover:border-sun-400 hover:bg-white hover:text-ink disabled:cursor-not-allowed disabled:opacity-50 sm:text-xs"
              :disabled="loading"
              @click="fillSuggestion(suggestion)"
            >
              {{ suggestion }}
            </button>
          </div>
        </form>

        <p
          v-if="loading"
          class="mt-3 flex items-center gap-2 text-xs font-medium text-forest-700"
          role="status"
        >
          <Loader2 class="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          正在按你的想法局部调整行程，其余时段保持不变，花费同步重算…
        </p>

        <p
          v-if="error"
          role="alert"
          class="mt-3 flex items-start gap-2 rounded-xl border border-coral-200 bg-coral-50 px-3 py-2.5 text-xs leading-relaxed text-coral-600"
        >
          <CircleAlert class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span><strong class="font-semibold">修改没有成功：</strong>{{ error }}</span>
        </p>

        <div
          v-if="notice"
          class="mt-3 flex items-start gap-2 rounded-xl border border-forest-200 bg-white/85 px-3 py-2.5 text-xs leading-relaxed text-forest-800"
          role="status"
          aria-live="polite"
        >
          <CheckCircle2 class="mt-0.5 h-4 w-4 shrink-0 text-forest-600" aria-hidden="true" />
          <span>{{ notice }}</span>
        </div>
      </div>
    </div>
  </section>
</template>
