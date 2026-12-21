<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  FileText,
  Loader2,
  MapPin,
  Search,
  Sparkles,
} from '@lucide/vue'

import { getApiErrorMessage, queryGuide } from '../api/plans'
import { CITY_OPTIONS, normalizeCity } from '../constants/cities'
import type { GuideResponse } from '../types/plan'
import AgentTracePanel from './AgentTracePanel.vue'

const props = withDefaults(
  defineProps<{
    city?: string
  }>(),
  { city: '合肥' },
)

const lookupCity = ref(normalizeCity(props.city))
const query = ref('')
const loading = ref(false)
const localError = ref('')
const errorMessage = ref('')
const result = ref<GuideResponse | null>(null)

watch(
  () => props.city,
  (value) => {
    const next = normalizeCity(value)
    if (next !== lookupCity.value) lookupCity.value = next
  },
)

watch(lookupCity, () => {
  result.value = null
  errorMessage.value = ''
  localError.value = ''
})

const suggestions = computed(() => [
  `${lookupCity.value}免费景点和学生美食`,
  `${lookupCity.value}学生证半价景点有哪些`,
  `${lookupCity.value}地铁公交怎么坐`,
  `${lookupCity.value}夜市小吃人均多少`,
])

async function runQuery(text: string): Promise<void> {
  if (loading.value) return
  errorMessage.value = ''
  localError.value = ''
  loading.value = true
  try {
    result.value = await queryGuide({ city: lookupCity.value, query: text })
  } catch (error) {
    result.value = null
    errorMessage.value = getApiErrorMessage(error)
  } finally {
    loading.value = false
  }
}

function handleSubmit(): void {
  if (loading.value) return
  const text = query.value.trim()
  if (!text) {
    localError.value = '先输入想查的景点、美食、交通或避坑问题。'
    return
  }
  void runQuery(text)
}

function applySuggestion(text: string): void {
  if (loading.value) return
  query.value = text
  void runQuery(text)
}
</script>

<template>
  <section
    class="rounded-[26px] border border-forest-100 bg-white/75 p-5 shadow-card backdrop-blur-sm sm:p-6"
    aria-labelledby="quick-lookup-heading"
  >
    <div class="flex items-start gap-3">
      <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-forest-100 text-forest-700">
        <Search class="h-5 w-5" aria-hidden="true" />
      </span>
      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <h2 id="quick-lookup-heading" class="font-serif text-xl font-bold text-ink">
            景点美食速查
          </h2>
          <span class="rounded-full bg-sun-100 px-2.5 py-0.5 text-[11px] font-semibold text-sun-700">
            P0 场景 2 · 已上线
          </span>
        </div>
        <p class="mt-1.5 max-w-2xl text-sm leading-relaxed text-ink-soft">
          按关键词直接查已收录 8 个城市的免费景点、学生优惠、美食人均、交通和避坑提醒，回答下方会列出引用的知识库来源。
        </p>
      </div>
    </div>

    <form class="mt-4 flex flex-col gap-2.5 sm:flex-row" novalidate @submit.prevent="handleSubmit">
      <label for="quick-city" class="sr-only">速查城市</label>
      <div class="relative shrink-0 sm:w-28">
        <select
          id="quick-city"
          v-model="lookupCity"
          class="field-input appearance-none pr-8 font-semibold"
          :disabled="loading"
        >
          <option v-for="city in CITY_OPTIONS" :key="city.slug" :value="city.name">
            {{ city.name }}
          </option>
        </select>
        <MapPin
          class="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-forest-500"
          aria-hidden="true"
        />
      </div>

      <label for="quick-query" class="sr-only">速查问题</label>
      <input
        id="quick-query"
        v-model="query"
        type="text"
        maxlength="120"
        :disabled="loading"
        class="field-input min-w-0 flex-1"
        placeholder="例如：合肥免费景点和学生美食"
        autocomplete="off"
      />

      <button type="submit" class="btn-primary shrink-0 sm:min-w-[122px]" :disabled="loading">
        <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
        <Search v-else class="h-4 w-4" aria-hidden="true" />
        {{ loading ? '查询中…' : '查询' }}
      </button>
    </form>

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
        class="rounded-full border border-forest-100 bg-cream px-3 py-1.5 text-[11px] font-medium text-ink-soft transition hover:border-forest-300 hover:bg-white hover:text-ink disabled:cursor-not-allowed disabled:opacity-50 sm:text-xs"
        :disabled="loading"
        @click="applySuggestion(suggestion)"
      >
        {{ suggestion }}
      </button>
    </div>

    <div
      v-if="loading"
      class="mt-4 flex items-center gap-2.5 rounded-2xl border border-dashed border-forest-200 bg-cream px-4 py-3 text-xs font-medium text-ink-soft"
      role="status"
    >
      <Loader2 class="h-4 w-4 animate-spin text-forest-600" aria-hidden="true" />
      正在检索{{ lookupCity }}知识库并整理回答与引用来源…
    </div>

    <div
      v-else-if="errorMessage"
      role="alert"
      class="mt-4 flex items-start gap-2.5 rounded-2xl border border-coral-200 bg-coral-50 px-4 py-3 text-xs leading-relaxed text-coral-600"
    >
      <CircleAlert class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div class="min-w-0">
        <p class="font-semibold">这次没有查到结果</p>
        <p class="mt-1">{{ errorMessage }}</p>
      </div>
    </div>

    <article
      v-else-if="result"
      class="mt-4 rounded-2xl border border-forest-100 bg-cream/80 p-4 sm:p-5"
      aria-live="polite"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-forest-700">
          <span class="inline-flex items-center gap-1 rounded-full bg-forest-800 px-2.5 py-1 text-cream">
            <Sparkles class="h-3 w-3 text-sun-300" aria-hidden="true" />
            {{ result.city }} · 速查结果
          </span>
          <span
            v-for="source in result.sources"
            :key="source"
            class="inline-flex items-center gap-1 rounded-full bg-forest-50 px-2.5 py-1"
          >
            <FileText class="h-3 w-3" aria-hidden="true" />
            {{ source }}
          </span>
        </div>
        <span class="text-[11px] text-ink-faint">问题：{{ result.query }}</span>
      </div>

      <p class="mt-3 text-sm leading-7 text-ink">{{ result.answer }}</p>

      <ul v-if="result.highlights.length > 0" class="mt-3 space-y-1.5">
        <li
          v-for="(item, index) in result.highlights"
          :key="index"
          class="flex items-start gap-2 text-[13px] leading-relaxed text-ink-soft"
        >
          <CheckCircle2 class="mt-0.5 h-4 w-4 shrink-0 text-forest-500" aria-hidden="true" />
          <span>{{ item }}</span>
        </li>
      </ul>

      <div v-if="result.citations.length > 0" class="mt-4 border-t border-dashed border-forest-200 pt-3">
        <p class="flex items-center gap-1.5 text-xs font-semibold text-forest-800">
          <FileText class="h-3.5 w-3.5" aria-hidden="true" />
          引用来源（{{ result.citations.length }} 个知识库片段）
        </p>
        <ul class="mt-2 space-y-2">
          <li
            v-for="(citation, index) in result.citations"
            :key="index"
            class="rounded-xl border border-forest-100/80 bg-white/80 px-3 py-2"
          >
            <div class="flex flex-wrap items-center justify-between gap-1.5">
              <span class="text-[11px] font-semibold text-forest-700">
                {{ citation.source_doc }} · {{ citation.section }}
              </span>
              <span class="font-mono text-[10px] text-ink-faint">
                相关度 {{ citation.score.toFixed(2) }}
              </span>
            </div>
            <p class="mt-1 text-xs leading-relaxed text-ink-soft">
              {{ citation.excerpt }}
            </p>
          </li>
        </ul>
      </div>

      <div class="mt-4">
        <AgentTracePanel
          :steps="result.agent_trace"
          title="速查调用轨迹"
          :subtitle="`意图识别 → 检索 ${result.sources.join('、')} → 大模型整理回答`"
          compact
        />
      </div>
    </article>

    <div
      v-else
      class="mt-4 flex items-center gap-2.5 rounded-2xl border border-dashed border-forest-200 bg-cream/70 px-4 py-3 text-xs text-ink-faint"
    >
      <ArrowRight class="h-3.5 w-3.5 shrink-0 text-forest-500" aria-hidden="true" />
      <span>输入问题或点上面的快捷问题，答案会附带来源文档与章节标签。</span>
    </div>
  </section>
</template>
