<script setup lang="ts">
import { computed, type Component } from 'vue'

const props = withDefaults(
  defineProps<{
    icon: Component
    label: string
    text: string
    tone?: 'neutral' | 'green' | 'amber'
  }>(),
  { tone: 'neutral' },
)

const toneClass = computed(
  () =>
    ({
      neutral: 'bg-forest-50/70 text-ink-soft',
      green: 'bg-forest-50 text-forest-900/80',
      amber: 'bg-sun-50 text-[#6a4e17]',
    })[props.tone],
)

const iconClass = computed(
  () =>
    ({
      neutral: 'text-forest-500',
      green: 'text-forest-600',
      amber: 'text-sun-600',
    })[props.tone],
)

const labelClass = computed(
  () =>
    ({
      neutral: 'text-ink',
      green: 'text-forest-800',
      amber: 'text-sun-700',
    })[props.tone],
)
</script>

<template>
  <div
    class="flex gap-2.5 rounded-xl px-3 py-2.5 text-[13px] leading-relaxed sm:text-sm"
    :class="toneClass"
  >
    <component :is="icon" class="mt-0.5 h-4 w-4 shrink-0" :class="iconClass" aria-hidden="true" />
    <p class="min-w-0">
      <span class="font-semibold" :class="labelClass">{{ label }}：</span>
      <span>{{ text }}</span>
    </p>
  </div>
</template>
