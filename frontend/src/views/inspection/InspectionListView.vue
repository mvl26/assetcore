<script setup lang="ts">
// IMM-11 P1-E2 — Danh sách phiếu kiểm định (06 §P1-E2.2.1).
// Bộ lọc drill từ dashboard qua query (`?result=Không đạt`, `?status=overdue`).
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCapabilities } from '@/composables/useCapabilities'
import { useInspectionStore } from '@/stores/imm11'
import type { InspectionListFilters } from '@/api/imm11'
import { formatDate } from '@/utils/formatters'
import {
  INSPECTION_RESULT_OPTIONS, INSPECTION_STATE_LABEL, INSPECTION_TYPE_OPTIONS,
  inspectionResultClass, inspectionStateClass, inspectionStateLabel,
} from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'

const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const store = useInspectionStore()

const q = (k: string) => (route.query[k] as string) || ''
const fState = ref(q('workflow_state'))
const fResult = ref(q('result'))
const fType = ref(q('inspection_type'))
const fOverdue = ref(q('status') === 'overdue')
const fAsset = ref(q('asset'))
const fDept = ref(q('department'))
const scope = ref<'all' | 'mine'>(q('scope') === 'mine' ? 'mine' : 'all')
const page = ref(1)
const PAGE_SIZE = 20

const STATES = Object.entries(INSPECTION_STATE_LABEL).map(([value, label]) => ({ value, label }))
const totalPages = computed(() => Math.max(1, Math.ceil(store.total / PAGE_SIZE)))
const hasFilter = computed(() =>
  !!(fState.value || fResult.value || fType.value || fOverdue.value || fAsset.value || fDept.value))
const emptyTitle = computed(() => hasFilter.value
  ? 'Không có phiếu kiểm định nào phù hợp'
  : 'Chưa có phiếu kiểm định')
const emptyHint = 'Lập kế hoạch cho thiết bị thuộc danh mục phải kiểm định.'

function filters(): InspectionListFilters {
  const f: InspectionListFilters = {}
  if (fState.value) f.workflow_state = fState.value
  if (fResult.value) f.result = fResult.value
  if (fType.value) f.inspection_type = fType.value
  if (fAsset.value) f.asset = fAsset.value
  if (fDept.value) f.department = fDept.value
  if (fOverdue.value) f.status = 'overdue'
  return f
}

async function load(p = 1): Promise<void> {
  page.value = p
  await store.fetchList(filters(), scope.value, p, PAGE_SIZE)
}

function reset(): void {
  fState.value = ''; fResult.value = ''; fType.value = ''; fOverdue.value = false; fAsset.value = ''; fDept.value = ''
  load(1)
}

function setScope(s: 'all' | 'mine'): void {
  scope.value = s
  load(1)
}

watch(() => [route.query.result, route.query.status, route.query.asset], () => {
  fResult.value = q('result'); fOverdue.value = q('status') === 'overdue'; fAsset.value = q('asset')
  load(1)
})

onMounted(() => load(1))
</script>

<template>
  <ListPageShell
    :loading="store.loading"
    :error-message="store.error"
    :is-empty="!store.items.length"
    :empty-title="emptyTitle"
    :empty-hint="emptyHint"
    @retry="load(page)">
    <template #header>
      <PageHeader
        title="Phiếu kiểm định"
        :subtitle="`Tổng ${store.total} phiếu`"
        :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection/dashboard' }, { label: 'Danh sách' }]">
        <template #actions>
          <button class="btn-ghost text-sm" @click="router.push('/inspection/regulations')">
            Danh mục phải kiểm định
          </button>
          <button v-if="can('inspection.create')" class="btn-primary" data-testid="btn-create"
            @click="router.push('/inspection/new')">
            Lập kế hoạch kiểm định
          </button>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="card p-4 mb-4 flex flex-wrap gap-3 items-end" data-testid="inspection-filters">
        <div class="flex gap-1" role="tablist" aria-label="Phạm vi">
          <button role="tab" :aria-selected="scope === 'all'" class="btn-ghost text-sm"
            :class="{ 'font-semibold': scope === 'all' }" @click="setScope('all')">Tất cả</button>
          <button role="tab" :aria-selected="scope === 'mine'" class="btn-ghost text-sm"
            :class="{ 'font-semibold': scope === 'mine' }" data-testid="tab-mine"
            @click="setScope('mine')">Phiếu của tôi</button>
        </div>
        <div class="form-group">
          <label class="form-label" for="f-state">Trạng thái</label>
          <select id="f-state" v-model="fState" class="form-select" @change="load(1)">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s.value" :value="s.value">{{ s.label }}</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="f-result">Kết quả</label>
          <select id="f-result" v-model="fResult" class="form-select" @change="load(1)">
            <option value="">Tất cả</option>
            <option v-for="r in INSPECTION_RESULT_OPTIONS" :key="r" :value="r">{{ r }}</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="f-type">Loại kiểm định</label>
          <select id="f-type" v-model="fType" class="form-select" @change="load(1)">
            <option value="">Tất cả</option>
            <option v-for="t in INSPECTION_TYPE_OPTIONS" :key="t" :value="t">{{ t }}</option>
          </select>
        </div>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="fOverdue" type="checkbox" @change="load(1)" /> Quá ngày dự kiến
        </label>
        <button v-if="hasFilter" class="btn-ghost text-sm" @click="reset">Xoá bộ lọc</button>
      </div>
    </template>

    <table class="table w-full text-sm" data-testid="inspection-table">
      <thead>
        <tr>
          <th>Mã phiếu</th><th>Thiết bị</th><th>Khoa</th><th>Loại thiết bị</th>
          <th>Loại kiểm định</th><th>Trạng thái</th><th>Ngày</th><th>Kết quả</th>
          <th>Hạn đến</th><th>Tổ chức kiểm định</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in store.items" :key="r.name" class="cursor-pointer hover:bg-gray-50"
          data-testid="inspection-row" @click="router.push(`/inspection/${r.name}`)">
          <td class="font-mono">{{ r.name }}</td>
          <td>{{ r.asset_name || r.asset }} <span class="text-gray-400">({{ r.asset }})</span></td>
          <td>{{ r.department || '—' }}</td>
          <td>{{ r.device_type_name || r.regulation }}</td>
          <td>{{ r.inspection_type }}</td>
          <td>
            <span class="badge" :class="inspectionStateClass(r.workflow_state)">
              {{ inspectionStateLabel(r.workflow_state) }}
            </span>
            <span v-if="r.is_overdue_plan" class="badge bg-red-100 text-red-700 ml-1">Quá ngày dự kiến</span>
          </td>
          <td>{{ formatDate(r.inspection_date || r.planned_date) }}</td>
          <td>
            <span v-if="r.result" class="badge" :class="inspectionResultClass(r.result)">{{ r.result }}</span>
            <span v-else class="text-gray-400">—</span>
          </td>
          <td>{{ formatDate(r.valid_until) }}</td>
          <td>{{ r.inspection_org || '—' }}</td>
        </tr>
      </tbody>
    </table>

    <template #pagination>
      <div v-if="totalPages > 1" class="flex justify-end gap-2 p-3" data-testid="pager">
        <button class="btn-ghost text-sm" :disabled="page <= 1" @click="load(page - 1)">Trước</button>
        <span class="text-sm self-center">Trang {{ page }}/{{ totalPages }}</span>
        <button class="btn-ghost text-sm" :disabled="page >= totalPages" @click="load(page + 1)">Sau</button>
      </div>
    </template>
  </ListPageShell>
</template>
