<script setup lang="ts">
import { Compass, History } from '@lucide/vue'

defineProps<{
  historyCount: number
}>()

const emit = defineEmits<{
  (event: 'open-history'): void
}>()
</script>

<template>
  <header class="sticky top-0 z-30 border-b border-line bg-white/90 backdrop-blur">
    <div class="mx-auto flex h-14 max-w-5xl items-center justify-between gap-3 px-4 sm:px-6">
      <a href="#top" class="flex min-w-0 items-center gap-2.5" aria-label="大学生穷游旅行规划助手">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-white">
          <Compass class="h-[18px] w-[18px]" aria-hidden="true" />
        </span>
        <span class="truncate text-[15px] font-semibold tracking-tight text-ink">大学生穷游旅行规划助手</span>
      </a>

      <button
        type="button"
        class="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-line bg-white px-3 py-1.5 text-[13px] font-medium text-ink-soft transition hover:border-brand-200 hover:bg-brand-50 hover:text-brand-700"
        @click="emit('open-history')"
      >
        <History class="h-4 w-4" aria-hidden="true" />
        <span>历史行程</span>
        <span
          v-if="historyCount > 0"
          class="rounded-full bg-brand-50 px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-brand-700"
        >
          {{ historyCount }}
        </span>
      </button>
    </div>
  </header>
</template>
