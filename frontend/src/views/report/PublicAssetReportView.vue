<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3.4 (R-01, R-02) — BC-15 Báo cáo kê khai, tình hình quản lý, sử dụng tài sản công.
// Cột ĐỘNG theo `columns` server trả (mẫu biểu có phiên bản — Nhà nước đổi mẫu không sửa FE).
// `IMM05-BC15-NOT-PUBLIC` ⇒ trang giải thích (đơn vị ngoài công lập), KHÔNG phải lỗi đỏ.
import { computed, onMounted, reactive, ref } from 'vue'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import DetailTabBar from '@/components/common/DetailTabBar.vue'
import { formatCurrency, formatDate } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'
import type { PublicAssetColumn, PublicAssetReportFilters } from '@/types/imm05'

const store = useStocktakeStore()
const notify = useNotify()

const lastYear = new Date().getFullYear() - 1
const filters = reactive({ period_from: `${lastYear}-01-01`, period_to: `${lastYear}-12-31`, department: '', category: '',
  funding_source: '', asset_origin: '' })
const tab = ref<string>('list')
const loading = ref(false)
const errorMsg = ref('')
const notPublic = ref('')
const periodError = ref('')

const report = computed(() => store.report)
const tabs = computed(() => [
  { key: 'list', label: 'Danh sách', badge: report.value?.count },
  { key: 'movement', label: 'Biến động' },
  { key: 'funding', label: 'Theo nguồn vốn' },
])
const fundingOptions = computed(() => report.value?.filter_options?.funding_source ?? [])
const originOptions = computed(() => report.value?.filter_options?.asset_origin ?? [])

function currentFilters(): PublicAssetReportFilters {
  return { period_from: filters.period_from, period_to: filters.period_to,
    department: filters.department || undefined, category: filters.category || undefined,
    funding_source: filters.funding_source || undefined, asset_origin: filters.asset_origin || undefined }
}

async function load(): Promise<void> {
  errorMsg.value = ''
  notPublic.value = ''
  periodError.value = ''
  if (!filters.period_from || !filters.period_to) {
    periodError.value = 'Chọn đủ kỳ báo cáo từ ngày – đến ngày.'
    return
  }
  loading.value = true
  try {
    const res = await store.fetchReport(currentFilters())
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
  const file = await store.exportReport(currentFilters())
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
      title="Kê khai tài sản công (BC-15)"
      subtitle="Báo cáo kê khai, tình hình quản lý, sử dụng tài sản công — theo mẫu biểu đang hiệu lực.">
      <template #actions>
        <button
          v-if="report" class="btn-primary text-sm" :disabled="store.saving || loading"
          @click="exportExcel">Xuất Excel</button>
      </template>
    </PageHeader>

    <form class="card mb-3 flex flex-wrap items-end gap-2 p-3" @submit.prevent="load">
      <div class="text-sm">Từ ngày *
        <DateInput v-model="filters.period_from" />
      </div>
      <div class="text-sm">Đến ngày *
        <DateInput v-model="filters.period_to" />
      </div>
      <div class="min-w-48 text-sm">Khoa
        <SmartSelect id="bc15-dept" v-model="filters.department" doctype="AC Department" placeholder="Toàn viện" />
      </div>
      <div class="min-w-48 text-sm">Nhóm thiết bị
        <SmartSelect id="bc15-cat" v-model="filters.category" doctype="AC Asset Category" placeholder="Mọi nhóm" />
      </div>
      <label v-if="fundingOptions.length" class="text-sm">Nguồn vốn
        <select v-model="filters.funding_source" class="form-input block" data-testid="bc15-funding">
          <option value="">Mọi nguồn vốn</option>
          <option v-for="o in fundingOptions" :key="o" :value="o">{{ o }}</option>
        </select>
      </label>
      <label v-if="originOptions.length" class="text-sm">Nguồn hình thành
        <select v-model="filters.asset_origin" class="form-input block" data-testid="bc15-origin">
          <option value="">Mọi nguồn hình thành</option>
          <option v-for="o in originOptions" :key="o" :value="o">{{ o }}</option>
        </select>
      </label>
      <button type="submit" class="btn-secondary text-sm" :disabled="loading">Xem báo cáo</button>
      <span v-if="periodError" class="w-full text-xs text-red-700" role="alert">{{ periodError }}</span>
    </form>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="bc15-loading">
      <div class="h-4 w-1/2 animate-pulse rounded bg-slate-200" />
      <div class="h-24 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang lập báo cáo…</span>
    </div>

    <div v-else-if="notPublic" class="card p-6 text-sm" role="status" data-testid="bc15-not-public">
      <p class="font-medium text-slate-800">Báo cáo này chỉ áp dụng cho đơn vị sự nghiệp công lập</p>
      <p class="mt-1 text-slate-600">{{ notPublic }}</p>
      <p class="mt-1 text-slate-500">Nếu bệnh viện là đơn vị công lập, quản trị viên cập nhật hồ sơ bệnh viện (áp dụng quy định tài sản công) rồi mở lại báo cáo.</p>
    </div>

    <div v-else-if="errorMsg" class="card p-4 text-sm text-red-700" role="alert" data-testid="bc15-error">
      {{ errorMsg }}
      <button class="btn-ghost ml-2 text-sm" @click="load">Thử lại</button>
    </div>

    <template v-else-if="report">
      <div class="card mb-3 grid gap-1 p-3 text-sm sm:grid-cols-2" data-testid="bc15-template">
        <p><span class="text-slate-500">Mẫu:</span> {{ report.template.report_name }} <template v-if="report.template.form_no">({{ report.template.form_no }})</template></p>
        <p><span class="text-slate-500">Phiên bản:</span> {{ report.template.version || '—' }}</p>
        <p><span class="text-slate-500">Kỳ báo cáo:</span> {{ formatDate(report.period_from) }} – {{ formatDate(report.period_to) }}</p>
        <p><span class="text-slate-500">Hạn nộp:</span> {{ report.deadline ? formatDate(report.deadline) : 'Chưa khai trong Hồ sơ bệnh viện' }}</p>
        <p v-if="report.excluded_note" class="text-xs text-slate-500 sm:col-span-2">{{ report.excluded_note }}</p>
      </div>

      <DetailTabBar v-model="tab" :tabs="tabs" />

      <div v-if="tab === 'list'" class="overflow-x-auto">
        <p v-if="!report.rows.length" class="card p-6 text-center text-sm text-slate-500">Không có tài sản công nào trong kỳ và phạm vi đã chọn.</p>
        <table v-else class="data-table" data-testid="bc15-table">
          <thead><tr><th v-for="c in report.columns" :key="c.key" :class="{ num: isNum(c) }">{{ c.label }}</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in report.rows" :key="String(r.asset ?? i)">
              <td v-for="c in report.columns" :key="c.key" :class="{ num: isNum(c) }">{{ cell(c, r) }}</td>
            </tr>
            <tr class="font-medium">
              <td v-for="(c, i) in report.columns" :key="c.key" :class="{ num: isNum(c) }">
                {{ i === 0 ? 'Tổng cộng' : (report.totals[c.key] !== undefined ? cell(c, report.totals) : '') }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-else-if="tab === 'funding'" class="overflow-x-auto" data-testid="bc15-funding-summary">
        <p v-if="!report.by_funding_source?.length" class="card p-6 text-center text-sm text-slate-500">Không có số liệu theo nguồn vốn.</p>
        <table v-else class="data-table">
          <thead><tr><th>Nguồn vốn</th><th class="num">Số lượng</th><th class="num">Nguyên giá</th><th class="num">Hao mòn lũy kế</th><th class="num">Giá trị còn lại</th></tr></thead>
          <tbody>
            <tr v-for="g in report.by_funding_source" :key="g.funding_source">
              <td>{{ g.funding_source || 'Chưa ghi nguồn vốn' }}</td><td class="num">{{ g.count }}</td>
              <td class="num">{{ formatCurrency(g.original_cost) }}</td><td class="num">{{ formatCurrency(g.accumulated_wear) }}</td>
              <td class="num">{{ formatCurrency(g.residual_value) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-else class="grid gap-3 sm:grid-cols-2" data-testid="bc15-movement">
        <section class="card p-3">
          <h2 class="mb-1 text-sm font-medium">Tăng trong kỳ (theo nguồn hình thành)</h2>
          <p v-if="!report.increases.length" class="text-sm text-slate-500">Không có tài sản tăng.</p>
          <div v-else class="overflow-x-auto"><table class="data-table">
            <thead><tr><th>Nguồn hình thành</th><th class="num">Số lượng</th><th class="num">Nguyên giá</th></tr></thead>
            <tbody>
              <tr v-for="g in report.increases" :key="g.reason"><td>{{ g.reason }}</td><td class="num">{{ g.count }}</td><td class="num">{{ formatCurrency(g.original_cost) }}</td></tr>
            </tbody>
          </table></div>
        </section>
        <section class="card p-3">
          <h2 class="mb-1 text-sm font-medium">Giảm trong kỳ (theo hình thức)</h2>
          <p v-if="!report.decreases.length" class="text-sm text-slate-500">Không có tài sản giảm.</p>
          <div v-else class="overflow-x-auto"><table class="data-table">
            <thead><tr><th>Hình thức</th><th class="num">Số lượng</th><th class="num">Nguyên giá</th></tr></thead>
            <tbody>
              <tr v-for="g in report.decreases" :key="g.reason"><td>{{ g.reason }}</td><td class="num">{{ g.count }}</td><td class="num">{{ formatCurrency(g.original_cost) }}</td></tr>
            </tbody>
          </table></div>
        </section>
      </div>
    </template>
  </div>
</template>
