<script setup lang="ts">
import { computed } from 'vue'
import { FileText, Sparkles } from '@lucide/vue'

import type { AgentTraceStep } from '../types/plan'

const props = withDefaults(
  defineProps<{
    steps: AgentTraceStep[]
    title?: string
    subtitle?: string
    defaultOpen?: boolean
    compact?: boolean
  }>(),
  {
    title: 'Agent 调用轨迹',
    subtitle: '',
    defaultOpen: false,
    compact: false,
  },
)

const ACTION_META: Record<string, { label: string; className: string }> = {
  intent: { label: '意图识别', className: 'bg-forest-100 text-forest-700' },
  decompose: { label: '需求拆解', className: 'bg-sun-100 text-sun-700' },
  tool: { label: '工具调用', className: 'bg-[#e9edf7] text-[#4d5d90]' },
  llm: { label: '大模型生成', className: 'bg-coral-50 text-coral-600' },
  validate: { label: '校验合并', className: 'bg-forest-50 text-forest-700' },
  complete: { label: '完成', className: 'bg-forest-800 text-cream' },
}

function actionLabel(action: string): string {
  return ACTION_META[action]?.label ?? action
}

function actionClass(action: string): string {
  return ACTION_META[action]?.className ?? 'bg-forest-50 text-forest-700'
}

const toolsUsed = computed(() => {
  const seen: string[] = []
  for (const step of props.steps) {
    if (step.tool && !seen.includes(step.tool)) seen.push(step.tool)
  }
  return seen
})

function formatInput(input?: Record<string, unknown>): string {
  if (!input) return ''
  const entries = Object.entries(input).filter(([, value]) => {
    if (value === null || value === undefined || value === '') return false
    if (Array.isArray(value) && value.length === 0) return false
    return true
  })
  if (entries.length === 0) return ''
  return entries
    .map(([key, value]) => `${key}=${typeof value === 'string' ? value : JSON.stringify(value)}`)
    .join(' · ')
}
</script>

<template>
  <details
    v-if="steps.length > 0"
    :open="defaultOpen"
    class="group rounded-[24px] border border-forest-100/90 bg-white/70 shadow-card backdrop-blur-sm"
  >
    <summary
      class="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 px-4 py-3.5 sm:px-5 [&::-webkit-details-marker]:hidden"
    >
      <span class="flex min-w-0 items-center gap-2.5">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-forest-800 text-sun-300">
          <Sparkles class="h-4 w-4" aria-hidden="true" />
        </span>
        <span class="min-w-0">
          <span class="flex flex-wrap items-center gap-2">
            <span class="font-serif text-base font-bold text-ink">{{ title }}</span>
            <span
              class="rounded-full bg-forest-50 px-2 py-0.5 text-[11px] font-semibold text-forest-700"
            >
              {{ steps.length }} 步
            </span>
          </span>
          <span v-if="subtitle" class="mt-0.5 block truncate text-[11px] text-ink-faint">
            {{ subtitle }}
          </span>
        </span>
      </span>

      <span class="flex shrink-0 items-center gap-2 text-[11px] font-medium text-ink-faint">
        <span v-if="toolsUsed.length > 0" class="hidden max-w-[260px] truncate sm:inline">
          工具：{{ toolsUsed.join(' → ') }}
        </span>
        <span class="inline-flex items-center gap-1 rounded-full border border-forest-100 bg-cream px-2.5 py-1 text-ink-soft transition group-open:bg-forest-50">
          <span class="group-open:hidden">展开</span>
          <span class="hidden group-open:inline">收起</span>
          <svg
            class="h-3 w-3 transition-transform duration-200 group-open:rotate-180"
            viewBox="0 0 12 12"
            fill="none"
            aria-hidden="true"
          >
            <path d="M2.5 4.5 6 8l3.5-3.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
      </span>
    </summary>

    <div class="border-t border-dashed border-forest-100 px-4 pb-4 pt-4 sm:px-5">
      <ol class="space-y-3">
        <li
          v-for="step in steps"
          :key="step.step"
          class="flex gap-3"
        >
          <span
            class="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-forest-50 text-[11px] font-bold tabular-nums text-forest-700"
          >
            {{ step.step }}
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span
                class="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold"
                :class="actionClass(step.action)"
              >
                {{ actionLabel(step.action) }}
              </span>
              <code
                v-if="step.tool"
                class="rounded-md bg-cream px-1.5 py-0.5 font-mono text-[11px] text-forest-700"
              >
                {{ step.tool }}
              </code>
            </div>
            <p class="mt-1.5 break-words text-[13px] leading-relaxed text-ink-soft">
              {{ step.detail }}
            </p>
            <p
              v-if="formatInput(step.input)"
              class="mt-1 break-all font-mono text-[11px] leading-relaxed text-ink-faint"
            >
              {{ formatInput(step.input) }}
            </p>

            <ul
              v-if="step.snippets && step.snippets.length > 0 && !compact"
              class="mt-2 space-y-1.5"
            >
              <li
                v-for="(snippet, snippetIndex) in step.snippets"
                :key="`${step.step}-${snippetIndex}`"
                class="rounded-xl border border-forest-100/80 bg-cream/80 px-3 py-2"
              >
                <div class="flex flex-wrap items-center justify-between gap-1.5">
                  <span class="inline-flex items-center gap-1.5 text-[11px] font-semibold text-forest-700">
                    <FileText class="h-3.5 w-3.5" aria-hidden="true" />
                    {{ snippet.source_doc }} · {{ snippet.section }}
                  </span>
                  <span class="font-mono text-[10px] text-ink-faint">
                    相关度 {{ snippet.score.toFixed(2) }}
                  </span>
                </div>
                <p class="mt-1 text-xs leading-relaxed text-ink-soft">
                  {{ snippet.excerpt }}
                </p>
              </li>
            </ul>
          </div>
        </li>
      </ol>
    </div>
  </details>
</template>
