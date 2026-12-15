<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b (P-08, COO §7.5) — «Thiết bị đặt, mượn đang sử dụng»: theo NCC, khoa,
// hợp đồng, hạn, trách nhiệm bảo trì, tình trạng kiểm định / hiệu chuẩn.
import { onMounted, ref } from 'vue'
import { usePlacedAgreementStore } from '@/stores/imm03'
import PageHeader from '@/components/common/PageHeader.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { PLACED_STATE_LABEL, placedStateLabel } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const store = usePlacedAgreementStore()
const supplier = ref('')
const department = ref('')
const status = ref('')
const STATES = ['Active', 'Expiring', 'Expired'] as const

function load(): Promise<void> {
  return store.fetchReport({ supplier: supplier.value, department: department.value, status: status.value })
}

function daysText(d?: number | null): string {
  if (d === null || d === undefined) return '—'
  return d >= 0 ? `${d} ngày` : `Quá ${-d} ngày`
}

/** Xuất bảng đang xem ra CSV (UTF-8 BOM — Excel mở đúng tiếng Việt). */
function exportCsv(): void {
  const head = ['Nhà cung cấp', 'Số hợp đồng', 'Loại', 'Khoa', 'Thiết bị', 'Mã thiết bị', 'Số sê-ri',
    'Hết hạn', 'Còn lại (ngày)', 'Trạng thái hợp đồng', 'Trách nhiệm bảo trì',
    'Trách nhiệm hiệu chuẩn, kiểm định', 'Hạn kiểm định', 'Hạn hiệu chuẩn']
  const rows = store.reportRows.map(r => [r.supplier_name, r.contract_no, r.agreement_type, r.department_name || '',
    r.asset_name || '', r.asset, r.serial || '', formatDate(r.end_date), r.days_to_end ?? '',
    placedStateLabel(r.status), r.maintenance_responsibility || '', r.calibration_inspection_responsibility || '',
    formatDate(r.next_inspection_due), formatDate(r.next_calibration_date)])
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = '﻿' + [head, ...rows].map(r => r.map(esc).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `thiet-bi-dat-muon-${new Date().toISOString().slice(0, 10)}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div class="page-container">
    <PageHeader
:back-to="{ name: 'PlacedAgreementList' }" back-label="← Hợp đồng đặt, mượn"
      title="Thiết bị đặt, mượn đang sử dụng"
      subtitle="Thiết bị thuộc sở hữu bên thứ ba đang dùng tại bệnh viện, kèm hạn hợp đồng và trách nhiệm bảo trì, kiểm định.">
      <template #actions>
        <button class="btn-ghost text-sm" :disabled="!store.reportRows.length" @click="exportCsv">Xuất Excel (.csv)</button>
      </template>
    </PageHeader>

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="load">
      <label class="min-w-48 text-sm">
        <span class="block text-xs text-slate-500">Nhà cung cấp</span>
        <SmartSelect id="placed-report-supplier" v-model="supplier" doctype="AC Supplier" placeholder="Tất cả" />
      </label>
      <label class="min-w-48 text-sm">
        <span class="block text-xs text-slate-500">Khoa</span>
        <SmartSelect id="placed-report-department" v-model="department" doctype="AC Department" placeholder="Tất cả" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Trạng thái hợp đồng</span>
        <select v-model="status" class="form-input" aria-label="Lọc trạng thái hợp đồng">
          <option value="">Đang hiệu lực (mọi trạng thái)</option>
          <option v-for="s in STATES" :key="s" :value="s">{{ PLACED_STATE_LABEL[s] }}</option>
        </select>
      </label>
      <button class="btn-secondary text-sm" type="submit">Xem báo cáo</button>
    </form>

    <SkeletonLoader v-if="store.loading" variant="table" :rows="6" />
    <div v-else-if="store.error" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.error }}
      <button class="ml-2 underline" @click="load">Thử lại</button>
    </div>
    <div v-else-if="store.reportRows.length === 0" class="rounded border border-dashed p-6 text-center text-sm text-slate-500">
      Không có thiết bị đặt, mượn nào đang sử dụng theo bộ lọc.
      <router-link :to="{ name: 'PlacedAgreementList' }" class="ml-1 text-emerald-700 underline">Xem hợp đồng</router-link>
    </div>
    <div v-else class="overflow-x-auto">
      <p class="mb-2 text-sm text-slate-500">{{ store.reportRows.length }} thiết bị</p>
      <table class="data-table">
        <thead>
          <tr>
            <th>Thiết bị</th><th>Nhà cung cấp</th><th>Hợp đồng</th><th>Khoa</th><th>Hết hạn</th>
            <th class="num">Còn lại</th><th>Bảo trì</th><th>Hiệu chuẩn, kiểm định</th>
            <th>Hạn kiểm định</th><th>Hạn hiệu chuẩn</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in store.reportRows" :key="`${r.agreement}-${r.asset}`">
            <td>
              <router-link :to="{ name: 'AssetDetail', params: { id: r.asset } }" class="font-medium text-emerald-700 hover:underline">
                {{ r.asset_name || r.asset }}
              </router-link>
              <span class="block text-xs text-slate-400">{{ r.serial || r.asset }}</span>
            </td>
            <td>{{ r.supplier_name }}</td>
            <td>
              <router-link :to="{ name: 'PlacedAgreementDetail', params: { id: r.agreement } }" class="hover:underline">{{ r.contract_no }}</router-link>
              <span class="block text-xs text-slate-400">{{ placedStateLabel(r.status) }}</span>
            </td>
            <td>{{ r.department_name || '—' }}</td>
            <td>{{ formatDate(r.end_date) }}</td>
            <td class="num" :class="(r.days_to_end ?? 999) < 30 ? 'font-medium text-amber-700' : ''">{{ daysText(r.days_to_end) }}</td>
            <td>{{ r.maintenance_responsibility || '—' }}</td>
            <td>{{ r.calibration_inspection_responsibility || '—' }}</td>
            <td>{{ formatDate(r.next_inspection_due) }}</td>
            <td>{{ formatDate(r.next_calibration_date) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
