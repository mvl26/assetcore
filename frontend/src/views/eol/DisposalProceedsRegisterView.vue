<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 RP-E4-01 — Sổ theo dõi tiền thu thanh lý, bán tài sản (NĐ 186/2025 Đ29;
// G8-03). Lọc theo ngày thực hiện xong; tổng thu, tổng chi phí xử lý, chênh lệch do BE
// `get_disposal_proceeds_register` tính. Drill dòng → hồ sơ xử lý tài sản.
import { onMounted, ref } from 'vue'
import { useApi } from '@/composables/useApi'
import {
  getDisposalProceedsRegister,
  type DisposalProceedsRegister,
} from '@/api/imm14'
import PageHeader from '@/components/common/PageHeader.vue'
import DateInput from '@/components/common/DateInput.vue'
import { formatCurrency, formatDate } from '@/utils/formatters'
import { decommissionStateLabel } from '@/constants/labels'

const api = useApi()

const THIS_YEAR = new Date().getFullYear()
const fromDate = ref(`${THIS_YEAR}-01-01`)
const toDate = ref(`${THIS_YEAR}-12-31`)
const loading = ref(false)
const errorMsg = ref('')
const register = ref<DisposalProceedsRegister | null>(null)

async function load(): Promise<void> {
  errorMsg.value = ''
  loading.value = true
  try {
    const res = await api.run(() => getDisposalProceedsRegister(fromDate.value, toDate.value), {
      silentSuccess: true,
      silentError: true,
    })
    if (res) register.value = res
    else errorMsg.value = api.lastError.value?.message || 'Không tải được sổ tiền thu.'
  } finally {
    loading.value = false
  }
}

function money(v: number | null | undefined): string {
  return v ? formatCurrency(v) : '—'
}

function printPage(): void {
  window.print()
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      title="Sổ theo dõi tiền thu thanh lý"
      subtitle="Số tiền thu được và chi phí xử lý của từng hồ sơ thanh lý, bán tài sản, theo ngày thực hiện xong.">
      <template #actions>
        <router-link to="/decommissions" class="btn-ghost text-sm">← Danh sách hồ sơ</router-link>
        <button v-if="register && register.items.length" class="btn-secondary text-sm" @click="printPage">In</button>
      </template>
    </PageHeader>

    <form class="card mb-3 flex flex-wrap items-end gap-3 p-3" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Từ ngày</span>
        <DateInput id="proceeds-from" v-model="fromDate" data-testid="proceeds-from" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Đến ngày</span>
        <DateInput id="proceeds-to" v-model="toDate" data-testid="proceeds-to" />
      </label>
      <button type="submit" class="btn-secondary text-sm" :disabled="loading">Xem sổ</button>
    </form>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="proceeds-loading">
      <div class="h-4 w-1/2 animate-pulse rounded bg-slate-200" />
      <div class="h-24 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang tải sổ tiền thu…</span>
    </div>

    <div v-else-if="errorMsg" class="card p-4 text-sm text-red-700" role="alert" data-testid="proceeds-error">
      {{ errorMsg }}
      <button class="btn-ghost ml-2 text-sm" @click="load">Thử lại</button>
    </div>

    <template v-else-if="register">
      <p v-if="!register.items.length" class="card p-6 text-center text-sm text-slate-500" data-testid="proceeds-empty">
        Không có hồ sơ nào thực hiện xong trong khoảng ngày đã chọn.
      </p>
      <div v-else class="overflow-x-auto">
        <table class="data-table" data-testid="proceeds-table">
          <thead>
            <tr>
              <th>Hồ sơ</th><th>Thiết bị</th><th>Hình thức</th><th>Ngày thực hiện xong</th>
              <th>Bên mua / nhận</th><th class="num">Tiền thu</th><th class="num">Chi phí xử lý</th>
              <th>Xử lý tiền thu</th><th>Trạng thái</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in register.items" :key="r.name">
              <td>
                <router-link :to="`/decommissions/${r.name}`" class="text-emerald-700 hover:underline">{{ r.name }}</router-link>
              </td>
              <td>{{ r.asset_name_snapshot || r.asset }}</td>
              <td>{{ r.disposal_type || '—' }}</td>
              <td>{{ formatDate(r.execution_done_date) }}</td>
              <td>{{ r.buyer || '—' }}</td>
              <td class="num">{{ money(r.proceeds_amount) }}</td>
              <td class="num">{{ money(r.disposal_cost) }}</td>
              <td>{{ r.proceeds_handling || '—' }}</td>
              <td>{{ decommissionStateLabel(r.workflow_state) }}</td>
            </tr>
            <tr class="font-medium" data-testid="proceeds-total">
              <td colspan="5">Tổng cộng</td>
              <td class="num">{{ formatCurrency(register.total_proceeds) }}</td>
              <td class="num">{{ formatCurrency(register.total_cost) }}</td>
              <td colspan="2" data-testid="proceeds-net">Chênh lệch thu − chi: {{ formatCurrency(register.net) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
