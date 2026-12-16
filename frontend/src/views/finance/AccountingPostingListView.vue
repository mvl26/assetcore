<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-07…F-11 (BR-00-78…84) — kế toán ERPNext (tuỳ chọn, D1): dải trạng thái adapter,
// hàng đợi bút toán (lọc + «Chạy lại» theo `can_retry` server), ánh xạ tài khoản và đối chiếu.
// Adapter tắt ⇒ hệ thống vẫn chạy đủ; màn chỉ để xem lý do + lịch sử bút toán «Bỏ qua».
import { onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import AccountingMappingPanel from '@/components/finance/AccountingMappingPanel.vue'
import DetailTabBar, { type DetailTab } from '@/components/common/DetailTabBar.vue'
import { POSTING_STATUS_LABEL, costSourceLabel, postingStatusClass, postingStatusLabel } from '@/constants/labels'
import { formatCurrency, formatDateTime } from '@/utils/formatters'

const store = useFinanceStore()
const notify = useNotify()
const filters = ref({ status: '', event_type: '', period: '' })
const page = ref(1)
const PAGE_SIZE = 20
const STATUSES = Object.keys(POSTING_STATUS_LABEL)
const EVENTS = ['Ghi tăng', 'Hao mòn', 'Ghi giảm', 'Thu thanh lý', 'Điều chỉnh kiểm kê'] as const
type TabKey = 'postings' | 'mappings' | 'reconcile'
const TABS: DetailTab[] = [
  { key: 'postings', label: 'Hàng đợi bút toán' },
  { key: 'mappings', label: 'Ánh xạ tài khoản' },
  { key: 'reconcile', label: 'Đối chiếu' },
]
const tab = ref<TabKey>('postings')
const recPeriod = ref('')

function load(): Promise<void> {
  const f = Object.fromEntries(Object.entries(filters.value).filter(([, v]) => v !== ''))
  return store.fetchPostings(f, page.value, PAGE_SIZE)
}
function applyFilter(): void {
  page.value = 1
  load()
}

async function retry(name: string): Promise<void> {
  const res = await store.retry(name)
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `bút toán ${name} (${postingStatusLabel(res.status)})` } })
  await load()
}

async function reconcile(): Promise<void> {
  if (!(await store.fetchReconciliation(recPeriod.value))) notify.fromError(store.lastApiError)
}

function sourceText(dt: string, name: string): string {
  return dt === 'IMM Hospital Profile' ? 'Hao mòn toàn kỳ' : `${costSourceLabel(dt)} ${name}`
}

onMounted(() => {
  store.fetchAccountingStatus()
  load()
})
</script>

<template>
  <ListPageShell
    :loading="store.postingsLoading"
    :error-message="store.postingsError"
    :is-empty="tab === 'postings' && !store.postings.length"
    empty-title="Chưa có bút toán nào trong hàng đợi"
    empty-hint="Bút toán được ghi khi nghiệm thu tài sản (ghi tăng) và khi chạy hao mòn kỳ; xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Kế toán ERPNext"
        subtitle="Hàng đợi bút toán sang ERPNext (Journal Entry nháp — kế toán duyệt trên ERPNext). Tuỳ chọn: tắt thì AssetCore vẫn chạy đủ." />
      <div
        v-if="store.accStatus" class="mb-3 rounded border p-3 text-sm" data-testid="accounting-status"
        :class="store.accStatus.enabled ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-amber-200 bg-amber-50 text-amber-800'">
        <template v-if="store.accStatus.enabled">
          Đang nối sổ kế toán ERPNext — công ty «{{ store.accStatus.company }}», {{ store.accStatus.mapping_count }} ánh xạ tài khoản.
        </template>
        <template v-else>Chưa nối sổ kế toán ERPNext: {{ store.accStatus.reason }}</template>
      </div>
      <DetailTabBar class="mb-3" :tabs="TABS" :model-value="tab" @update:model-value="tab = $event as TabKey" />
    </template>

    <template #filters>
      <div v-if="tab === 'postings'" class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="filters.status" class="form-input" aria-label="Lọc trạng thái bút toán" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATUSES" :key="s" :value="s">{{ POSTING_STATUS_LABEL[s] }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Loại phát sinh</span>
          <select v-model="filters.event_type" class="form-input" aria-label="Lọc loại phát sinh" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="e in EVENTS" :key="e" :value="e">{{ e }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Kỳ</span>
          <input v-model="filters.period" class="form-input w-28" placeholder="2026-01" aria-label="Lọc kỳ" @keydown.enter="applyFilter" />
        </label>
      </div>
    </template>

    <div v-if="tab === 'postings'" class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr><th>Thời điểm</th><th>Loại phát sinh</th><th>Kỳ</th><th>Chứng từ</th><th class="num">Số tiền</th><th>Trạng thái</th><th>Bút toán ERPNext</th><th></th></tr>
        </thead>
        <tbody>
          <tr v-for="r in store.postings" :key="r.name">
            <td>{{ formatDateTime(r.creation) }}</td>
            <td>{{ r.event_type }}</td>
            <td>{{ r.period || '—' }}</td>
            <td>{{ sourceText(r.source_doctype, r.source_name) }}</td>
            <td class="num">{{ formatCurrency(r.amount) }}</td>
            <td>
              <span class="rounded px-2 py-0.5 text-xs font-medium" :class="postingStatusClass(r.status)">{{ postingStatusLabel(r.status) }}</span>
              <span v-if="r.message" class="block text-xs text-slate-500">{{ r.message }}</span>
            </td>
            <td>{{ r.journal_entry || '—' }}</td>
            <td>
              <button v-if="r.can_retry" class="btn-ghost text-xs" :disabled="store.saving" :aria-label="`Chạy lại bút toán ${r.name}`" @click="retry(r.name)">Chạy lại</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <AccountingMappingPanel v-else-if="tab === 'mappings'" />

    <div v-else class="space-y-3" data-testid="reconcile-panel">
      <form class="flex flex-wrap items-end gap-2" @submit.prevent="reconcile">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Kỳ đối chiếu (năm-tháng)</span>
          <input v-model="recPeriod" class="form-input w-28" placeholder="2026-12" aria-label="Kỳ đối chiếu" />
        </label>
        <button class="btn-secondary text-sm" type="submit" :disabled="!store.accStatus?.enabled">Đối chiếu</button>
      </form>
      <p v-if="!store.accStatus?.enabled" class="text-sm text-slate-500">Cần nối sổ kế toán ERPNext để đối chiếu số dư.</p>
      <div v-if="store.reconciliation" class="overflow-x-auto">
      <table class="data-table">
        <thead><tr><th>Tài khoản</th><th>Nguồn vốn</th><th class="num">Số AssetCore</th><th class="num">Số dư ERPNext</th><th class="num">Chênh lệch</th></tr></thead>
        <tbody>
          <tr v-for="r in store.reconciliation.rows" :key="`${r.account}-${r.funding_source}`" :class="Math.abs(r.diff) >= 1 ? 'bg-red-50 text-red-700' : ''">
            <td>{{ r.account }}</td><td>{{ r.funding_source || '—' }}</td>
            <td class="num">{{ formatCurrency(r.assetcore_amount) }}</td>
            <td class="num">{{ formatCurrency(r.gl_balance) }}</td>
            <td class="num">{{ formatCurrency(r.diff) }}</td>
          </tr>
        </tbody>
      </table>
      </div>
    </div>

    <template #pagination>
      <div v-if="tab === 'postings'" class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.postingsTotal }} bút toán</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.postingsTotal" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
