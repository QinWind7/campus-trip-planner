<script setup lang="ts">
import type { Component } from 'vue'
import { AlertTriangle, Bus, GraduationCap, Landmark, Lock, Search, Utensils } from '@lucide/vue'

interface Topic {
  label: string
  icon: Component
}

const topics: Topic[] = [
  { label: '免费景点', icon: Landmark },
  { label: '学生优惠', icon: GraduationCap },
  { label: '夜市小吃', icon: Utensils },
  { label: '公交地铁', icon: Bus },
  { label: '避坑提醒', icon: AlertTriangle },
]
</script>

<template>
  <section
    class="rounded-[26px] border border-dashed border-forest-200 bg-white/55 p-5 sm:p-6"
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
            下一步 · P0 场景 2
          </span>
        </div>
        <p class="mt-1.5 max-w-xl text-sm leading-relaxed text-ink-soft">
          后面可以按景点名或关键词，直接查合肥的免费景点、学生优惠、美食和交通。本版本先占位，不发起查询请求。
        </p>
      </div>
    </div>

    <div
      class="mt-4 flex items-center gap-2.5 rounded-2xl border border-forest-100 bg-cream px-4 py-3 text-sm text-ink-faint"
      aria-disabled="true"
    >
      <Search class="h-4 w-4 shrink-0 text-ink-faint/80" aria-hidden="true" />
      <span class="min-w-0 flex-1 truncate">
        搜索景点或美食，例如：包公园、官亭路、室内免费展馆…
      </span>
      <span
        class="inline-flex shrink-0 items-center gap-1 rounded-full bg-forest-50 px-2.5 py-1 text-[11px] font-semibold text-forest-700"
      >
        <Lock class="h-3 w-3" aria-hidden="true" />
        即将开放
      </span>
    </div>

    <div class="mt-4 flex flex-wrap gap-2">
      <span
        v-for="topic in topics"
        :key="topic.label"
        class="inline-flex cursor-default items-center gap-1.5 rounded-full border border-forest-100 bg-white/70 px-3 py-1.5 text-xs text-ink-soft"
      >
        <component :is="topic.icon" class="h-3.5 w-3.5 text-forest-600" aria-hidden="true" />
        {{ topic.label }}
      </span>
    </div>
  </section>
</template>
