<script setup lang="ts">
import { Loader2 } from '@lucide/vue'

withDefaults(
  defineProps<{
    city?: string
  }>(),
  { city: '合肥' },
)
</script>

<template>
  <div class="space-y-4" role="status" aria-live="polite" aria-label="正在生成行程">
    <div class="flex items-center gap-2 px-1 text-sm text-ink-soft">
      <Loader2 class="h-4 w-4 animate-spin text-brand-600" aria-hidden="true" />
      <span>正在检索{{ city }}知识库并生成行程，通常需要 10-30 秒…</span>
    </div>

    <!-- 总览骨架 -->
    <div class="card p-4 sm:p-5">
      <div class="skeleton h-3 w-16"></div>
      <div class="skeleton mt-2.5 h-5 w-48"></div>
      <div class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div v-for="item in 4" :key="item" class="rounded-xl border border-line bg-canvas px-3.5 py-3">
          <div class="skeleton h-3 w-12"></div>
          <div class="skeleton mt-2.5 h-5 w-16"></div>
        </div>
      </div>
      <div class="skeleton mt-4 h-1.5 w-full"></div>
      <div class="skeleton mt-4 h-14 w-full rounded-xl"></div>
    </div>

    <!-- 每日行程骨架 -->
    <div v-for="day in 2" :key="day" class="card overflow-hidden">
      <div class="flex items-center justify-between gap-3 border-b border-line bg-canvas/70 px-4 py-3 sm:px-5">
        <div class="flex items-center gap-3">
          <div class="skeleton h-8 w-8 rounded-lg"></div>
          <div>
            <div class="skeleton h-4 w-36"></div>
            <div class="skeleton mt-1.5 h-3 w-24"></div>
          </div>
        </div>
        <div class="skeleton h-4 w-20"></div>
      </div>
      <div class="space-y-5 px-4 py-4 sm:px-5">
        <div v-for="period in 3" :key="period">
          <div class="flex items-center justify-between gap-3">
            <div class="flex flex-1 items-center gap-2">
              <div class="skeleton h-5 w-12 rounded-full"></div>
              <div class="skeleton h-4 w-2/5"></div>
            </div>
            <div class="skeleton h-4 w-10"></div>
          </div>
          <div class="skeleton mt-2.5 h-3 w-1/2"></div>
          <div class="skeleton mt-2 h-3 w-11/12"></div>
          <div class="skeleton mt-1.5 h-3 w-4/5"></div>
        </div>
      </div>
    </div>
  </div>
</template>
