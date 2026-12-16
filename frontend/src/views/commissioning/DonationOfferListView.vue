<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.1 — Danh sách đề nghị tài trợ, viện trợ, tặng cho (G2-09, G2-10).
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useDonationStore } from '@/stores/donation'
import { useCapabilities } from '@/composables/useCapabilities'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import {
  DONATION_FORMS, DONATION_STATE_LABEL, DONOR_TYPES, donationStateClass, donationStateLabel,
} from '@/constants/labels'
import { formatCurrency } from '@/utils/formatters'

const store = useDonationStore()
const router = useRouter()
const { can } = useCapabilities()

const EMPTY = { workflow_state: '', donor_type: '', donation_form: '', year: '', search: '' }
const filters = ref({ ...EMPTY })
const page = ref(1)
const PAGE_SIZE = 20
const STATES = Object.keys(DONATION_STATE_LABEL)
const THIS_YEAR = new Date().getFullYear()
const YEARS = Array.from({ length: 6 }, (_, i) => String(THIS_YEAR - i))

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
  filters.value = { ...EMPTY }
  applyFilter()
}

const hasFilter = () => Object.values(filters.value).some(v => v !== '' && v !== null)

function open(name: string): void {
  router.push({ name: 'DonationOfferDetail', params: { id: name } })
}

/** Điểm chỉ có nghĩa sau khi đã chấm ít nhất một câu (BE trả 0 khi chưa chấm). */
function scoreText(score: number, state: string): string {
  if (state === 'Received' && !score) return '—'
  return `${Math.round(score)}%`
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.error"
    :is-empty="!store.items.length"
    empty-title="Chưa có đề nghị tài trợ nào"
    empty-hint="Ghi nhận khi có tổ chức, cá nhân đề nghị tặng, viện trợ thiết bị; hoặc xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Tiếp nhận thiết bị tài trợ, viện trợ, tặng cho"
        subtitle="Đánh giá theo bộ tiêu chí, trình hội đồng và quyết định tiếp nhận; mỗi chiếc được chấp nhận sinh một phiếu nghiệm thu.">
        <template #actions>
          <router-link :to="{ name: 'DonationAnnualReport' }" class="btn-secondary text-sm">Báo cáo theo năm</router-link>
          <router-link v-if="can('donation.create')" :to="{ name: 'DonationOfferCreate' }" class="btn-primary text-sm">+ Ghi nhận đề nghị</router-link>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Bên tặng</span>
          <input v-model="filters.search" class="form-input" aria-label="Tìm theo tên bên tặng" @keydown.enter="applyFilter" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="filters.workflow_state" class="form-input" aria-label="Lọc trạng thái" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ DONATION_STATE_LABEL[s] }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Loại bên tặng</span>
          <select v-model="filters.donor_type" class="form-input" aria-label="Lọc loại bên tặng" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="t in DONOR_TYPES" :key="t" :value="t">{{ t }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Hình thức</span>
          <select v-model="filters.donation_form" class="form-input" aria-label="Lọc hình thức" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="f in DONATION_FORMS" :key="f" :value="f">{{ f }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Năm ghi nhận</span>
          <select v-model="filters.year" class="form-input" aria-label="Lọc năm ghi nhận" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="y in YEARS" :key="y" :value="y">{{ y }}</option>
          </select>
        </label>
        <button v-if="hasFilter()" class="btn-ghost text-sm" @click="clearFilters">Xoá bộ lọc</button>
      </div>
    </template>

    <template #empty-action>
      <router-link v-if="can('donation.create')" :to="{ name: 'DonationOfferCreate' }" class="btn-primary text-sm">
        + Ghi nhận đề nghị đầu tiên
      </router-link>
    </template>

    <div class="overflow-x-auto">
    <table class="data-table">
      <thead>
        <tr>
          <th>Bên tặng</th><th>Hình thức</th><th>Khoa nhận</th><th>Trạng thái</th>
          <th class="num">Số chiếc</th><th class="num">Giá trị ghi sổ</th><th class="num">Điểm đánh giá</th>
        </tr>
      </thead>
      <tbody>
        <tr
v-for="r in store.items" :key="r.name" class="cursor-pointer hover:bg-slate-50" tabindex="0"
          @click="open(r.name)" @keydown.enter="open(r.name)">
          <td>
            <div class="font-medium">{{ r.donor_name }}</div>
            <div class="text-xs text-slate-500">{{ r.donor_type }} · <span class="font-mono">{{ r.name }}</span></div>
          </td>
          <td>{{ r.donation_form }}</td>
          <td>{{ r.receiving_department_name || '—' }}</td>
          <td>
            <span class="rounded px-2 py-0.5 text-xs font-medium" :class="donationStateClass(r.workflow_state)">
              {{ donationStateLabel(r.workflow_state) }}
            </span>
            <span v-if="r.has_used_equipment" class="ml-1 text-xs text-amber-700">Có máy đã qua sử dụng</span>
          </td>
          <td class="num">{{ r.unit_count }}</td>
          <td class="num">{{ r.recognized_value ? formatCurrency(r.recognized_value) : '—' }}</td>
          <td class="num">
            {{ scoreText(r.assessment_score, r.workflow_state) }}
            <span v-if="r.critical_fail" class="ml-1 text-xs font-medium text-danger-700" title="Có tiêu chí bắt buộc không đạt">★ không đạt</span>
          </td>
        </tr>
      </tbody>
    </table>
    </div>

    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.total }} đề nghị</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.total" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
