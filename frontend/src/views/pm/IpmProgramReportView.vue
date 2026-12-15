<script setup lang="ts">
// P1-E1 / NT-12 — Báo cáo chương trình IPM theo điểm EM (COO §2.7, docs/imm-08 06 §P1-E1.1).
import { ref, onMounted, watch } from 'vue'
import { getIpmProgramReport, type IpmProgramReport } from '@/api/imm08'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { BYT_DEVICE_CLASS_LABEL, BYT_DEVICE_CLASS_OPTIONS } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const report = ref<IpmProgramReport | null>(null)
const loading = ref(false)
const loadError = ref('')
const filters = ref({ byt_device_class: '', in_ipm_program: '' })

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const f: Record<string, unknown> = {}
    if (filters.value.byt_device_class) f.byt_device_class = filters.value.byt_device_class
    if (filters.value.in_ipm_program !== '') f.in_ipm_program = Number(filters.value.in_ipm_program)
    report.value = await getIpmProgramReport(f)
  } catch (e) {
    loadError.value = (e as Error).message || 'Không tải được báo cáo chương trình IPM'
  } finally {
    loading.value = false
  }
}

watch(filters, load, { deep: true })
onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="loading && !report"
    :error-message="loadError"
    :is-empty="!report?.rows.length"
    empty-title="Chưa có model nào được duyệt điểm EM"
    @retry="load">
    <template #header>
    <PageHeader
      title="Chương trình IPM"
      subtitle="Model đã có điểm EM được duyệt — chu kỳ đề xuất, chu kỳ duyệt và độ lệch"
      :breadcrumb="[{ label: 'Chấm điểm EM', to: '/pm/em-scorings' }, { label: 'Chương trình IPM' }]"
    />
    </template>
    <template #summary>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4" data-testid="ipm-totals">
        <div class="card p-4"><div class="text-xs text-slate-400">Model đã chấm</div><div class="text-2xl font-bold">{{ report?.totals.models }}</div></div>
        <div class="card p-4"><div class="text-xs text-slate-400">Thuộc IPM</div><div class="text-2xl font-bold text-green-700">{{ report?.totals.in_program }}</div></div>
        <div class="card p-4"><div class="text-xs text-slate-400">Chỉ sửa khi hỏng</div><div class="text-2xl font-bold text-amber-700">{{ report?.totals.repair_only }}</div></div>
        <div class="card p-4"><div class="text-xs text-slate-400">Có chênh lệch chu kỳ</div><div class="text-2xl font-bold">{{ report?.totals.with_deviation }}</div></div>
      </div>
    </template>
    <template #filters>
    <div class="card p-4 mb-4 grid grid-cols-1 md:grid-cols-3 gap-3">
      <select v-model="filters.byt_device_class" class="form-select">
        <option value="">Tất cả loại TTBYT</option>
        <option v-for="c in BYT_DEVICE_CLASS_OPTIONS" :key="c" :value="c">{{ BYT_DEVICE_CLASS_LABEL[c] }}</option>
      </select>
      <select v-model="filters.in_ipm_program" class="form-select">
        <option value="">Mọi chương trình</option>
        <option value="1">Thuộc chương trình IPM</option>
        <option value="0">Chỉ sửa khi hỏng</option>
      </select>
    </div>

    </template>
        <table class="w-full text-sm">
          <thead class="bg-slate-50 text-slate-500 text-xs">
            <tr>
              <th class="px-4 py-3 text-left">Model</th>
              <th class="px-4 py-3 text-left">Loại TTBYT</th>
              <th class="px-4 py-3 text-right">Điểm EM</th>
              <th class="px-4 py-3 text-left">Chương trình</th>
              <th class="px-4 py-3 text-right">Đề xuất (th)</th>
              <th class="px-4 py-3 text-right">Duyệt (th)</th>
              <th class="px-4 py-3 text-right">Lệch (th)</th>
              <th class="px-4 py-3 text-right">Số thiết bị</th>
              <th class="px-4 py-3 text-left">Hiệu lực đến</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in report?.rows || []" :key="r.scoring" class="border-t">
              <td class="px-4 py-3">
                <router-link :to="`/pm/em-scorings/${r.scoring}`" class="text-blue-600 hover:underline">{{ r.model_name || r.device_model }}</router-link>
              </td>
              <td class="px-4 py-3">{{ BYT_DEVICE_CLASS_LABEL[r.byt_device_class] || '—' }}</td>
              <td class="px-4 py-3 text-right font-semibold">{{ r.em_number }}</td>
              <td class="px-4 py-3">{{ r.in_ipm_program ? 'IPM' : 'Chỉ sửa khi hỏng' }}</td>
              <td class="px-4 py-3 text-right">{{ r.suggested_ipm_months || '—' }}</td>
              <td class="px-4 py-3 text-right">{{ r.approved_ipm_months || '—' }}</td>
              <td class="px-4 py-3 text-right" :class="r.deviation_months ? 'text-amber-700 font-semibold' : ''" :title="r.deviation_reason || ''">
                {{ r.deviation_months > 0 ? `+${r.deviation_months}` : r.deviation_months }}
              </td>
              <td class="px-4 py-3 text-right">{{ r.asset_count }}</td>
              <td class="px-4 py-3">{{ r.valid_until ? formatDate(r.valid_until) : '—' }}</td>
            </tr>
          </tbody>
        </table>
  </ListPageShell>
</template>
