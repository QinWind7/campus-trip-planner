<script setup lang="ts">
import { ArrowRight, Clock, Sparkles } from '@lucide/vue'

const emit = defineEmits<{
  (event: 'quick-start'): void
}>()
</script>

<template>
  <section class="surface-card relative overflow-hidden p-6 sm:p-8 lg:p-9">
    <div class="pointer-events-none absolute -right-16 -top-20 h-52 w-52 rounded-full bg-sun-200/40 blur-2xl"></div>
    <div class="pointer-events-none absolute -bottom-20 -left-16 h-52 w-52 rounded-full bg-forest-100/80 blur-2xl"></div>

    <div class="relative grid items-center gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.92fr)] lg:gap-8">
      <div>
        <p class="eyebrow text-forest-500">Start Here</p>
        <h2 class="mt-2 font-serif text-2xl font-bold leading-tight text-ink sm:text-[28px]">
          下一站，去哪里穷游？
        </h2>
        <p class="mt-3 max-w-md text-sm leading-7 text-ink-soft">
          填好左边的目的地、天数和预算，或者直接点一下，先看看一份 2 天 1 晚的合肥学生穷游方案长什么样。目的地支持合肥、南京、武汉、杭州、苏州、郑州、徐州、洛阳 8 个城市。
        </p>

        <button
          type="button"
          class="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-sun-300 px-5 py-3.5 text-sm font-bold text-forest-900 shadow-sun transition duration-200 hover:-translate-y-0.5 hover:bg-sun-400 active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
          @click="emit('quick-start')"
        >
          <Sparkles class="h-4 w-4" aria-hidden="true" />
          一键生成「合肥2天学生穷游」
          <ArrowRight class="h-4 w-4" aria-hidden="true" />
        </button>

        <p class="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-ink-faint">
          <span class="inline-flex items-center gap-1.5">
            <Clock class="h-3.5 w-3.5" aria-hidden="true" />
            约 10-30 秒生成
          </span>
          <span aria-hidden="true">·</span>
          <span>6 个时段卡片</span>
          <span aria-hidden="true">·</span>
          <span>含学生优惠与避坑提示</span>
        </p>
      </div>

      <div class="relative mx-auto w-full max-w-[400px]">
        <svg
          viewBox="0 0 420 260"
          class="h-auto w-full"
          role="img"
          aria-label="一张画着合肥穷游路线的校园手账地图插画"
        >
          <circle cx="332" cy="56" r="36" fill="#ffe38c" />
          <circle
            cx="332"
            cy="56"
            r="50"
            fill="none"
            stroke="#f7bd3a"
            stroke-opacity=".4"
            stroke-width="2"
            stroke-dasharray="4 8"
          />
          <path d="M40 208c28-68 94-114 178-114 72 0 132 36 162 98v46H40z" fill="#dfece2" />
          <path
            d="M32 132c16-22 34-26 50-12 12 11 4 26-8 24-10-2-8-14 2-14"
            fill="none"
            stroke="#9dc0a6"
            stroke-width="3"
            stroke-linecap="round"
            opacity=".8"
          />

          <g transform="rotate(-5 210 128)">
            <rect x="64" y="44" width="292" height="174" rx="22" fill="#fffcf5" stroke="#c5dbc9" stroke-width="2" />
            <path d="M191 45v172M260 45v172" stroke="#e1ede3" stroke-width="1.5" stroke-dasharray="5 6" />
            <path
              d="M98 186c34-10 42-70 88-74 44-4 50 44 86 28 20-9 28-36 42-50"
              fill="none"
              stroke="#4f825f"
              stroke-width="3.5"
              stroke-linecap="round"
              stroke-dasharray="2 9"
            />
            <circle cx="98" cy="186" r="9" fill="#ffd25a" stroke="#21382b" stroke-width="3" />
            <circle cx="186" cy="112" r="9" fill="#ef9478" stroke="#21382b" stroke-width="3" />
            <g transform="translate(300 70)">
              <path
                d="M0 22C0 10 9 2 20 2s20 8 20 20c0 14-20 30-20 30S0 36 0 22z"
                fill="#2f533d"
              />
              <circle cx="20" cy="21" r="7" fill="#fffcf5" />
            </g>
            <path d="M82 72h62M82 86h36" stroke="#c5dbc9" stroke-width="4" stroke-linecap="round" />
            <rect x="276" y="176" width="56" height="8" rx="4" fill="#ffe38c" />
            <rect x="276" y="190" width="34" height="8" rx="4" fill="#e1ede3" />
          </g>
        </svg>

        <span
          class="absolute left-0 top-2 -rotate-[5deg] rounded-full border border-forest-100 bg-white px-3 py-1.5 text-[11px] font-semibold text-forest-700 shadow-card sm:left-2 sm:text-xs"
        >
          免费景点优先
        </span>
        <span
          class="absolute right-0 top-12 rotate-[5deg] rounded-full border border-sun-200 bg-sun-50 px-3 py-1.5 text-[11px] font-semibold text-sun-700 shadow-card sm:right-1 sm:text-xs"
        >
          学生票半价
        </span>
        <span
          class="absolute bottom-0 left-3 rotate-[3deg] rounded-full border border-forest-100 bg-white px-3 py-1.5 text-[11px] font-semibold text-ink shadow-card sm:left-8 sm:text-xs"
        >
          2 天人均 ¥170 起
        </span>
      </div>
    </div>
  </section>
</template>
