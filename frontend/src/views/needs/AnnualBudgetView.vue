<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Ngân sách thiết bị hằng năm (IMM-01): dự toán từng khoản cạnh số năm trước và số đã
// chi thật (sổ chi phí). Quyền gửi, duyệt, trả lại do máy chủ quyết theo từng lần mở.
import { computed, ref, watch } from 'vue'
import PageHeader from '@/components/common/PageHeader.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import PageState from '@/components/common/PageState.vue'
import { useApi } from '@/composables/useApi'
import { useLoad } from '@/composables/useLoad'
import { formatCurrency } from '@/utils/formatters'
import {
  decideAnnualBudget, getAnnualBudget, saveAnnualBudget, submitAnnualBudget, type AnnualBudget, type BudgetLine,
} from '@/api/planning'

const api = useApi()
const year = ref(new Date().getFullYear() + 1)
const years = computed(() => [-2, -1, 0, 1, 2].map((d) => new Date().getFullYear() + d))
const { data, loading, error, reload } = useLoad(() => getAnnualBudget(year.value))
const lines = ref<BudgetLine[]>([])
const dirty = ref(false)
const reason = ref('')
watch(data, (b) => { lines.value = (b?.lines ?? []).map((l) => ({ ...l })); dirty.value = false; reason.value = '' })

const total = computed(() => lines.value.reduce((s, l) => s + (l.planned || 0), 0))
const diff = computed(() => (data.value ? total.value - data.value.prev_total : 0))
const maxQuarter = computed(() => Math.max(1, ...(data.value?.quarters ?? [])))

function use(b: AnnualBudget | null): void { if (b) data.value = b }
async function save(): Promise<void> {
  use(await api.run(() => saveAnnualBudget(year.value, lines.value), { successMessage: 'Đã lưu dự toán' }))
}
async function send(): Promise<void> {
  use(await api.run(() => submitAnnualBudget(year.value), { successMessage: 'Đã gửi kế toán duyệt' }))
}
async function decide(approve: 0 | 1): Promise<void> {
  use(await api.run(() => decideAnnualBudget(year.value, approve, reason.value), { successMessage: approve ? 'Đã duyệt dự toán' : 'Đã trả lại' }))
}
function over(l: BudgetLine): boolean { return l.planned > 0 && l.spent > l.planned }
</script>

<template>
  <PageState :loading="loading && !data" :error="error" @retry="reload">
    <template #header>
      <PageHeader title="Ngân sách thiết bị" subtitle="Số đã chi lấy từ sổ chi phí của từng phiếu.">
        <template #actions>
          <label for="ab-year" class="text-base">Năm</label>
          <select id="ab-year" v-model.number="year" class="form-select w-auto" @change="reload"><option v-for="y in years" :key="y" :value="y">{{ y }}</option></select>
        </template>
      </PageHeader>
    </template>

    <template v-if="data">
      <p v-if="data.return_reason" class="mb-4 rounded-card bg-warning-50 p-4 text-base text-warning-700"><b>Kế toán trả lại:</b> {{ data.return_reason }}</p>
      <div class="card mb-5 flex flex-wrap gap-x-10 gap-y-3">
        <div><p class="text-base text-slate-600">Dự toán {{ year }}</p><p class="text-2xl font-bold">{{ formatCurrency(total) }}</p>
          <p v-if="data.prev_total" class="text-base text-slate-600">{{ diff >= 0 ? 'Tăng' : 'Giảm' }} {{ formatCurrency(Math.abs(diff)) }} so với {{ year - 1 }}</p></div>
        <div><p class="text-base text-slate-600">Đã chi {{ year }}</p><p class="text-2xl font-bold">{{ formatCurrency(data.spent) }}</p></div>
        <div><p class="text-base text-slate-600">Tình trạng</p><p class="text-2xl font-bold">{{ data.status }}</p>
          <p v-if="data.status !== 'Nháp'" class="text-base text-slate-600">{{ data.status === 'Đã duyệt' ? data.decided_by_name : `Người gửi: ${data.submitted_by_name}` }}</p></div>
        <div class="min-w-[16rem] flex-1">
          <p class="text-base text-slate-600">Đã chi từng quý</p>
          <ul class="mt-1 space-y-1">
            <li v-for="(q, i) in data.quarters" :key="i" class="grid grid-cols-[3.5rem_1fr_auto] items-center gap-2 text-sm">
              <span>Quý {{ i + 1 }}</span><span class="h-2 rounded-full bg-slate-200" aria-hidden="true"><span class="block h-2 rounded-full bg-brand-600" :style="{ width: `${(q / maxQuarter) * 100}%` }" /></span><span class="tabular-nums">{{ formatCurrency(q) }}</span>
            </li>
          </ul>
        </div>
      </div>

      <div class="table-wrapper overflow-x-auto">
        <table class="data-table">
          <thead><tr><th>Khoản</th><th class="num">Dự toán {{ year - 1 }}</th><th class="num">Đã chi {{ year - 1 }}</th><th class="num">Dự toán {{ year }}</th><th class="num">Đã chi {{ year }}</th><th>Lý do tăng, giảm</th></tr></thead>
          <tbody>
            <tr v-for="l in lines" :key="l.category">
              <td class="font-medium">{{ l.category }}</td>
              <td class="num">{{ l.prev_planned ? formatCurrency(l.prev_planned) : '' }}</td>
              <td class="num">{{ l.prev_spent ? formatCurrency(l.prev_spent) : '' }}</td>
              <td class="num"><CurrencyInput v-if="data.can_edit" class="form-input w-full min-w-[9rem] text-right" v-model="l.planned" :aria-label="`Dự toán ${l.category}`" @change="dirty = true" /><template v-else>{{ formatCurrency(l.planned) }}</template></td>
              <td :class="['num', over(l) && 'font-semibold text-danger-700']">{{ l.spent ? formatCurrency(l.spent) : '' }}<span v-if="over(l)" class="block text-sm">Vượt dự toán</span></td>
              <td><input v-if="data.can_edit" v-model="l.note" class="form-input min-w-[12rem]" :aria-label="`Lý do, ${l.category}`" @input="dirty = true"><template v-else>{{ l.note }}</template></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="data.can_edit" class="mt-4 flex flex-wrap justify-end gap-2">
        <button type="button" class="btn-secondary" :disabled="!dirty || api.loading.value" @click="save">Lưu nháp</button>
        <button type="button" class="btn-primary" :disabled="dirty || !data.can_submit || api.loading.value" @click="send">Gửi kế toán duyệt</button>
      </div>
      <form v-if="data.can_decide" class="card mt-4 space-y-3" @submit.prevent="decide(1)">
        <label for="ab-reason" class="form-label">Lý do trả lại (bắt buộc khi trả lại)</label>
        <textarea id="ab-reason" v-model="reason" rows="2" class="form-textarea" />
        <div class="flex flex-wrap justify-end gap-2">
          <button type="button" class="btn-secondary" :disabled="!reason.trim() || api.loading.value" @click="decide(0)">Trả lại</button>
          <button type="submit" class="btn-primary" :disabled="api.loading.value">Duyệt dự toán</button>
        </div>
      </form>
    </template>
  </PageState>
</template>
