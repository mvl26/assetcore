<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (L-01) — Danh sách hồ sơ tài sản bị mất. Hồ sơ chỉ sinh từ phiên kiểm kê
// (hướng xử lý «Lập hồ sơ thiếu mất») — màn này không có nút tạo mới.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { LOSS_CASE_STATE_LABEL, lossCaseStateClass, lossCaseStateLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'

const store = useStocktakeStore()
const router = useRouter()

const EMPTY = { status: '', department: '', search: '', overdue: false }
const filters = ref({ ...EMPTY })
const page = ref(1)
const PAGE_SIZE = 20
const STATES = Object.keys(LOSS_CASE_STATE_LABEL)

const listLoading = ref(false)
async function load(): Promise<void> {
  listLoading.value = true
  try {
    const f: Record<string, unknown> = {}
    if (filters.value.status) f.status = filters.value.status
    if (filters.value.department) f.department = filters.value.department
    if (filters.value.search) f.search = filters.value.search
    if (filters.value.overdue) f.overdue = 1
    await store.fetchLossList(f, page.value, PAGE_SIZE)
  } finally {
    listLoading.value = false
  }
}

function applyFilter(): void {
  page.value = 1
  load()
}
function clearFilters(): void {
  filters.value = { ...EMPTY }
  applyFilter()
}
const hasFilter = () => !!(filters.value.status || filters.value.department || filters.value.search || filters.value.overdue)

function open(name: string): void {
  router.push({ name: 'AssetLossCaseDetail', params: { id: name } })
}

function deadlineText(d?: number | null): string {
  if (d === null || d === undefined) return '—'
  return d >= 0 ? `Còn ${d} ngày` : `Quá hạn ${-d} ngày`
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.error"
    :is-empty="!store.lossItems.length"
    empty-title="Chưa có hồ sơ tài sản bị mất nào"
    empty-hint="Hồ sơ được lập từ phiên kiểm kê khi chọn hướng xử lý «Lập hồ sơ thiếu mất»; hoặc xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Hồ sơ tài sản bị mất"
        subtitle="Điều tra nguyên nhân, xác định trách nhiệm, trình cấp có thẩm quyền và ghi giảm sổ.">
        <template #actions>
          <router-link :to="{ name: 'StocktakeList' }" class="btn-ghost text-sm">Phiên kiểm kê</router-link>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Tên thiết bị</span>
          <input v-model="filters.search" class="form-input" aria-label="Tìm theo tên thiết bị" @keydown.enter="applyFilter" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="filters.status" class="form-input" aria-label="Lọc trạng thái" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ LOSS_CASE_STATE_LABEL[s] }}</option>
          </select>
        </label>
        <div class="min-w-48 text-sm">
          <span class="block text-xs text-slate-500">Khoa</span>
          <SmartSelect id="alc-filter-dept" v-model="filters.department" doctype="AC Department" placeholder="Tất cả" @update:model-value="applyFilter" />
        </div>
        <label class="flex items-center gap-1 text-sm">
          <input v-model="filters.overdue" type="checkbox" aria-label="Chỉ hồ sơ quá hạn điều tra" @change="applyFilter" /> Quá hạn điều tra
        </label>
        <button v-if="hasFilter()" class="btn-ghost text-sm" @click="clearFilters">Xoá bộ lọc</button>
      </div>
    </template>

    <div class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>Thiết bị</th><th>Khoa</th><th>Ngày phát hiện</th><th>Hạn điều tra</th>
            <th class="num">Giá trị sổ</th><th>Trạng thái</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in store.lossItems" :key="r.name" class="cursor-pointer hover:bg-slate-50" tabindex="0"
            @click="open(r.name)" @keydown.enter="open(r.name)">
            <td>
              <div class="font-medium">{{ r.asset_name || r.asset }}</div>
              <div class="text-xs text-slate-500">{{ r.asset }}</div>
            </td>
            <td>{{ r.department_name || '—' }}</td>
            <td>{{ formatDate(r.discovered_date) }}</td>
            <td :class="(r.days_to_deadline ?? 1) < 0 ? 'font-medium text-red-700' : ''">
              {{ r.investigation_deadline ? formatDate(r.investigation_deadline) : '—' }}
              <span class="block text-xs">{{ deadlineText(r.days_to_deadline) }}</span>
            </td>
            <td class="num">{{ formatCurrency(r.book_value) }}</td>
            <td>
              <span class="rounded px-2 py-0.5 text-xs font-medium" :class="lossCaseStateClass(r.status)">
                {{ lossCaseStateLabel(r.status) }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.lossTotal }} hồ sơ</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.lossTotal" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
