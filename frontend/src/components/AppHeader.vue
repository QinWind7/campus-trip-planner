<script setup lang="ts">
import { Compass } from '@lucide/vue'
</script>

<template>
  <header class="sticky top-0 z-40 border-b border-forest-100/80 bg-paper/85 backdrop-blur-xl">
    <div class="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
      <a
        href="#top"
        class="group flex min-w-0 items-center gap-2.5 rounded-xl focus-visible:outline-none"
        aria-label="回到页面顶部"
      >
        <span
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-forest-800 text-sun-300 shadow-sm transition duration-300 group-hover:-rotate-6"
        >
          <Compass class="h-5 w-5" aria-hidden="true" />
        </span>
        <span class="min-w-0">
          <span class="block truncate text-[13px] font-bold leading-tight text-ink sm:text-[15px]">
            大学生穷游旅行规划助手
          </span>
          <span class="hidden text-[10px] font-semibold uppercase tracking-[0.18em] text-ink-faint sm:block">
            Campus Budget Travel
          </span>
        </span>
      </a>

      <div class="flex shrink-0 items-center gap-2">
        <span
          class="inline-flex items-center gap-1.5 rounded-full border border-forest-100 bg-white/70 px-2.5 py-1 text-[11px] font-medium text-ink-soft sm:px-3 sm:text-xs"
        >
          <span class="h-1.5 w-1.5 rounded-full bg-forest-500" aria-hidden="true"></span>
          已收录：8 城
        </span>
        <span
          class="hidden items-center rounded-full bg-forest-800 px-3 py-1 text-[11px] font-semibold text-cream md:inline-flex"
        >
          MVP-1 · RAG + Agent
        </span>
      </div>
    </div>
  </header>
</template>
