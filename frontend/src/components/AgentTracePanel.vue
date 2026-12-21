<script setup lang="ts">
import { computed } from 'vue'
import { ChevronDown, FileText } from '@lucide/vue'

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
  intent: { label: '意图识别', className: 'bg-brand-50 text-brand-700' },
  decompose: { label: '需求拆解', className: 'bg-sky-50 text-sky-700' },
  tool: { label: '工具调用', className: 'bg-slate-100 text-slate-600' },
  llm: { label: '大模型生成', className: 'bg-amber-50 text-amber-700' },
  validate: { label: '校验合并', className: 'bg-success-50 text-success-700' },
  complete: { label: '完成', className: 'bg-brand-600 text-white' },
  security: { label: '安全拦截', className: 'bg-danger-50 text-danger-700' },
}

function actionLabel(action: string): string {
  return ACTION_META[action]?.label ?? action
}

function actionClass(action: string): string {
  return ACTION_META[action]?.className ?? 'bg-slate-100 text-slate-600'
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
    class="group rounded-2xl border border-line bg-white"
  >
    <summary
      class="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 [&::-webkit-details-marker]:hidden"
    >
      <span class="flex min-w-0 items-center gap-2 text-xs text-ink-soft">
        <span class="font-medium text-ink">{{ title }}</span>
        <span class="rounded-full bg-canvas px-2 py-0.5 text-[11px] tabular-nums text-ink-faint">{{ steps.length }} 步</span>
        <span v-if="subtitle" class="hidden truncate text-[11px] text-ink-faint sm:inline">{{ subtitle }}</span>
      </span>
      <span class="flex shrink-0 items-center gap-1 text-[11px] font-medium text-ink-faint transition group-open:text-brand-700">
        <span class="group-open:hidden">展开</span>
        <span class="hidden group-open:inline">收起</span>
        <ChevronDown class="h-3.5 w-3.5 transition-transform duration-200 group-open:rotate-180" aria-hidden="true" />
      </span>
    </summary>

    <div class="border-t border-line px-4 pb-4 pt-3.5">
      <p v-if="toolsUsed.length > 0 && !compact" class="mb-3 text-[11px] text-ink-faint">
        工具：{{ toolsUsed.join(' → ') }}
      </p>
      <ol class="space-y-3">
        <li v-for="step in steps" :key="step.step" class="flex gap-2.5">
          <span
            class="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-canvas text-[11px] font-semibold tabular-nums text-ink-soft"
          >
            {{ step.step }}
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="pill !px-2 !py-0.5 text-[11px]" :class="actionClass(step.action)">
                {{ actionLabel(step.action) }}
              </span>
              <code v-if="step.tool" class="rounded bg-canvas px-1.5 py-0.5 font-mono text-[11px] text-ink-soft">
                {{ step.tool }}
              </code>
            </div>
            <p class="mt-1 break-words text-xs leading-relaxed text-ink-soft">{{ step.detail }}</p>
            <p
              v-if="formatInput(step.input)"
              class="mt-1 break-all font-mono text-[11px] leading-relaxed text-ink-faint"
            >
              {{ formatInput(step.input) }}
            </p>

            <ul v-if="step.snippets && step.snippets.length > 0 && !compact" class="mt-2 space-y-1.5">
              <li
                v-for="(snippet, snippetIndex) in step.snippets"
                :key="`${step.step}-${snippetIndex}`"
                class="rounded-lg border border-line bg-canvas px-2.5 py-2"
              >
                <div class="flex flex-wrap items-center justify-between gap-1.5">
                  <span class="inline-flex items-center gap-1 text-[11px] font-medium text-ink-soft">
                    <FileText class="h-3 w-3" aria-hidden="true" />
                    {{ snippet.source_doc }} · {{ snippet.section }}
                  </span>
                  <span class="font-mono text-[10px] text-ink-faint">相关度 {{ snippet.score.toFixed(2) }}</span>
                </div>
                <p class="mt-1 text-[11px] leading-relaxed text-ink-soft">{{ snippet.excerpt }}</p>
              </li>
            </ul>
          </div>
        </li>
      </ol>
    </div>
  </details>
</template>
