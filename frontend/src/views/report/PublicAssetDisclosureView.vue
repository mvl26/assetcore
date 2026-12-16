<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 P1 #17 (R-04, R-05) — Công khai tài sản công NĐ 186/2025/NĐ-CP Đ104–Đ105: tình hình
// hình thành · quản lý, sử dụng · xử lý. Mỗi phần theo một `IMM Report Template` có phiên bản; cột
// ĐỘNG theo server. Số hiệu mẫu chưa xác nhận ⇒ hiện «Chờ xác nhận», không tự đặt số hiệu.
import { computed, onMounted, reactive, ref } from 'vue'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DateInput from '@/components/common/DateInput.vue'
import DetailTabBar from '@/components/common/DetailTabBar.vue'
import { formatCurrency, formatDate } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'
import type { PublicAssetColumn, PublicDisclosureKey } from '@/types/imm05'

const store = useStocktakeStore()
const notify = useNotify()

const lastYear = new Date().getFullYear() - 1
const period = reactive({ from: `${lastYear}-01-01`, to: `${lastYear}-12-31` })
const tab = ref<string>('formation')
const tabKey = computed(() => tab.value as PublicDisclosureKey)
const loading = ref(false)
const errorMsg = ref('')
const notPublic = ref('')
const periodError = ref('')

const report = computed(() => store.disclosure)
const LABEL: Record<PublicDisclosureKey, string> = {
  formation: 'Hình thành', usage: 'Quản lý, sử dụng', disposal: 'Xử lý',
}
const tabs = computed(() => (Object.keys(LABEL) as PublicDisclosureKey[]).map((key) => ({
  key, label: LABEL[key], badge: report.value?.sections[key]?.count,
})))
const section = computed(() => report.value?.sections[tabKey.value] ?? null)
const EMPTY: Record<PublicDisclosureKey, string> = {
  formation: 'Không có tài sản công nào hình thành trong kỳ.',
  usage: 'Không có tài sản công nào đang quản lý tại cuối kỳ.',
  disposal: 'Không có tài sản công nào được xử lý trong kỳ.',
}

async function load(): Promise<void> {
  errorMsg.value = ''
  notPublic.value = ''
  periodError.value = ''
  if (!period.from || !period.to) {
    periodError.value = 'Chọn đủ kỳ báo cáo từ ngày – đến ngày.'
    return
  }
  loading.value = true
  try {
    const res = await store.fetchDisclosure(period.from, period.to)
    if (!res) {
      const err = store.lastApiError
      if (err?.messageCode === MSG.IMM05_BC15_NOT_PUBLIC) notPublic.value = err.message
      else errorMsg.value = err?.message || 'Không tải được báo cáo.'
    }
  } finally {
    loading.value = false
  }
}

async function exportExcel(): Promise<void> {
  const file = await store.exportDisclosure(period.from, period.to)
  if (!file) { notify.fromError(store.lastApiError); return }
  saveBlob(file.blob, file.filename)
}

function cell(col: PublicAssetColumn, row: Record<string, unknown>): string {
  const v = row[col.key]
  if (v === null || v === undefined || v === '') return ''
  if (col.fmt === 'Tiền') return formatCurrency(Number(v))
  if (col.fmt === 'Số') return Number(v).toLocaleString('vi-VN')
  if (col.fmt === 'Ngày') return formatDate(String(v))
  return String(v)
}
const isNum = (c: PublicAssetColumn) => c.fmt === 'Tiền' || c.fmt === 'Số'

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      title="Công khai tài sản công"
      subtitle="Tình hình hình thành, quản lý, sử dụng và xử lý tài sản công (NĐ 186/2025/NĐ-CP Đ104–Đ105) — theo mẫu đang hiệu lực.">
      <template #actions>
        <button
          v-if="report" class="btn-primary text-sm" :disabled="store.saving || loading"
          data-testid="disc-export" @click="exportExcel">Xuất Excel</button>
      </template>
    </PageHeader>

    <form class="card mb-3 flex flex-wrap items-end gap-2 p-3" @submit.prevent="load">
      <div class="text-sm">Từ ngày *
        <DateInput v-model="period.from" />
      </div>
      <div class="text-sm">Đến ngày *
        <DateInput v-model="period.to" />
      </div>
      <button type="submit" class="btn-secondary text-sm" :disabled="loading">Xem báo cáo</button>
      <span v-if="periodError" class="w-full text-xs text-red-700" role="alert">{{ periodError }}</span>
    </form>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="disc-loading">
      <div class="h-4 w-1/2 animate-pulse rounded bg-slate-200" />
      <div class="h-24 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang lập báo cáo…</span>
    </div>

    <div v-else-if="notPublic" class="card p-6 text-sm" role="status" data-testid="disc-not-public">
      <p class="font-medium text-slate-800">Báo cáo này chỉ áp dụng cho đơn vị sự nghiệp công lập</p>
      <p class="mt-1 text-slate-600">{{ notPublic }}</p>
    </div>

    <div v-else-if="errorMsg" class="card p-4 text-sm text-red-700" role="alert" data-testid="disc-error">
      {{ errorMsg }}
      <button class="btn-ghost ml-2 text-sm" @click="load">Thử lại</button>
    </div>

    <template v-else-if="report">
      <DetailTabBar v-model="tab" :tabs="tabs" />

      <div v-if="section" class="card mb-3 grid gap-1 p-3 text-sm sm:grid-cols-2" data-testid="disc-template">
        <p><span class="text-slate-500">Mẫu:</span> {{ section.template.report_name }}</p>
        <p><span class="text-slate-500">Số hiệu mẫu:</span>
          <span v-if="section.template.form_confirmed">{{ section.template.form_no }}</span>
          <span v-else class="text-amber-700" data-testid="disc-form-pending">Chờ xác nhận</span>
          · phiên bản {{ section.template.version || '—' }}
        </p>
        <p><span class="text-slate-500">Kỳ báo cáo:</span> {{ formatDate(report.period_from) }} – {{ formatDate(report.period_to) }}</p>
        <p><span class="text-slate-500">Căn cứ:</span> {{ report.legal_basis }}</p>
        <p v-if="!section.template.form_confirmed" class="text-xs text-amber-700 sm:col-span-2">
          Số hiệu và bộ cột của mẫu chưa được xác nhận — kế toán đối chiếu văn bản rồi thêm phiên bản mẫu mới; báo cáo tự theo phiên bản đang hiệu lực.
        </p>
        <p v-if="report.excluded_note" class="text-xs text-slate-500 sm:col-span-2">{{ report.excluded_note }}</p>
      </div>

      <div v-if="section" class="overflow-x-auto">
        <p v-if="!section.rows.length" class="card p-6 text-center text-sm text-slate-500" data-testid="disc-empty">{{ EMPTY[tabKey] }}</p>
        <table v-else class="data-table" data-testid="disc-table">
          <thead><tr><th v-for="c in section.template.columns" :key="c.key" :class="{ num: isNum(c) }">{{ c.label }}</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in section.rows" :key="i">
              <td v-for="c in section.template.columns" :key="c.key" :class="{ num: isNum(c) }">{{ cell(c, r) }}</td>
            </tr>
            <tr class="font-medium">
              <td v-for="(c, i) in section.template.columns" :key="c.key" :class="{ num: isNum(c) }">
                {{ i === 0 ? 'Tổng cộng' : (section.totals[c.key] !== undefined && isNum(c) ? cell(c, section.totals) : '') }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
