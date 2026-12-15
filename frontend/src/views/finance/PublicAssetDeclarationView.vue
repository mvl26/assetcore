<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-12 (BR-00-85, BC-15) — danh sách kê khai tài sản công. Chỉ tài sản `is_public_asset`;
// hồ sơ bệnh viện không áp quy định tài sản công ⇒ thông báo, không bảng. Xuất theo mẫu
// `IMM Report Template` để Đợt 5 (OQ-E5-21) — tạm xuất CSV cột cố định.
import { onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import PageHeader from '@/components/common/PageHeader.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { formatCurrency, formatDate } from '@/utils/formatters'

const store = useFinanceStore()
const year = ref<number>(new Date().getFullYear())
const department = ref('')
const fundingSource = ref('')
const FUNDING = ['NSNN', 'Tài trợ', 'Xã hội hóa', 'BHYT', 'Khác'] as const

function load(): Promise<void> {
  return store.fetchDeclaration({ year: year.value, department: department.value, funding_source: fundingSource.value })
}

function exportCsv(): void {
  const rows = store.declaration?.rows ?? []
  const head = ['Mã tài sản', 'Tên tài sản', 'Nhóm tài sản', 'Khoa', 'Nguồn hình thành', 'Nguồn vốn',
    'Ngày đưa vào sử dụng', 'Nguyên giá', 'Hao mòn luỹ kế', 'Giá trị còn lại', 'Tỷ lệ hao mòn (%/năm)', 'Mã CSDL quốc gia']
  const body = rows.map(r => [r.asset_code || r.name, r.asset_name, r.asset_category, r.department, r.asset_origin,
    r.funding_source, formatDate(r.commissioning_date), r.gross_purchase_amount ?? 0, r.accumulated_depreciation ?? 0,
    r.current_book_value ?? 0, r.annual_wear_rate ?? '', r.national_db_code])
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = '﻿' + [head, ...body].map(row => row.map(esc).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `ke-khai-tai-san-cong-${year.value}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div class="page-container">
    <PageHeader
      title="Kê khai tài sản công"
      subtitle="Thiết bị là tài sản công của bệnh viện — nguyên giá, hao mòn luỹ kế, giá trị còn lại theo nguồn vốn.">
      <template #actions>
        <button class="btn-ghost text-sm" :disabled="!store.declaration?.rows.length" @click="exportCsv">Xuất Excel (.csv)</button>
      </template>
    </PageHeader>

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Năm kê khai</span>
        <input v-model.number="year" type="number" min="2000" max="2100" class="form-input w-28" aria-label="Năm kê khai" />
      </label>
      <label class="min-w-48 text-sm">
        <span class="block text-xs text-slate-500">Khoa</span>
        <SmartSelect id="public-asset-department" v-model="department" doctype="AC Department" placeholder="Tất cả" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Nguồn vốn</span>
        <select v-model="fundingSource" class="form-input" aria-label="Lọc nguồn vốn">
          <option value="">Tất cả</option>
          <option v-for="f in FUNDING" :key="f" :value="f">{{ f }}</option>
        </select>
      </label>
      <button class="btn-secondary text-sm" type="submit">Xem</button>
    </form>

    <SkeletonLoader v-if="store.declarationLoading" variant="table" :rows="6" />
    <div v-else-if="store.error" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.error }}
      <button class="ml-2 underline" @click="load">Thử lại</button>
    </div>
    <div v-else-if="store.declaration && !store.declaration.applicable" class="rounded border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800" data-testid="public-asset-not-applicable">
      Hồ sơ bệnh viện không áp dụng quy định tài sản công — không có danh sách kê khai.
    </div>
    <div v-else-if="!store.declaration?.rows.length" class="rounded border border-dashed p-6 text-center text-sm text-slate-500">
      Không có tài sản công nào theo bộ lọc.
    </div>
    <template v-else>
      <div class="mb-3 grid gap-3 sm:grid-cols-4">
        <div v-for="b in store.declaration.by_funding_source" :key="b.funding_source" class="rounded-lg border p-3 text-sm">
          <p class="text-xs text-slate-500">{{ b.funding_source || 'Chưa khai nguồn vốn' }} · {{ b.count }} tài sản</p>
          <p class="font-semibold">{{ formatCurrency(b.gross) }}</p>
          <p class="text-xs text-slate-500">Còn lại {{ formatCurrency(b.book) }}</p>
        </div>
      </div>
      <div class="overflow-x-auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>Tài sản</th><th>Khoa</th><th>Nguồn hình thành</th><th>Nguồn vốn</th><th>Đưa vào sử dụng</th>
              <th class="num">Nguyên giá</th><th class="num">Hao mòn luỹ kế</th><th class="num">Giá trị còn lại</th><th>Mã CSDL quốc gia</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in store.declaration.rows" :key="r.name">
              <td>
                <router-link :to="{ name: 'AssetDetail', params: { id: r.name } }" class="font-medium text-emerald-700 hover:underline">
                  {{ r.asset_name || r.name }}
                </router-link>
                <span class="block text-xs text-slate-400">{{ r.asset_code || r.name }}</span>
              </td>
              <td>{{ r.department || '—' }}</td>
              <td>{{ r.asset_origin || '—' }}</td>
              <td>{{ r.funding_source || '—' }}</td>
              <td>{{ formatDate(r.commissioning_date) }}</td>
              <td class="num">{{ formatCurrency(r.gross_purchase_amount ?? 0) }}</td>
              <td class="num">{{ formatCurrency(r.accumulated_depreciation ?? 0) }}</td>
              <td class="num">{{ formatCurrency(r.current_book_value ?? 0) }}</td>
              <td>{{ r.national_db_code || 'Chưa đồng bộ' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
