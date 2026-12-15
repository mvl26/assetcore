<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b — tab «Khối lượng»: cam kết so với đã dùng + ghi khối lượng theo tháng
// (P-06, BR-03-24). Presentational: phát `record` cho view gọi store.
import { computed, ref } from 'vue'
import { formatPercent } from '@/utils/formatters'
import type { PlacedVolumeLine, PlacedVolumeSummary } from '@/types/imm03'

const props = defineProps<{
  log: PlacedVolumeLine[]
  summary: PlacedVolumeSummary
  uom?: string | null
  canRecord: boolean
  busy?: boolean
}>()
const emit = defineEmits<{ (e: 'record', period: string, used: number, note: string): void }>()

const period = ref(new Date().toISOString().slice(0, 7))
const used = ref<number | null>(null)
const note = ref('')

const usedPct = computed(() => {
  const c = props.summary.committed_volume
  return c > 0 ? Math.round(Math.min(100, (props.summary.used_volume / c) * 100) * 10) / 10 : 0
})
const expectedPct = computed(() => Math.round(Math.min(100, props.summary.elapsed_ratio * 100) * 10) / 10)
const fmt = (v: number) => new Intl.NumberFormat('vi-VN').format(v)

function submit(): void {
  if (used.value === null || used.value < 0 || !period.value) return
  emit('record', period.value, Number(used.value), note.value)
  used.value = null
  note.value = ''
}
</script>

<template>
  <section class="card p-4" data-testid="placed-volume-tab">
    <div v-if="props.summary.committed_volume > 0" class="mb-4">
      <div class="mb-1 flex justify-between text-sm">
        <span>Đã dùng {{ fmt(props.summary.used_volume) }} / cam kết {{ fmt(props.summary.committed_volume) }} {{ props.uom || '' }}</span>
        <span
v-if="props.summary.deviation_pct !== null"
          :class="Math.abs(props.summary.deviation_pct) > 20 ? 'font-medium text-amber-700' : 'text-slate-500'">
          Lệch so với tiến độ thời gian: {{ props.summary.deviation_pct > 0 ? '+' : '' }}{{ props.summary.deviation_pct }}%
        </span>
      </div>
      <div
class="relative h-3 rounded bg-slate-100" role="img"
        :aria-label="`Đã dùng ${formatPercent(usedPct)} khối lượng cam kết; thời gian hợp đồng đã qua ${formatPercent(expectedPct)}`">
        <div class="h-3 rounded bg-emerald-500" :style="{ width: `${usedPct}%` }" />
        <div class="absolute top-0 h-3 w-0.5 bg-slate-700" :style="{ left: `${expectedPct}%` }" />
      </div>
      <p class="mt-1 text-xs text-slate-500">Vạch đậm: mức dự kiến theo thời gian hợp đồng đã qua ({{ formatPercent(expectedPct) }}).</p>
    </div>
    <p v-else class="mb-4 text-sm text-slate-500">Hợp đồng không khai khối lượng cam kết.</p>

    <div v-if="props.canRecord" class="mb-3 flex flex-wrap items-end gap-2">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tháng</span>
        <input v-model="period" type="month" class="form-input" aria-label="Tháng ghi khối lượng" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Khối lượng đã dùng</span>
        <input v-model.number="used" type="number" min="0" class="form-input w-36 text-right" aria-label="Khối lượng đã dùng" />
      </label>
      <label class="min-w-48 flex-1 text-sm">
        <span class="block text-xs text-slate-500">Ghi chú</span>
        <input v-model="note" class="form-input w-full" aria-label="Ghi chú khối lượng" />
      </label>
      <button class="btn-primary text-sm" :disabled="used === null || props.busy" @click="submit">Ghi khối lượng</button>
    </div>

    <p v-if="!props.log.length" class="text-sm text-slate-500">Chưa ghi khối lượng tháng nào.</p>
    <table v-else class="data-table">
      <thead><tr><th>Tháng</th><th class="num">Đã dùng</th><th>Ghi chú</th></tr></thead>
      <tbody>
        <tr v-for="r in props.log" :key="r.period">
          <td>{{ r.period }}</td>
          <td class="num">{{ fmt(r.used_volume) }}</td>
          <td>{{ r.note || '—' }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
