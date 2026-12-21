<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  CircleAlert,
  Compass,
  Info,
  Lightbulb,
  Loader2,
  MapPin,
  Minus,
  Plus,
  RotateCcw,
  Sparkles,
  Wallet,
} from '@lucide/vue'

import { CITY_OPTIONS } from '../constants/cities'
import type { PlanFormState, PlanRequest } from '../types/plan'

const props = defineProps<{
  form: PlanFormState
  loading: boolean
}>()

const emit = defineEmits<{
  (event: 'submit', payload: PlanRequest): void
  (event: 'quick'): void
  (event: 'reset'): void
}>()

const formError = ref('')
const budgetPresets = [300, 500, 800]
const tips = computed(() => [
  `学生证随身带：${props.form.city}等城市的故居、博物馆多数可享学生半价。`,
  '免费场馆优先：博物馆、城市公园和美术馆通常免费，记得提前预约。',
  '住地铁口青旅、吃学校周边小吃街：把预算留给体验，不留给溢价。',
])

function stepDays(delta: number): void {
  const raw = Number(props.form.days)
  const current = Number.isFinite(raw) ? Math.round(raw) : 2
  props.form.days = Math.min(7, Math.max(1, current + delta))
  formError.value = ''
}

function applyBudget(amount: number): void {
  props.form.budget = amount
  formError.value = ''
}

function handleQuick(): void {
  formError.value = ''
  emit('quick')
}

function handleReset(): void {
  formError.value = ''
  emit('reset')
}

function handleSubmit(): void {
  const city = props.form.city.trim()
  const days = Number(props.form.days)
  const budget = Number(props.form.budget)
  const preference = props.form.preference.trim() || '学生穷游'

  if (!city) {
    formError.value = '请选择目的地城市。'
    return
  }
  if (!Number.isInteger(days) || days < 1 || days > 7) {
    formError.value = '天数请填写 1-7 之间的整数。'
    return
  }
  if (!Number.isFinite(budget) || budget <= 0) {
    formError.value = '预算请填写大于 0 的数字。'
    return
  }
  if (budget > 1_000_000) {
    formError.value = '预算数值过大，请填写 1,000,000 元以内的金额。'
    return
  }

  formError.value = ''
  props.form.city = city
  props.form.days = days
  props.form.budget = budget
  props.form.preference = preference
  emit('submit', { city, days, budget, preference })
}
</script>

<template>
  <div class="space-y-4">
    <section class="overflow-hidden rounded-[28px] border border-forest-100 bg-cream shadow-card">
      <div class="border-b border-forest-100 bg-gradient-to-br from-forest-50 via-cream to-sun-50/70 px-5 py-5 sm:px-6">
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-2xl bg-forest-800 text-sun-300">
              <Compass class="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <h2 class="font-serif text-xl font-bold leading-tight text-ink">定制穷游行程</h2>
              <p class="mt-0.5 text-xs text-ink-faint">填 4 项信息，生成可执行时间表</p>
            </div>
          </div>
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-ink-faint transition hover:bg-white hover:text-ink disabled:cursor-not-allowed disabled:opacity-40"
            :disabled="loading"
            @click="handleReset"
          >
            <RotateCcw class="h-3.5 w-3.5" aria-hidden="true" />
            重置
          </button>
        </div>

        <button
          type="button"
          class="group mt-4 flex w-full items-center justify-between gap-3 rounded-2xl bg-sun-300 px-4 py-3.5 text-left text-forest-900 shadow-sun transition duration-200 hover:-translate-y-0.5 hover:bg-sun-400 active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0"
          :disabled="loading"
          @click="handleQuick"
        >
          <span class="flex items-center gap-2.5 text-sm font-bold sm:text-[15px]">
            <Sparkles class="h-4 w-4" aria-hidden="true" />
            合肥2天学生穷游
          </span>
          <span class="flex shrink-0 items-center gap-1 text-xs font-semibold">
            一键生成
            <ArrowRight
              class="h-3.5 w-3.5 transition duration-200 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </span>
        </button>
      </div>

      <div class="p-5 sm:p-6">
        <div class="mb-5 flex items-center gap-3 text-[11px] font-medium text-ink-faint">
          <span class="h-px flex-1 bg-forest-100"></span>
          也可以自己填
          <span class="h-px flex-1 bg-forest-100"></span>
        </div>

        <form class="space-y-4" novalidate @submit.prevent="handleSubmit">
          <div>
            <label for="plan-city" class="field-label">
              <MapPin class="h-4 w-4 text-forest-600" aria-hidden="true" />
              目的地
            </label>
            <div class="relative">
              <select
                id="plan-city"
                v-model="form.city"
                class="field-input appearance-none pr-[5.8rem] font-semibold"
                :disabled="loading"
              >
                <option v-for="city in CITY_OPTIONS" :key="city.slug" :value="city.name">
                  {{ city.name }}
                </option>
              </select>
              <span
                class="pointer-events-none absolute right-3 top-1/2 inline-flex -translate-y-1/2 items-center gap-1 rounded-full bg-forest-50 px-2 py-1 text-[10px] font-semibold text-forest-700"
              >
                已收录 {{ CITY_OPTIONS.length }} 城
                <svg class="h-3 w-3" viewBox="0 0 12 12" fill="none" aria-hidden="true">
                  <path d="M2.5 4.5 6 8l3.5-3.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </span>
            </div>
            <p class="mt-1.5 text-[11px] text-ink-faint">
              合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳
            </p>
          </div>

          <div class="grid grid-cols-2 gap-3.5">
            <div>
              <label for="plan-days" class="field-label">
                <CalendarDays class="h-4 w-4 text-forest-600" aria-hidden="true" />
                天数
              </label>
              <div
                class="flex items-stretch overflow-hidden rounded-2xl border border-forest-100 bg-white transition focus-within:border-forest-400 focus-within:ring-4 focus-within:ring-forest-100"
              >
                <button
                  type="button"
                  class="flex w-10 shrink-0 items-center justify-center text-ink-soft transition hover:bg-forest-50 disabled:cursor-not-allowed disabled:opacity-30"
                  :disabled="loading || Number(form.days) <= 1"
                  aria-label="减少一天"
                  @click="stepDays(-1)"
                >
                  <Minus class="h-4 w-4" aria-hidden="true" />
                </button>
                <input
                  id="plan-days"
                  v-model.number="form.days"
                  type="number"
                  min="1"
                  max="7"
                  step="1"
                  inputmode="numeric"
                  :disabled="loading"
                  class="no-spin w-full min-w-0 border-0 bg-transparent px-1 py-3 text-center text-[15px] font-semibold text-ink focus:outline-none focus-visible:outline-none disabled:cursor-not-allowed"
                />
                <button
                  type="button"
                  class="flex w-10 shrink-0 items-center justify-center text-ink-soft transition hover:bg-forest-50 disabled:cursor-not-allowed disabled:opacity-30"
                  :disabled="loading || Number(form.days) >= 7"
                  aria-label="增加一天"
                  @click="stepDays(1)"
                >
                  <Plus class="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
              <p class="mt-1.5 text-[11px] text-ink-faint">1-7 天，默认 2 天</p>
            </div>

            <div>
              <label for="plan-budget" class="field-label">
                <Wallet class="h-4 w-4 text-sun-600" aria-hidden="true" />
                预算
              </label>
              <div class="relative">
                <span
                  class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-semibold text-ink-faint"
                >
                  ¥
                </span>
                <input
                  id="plan-budget"
                  v-model.number="form.budget"
                  type="number"
                  min="50"
                  step="50"
                  inputmode="decimal"
                  :disabled="loading"
                  class="field-input no-spin pl-8 pr-2 font-semibold tabular-nums"
                />
              </div>
              <div class="mt-1.5 flex gap-1.5" role="group" aria-label="常用预算">
                <button
                  v-for="amount in budgetPresets"
                  :key="amount"
                  type="button"
                  class="rounded-lg px-2 py-1 text-[11px] font-semibold tabular-nums transition disabled:cursor-not-allowed disabled:opacity-50"
                  :class="
                    Number(form.budget) === amount
                      ? 'bg-forest-700 text-cream'
                      : 'bg-forest-50 text-ink-soft hover:bg-forest-100'
                  "
                  :disabled="loading"
                  :aria-pressed="Number(form.budget) === amount"
                  :title="`预算 ${amount} 元`"
                  @click="applyBudget(amount)"
                >
                  {{ amount }}
                </button>
              </div>
            </div>
          </div>

          <div>
            <label for="plan-preference" class="field-label">
              <Sparkles class="h-4 w-4 text-sun-600" aria-hidden="true" />
              补充需求
            </label>
            <input
              id="plan-preference"
              v-model="form.preference"
              type="text"
              maxlength="60"
              placeholder="例如：少走路、室内为主、想吃夜市"
              class="field-input"
              :disabled="loading"
            />
            <p class="mt-1.5 text-[11px] leading-relaxed text-ink-faint">
              默认「学生穷游」：优先免费景点、学生票和平价小吃。
            </p>
          </div>

          <p
            v-if="formError"
            role="alert"
            class="flex items-start gap-1.5 rounded-xl bg-coral-50 px-3 py-2 text-xs font-medium leading-relaxed text-coral-600"
          >
            <CircleAlert class="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {{ formError }}
          </p>

          <button type="submit" class="btn-primary w-full" :disabled="loading" :aria-busy="loading">
            <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>{{ loading ? '正在检索知识库并生成行程…' : '生成我的穷游行程' }}</span>
            <ArrowRight v-if="!loading" class="h-4 w-4" aria-hidden="true" />
          </button>
          <p class="text-center text-[11px] text-ink-faint">
            由 RAG 知识库 + 大模型生成，通常需要 10-30 秒
          </p>
        </form>

        <div
          class="mt-4 flex items-start gap-2 rounded-xl bg-forest-50/80 px-3 py-2.5 text-[11px] leading-relaxed text-ink-soft"
        >
          <Info class="mt-0.5 h-3.5 w-3.5 shrink-0 text-forest-600" aria-hidden="true" />
          <span>当前为 MVP-1：行程由 8 城静态知识库检索 + 大模型生成，价格与开放时间出行前请再核对官方公告。</span>
        </div>
      </div>
    </section>

    <section class="rounded-2xl border border-forest-100/80 bg-white/60 p-4 sm:p-5">
      <h3 class="flex items-center gap-2 text-sm font-bold text-ink">
        <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-sun-100 text-sun-700">
          <Lightbulb class="h-4 w-4" aria-hidden="true" />
        </span>
        学生省钱三件事
      </h3>
      <ul class="mt-3 space-y-2.5">
        <li
          v-for="tip in tips"
          :key="tip"
          class="flex items-start gap-2 text-xs leading-relaxed text-ink-soft"
        >
          <CheckCircle2 class="mt-0.5 h-3.5 w-3.5 shrink-0 text-forest-500" aria-hidden="true" />
          <span>{{ tip }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>
