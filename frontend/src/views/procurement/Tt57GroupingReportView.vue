<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 P1 #25 (COO §7.5) — «Phân nhóm TT 57 theo gói thầu»: mỗi quyết định mua sắm, số
// dòng hàng hoá theo nhóm 1–6, dòng thiếu nhóm (gói thuộc diện áp dụng), dòng thiếu văn
// bản phân nhóm.
import { onMounted, ref } from 'vue'
import { useImm03Store } from '@/stores/imm03'
import PageHeader from '@/components/common/PageHeader.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import DateInput from '@/components/common/DateInput.vue'
import { stateLabel } from '@/utils/wave2Labels'
import { formatDate } from '@/utils/formatters'

const store = useImm03Store()
const fromDate = ref('')
const toDate = ref('')
const expanded = ref<Record<string, boolean>>({})

function load(): Promise<void> {
  return store.fetchTt57Report({ from_date: fromDate.value || undefined, to_date: toDate.value || undefined })
}

/** Xuất từng dòng hàng hoá ra CSV (UTF-8 BOM — Excel mở đúng tiếng Việt). */
function exportCsv(): void {
  const r = store.tt57Report
  if (!r) return
  const head = ['Quyết định mua sắm', 'Kế hoạch lựa chọn nhà thầu', 'Ngày duyệt kế hoạch', 'Thuộc diện áp dụng',
    'Nhà thầu trúng', 'STT', 'Hàng hoá', 'Loại TTBYT', 'Số lượng', 'Hình thức hợp đồng', 'Nhóm TT 57',
    'Tài liệu chứng minh', 'Có văn bản phân nhóm']
  const rows = r.packages.flatMap(p => p.items.map(it => [p.decision, p.plan_ref || '', formatDate(p.plan_approved_date),
    p.applies ? 'Có' : 'Không', p.winner_supplier_name || '', it.idx, it.item_description, it.byt_device_class || '',
    it.quantity ?? '', it.contract_model || '', it.tt57_group || '', it.standard_evidence_type || '',
    it.grouping_doc ? 'Có' : 'Không']))
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = '﻿' + [head, ...rows].map(x => x.map(esc).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `phan-nhom-tt57-${new Date().toISOString().slice(0, 10)}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(load)
</script>

<template>
  <div class="page-container">
    <PageHeader
      :back-to="{ name: 'ProcurementDecisionList' }" back-label="← Quyết định mua sắm"
      title="Phân nhóm TT 57 theo gói thầu"
      subtitle="Số dòng hàng hoá theo nhóm 1–6 (TT 57/2025/TT-BYT) của từng quyết định mua sắm, kèm dòng còn thiếu nhóm hoặc văn bản phân nhóm.">
      <template #actions>
        <button class="btn-ghost text-sm" :disabled="!store.tt57Report?.packages.length" @click="exportCsv">Xuất Excel (.csv)</button>
      </template>
    </PageHeader>

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Lập quyết định từ ngày</span>
        <DateInput id="tt57-from" v-model="fromDate" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Đến ngày</span>
        <DateInput id="tt57-to" v-model="toDate" />
      </label>
      <button class="btn-secondary text-sm" type="submit">Xem báo cáo</button>
    </form>

    <SkeletonLoader v-if="store.loading" variant="table" :rows="6" />
    <div v-else-if="store.error" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.error }}
      <button class="ml-2 underline" @click="load">Thử lại</button>
    </div>
    <div v-else-if="!store.tt57Report?.packages.length" class="rounded border border-dashed p-6 text-center text-sm text-slate-500"
         data-testid="tt57-empty">
      Chưa có quyết định mua sắm nào theo bộ lọc.
      <router-link :to="{ name: 'ProcurementDecisionList' }" class="ml-1 text-emerald-700 underline">Xem quyết định mua sắm</router-link>
    </div>
    <div v-else class="overflow-x-auto" data-testid="tt57-table">
      <p class="mb-2 text-sm text-slate-500">
        {{ store.tt57Report.totals.packages }} gói thầu · {{ store.tt57Report.totals.items }} dòng hàng hoá ·
        bắt buộc phân nhóm với kế hoạch duyệt từ {{ formatDate(store.tt57Report.effective_from) }}
      </p>
      <table class="data-table">
        <thead>
          <tr>
            <th>Quyết định mua sắm</th><th>Kế hoạch (ngày duyệt)</th><th>Trạng thái</th>
            <th v-for="g in store.tt57Report.groups" :key="g" class="num">{{ g }}</th>
            <th class="num">Thiếu nhóm</th><th class="num">Thiếu văn bản</th><th></th>
          </tr>
        </thead>
        <tbody>
          <template v-for="p in store.tt57Report.packages" :key="p.decision">
            <tr>
              <td>
                <router-link :to="{ name: 'ProcurementDecisionDetail', params: { id: p.decision } }" class="font-medium text-emerald-700 hover:underline">
                  {{ p.decision }}
                </router-link>
                <span v-if="p.winner_supplier_name" class="block text-xs text-slate-400">{{ p.winner_supplier_name }}</span>
              </td>
              <td>
                {{ p.plan_ref || '—' }}
                <span class="block text-xs text-slate-400">
                  {{ formatDate(p.plan_approved_date) }}{{ p.applies ? ' · thuộc diện áp dụng' : '' }}
                </span>
              </td>
              <td>{{ p.workflow_state ? stateLabel(p.workflow_state) : '—' }}</td>
              <td v-for="g in store.tt57Report.groups" :key="g" class="num">{{ p.by_group[g] || '—' }}</td>
              <td class="num" :class="p.missing_group ? 'font-medium text-red-700' : ''">{{ p.missing_group || '—' }}</td>
              <td class="num" :class="p.missing_doc ? 'font-medium text-amber-700' : ''">{{ p.missing_doc || '—' }}</td>
              <td>
                <button v-if="p.items.length" type="button" class="text-sm text-emerald-700 hover:underline focus-visible:ring-2 focus-visible:ring-emerald-500"
                        :aria-expanded="!!expanded[p.decision]" :aria-label="`Xem dòng hàng hoá của ${p.decision}`"
                        @click="expanded[p.decision] = !expanded[p.decision]">
                  {{ expanded[p.decision] ? 'Ẩn dòng' : `${p.items_count} dòng` }}
                </button>
              </td>
            </tr>
            <tr v-if="expanded[p.decision]">
              <td :colspan="store.tt57Report.groups.length + 6" class="bg-slate-50">
                <ul class="space-y-1 text-sm" data-testid="tt57-items">
                  <li v-for="it in p.items" :key="it.idx">
                    {{ it.idx }}. {{ it.item_description }}
                    <span class="text-slate-500">
                      — {{ it.tt57_group || 'chưa có nhóm' }}{{ it.byt_device_class ? ` · loại ${it.byt_device_class}` : '' }}
                      · {{ it.standard_evidence_type || 'chưa có tài liệu chứng minh' }}
                    </span>
                    <a v-if="it.grouping_doc" :href="it.grouping_doc" target="_blank" rel="noopener" class="ml-1 text-emerald-700 hover:underline">Văn bản phân nhóm</a>
                  </li>
                </ul>
              </td>
            </tr>
          </template>
        </tbody>
        <tfoot>
          <tr class="font-semibold">
            <td colspan="3">Tổng</td>
            <td v-for="g in store.tt57Report.groups" :key="g" class="num">{{ store.tt57Report.totals.by_group[g] || '—' }}</td>
            <td class="num">{{ store.tt57Report.totals.missing_group }}</td>
            <td class="num">{{ store.tt57Report.totals.missing_doc }}</td>
            <td></td>
          </tr>
        </tfoot>
      </table>
    </div>
  </div>
</template>
