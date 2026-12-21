<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  CheckCircle2,
  CircleAlert,
  FileText,
  Loader2,
  MapPin,
  Search,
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
  <section class="card p-4 sm:p-5" aria-labelledby="quick-lookup-heading">
    <div class="flex items-start gap-3">
      <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
        <Search class="h-[18px] w-[18px]" aria-hidden="true" />
      </span>
      <div class="min-w-0">
        <h2 id="quick-lookup-heading" class="text-base font-semibold text-ink">景点美食速查</h2>
        <p class="mt-0.5 text-xs leading-relaxed text-ink-soft">
          查免费景点、学生优惠、美食人均、交通与避坑，回答下方附带知识库引用来源。
        </p>
      </div>
    </div>

    <form class="mt-4 flex flex-col gap-2 sm:flex-row" novalidate @submit.prevent="handleSubmit">
      <label for="quick-city" class="sr-only">速查城市</label>
      <div class="relative shrink-0 sm:w-28">
        <select
          id="quick-city"
          v-model="lookupCity"
          class="field-input appearance-none pr-8 font-medium"
          :disabled="loading"
        >
          <option v-for="city in CITY_OPTIONS" :key="city.slug" :value="city.name">
            {{ city.name }}
          </option>
        </select>
        <MapPin
          class="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-faint"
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

      <button type="submit" class="btn-primary shrink-0 sm:min-w-[96px]" :disabled="loading">
        <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
        <Search v-else class="h-4 w-4" aria-hidden="true" />
        {{ loading ? '查询中' : '查询' }}
      </button>
    </form>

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
        @click="applySuggestion(suggestion)"
      >
        {{ suggestion }}
      </button>
    </div>

    <div v-if="loading" class="mt-4 space-y-2.5 rounded-xl border border-line bg-canvas p-4" role="status">
      <div class="skeleton h-3.5 w-full"></div>
      <div class="skeleton h-3.5 w-11/12"></div>
      <div class="skeleton h-3.5 w-2/3"></div>
    </div>

    <div
      v-else-if="errorMessage"
      role="alert"
      class="mt-4 flex items-start gap-2.5 rounded-xl border border-danger-200 bg-danger-50 px-3.5 py-3 text-xs leading-relaxed text-danger-700"
    >
      <CircleAlert class="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div class="min-w-0">
        <p class="font-medium">这次没有查到结果</p>
        <p class="mt-0.5">{{ errorMessage }}</p>
      </div>
    </div>

    <article v-else-if="result" class="mt-4 rounded-xl border border-line bg-canvas p-4" aria-live="polite">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="pill bg-brand-600 text-white">{{ result.city }} · 速查结果</span>
          <span v-for="source in result.sources" :key="source" class="pill bg-white text-ink-soft ring-1 ring-line">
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
          <CheckCircle2 class="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
          <span>{{ item }}</span>
        </li>
      </ul>

      <div v-if="result.citations.length > 0" class="mt-4 border-t border-line pt-3">
        <p class="flex items-center gap-1.5 text-xs font-semibold text-ink">
          <FileText class="h-3.5 w-3.5 text-ink-faint" aria-hidden="true" />
          引用来源（{{ result.citations.length }} 个知识库片段）
        </p>
        <ul class="mt-2 space-y-2">
          <li
            v-for="(citation, index) in result.citations"
            :key="index"
            class="rounded-lg border border-line bg-white px-3 py-2"
          >
            <div class="flex flex-wrap items-center justify-between gap-1.5">
              <span class="text-[11px] font-semibold text-ink-soft">
                {{ citation.source_doc }} · {{ citation.section }}
              </span>
              <span class="font-mono text-[10px] text-ink-faint">
                相关度 {{ citation.score.toFixed(2) }}
              </span>
            </div>
            <p class="mt-1 text-xs leading-relaxed text-ink-soft">{{ citation.excerpt }}</p>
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
      class="mt-4 rounded-xl border border-dashed border-line bg-canvas px-4 py-3 text-xs leading-relaxed text-ink-faint"
    >
      输入问题或点击上方快捷问题，回答会附带来源文档与章节标签。
    </div>
  </section>
</template>
