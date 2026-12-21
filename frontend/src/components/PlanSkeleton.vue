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
  <div class="space-y-6" role="status" aria-live="polite" aria-label="正在生成行程">
    <div class="flex items-center gap-2.5 px-1 text-sm font-medium text-ink-soft">
      <span class="flex h-8 w-8 items-center justify-center rounded-full bg-forest-100 text-forest-700">
        <Loader2 class="h-4 w-4 animate-spin" aria-hidden="true" />
      </span>
      <span>正在检索{{ city }}知识库并生成行程，通常需要 10-30 秒，马上就好…</span>
    </div>

    <!-- 总览骨架 -->
    <div class="relative overflow-hidden rounded-[28px] bg-forest-900 p-5 sm:p-7 lg:p-8">
      <div class="flex items-center justify-between gap-4">
        <div class="skeleton skeleton-on-dark h-5 w-24"></div>
        <div class="skeleton skeleton-on-dark h-5 w-28"></div>
      </div>
      <div class="skeleton skeleton-on-dark mt-5 h-7 w-3/5"></div>
      <div class="skeleton skeleton-on-dark mt-4 h-3.5 w-full"></div>
      <div class="skeleton skeleton-on-dark mt-2.5 h-3.5 w-4/5"></div>

      <div class="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div
          v-for="item in 4"
          :key="item"
          class="rounded-2xl border border-white/10 bg-white/[0.06] px-4 py-3.5"
        >
          <div class="skeleton skeleton-on-dark h-3 w-12"></div>
          <div class="skeleton skeleton-on-dark mt-3 h-7 w-20"></div>
        </div>
      </div>

      <div class="skeleton skeleton-on-dark mt-6 h-2 w-full"></div>

      <div class="mt-5 rounded-2xl border border-white/10 bg-white/[0.06] p-4">
        <div class="flex items-start gap-3">
          <div class="skeleton skeleton-on-dark h-9 w-9 shrink-0 skeleton-rounded"></div>
          <div class="flex-1">
            <div class="skeleton skeleton-on-dark h-3.5 w-20"></div>
            <div class="skeleton skeleton-on-dark mt-2.5 h-3 w-full"></div>
            <div class="skeleton skeleton-on-dark mt-2 h-3 w-3/4"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- 迭代区占位 -->
    <div class="rounded-[26px] border border-sun-200/70 bg-sun-50/60 p-5 sm:p-6">
      <div class="flex items-start gap-3">
        <div class="skeleton h-10 w-10 shrink-0 skeleton-rounded"></div>
        <div class="flex-1">
          <div class="skeleton h-4 w-40"></div>
          <div class="skeleton mt-2.5 h-3 w-11/12"></div>
          <div class="mt-4 flex flex-col gap-2.5 sm:flex-row">
            <div class="skeleton skeleton-rounded h-11 flex-1"></div>
            <div class="skeleton skeleton-rounded h-11 w-full sm:w-28"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- 每日行程骨架 -->
    <div
      v-for="day in 2"
      :key="day"
      class="rounded-[26px] border border-forest-100/90 bg-white/70 p-4 sm:p-6"
    >
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <div class="skeleton h-11 w-11 skeleton-rounded"></div>
          <div>
            <div class="skeleton h-4 w-36"></div>
            <div class="skeleton mt-2 h-3 w-24"></div>
          </div>
        </div>
        <div class="skeleton h-8 w-28 skeleton-rounded"></div>
      </div>

      <div class="mt-6 space-y-5">
        <div v-for="period in 3" :key="period" class="flex gap-3 sm:gap-4">
          <div class="flex w-9 shrink-0 justify-center sm:w-10">
            <div class="skeleton h-9 w-9 sm:h-10 sm:w-10"></div>
          </div>
          <div class="min-w-0 flex-1 rounded-2xl border border-forest-100/80 bg-cream p-4 sm:p-5">
            <div class="flex flex-wrap items-start justify-between gap-3">
              <div class="min-w-0 flex-1 basis-[200px]">
                <div class="skeleton h-5 w-14 skeleton-rounded"></div>
                <div class="skeleton mt-3 h-4 w-4/5"></div>
                <div class="skeleton mt-2.5 h-3 w-1/2"></div>
              </div>
              <div class="skeleton h-9 w-20 skeleton-rounded"></div>
            </div>
            <div class="mt-4 space-y-2.5">
              <div class="skeleton skeleton-rounded h-9 w-full"></div>
              <div class="skeleton skeleton-rounded h-10 w-full"></div>
              <div class="skeleton skeleton-rounded h-10 w-11/12"></div>
            </div>
            <div class="mt-4 flex items-center justify-between gap-3 border-t border-dashed border-forest-100 pt-3">
              <div class="skeleton h-5 w-28 skeleton-rounded"></div>
              <div class="skeleton h-3 w-24"></div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
