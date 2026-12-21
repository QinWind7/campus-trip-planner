<script setup lang="ts">
import { Compass, MapPin, Route, Sparkles, Wallet } from '@lucide/vue'

const barcode = [
  12, 22, 15, 26, 11, 20, 16, 24, 13, 19, 10, 25, 14, 21, 12, 23, 15, 18, 11, 24, 16, 13, 22, 19, 12,
  20, 15, 23, 10, 18,
]
</script>

<template>
  <section class="relative overflow-hidden">
    <div class="pointer-events-none absolute -left-24 top-8 h-64 w-64 rounded-full bg-sun-200/40 blur-3xl"></div>
    <div class="pointer-events-none absolute right-0 top-0 h-72 w-72 rounded-full bg-forest-200/50 blur-3xl"></div>

    <div class="relative mx-auto max-w-6xl px-4 pb-8 pt-10 sm:px-6 sm:pb-10 sm:pt-14 lg:px-8">
      <div class="grid items-center gap-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)]">
        <div>
          <p
            class="inline-flex items-center gap-2 rounded-full border border-forest-200/80 bg-cream/80 px-3.5 py-1.5 text-[11px] font-bold uppercase tracking-[0.16em] text-forest-700"
          >
            <Sparkles class="h-3.5 w-3.5 text-sun-600" aria-hidden="true" />
            Campus Budget Travel · 校园穷游实验室
          </p>

          <h1
            class="mt-5 text-balance font-serif text-[2.05rem] font-bold leading-[1.2] tracking-tight text-ink sm:text-5xl lg:text-[3.35rem]"
          >
            大学生穷游<span class="relative inline-block text-forest-700"
              >旅行规划助手<svg
                class="absolute -bottom-2 left-0 h-2.5 w-full text-sun-400 sm:-bottom-3 sm:h-3"
                viewBox="0 0 240 12"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path
                  d="M3 8.5C55 3 120 2.5 237 7"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="5"
                  stroke-linecap="round"
                />
              </svg></span
            >
          </h1>

          <p class="mt-6 max-w-xl text-[15px] leading-7 text-ink-soft sm:text-base">
            把目的地、天数和预算说清楚，帮你从 <strong class="font-semibold text-ink">8 个城市知识库</strong>里检索并排好<strong class="font-semibold text-ink">免费景点、学生票和平价小吃</strong>，生成一张能直接出发的时间表，连避坑提醒和引用来源也一起带上。
          </p>

          <div class="mt-6 flex flex-wrap gap-2">
            <span class="chip">
              <MapPin class="h-3.5 w-3.5 text-forest-600" aria-hidden="true" />
              已收录 8 城 · 首站合肥
            </span>
            <span class="chip">
              <Wallet class="h-3.5 w-3.5 text-sun-600" aria-hidden="true" />
              500 元玩 2 天
            </span>
            <span class="chip">
              <Route class="h-3.5 w-3.5 text-forest-600" aria-hidden="true" />
              RAG 知识库 + Agent 调度
            </span>
          </div>
        </div>

        <!-- 装饰性预算单：示例数据与 hefei.md 的 500 元预算参考一致 -->
        <div class="relative mx-auto hidden w-full max-w-[360px] lg:block" aria-hidden="true">
          <div
            class="absolute -right-2 -top-3 z-10 rotate-[7deg] rounded-2xl bg-sun-300 px-3.5 py-2 text-xs font-bold text-forest-900 shadow-sun"
          >
            学生价 · 500 元内
          </div>

          <div
            class="relative rotate-[2.5deg] rounded-[26px] border border-forest-100 bg-cream p-6 shadow-lift transition duration-500 hover:rotate-[1deg]"
          >
            <div class="absolute left-1/2 top-0 h-5 w-24 -translate-x-1/2 -translate-y-1/2 -rotate-2 rounded-sm bg-sun-200/80"></div>

            <div class="flex items-start justify-between gap-4">
              <div>
                <p class="eyebrow text-forest-500">Weekend Escape</p>
                <h2 class="mt-1.5 font-serif text-xl font-bold text-ink">周末出走预算单</h2>
                <p class="mt-1 text-xs text-ink-faint">合肥 · 2 天 1 晚 · 人均</p>
              </div>
              <div class="flex h-11 w-11 items-center justify-center rounded-2xl bg-forest-800 text-sun-300">
                <Compass class="h-5 w-5" />
              </div>
            </div>

            <div class="my-5 border-t border-dashed border-forest-200"></div>

            <ul class="space-y-3 text-sm">
              <li class="flex items-center justify-between gap-3">
                <span class="flex items-center gap-2 text-ink-soft">
                  <span class="h-1.5 w-1.5 rounded-full bg-forest-400"></span>景点门票（学生半价）
                </span>
                <span class="font-semibold tabular-nums text-ink">¥10</span>
              </li>
              <li class="flex items-center justify-between gap-3">
                <span class="flex items-center gap-2 text-ink-soft">
                  <span class="h-1.5 w-1.5 rounded-full bg-sun-400"></span>两天餐饮与夜市小吃
                </span>
                <span class="font-semibold tabular-nums text-ink">¥130</span>
              </li>
              <li class="flex items-center justify-between gap-3">
                <span class="flex items-center gap-2 text-ink-soft">
                  <span class="h-1.5 w-1.5 rounded-full bg-forest-400"></span>市内地铁公交与骑行
                </span>
                <span class="font-semibold tabular-nums text-ink">¥30</span>
              </li>
              <li class="flex items-center justify-between gap-3">
                <span class="flex items-center gap-2 text-ink-soft">
                  <span class="h-1.5 w-1.5 rounded-full bg-coral-400"></span>青旅床位 1 晚
                </span>
                <span class="font-semibold tabular-nums text-ink">¥105</span>
              </li>
              <li class="flex items-center justify-between gap-3">
                <span class="flex items-center gap-2 text-ink-soft">
                  <span class="h-1.5 w-1.5 rounded-full bg-forest-300"></span>城际往返预留
                </span>
                <span class="font-semibold tabular-nums text-ink">¥120</span>
              </li>
            </ul>

            <div class="my-5 border-t border-dashed border-forest-200"></div>

            <div class="flex items-end justify-between gap-4">
              <div>
                <p class="text-xs font-medium text-ink-soft">全程参考合计</p>
                <p class="mt-1 text-xs text-ink-faint">留 105 元机动，不超 500 元</p>
              </div>
              <p class="font-serif text-4xl font-bold tracking-tight text-forest-800">¥395</p>
            </div>

            <div class="mt-5 flex items-center justify-between gap-4">
              <div class="flex h-7 flex-1 items-end gap-[3px] opacity-30">
                <span
                  v-for="(height, index) in barcode"
                  :key="index"
                  class="block w-[3px] rounded-sm bg-forest-900"
                  :style="{ height: `${height}px` }"
                ></span>
              </div>
              <span class="shrink-0 text-[10px] font-semibold tracking-[0.18em] text-ink-faint">
                HEFEI · 2D1N
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
