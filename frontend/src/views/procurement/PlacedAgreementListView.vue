<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b (P-01, BR-03-23) — Danh sách hợp đồng đặt, mượn, thuê thiết bị.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { usePlacedAgreementStore } from '@/stores/imm03'
import { useCapabilities } from '@/composables/useCapabilities'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { PLACED_AGREEMENT_TYPES, PLACED_STATE_LABEL, placedStateClass, placedStateLabel } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const store = usePlacedAgreementStore()
const router = useRouter()
const { can } = useCapabilities()

const filters = ref({ agreement_type: '', supplier: '', department: '', status: '', expiring_within_days: '', search: '' })
const page = ref(1)
const PAGE_SIZE = 20
const STATES = Object.keys(PLACED_STATE_LABEL)

const listLoading = ref(false)
async function load(): Promise<void> {
  listLoading.value = true
  try {
    const f = Object.fromEntries(Object.entries(filters.value).filter(([, v]) => v !== '' && v !== null))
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
  filters.value = { agreement_type: '', supplier: '', department: '', status: '', expiring_within_days: '', search: '' }
  applyFilter()
}

const hasFilter = () => Object.values(filters.value).some(v => v !== '' && v !== null)

function open(name: string): void {
  router.push({ name: 'PlacedAgreementDetail', params: { id: name } })
}

function daysText(d?: number | null): string {
  if (d === null || d === undefined) return '—'
  return d >= 0 ? `${d} ngày` : `Quá ${-d} ngày`
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.error"
    :is-empty="!store.items.length"
    empty-title="Chưa có hợp đồng đặt, mượn thiết bị nào"
    empty-hint="Soạn hợp đồng khi nhà cung cấp đặt, cho mượn hoặc cho thuê thiết bị; hoặc xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader
title="Hợp đồng đặt, mượn, thuê thiết bị"
        subtitle="Thiết bị thuộc sở hữu bên thứ ba — vẫn bảo trì, hiệu chuẩn; không tính hao mòn, không thanh lý.">
        <template #actions>
          <router-link :to="{ name: 'PlacedEquipmentReport' }" class="btn-ghost text-sm">Báo cáo thiết bị đang sử dụng</router-link>
          <router-link v-if="can('procurement.create')" :to="{ name: 'PlacedAgreementCreate' }" class="btn-primary text-sm">+ Soạn hợp đồng</router-link>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Số hợp đồng</span>
          <input v-model="filters.search" class="form-input" aria-label="Tìm số hợp đồng" @keydown.enter="applyFilter" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Loại</span>
          <select v-model="filters.agreement_type" class="form-input" aria-label="Lọc loại hợp đồng" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="t in PLACED_AGREEMENT_TYPES" :key="t" :value="t">{{ t }}</option>
          </select>
        </label>
        <label class="min-w-48 text-sm">
          <span class="block text-xs text-slate-500">Nhà cung cấp</span>
          <SmartSelect id="placed-filter-supplier" v-model="filters.supplier" doctype="AC Supplier" placeholder="Tất cả" @update:model-value="applyFilter" />
        </label>
        <label class="min-w-48 text-sm">
          <span class="block text-xs text-slate-500">Khoa</span>
          <SmartSelect id="placed-filter-department" v-model="filters.department" doctype="AC Department" placeholder="Tất cả" @update:model-value="applyFilter" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="filters.status" class="form-input" aria-label="Lọc trạng thái" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ PLACED_STATE_LABEL[s] }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Sắp hết hạn trong</span>
          <select v-model="filters.expiring_within_days" class="form-input" aria-label="Lọc sắp hết hạn" @change="applyFilter">
            <option value="">—</option>
            <option value="30">30 ngày</option>
            <option value="60">60 ngày</option>
            <option value="90">90 ngày</option>
          </select>
        </label>
        <button v-if="hasFilter()" class="btn-ghost text-sm" @click="clearFilters">Xoá bộ lọc</button>
      </div>
    </template>

    <template #empty-action>
      <router-link v-if="can('procurement.create')" :to="{ name: 'PlacedAgreementCreate' }" class="btn-primary text-sm">
        + Soạn hợp đồng đầu tiên
      </router-link>
    </template>

    <div class="overflow-x-auto">
    <table class="data-table">
      <thead>
        <tr>
          <th>Số hợp đồng</th><th>Nhà cung cấp</th><th>Loại</th><th>Khoa</th><th>Hiệu lực</th>
          <th class="num">Còn lại</th><th class="num">Thiết bị</th><th>Trạng thái</th>
        </tr>
      </thead>
      <tbody>
        <tr
v-for="r in store.items" :key="r.name" class="cursor-pointer hover:bg-slate-50" tabindex="0"
          @click="open(r.name)" @keydown.enter="open(r.name)">
          <td class="font-medium">{{ r.contract_no }}</td>
          <td>{{ r.supplier_name }}</td>
          <td>{{ r.agreement_type }}</td>
          <td>{{ r.department_name || '—' }}</td>
          <td>{{ formatDate(r.start_date) }} – {{ formatDate(r.end_date) }}</td>
          <td class="num" :class="(r.days_to_end ?? 999) < 30 ? 'font-medium text-amber-700' : ''">{{ daysText(r.days_to_end) }}</td>
          <td class="num">{{ r.asset_count }}</td>
          <td>
            <span class="rounded px-2 py-0.5 text-xs font-medium" :class="placedStateClass(r.status)">
              {{ placedStateLabel(r.status) }}
            </span>
          </td>
        </tr>
      </tbody>
    </table>
    </div>

    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.total }} hợp đồng</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.total" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
