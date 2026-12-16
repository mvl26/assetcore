<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7 RP-E7-01 — Báo cáo tài trợ thiết bị theo năm (G2-10; công khai hình thành tài
// sản công NĐ 186/2025 Đ104). Gom theo bên tặng; số liệu do BE `get_annual_donation_report` tính.
import { computed, onMounted, ref } from 'vue'
import { useDonationStore } from '@/stores/donation'
import PageHeader from '@/components/common/PageHeader.vue'
import { formatCurrency } from '@/utils/formatters'

const store = useDonationStore()

const THIS_YEAR = new Date().getFullYear()
const YEARS = Array.from({ length: 6 }, (_, i) => THIS_YEAR - i)
const year = ref<number>(THIS_YEAR)
const loading = ref(false)
const errorMsg = ref('')

const report = computed(() => store.annualReport)

async function load(): Promise<void> {
  errorMsg.value = ''
  loading.value = true
  try {
    const res = await store.fetchAnnualReport(year.value)
    if (!res) errorMsg.value = store.lastApiError?.message || 'Không tải được báo cáo.'
  } finally {
    loading.value = false
  }
}

function rate(v: number | null): string {
  return v === null || v === undefined ? '—' : `${v.toLocaleString('vi-VN')}%`
}

function printPage(): void {
  window.print()
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      title="Báo cáo tài trợ thiết bị theo năm"
      subtitle="Đề nghị tài trợ, viện trợ, tặng cho theo bên tặng: số hồ sơ, số chiếc tiếp nhận và giá trị ghi nhận.">
      <template #actions>
        <router-link :to="{ name: 'DonationOfferList' }" class="btn-ghost text-sm">← Danh sách đề nghị</router-link>
        <button v-if="report && report.rows.length" class="btn-secondary text-sm" @click="printPage">In</button>
      </template>
    </PageHeader>

    <form class="card mb-3 flex flex-wrap items-end gap-2 p-3" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Năm tiếp nhận</span>
        <select v-model.number="year" class="form-input" aria-label="Năm báo cáo" data-testid="don-report-year">
          <option v-for="y in YEARS" :key="y" :value="y">{{ y }}</option>
        </select>
      </label>
      <button type="submit" class="btn-secondary text-sm" :disabled="loading">Xem báo cáo</button>
    </form>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="don-report-loading">
      <div class="h-4 w-1/2 animate-pulse rounded bg-slate-200" />
      <div class="h-24 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang lập báo cáo…</span>
    </div>

    <div v-else-if="errorMsg" class="card p-4 text-sm text-red-700" role="alert" data-testid="don-report-error">
      {{ errorMsg }}
      <button class="btn-ghost ml-2 text-sm" @click="load">Thử lại</button>
    </div>

    <template v-else-if="report">
      <p v-if="!report.rows.length" class="card p-6 text-center text-sm text-slate-500" data-testid="don-report-empty">
        Năm {{ report.year }} chưa có đề nghị tài trợ nào.
      </p>
      <div v-else class="overflow-x-auto">
        <table class="data-table" data-testid="don-report-table">
          <thead>
            <tr>
              <th>Bên tặng</th><th>Loại bên tặng</th><th>Hình thức</th>
              <th class="num">Số hồ sơ</th><th class="num">Chấp nhận</th><th class="num">Từ chối</th>
              <th class="num">Số chiếc tiếp nhận</th><th class="num">Giá trị ghi nhận</th><th class="num">Tỷ lệ chấp nhận</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in report.rows" :key="`${r.donor_name}-${r.donor_type}-${r.donation_form}-${i}`">
              <td>{{ r.donor_name || '—' }}</td>
              <td>{{ r.donor_type || '—' }}</td>
              <td>{{ r.donation_form || '—' }}</td>
              <td class="num">{{ r.offers }}</td>
              <td class="num">{{ r.accepted }}</td>
              <td class="num">{{ r.declined }}</td>
              <td class="num">{{ r.units_accepted }}</td>
              <td class="num">{{ formatCurrency(r.recognized_value) }}</td>
              <td class="num">{{ rate(r.acceptance_rate) }}</td>
            </tr>
            <tr class="font-medium" data-testid="don-report-total">
              <td colspan="3">Tổng cộng</td>
              <td class="num">{{ report.totals.offers }}</td>
              <td class="num">{{ report.totals.accepted }}</td>
              <td class="num">{{ report.totals.declined }}</td>
              <td class="num">{{ report.totals.units_accepted }}</td>
              <td class="num">{{ formatCurrency(report.totals.recognized_value) }}</td>
              <td class="num">{{ rate(report.totals.acceptance_rate) }}</td>
            </tr>
          </tbody>
        </table>
        <p class="mt-2 text-xs text-slate-500">
          Tỷ lệ chấp nhận tính trên số hồ sơ đã có kết luận (chấp nhận hoặc từ chối). Giá trị ghi nhận là
          giá trị theo quyết định tiếp nhận.
        </p>
      </div>
    </template>
  </div>
</template>
