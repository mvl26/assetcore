<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-01, S-13) — Danh sách phiên kiểm kê thiết bị + tỷ lệ định vị qua các năm.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import { useCapabilities } from '@/composables/useCapabilities'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import {
  STOCKTAKE_STATE_LABEL, STOCKTAKE_TYPES, stocktakeStateClass, stocktakeStateLabel,
} from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const store = useStocktakeStore()
const router = useRouter()
const { can } = useCapabilities()

const EMPTY_FILTERS = { status: '', stocktake_type: '', year: '', search: '' }
const filters = ref({ ...EMPTY_FILTERS })
const page = ref(1)
const PAGE_SIZE = 20
const STATES = Object.keys(STOCKTAKE_STATE_LABEL)
const thisYear = new Date().getFullYear()
const YEARS = Array.from({ length: 6 }, (_, i) => String(thisYear + 1 - i))

const listLoading = ref(false)
async function load(): Promise<void> {
  listLoading.value = true
  try {
    const f = Object.fromEntries(Object.entries(filters.value).filter(([, v]) => v !== ''))
    await store.fetchList(f, page.value, PAGE_SIZE)
  } finally {
    listLoading.value = false
  }
}

function applyFilter(): void {
  page.value = 1
  load()
}

function clearFilters(): void {
  filters.value = { ...EMPTY_FILTERS }
  applyFilter()
}

const hasFilter = () => Object.values(filters.value).some(v => v !== '')

function open(name: string): void {
  router.push({ name: 'StocktakeDetail', params: { id: name } })
}

function rate(v?: number | null): string {
  return v === null || v === undefined ? '—' : `${Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%`
}

onMounted(() => {
  load()
  store.fetchTrend()
})
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.error"
    :is-empty="!store.items.length"
    empty-title="Chưa có phiên kiểm kê nào"
    empty-hint="Tạo phiên kiểm kê định kỳ năm hoặc đột xuất; hoặc xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Phiên kiểm kê thiết bị"
        subtitle="Đối chiếu sổ tài sản với thực tế tại khoa — quét nhãn QR, xử lý chênh lệch, lập biên bản.">
        <template #actions>
          <router-link :to="{ name: 'AssetLossCaseList' }" class="btn-ghost text-sm">Hồ sơ tài sản bị mất</router-link>
          <router-link v-if="can('stocktake.create')" :to="{ name: 'StocktakeCreate' }" class="btn-primary text-sm">+ Tạo phiên</router-link>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Tiêu đề</span>
          <input v-model="filters.search" class="form-input" aria-label="Tìm theo tiêu đề phiên" @keydown.enter="applyFilter" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="filters.status" class="form-input" aria-label="Lọc trạng thái" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ STOCKTAKE_STATE_LABEL[s] }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Loại</span>
          <select v-model="filters.stocktake_type" class="form-input" aria-label="Lọc loại phiên" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="t in STOCKTAKE_TYPES" :key="t" :value="t">{{ t }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Năm chốt sổ</span>
          <select v-model="filters.year" class="form-input" aria-label="Lọc năm" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="y in YEARS" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
        <button v-if="hasFilter()" class="btn-ghost text-sm" @click="clearFilters">Xoá bộ lọc</button>
      </div>
      <div v-if="store.trend.length" class="mb-3 rounded border border-slate-200 bg-slate-50 p-3 text-sm" data-testid="stk-trend">
        <p class="mb-1 font-medium text-slate-700">Tỷ lệ định vị được thiết bị qua các năm</p>
        <ul class="flex flex-wrap gap-4">
          <li v-for="t in store.trend" :key="t.stocktake">
            <span class="text-slate-500">{{ t.year }}:</span>
            <span class="font-medium">{{ rate(t.location_rate) }}</span>
            <span class="text-xs text-slate-500"> ({{ t.found_count }}/{{ t.book_count }})</span>
          </li>
        </ul>
      </div>
    </template>

    <template #empty-action>
      <router-link v-if="can('stocktake.create')" :to="{ name: 'StocktakeCreate' }" class="btn-primary text-sm">
        + Tạo phiên kiểm kê đầu tiên
      </router-link>
    </template>

    <div class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>Tiêu đề</th><th>Loại</th><th>Ngày chốt sổ</th><th>Thời gian</th>
            <th class="num">Đã kiểm / sổ</th><th class="num">Tỷ lệ định vị</th><th>Trạng thái</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in store.items" :key="r.name" class="cursor-pointer hover:bg-slate-50" tabindex="0"
            @click="open(r.name)" @keydown.enter="open(r.name)">
            <td class="font-medium">{{ r.title }}</td>
            <td>{{ r.stocktake_type }}</td>
            <td>{{ formatDate(r.reference_date) }}</td>
            <td>{{ r.start_date ? formatDate(r.start_date) : '—' }} – {{ r.end_date ? formatDate(r.end_date) : '—' }}</td>
            <td class="num">{{ r.checked_count ?? 0 }} / {{ r.book_count ?? 0 }}</td>
            <td class="num">{{ rate(r.location_rate) }}</td>
            <td>
              <span class="rounded px-2 py-0.5 text-xs font-medium" :class="stocktakeStateClass(r.status)">
                {{ stocktakeStateLabel(r.status) }}
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.total }} phiên</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.total" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
