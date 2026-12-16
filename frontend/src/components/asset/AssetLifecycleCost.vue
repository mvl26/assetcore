<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 (BR-00-65…68) — tab «Chi phí vòng đời» trong chi tiết tài sản: tổng chi phí sở hữu,
// tỷ lệ chi phí vận hành / nguyên giá, so với ước tính 5 năm, bảng theo loại chi phí và
// danh sách dòng sổ (mở chứng từ nguồn). Nhập tay chỉ chi phí «Năng lượng, vận hành».
import { computed, onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import { COST_TYPES, costSourceLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'
import type { CostEntry } from '@/types/finance'

const props = defineProps<{ asset: string }>()

const store = useFinanceStore()
const notify = useNotify()
const showCancelled = ref(false)
const page = ref(1)

const typeRows = computed(() => {
  const by = store.tco?.by_cost_type ?? {}
  return COST_TYPES.filter(t => by[t] !== undefined).map(t => ({ type: t, amount: by[t] as number }))
})
const canLoadMore = computed(() => store.entries.length < store.entriesTotal)

function load(reset = true): Promise<void> {
  if (reset) page.value = 1
  return store.fetchAssetCost(props.asset, { includeCancelled: showCancelled.value, page: page.value })
}
function loadMore(): void {
  page.value += 1
  load(false)
}

/** Đường tới chứng từ nguồn trong SPA (null = không có màn riêng). */
function sourceRoute(r: CostEntry): Record<string, unknown> | null {
  const id = r.source_name
  switch (r.source_doctype) {
    case 'PM Work Order': return { name: 'PMWorkOrderDetail', params: { id } }
    case 'Asset Repair': return { path: `/cm/work-orders/${encodeURIComponent(id)}` }
    case 'IMM Asset Calibration': return { name: 'CalibrationDetail', params: { id } }
    case 'IMM Asset Inspection': return { name: 'InspectionDetail', params: { id } }
    default: return null
  }
}

// ── Nhập chi phí vận hành ─────────────────────────────────────────────────
const dialog = ref(false)
const modalError = ref<string | null>(null)
const form = ref({ amount: 0, period_from: '', period_to: '', note: '' })
function openDialog(): void {
  form.value = { amount: 0, period_from: '', period_to: '', note: '' }
  modalError.value = null
  dialog.value = true
}
async function submitManual(): Promise<void> {
  const res = await store.createManualCost({ asset: props.asset, ...form.value })
  if (!res) {
    modalError.value = store.lastApiError?.message || 'Không lưu được chi phí.'
    notify.fromError(store.lastApiError)
    return
  }
  dialog.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'chi phí năng lượng, vận hành' } })
  await load()
}

onMounted(() => load())
</script>

<template>
  <section class="space-y-4" data-testid="asset-lifecycle-cost">
    <div v-if="store.tcoLoading && !store.tco" class="text-sm text-slate-400">Đang tải chi phí vòng đời…</div>
    <div v-else-if="store.tcoError" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.tcoError }}
      <button class="ml-2 underline" @click="load()">Thử lại</button>
    </div>
    <template v-else-if="store.tco">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="text-sm font-semibold text-slate-700">Chi phí vòng đời (tổng chi phí sở hữu)</h3>
        <button v-if="store.tco.can_create_manual" class="btn-secondary text-sm" @click="openDialog">
          + Nhập chi phí vận hành
        </button>
      </div>

      <div v-if="!store.tco.has_entries" class="rounded border border-dashed p-6 text-center text-sm text-slate-500" data-testid="cost-empty">
        Chưa có chi phí nào được ghi nhận cho thiết bị này.
      </div>
      <template v-else>
        <div class="grid gap-3 sm:grid-cols-4">
          <div class="rounded-lg border p-3">
            <p class="text-xs text-slate-500">Tổng chi phí sở hữu</p>
            <p class="text-lg font-semibold">{{ formatCurrency(store.tco.total) }}</p>
          </div>
          <div class="rounded-lg border p-3">
            <p class="text-xs text-slate-500">Nguyên giá</p>
            <p class="text-lg font-semibold">{{ formatCurrency(store.tco.gross) }}</p>
          </div>
          <div class="rounded-lg border p-3">
            <p class="text-xs text-slate-500">Chi phí vận hành, bảo trì / nguyên giá</p>
            <p class="text-lg font-semibold">{{ store.tco.cosr_pct === null ? '—' : `${store.tco.cosr_pct}%` }}</p>
          </div>
          <div class="rounded-lg border p-3">
            <p class="text-xs text-slate-500">Ước tính 5 năm khi lập nhu cầu</p>
            <p class="text-lg font-semibold">{{ store.tco.tco_5y_estimate ? formatCurrency(store.tco.tco_5y_estimate) : '—' }}</p>
            <p v-if="store.tco.tco_5y_gap" class="text-xs" :class="store.tco.tco_5y_gap > 0 ? 'text-red-700' : 'text-emerald-700'">
              {{ store.tco.tco_5y_gap > 0 ? 'Vượt' : 'Còn' }} {{ formatCurrency(Math.abs(store.tco.tco_5y_gap)) }}
            </p>
          </div>
        </div>

        <table class="data-table">
          <thead><tr><th>Loại chi phí</th><th class="num">Số tiền</th></tr></thead>
          <tbody>
            <tr v-for="t in typeRows" :key="t.type"><td>{{ t.type }}</td><td class="num">{{ formatCurrency(t.amount) }}</td></tr>
          </tbody>
        </table>

        <div class="flex items-center justify-between">
          <h4 class="text-sm font-semibold text-slate-700">Các dòng chi phí</h4>
          <label class="flex items-center gap-1 text-xs text-slate-600">
            <input v-model="showCancelled" type="checkbox" @change="load()" /> Hiện dòng đã huỷ
          </label>
        </div>
        <div class="overflow-x-auto">
          <table class="data-table">
            <thead><tr><th>Ngày</th><th>Loại chi phí</th><th class="num">Số tiền</th><th>Chứng từ</th><th>Ghi chú</th></tr></thead>
            <tbody>
              <tr v-for="r in store.entries" :key="r.name" :class="r.status === 'Cancelled' ? 'text-slate-400 line-through' : ''">
                <td>{{ formatDate(r.posting_date) }}</td>
                <td>{{ r.cost_type }}</td>
                <td class="num">{{ formatCurrency(r.amount) }}</td>
                <td>
                  <router-link v-if="sourceRoute(r)" :to="sourceRoute(r)!" class="text-emerald-700 hover:underline">
                    {{ costSourceLabel(r.source_doctype) }}
                  </router-link>
                  <span v-else>{{ costSourceLabel(r.source_doctype) }}</span>
                </td>
                <td class="text-xs">
                  <template v-if="r.is_manual">{{ formatDate(r.period_from) }} – {{ formatDate(r.period_to) }} {{ r.note }}</template>
                  <template v-if="r.status === 'Cancelled'">Đã huỷ: {{ r.cancel_reason }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button v-if="canLoadMore" class="btn-ghost text-sm" :disabled="store.tcoLoading" @click="loadMore">Tải thêm</button>
      </template>
    </template>

    <BaseModal v-if="dialog" title="Nhập chi phí năng lượng, vận hành" :error="modalError" @close="dialog = false">
      <form id="manual-cost-form" class="grid gap-3" @submit.prevent="submitManual">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Số tiền (VND)</span>
          <input v-model.number="form.amount" type="number" min="1" step="1000" class="form-input w-full" required aria-label="Số tiền" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Từ ngày</span>
          <DateInput v-model="form.period_from" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Đến ngày</span>
          <DateInput v-model="form.period_to" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Ghi chú</span>
          <input v-model="form.note" class="form-input w-full" aria-label="Ghi chú" />
        </label>
      </form>
      <template #footer>
        <button class="btn-ghost text-sm" @click="dialog = false">Huỷ</button>
        <button class="btn-primary text-sm" type="submit" form="manual-cost-form" :disabled="store.saving">Ghi chi phí</button>
      </template>
    </BaseModal>
  </section>
</template>
