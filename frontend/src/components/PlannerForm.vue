<script setup lang="ts">
import { ref } from 'vue'
import {
  ArrowRight,
  CalendarDays,
  CircleAlert,
  Loader2,
  MapPin,
  Minus,
  Plus,
  RotateCcw,
  Sparkles,
  Wallet,
} from '@lucide/vue'

import { CITY_OPTIONS, QUICK_PRESETS } from '../constants/cities'
import type { PlanFormState, PlanRequest, QuickPreset } from '../types/plan'

const props = defineProps<{
  form: PlanFormState
  loading: boolean
}>()

const emit = defineEmits<{
  (event: 'submit', payload: PlanRequest): void
  (event: 'quick', preset: QuickPreset): void
  (event: 'reset'): void
}>()

const formError = ref('')
const budgetPresets = [300, 500, 800]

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

function handleQuick(preset: QuickPreset): void {
  if (props.loading) return
  formError.value = ''
  emit('quick', preset)
}

function handleReset(): void {
  if (props.loading) return
  formError.value = ''
  emit('reset')
}

function handleSubmit(): void {
  if (props.loading) return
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
  <section class="card p-4 sm:p-5" aria-labelledby="planner-heading">
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h1 id="planner-heading" class="text-base font-semibold text-ink sm:text-[17px]">规划行程</h1>
        <p class="mt-0.5 text-xs leading-relaxed text-ink-soft">
          选城市、天数、预算和补充需求，生成带学生优惠、避坑提示与知识库来源的穷游时间表。
        </p>
      </div>
      <button type="button" class="btn-ghost" :disabled="loading" @click="handleReset">
        <RotateCcw class="h-3.5 w-3.5" aria-hidden="true" />
        重置
      </button>
    </div>

    <div class="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="快捷方案">
      <span class="text-[11px] font-medium text-ink-faint">快捷生成：</span>
      <button
        v-for="preset in QUICK_PRESETS"
        :key="preset.label"
        type="button"
        class="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 transition hover:border-brand-300 hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-50"
        :disabled="loading"
        @click="handleQuick(preset)"
      >
        <Sparkles class="h-3.5 w-3.5" aria-hidden="true" />
        {{ preset.label }}
      </button>
    </div>

    <form class="mt-4 space-y-3" novalidate @submit.prevent="handleSubmit">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
        <div class="lg:col-span-3">
          <label for="plan-city" class="field-label">
            <MapPin class="h-3.5 w-3.5 text-brand-600" aria-hidden="true" />
            目的地
          </label>
          <select id="plan-city" v-model="form.city" class="field-input font-medium" :disabled="loading">
            <option v-for="city in CITY_OPTIONS" :key="city.slug" :value="city.name">
              {{ city.name }}
            </option>
          </select>
        </div>

        <div class="lg:col-span-2">
          <label for="plan-days" class="field-label">
            <CalendarDays class="h-3.5 w-3.5 text-brand-600" aria-hidden="true" />
            天数
          </label>
          <div
            class="flex items-stretch overflow-hidden rounded-xl border border-line bg-white transition focus-within:border-brand-500 focus-within:ring-4 focus-within:ring-brand-100"
          >
            <button
              type="button"
              class="flex w-9 shrink-0 items-center justify-center text-ink-soft transition hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-30"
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
              class="no-spin w-full min-w-0 border-0 bg-transparent px-1 py-2.5 text-center text-sm font-semibold text-ink focus:outline-none focus-visible:outline-none disabled:cursor-not-allowed"
            />
            <button
              type="button"
              class="flex w-9 shrink-0 items-center justify-center text-ink-soft transition hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-30"
              :disabled="loading || Number(form.days) >= 7"
              aria-label="增加一天"
              @click="stepDays(1)"
            >
              <Plus class="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div class="lg:col-span-3">
          <label for="plan-budget" class="field-label">
            <Wallet class="h-3.5 w-3.5 text-brand-600" aria-hidden="true" />
            预算（元）
          </label>
          <div class="relative">
            <span
              class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-medium text-ink-faint"
            >
              ¥
            </span>
            <input
              id="plan-budget"
              v-model.number="form.budget"
              type="number"
              min="1"
              step="50"
              inputmode="decimal"
              :disabled="loading"
              class="field-input no-spin pl-8 font-semibold tabular-nums"
            />
          </div>
          <div class="mt-1.5 flex items-center gap-1.5" role="group" aria-label="常用预算">
            <button
              v-for="amount in budgetPresets"
              :key="amount"
              type="button"
              class="rounded-md px-2 py-0.5 text-[11px] font-medium tabular-nums transition disabled:cursor-not-allowed disabled:opacity-50"
              :class="
                Number(form.budget) === amount
                  ? 'bg-brand-600 text-white'
                  : 'bg-canvas text-ink-soft hover:bg-brand-50 hover:text-brand-700'
              "
              :disabled="loading"
              :aria-pressed="Number(form.budget) === amount"
              @click="applyBudget(amount)"
            >
              ¥{{ amount }}
            </button>
          </div>
        </div>

        <div class="sm:col-span-2 lg:col-span-4">
          <label for="plan-preference" class="field-label">
            <Sparkles class="h-3.5 w-3.5 text-brand-600" aria-hidden="true" />
            补充需求
          </label>
          <input
            id="plan-preference"
            v-model="form.preference"
            type="text"
            maxlength="60"
            placeholder="例如：少走路、室内为主、想吃夜市"
            autocomplete="off"
            class="field-input"
            :disabled="loading"
          />
        </div>
      </div>

      <p
        v-if="formError"
        role="alert"
        class="flex items-start gap-1.5 rounded-lg bg-danger-50 px-3 py-2 text-xs font-medium leading-relaxed text-danger-600"
      >
        <CircleAlert class="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        {{ formError }}
      </p>

      <div class="flex flex-col-reverse items-stretch gap-2 sm:flex-row sm:items-center sm:justify-between">
        <p class="text-[11px] leading-relaxed text-ink-faint">
          通常 10-30 秒生成；结果会自动保存到「历史行程」，价格与开放时间出行前请核对官方公告。
        </p>
        <button type="submit" class="btn-primary shrink-0 sm:min-w-[148px]" :disabled="loading" :aria-busy="loading">
          <Loader2 v-if="loading" class="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>{{ loading ? '正在生成行程…' : '生成行程' }}</span>
          <ArrowRight v-if="!loading" class="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </form>
  </section>
</template>
