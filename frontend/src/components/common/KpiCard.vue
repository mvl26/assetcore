<script setup lang="ts">
// KpiCard — shared KPI tile, design-system spec §3 + Dashboard.jsx
// - Manrope 30px bold, -0.02em tracking
// - 13px slate-600 label
// - 12px trend in semantic color
import { computed } from 'vue'

type ToneName = 'primary' | 'success' | 'warning' | 'danger' | 'neutral' | 'info'

const props = withDefaults(defineProps<{
  label: string
  value: string | number
  trend?: string
  color?: ToneName
}>(), {
  color: 'primary',
})

const TONE: Record<ToneName, { trend: string }> = {
  primary: { trend: '#1d4ed8' },
  info:    { trend: '#1d4ed8' },
  success: { trend: '#059669' },
  warning: { trend: '#d97706' },
  danger:  { trend: '#dc2626' },
  neutral: { trend: '#475569' },
}

const tone = computed(() => TONE[props.color])
</script>

<template>
  <div
    class="kpi-tile bg-white border border-slate-200 rounded-card p-4"
  >
    <div class="kpi-label text-[13px] font-semibold text-slate-600">{{ label }}</div>
    <div
      class="kpi-value font-display font-bold text-[30px] leading-none mt-1.5 tracking-[-0.02em] text-slate-900"
    >
{{ value }}
</div>
    <div
      v-if="trend"
      class="kpi-trend text-xs font-medium mt-1.5"
      :style="{ color: tone.trend }"
    >
{{ trend }}
</div>
  </div>
</template>
