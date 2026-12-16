<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-04 (BC-09, COO §6.7) — «Chi phí vòng đời thiết bị»: nhóm theo thiết bị / model / khoa,
// cột theo loại chi phí, tỷ lệ chi phí vận hành, bảo trì / nguyên giá; xuất CSV.
import { computed, onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import PageHeader from '@/components/common/PageHeader.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import DateInput from '@/components/common/DateInput.vue'
import { formatCurrency } from '@/utils/formatters'
import { toCsv } from '@/utils/csv'

const store = useFinanceStore()
const groupBy = ref<'asset' | 'device_model' | 'department'>('asset')
const department = ref('')
const fromDate = ref('')
const toDate = ref('')
const GROUPS = [
  { value: 'asset', label: 'Thiết bị' },
  { value: 'device_model', label: 'Model' },
  { value: 'department', label: 'Khoa' },
] as const

/** Chỉ hiện cột loại chi phí có số liệu (bảng 12 cột rỗng khó đọc). */
const columns = computed(() => {
  const r = store.report
  if (!r) return []
  return r.cost_types.filter(t => r.rows.some(x => x.by_cost_type[t]))
})

function load(): Promise<void> {
  return store.fetchTcoReport({ group_by: groupBy.value, department: department.value,
    from_date: fromDate.value, to_date: toDate.value })
}

function exportCsv(): void {
  const r = store.report
  if (!r) return
  const groupLabel = GROUPS.find(g => g.value === groupBy.value)?.label ?? ''
  const head = [groupLabel, 'Nguyên giá', ...columns.value, 'Tổng chi phí', 'Chi phí vận hành, bảo trì / nguyên giá (%)',
    'Tổng chi phí sở hữu 5 năm (ước tính)', 'Chênh lệch thực tế - ước tính']
  const rows = r.rows.map(x => [x.label || x.key || '(không xác định)', x.gross,
    ...columns.value.map(t => x.by_cost_type[t] ?? 0), x.total, x.cosr_pct ?? '',
    x.tco_5y_estimate ?? '', x.tco_5y_gap ?? ''])
  const csv = toCsv([head, ...rows])
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `chi-phi-vong-doi-${new Date().toISOString().slice(0, 10)}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div class="page-container">
    <PageHeader
      title="Chi phí vòng đời thiết bị"
      subtitle="Tổng chi phí sở hữu theo loại chi phí — chỉ gồm chi phí bệnh viện chịu, đã ghi sổ.">
      <template #actions>
        <button class="btn-ghost text-sm" :disabled="!store.report?.rows.length" @click="exportCsv">Xuất Excel (.csv)</button>
      </template>
    </PageHeader>

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Nhóm theo</span>
        <select v-model="groupBy" class="form-input" aria-label="Nhóm báo cáo theo">
          <option v-for="g in GROUPS" :key="g.value" :value="g.value">{{ g.label }}</option>
        </select>
      </label>
      <label class="min-w-48 text-sm">
        <span class="block text-xs text-slate-500">Khoa</span>
        <SmartSelect id="tco-report-department" v-model="department" doctype="AC Department" placeholder="Tất cả" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Từ ngày</span>
        <DateInput v-model="fromDate" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Đến ngày</span>
        <DateInput v-model="toDate" />
      </label>
      <button class="btn-secondary text-sm" type="submit">Xem báo cáo</button>
    </form>

    <SkeletonLoader v-if="store.reportLoading" variant="table" :rows="6" />
    <div v-else-if="store.error" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.error }}
      <button class="ml-2 underline" @click="load">Thử lại</button>
    </div>
    <div v-else-if="!store.report?.rows.length" class="rounded border border-dashed p-6 text-center text-sm text-slate-500">
      Chưa có chi phí nào được ghi nhận theo bộ lọc.
    </div>
    <div v-else class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>{{ GROUPS.find(g => g.value === store.report?.group_by)?.label }}</th>
            <th class="num">Nguyên giá</th>
            <th v-for="c in columns" :key="c" class="num">{{ c }}</th>
            <th class="num">Tổng chi phí</th>
            <th class="num">Vận hành, bảo trì / nguyên giá</th>
            <th class="num" title="Tổng chi phí sở hữu 5 năm ước tính lúc đề xuất nhu cầu, so với chi phí thực tế của các thiết bị có ước tính">Tổng chi phí sở hữu 5 năm (ước tính)</th>
            <th class="num">Chênh lệch thực tế − ước tính</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in store.report.rows" :key="r.key">
            <td>
              <router-link v-if="store.report.group_by === 'asset' && r.key" :to="{ name: 'AssetDetail', params: { id: r.key } }" class="text-emerald-700 hover:underline">
                {{ r.label || r.key }}
              </router-link>
              <span v-else>{{ r.label || '(không xác định)' }}</span>
            </td>
            <td class="num">{{ formatCurrency(r.gross) }}</td>
            <td v-for="c in columns" :key="c" class="num">{{ r.by_cost_type[c] ? formatCurrency(r.by_cost_type[c]) : '—' }}</td>
            <td class="num font-medium">{{ formatCurrency(r.total) }}</td>
            <td class="num">{{ r.cosr_pct === null ? '—' : `${r.cosr_pct}%` }}</td>
            <td class="num" data-testid="tco5y-estimate">
              <template v-if="r.tco_5y_estimate">
                {{ formatCurrency(r.tco_5y_estimate) }}
                <span v-if="r.asset_count && r.tco_5y_asset_count !== r.asset_count" class="block text-xs text-slate-500">
                  {{ r.tco_5y_asset_count }}/{{ r.asset_count }} thiết bị có ước tính
                </span>
              </template>
              <span v-else>—</span>
            </td>
            <td class="num" data-testid="tco5y-gap" :class="(r.tco_5y_gap ?? 0) > 0 ? 'text-red-700' : ''">
              {{ r.tco_5y_gap === null || r.tco_5y_gap === undefined ? '—' : formatCurrency(r.tco_5y_gap) }}
            </td>
          </tr>
        </tbody>
        <tfoot>
          <tr class="font-semibold">
            <td>Tổng</td>
            <td class="num">{{ formatCurrency(store.report.totals.gross) }}</td>
            <td v-for="c in columns" :key="c" class="num">{{ formatCurrency(store.report.totals[c] ?? 0) }}</td>
            <td class="num">{{ formatCurrency(store.report.totals.total) }}</td>
            <td></td>
            <td class="num">{{ store.report.totals.tco_5y_estimate ? formatCurrency(store.report.totals.tco_5y_estimate) : '—' }}</td>
            <td></td>
          </tr>
        </tfoot>
      </table>
    </div>
  </div>
</template>
