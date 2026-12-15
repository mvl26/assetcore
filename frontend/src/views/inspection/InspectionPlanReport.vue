<script setup lang="ts">
// IMM-11 P1-E2 — Báo cáo "Kế hoạch kiểm định năm" (I-10, 06 §P1-E2.2.6).
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getInspectionPlan } from '@/api/imm11'
import type { InspectionPlan } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { formatCurrency, formatDate } from '@/utils/formatters'
import { assetInspectionStatusClass } from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'

const router = useRouter()
const year = ref(new Date().getFullYear() + 1)
const department = ref('')
const data = ref<InspectionPlan | null>(null)
const loading = ref(false)
const error = ref('')

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    data.value = await getInspectionPlan(year.value, department.value || '')
  } catch (e) {
    data.value = null
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

/** Xuất CSV (mở được bằng Excel) — dữ liệu đúng như bảng đang xem. */
function exportCsv(): void {
  if (!data.value) return
  const head = ['Thiết bị', 'Mã', 'Khoa', 'Loại thiết bị', 'Hạn', 'Trạng thái', 'Tổ chức', 'Chi phí dự kiến']
  const rows = data.value.items.map((r) => [
    r.asset_name || '', r.asset, r.department || '', r.device_type_name || '', r.due_date,
    r.inspection_status || '', r.planned_org || '', r.estimated_cost ?? '',
  ])
  const csv = [head, ...rows].map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `ke-hoach-kiem-dinh-${year.value}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div class="page-container" data-testid="inspection-plan-report">
    <PageHeader title="Kế hoạch kiểm định năm"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection/dashboard' }, { label: 'Kế hoạch năm' }]" />

    <div class="card p-4 mb-4 flex flex-wrap gap-3 items-end">
      <div class="form-group">
        <label class="form-label" for="year">Năm</label>
        <input id="year" v-model.number="year" type="number" min="2020" max="2100" class="form-input w-28" />
      </div>
      <div class="form-group">
        <label class="form-label" for="dept">Khoa</label>
        <SmartSelect id="dept" v-model="department" doctype="AC Department" placeholder="Tất cả khoa" />
      </div>
      <button class="btn-primary" data-testid="btn-view" @click="load">Xem</button>
      <button class="btn-ghost" :disabled="!data?.items.length" @click="exportCsv">Xuất Excel</button>
    </div>

    <div v-if="loading" class="card p-6">Đang tải…</div>
    <div v-else-if="error" class="card p-6 text-red-700" role="alert">{{ error }}
      <button class="btn-ghost text-sm ml-2" @click="load">Thử lại</button>
    </div>
    <template v-else-if="data">
      <div v-if="!data.items.length" class="card p-6 text-gray-500" data-testid="plan-empty">
        Không có thiết bị nào đến hạn kiểm định trong năm {{ data.year }}.
      </div>
      <div v-else class="card overflow-x-auto">
        <table class="table w-full text-sm">
          <thead>
            <tr><th>Thiết bị</th><th>Khoa</th><th>Loại thiết bị</th><th>Hạn</th><th>Trạng thái</th>
              <th>Tổ chức</th><th class="text-right">Chi phí dự kiến</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in data.items" :key="r.asset" data-testid="plan-row">
              <td><a class="link" @click="router.push(`/assets/${r.asset}`)">{{ r.asset_name || r.asset }}</a></td>
              <td>{{ r.department || '—' }}</td>
              <td>{{ r.device_type_name || r.regulation }}</td>
              <td>{{ formatDate(r.due_date) }}</td>
              <td><span class="badge" :class="assetInspectionStatusClass(r.inspection_status)">{{ r.inspection_status }}</span></td>
              <td>{{ r.planned_org || '—' }}</td>
              <td class="text-right">{{ r.estimated_cost != null ? formatCurrency(r.estimated_cost) : '—' }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr v-for="c in data.cost_by_department" :key="c.department" class="text-gray-600">
              <td colspan="6">Tổng khoa {{ c.department || '—' }}</td>
              <td class="text-right">{{ formatCurrency(c.estimated_cost) }}</td>
            </tr>
            <tr class="font-semibold">
              <td colspan="6">Tổng chi phí dự kiến</td>
              <td class="text-right" data-testid="plan-total">{{ formatCurrency(data.total_estimated_cost) }}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </template>
  </div>
</template>
