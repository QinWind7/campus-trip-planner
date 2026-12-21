<script setup lang="ts">
import { Map, Sparkles } from '@lucide/vue'

const emit = defineEmits<{
  (event: 'quick-start'): void
}>()
</script>

<template>
  <section class="card flex flex-col items-center px-6 py-12 text-center">
    <span class="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
      <Map class="h-6 w-6" aria-hidden="true" />
    </span>
    <h2 class="mt-4 text-base font-semibold text-ink">还没有生成行程</h2>
    <p class="mt-1.5 max-w-sm text-sm leading-relaxed text-ink-soft">
      在上方选好目的地、天数和预算后点击「生成行程」，也可以用快捷按钮一键生成合肥 2 天学生穷游方案。
    </p>
    <button type="button" class="btn-primary mt-5" @click="emit('quick-start')">
      <Sparkles class="h-4 w-4" aria-hidden="true" />
      一键生成合肥 2 天学生穷游
    </button>
  </section>
</template>
