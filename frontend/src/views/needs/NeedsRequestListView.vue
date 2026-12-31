<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
import { ref, reactive, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useImm01Store } from '@/stores/imm01'
import { useRefDataStore } from '@/stores/imm00'
import type { NeedsRequestFilters, RequestType, NeedsRequestState, PriorityClass } from '@/types/imm01'
import {
  stateLabel, requestTypeLabel, priorityBadge, formatVnd,
} from '@/utils/wave2Labels'
import PageHeader from '@/components/common/PageHeader.vue'
import FilterToggleButton from '@/components/common/FilterToggleButton.vue'
import ListFilterBar, { type FilterChip } from '@/components/common/ListFilterBar.vue'
import BasePagination from '@/components/common/BasePagination.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import KpiCard from '@/components/common/KpiCard.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { useCapabilities } from '@/composables/useCapabilities'

const { can } = useCapabilities()
const router = useRouter()
const route  = useRoute()
const store  = useImm01Store()
const refData = useRefDataStore()

const WORKFLOW_STATES: NeedsRequestState[] = [
  'Draft', 'Submitted', 'Reviewing', 'Prioritized',
  'Budgeted', 'Pending Approval', 'Approved', 'Rejected',
]
const REQUEST_TYPES: RequestType[] = ['New', 'Replacement', 'Upgrade', 'Add-on']
const PRIORITY_CLASSES: PriorityClass[] = ['P1', 'P2', 'P3', 'P4']

const showFilters = ref(false)
const filters = reactive<{
  workflow_state: NeedsRequestState | ''
  request_type: RequestType | ''
  priority_class: PriorityClass | ''
  requesting_department: string
  search: string
  overdue: boolean
}>({
  workflow_state: '',
  request_type: '',
  priority_class: '',
  requesting_department: '',
  search: '',
  overdue: false,
})

const totalPages    = computed(() => Math.max(1, Math.ceil(store.total / store.pageSize)))
const totalApproved = computed(() => store.kpis?.by_state?.['Approved'] ?? 0)

const activeChips = computed<FilterChip[]>(() => {
  const chips: FilterChip[] = []
  if (filters.overdue)
    chips.push({ key: 'overdue', label: 'Chỉ phiếu quá hạn (> 30 ngày)' })
  if (filters.workflow_state)
    chips.push({ key: 'workflow_state', label: stateLabel(filters.workflow_state) })
  if (filters.request_type)
    chips.push({ key: 'request_type', label: requestTypeLabel(filters.request_type) })
  if (filters.priority_class)
    chips.push({ key: 'priority_class', label: `${filters.priority_class} • ${priorityBadge(filters.priority_class)}` })
  if (filters.requesting_department) {
    const d = refData.departments.find(x => x.name === filters.requesting_department)
    chips.push({ key: 'requesting_department', label: d?.department_name ?? filters.requesting_department })
  }
  if (filters.search.trim())
    chips.push({ key: 'search', label: `"${filters.search.trim()}"` })
  return chips
})

function buildPayload(): NeedsRequestFilters & { search?: string } {
  const f: NeedsRequestFilters & { search?: string } = {}
  // Overdue là filter SSoT server-side: BE tự áp state ∈ {Submitted,Reviewing} + tuổi
  // > 30 ngày → KHÔNG kèm workflow_state để tránh xung đột predicate.
  if (filters.overdue) f.overdue = 1
  if (filters.workflow_state) f.workflow_state = filters.workflow_state
  if (filters.request_type) f.request_type = filters.request_type
  if (filters.priority_class) f.priority_class = filters.priority_class
  if (filters.requesting_department) f.requesting_department = filters.requesting_department
  if (filters.search.trim()) f.search = filters.search.trim()
  return f
}

// ── Trạng thái nạp danh sách (AC-UX-047 lô 3 · biến thể D — 02 §14.2, khuôn §13.2) ─────────
// `stores/imm01.ts:43` dọn ô `error` ở đầu `fetchNeedsRequests`, NHƯNG `fetchKpis` (`:118`)
// ghi vào CÙNG ô đó. Bind thẳng `store.error` ⇒ một lượt nạp chỉ số hiệu suất hỏng sẽ xoá
// trắng danh sách đang hiển thị (INV-UX3-28). Vì vậy CHỤP lỗi ngay sau `await` của lượt nạp
// danh sách rồi trả ô dùng chung về sạch.
const loadError = ref<string | null>(null)

async function load(p = 1) {
  loadError.value = null
  store.error = null
  await store.fetchNeedsRequests(buildPayload(), p, store.pageSize)
  loadError.value = store.error ?? null
  if (loadError.value) store.error = null
}

/** Điểm vào DUY NHẤT của «Thử lại» — giữ nguyên bộ lọc VÀ trang đang xem (02 §14.4). */
function reload() { return load(store.page) }

function applyFilters() { return load(1) }
function clearChip(key: string) {
  if (key === 'overdue') filters.overdue = false
  else (filters as Record<string, string | boolean>)[key] = ''
  applyFilters()
}
function resetFilters() {
  filters.workflow_state = ''
  filters.request_type = ''
  filters.priority_class = ''
  filters.requesting_department = ''
  filters.search = ''
  filters.overdue = false
  load(1)
}

// Chữ trạng thái rỗng — SSoT là bảng copy 02 §14.4 (LL-FE-53: 100% tiếng Việt).
const emptyTitle = computed(() =>
  activeChips.value.length > 0 ? 'Không có đề xuất nào phù hợp' : 'Chưa có đề xuất nhu cầu nào',
)
const emptyHint =
  'Đề xuất nhu cầu là bước đầu của vòng đời thiết bị — khoa/phòng lập, phòng vật tư thẩm định.'
/** KPI "Phiếu tồn quá 30 ngày" bấm được → bật/tắt lọc overdue (SSoT server). */
function toggleOverdue() {
  filters.overdue = !filters.overdue
  applyFilters()
}
function quickFilter(key: keyof typeof filters, value: string) {
  if (!value) return
  if ((filters as Record<string, string | boolean>)[key] === value) return
  ;(filters as Record<string, string | boolean>)[key] = value
  showFilters.value = false
  applyFilters()
}

function goCreate()          { router.push({ name: 'NeedsRequestCreate' }) }
function goDetail(n: string) { router.push({ name: 'NeedsRequestDetail', params: { id: n } }) }
function goPage(p: number)   { return load(p) }

onMounted(async () => {
  // Deep-link từ thông báo escalation "phiếu nhu cầu quá hạn" (?overdue=1) → mở sẵn
  // danh sách đã lọc phiếu quá hạn (điểm đến hành động cho Needs Manager).
  if (route.query.overdue === '1' || route.query.overdue === 'true') filters.overdue = true
  // TUẦN TỰ (02 §14.4): nạp danh sách xong mới nạp chỉ số — chạy song song thì lỗi của chỉ số
  // có thể rơi vào ô dùng chung ĐÚNG lúc lượt nạp danh sách đang chụp lỗi.
  await load(1)
  store.fetchKpis()
  refData.fetchAll()
})
</script>

<template>
  <div>
    <ListPageShell
      :loading="store.loading"
      :error-message="loadError"
      :is-empty="!store.needsRequests.length"
      :empty-title="emptyTitle"
      :empty-hint="emptyHint"
      @retry="reload">
      <template #header>
    <PageHeader
      title="Đề xuất nhu cầu thiết bị"
      :subtitle="`Tổng ${store.total} đề xuất — tiếp nhận, chấm điểm ưu tiên và lập dự toán.`"
    >
      <template #actions>
        <FilterToggleButton v-model="showFilters" :count="activeChips.length" />
        <button v-if="can('needs.create')" class="btn-primary shrink-0" @click="goCreate">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
          </svg>
          Tạo đề xuất
        </button>
      </template>
    </PageHeader>
      </template>

      <template #filters>
    <ListFilterBar
      v-model:search="filters.search"
      :show="showFilters"
      :chips="activeChips"
      search-placeholder="Tìm theo mã phiếu hoặc tên model..."
      @apply="applyFilters"
      @reset="resetFilters"
      @clear-chip="clearChip"
    >
      <template #fields>
        <select v-model="filters.workflow_state" class="form-select text-sm" @change="applyFilters">
          <option value="">Tất cả trạng thái</option>
          <option v-for="s in WORKFLOW_STATES" :key="s" :value="s">{{ stateLabel(s) }}</option>
        </select>
        <select v-model="filters.request_type" class="form-select text-sm" @change="applyFilters">
          <option value="">Tất cả loại đề xuất</option>
          <option v-for="t in REQUEST_TYPES" :key="t" :value="t">{{ requestTypeLabel(t) }}</option>
        </select>
        <select v-model="filters.priority_class" class="form-select text-sm" @change="applyFilters">
          <option value="">Tất cả mức ưu tiên</option>
          <option v-for="p in PRIORITY_CLASSES" :key="p" :value="p">{{ p }} — {{ priorityBadge(p) }}</option>
        </select>
        <select v-model="filters.requesting_department" class="form-select text-sm" @change="applyFilters">
          <option value="">Tất cả khoa/phòng</option>
          <option v-for="d in refData.departments" :key="d.name" :value="d.name">{{ d.department_name }}</option>
        </select>
      </template>
    </ListFilterBar>
      </template>

      <template #skeleton><SkeletonLoader variant="table" :rows="6" /></template>

      <template #empty-action>
        <button
          v-if="activeChips.length > 0"
          class="text-xs text-brand-600 hover:text-brand-700 font-medium underline"
          @click="resetFilters"
        >Xóa bộ lọc để xem tất cả</button>
        <button v-else-if="can('needs.create')" class="btn-primary" @click="goCreate">
          Tạo đề xuất nhu cầu
        </button>
      </template>

      <!-- Dải chỉ số hiệu suất — `#summary` CHỈ render ở trạng thái rỗng/có-dữ-liệu ⇒ hết cảnh
           in số của một lượt nạp hỏng (INV-UX3-27). -->
      <template #summary>
    <div v-if="store.kpis" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
      <KpiCard
        :label="'Phiếu tồn quá 30 ngày'"
        :value="store.kpis.backlog_over_30d"
        :color="store.kpis.backlog_over_30d > 0 ? 'warning' : 'neutral'"
        role="button"
        tabindex="0"
        class="cursor-pointer transition-shadow"
        :class="filters.overdue ? 'ring-2 ring-amber-400 rounded-xl' : 'hover:ring-1 hover:ring-amber-200 rounded-xl'"
        :title="filters.overdue ? 'Bỏ lọc phiếu quá hạn' : 'Bấm để lọc chỉ phiếu quá hạn (> 30 ngày, Đã gửi/Đang rà soát)'"
        @click="toggleOverdue"
        @keydown.enter="toggleOverdue"
        @keydown.space.prevent="toggleOverdue"
      />
      <KpiCard
        :label="'Tỷ lệ qua kiểm tra ban đầu'"
        :value="`${store.kpis.g01_pass_rate.toFixed(1)}%`"
        color="success"
      />
      <KpiCard
        :label="'Tỷ lệ sử dụng ngân sách'"
        :value="`${store.kpis.envelope_utilization.toFixed(1)}%`"
        color="primary"
      />
      <KpiCard
        :label="'Đã được duyệt'"
        :value="totalApproved"
        color="success"
      />
    </div>
      </template>

      <template #toolbar>
      <div class="flex items-center justify-between px-4 py-3 border-b border-slate-100 bg-slate-50/60">
        <span class="text-xs text-slate-500">
          <span v-if="activeChips.length > 0">
            Kết quả lọc: <strong class="text-slate-700">{{ store.total }}</strong> phiếu
          </span>
          <span v-else>
            Hiển thị <strong class="text-slate-700">{{ store.needsRequests.length }}</strong> / {{ store.total }} phiếu
          </span>
        </span>
        <div v-if="activeChips.length > 0" class="flex items-center gap-2">
          <span class="text-xs text-slate-400">{{ activeChips.length }} bộ lọc đang áp dụng</span>
          <button class="text-xs text-red-500 hover:text-red-700 font-medium" @click="resetFilters">Xóa tất cả</button>
        </div>
      </div>
      </template>

        <!-- Mobile cards -->
        <div class="mobile-card-list sm:hidden">
          <div
            v-for="nr in store.needsRequests"
            :key="nr.name"
            class="mobile-card"
            @click="goDetail(nr.name)"
          >
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-sm font-semibold text-brand-700">{{ nr.name }}</span>
              <StatusBadge :state="nr.workflow_state" />
            </div>
            <p class="text-sm font-medium text-slate-900 truncate">{{ nr.device_model_name || nr.device_model_ref || '—' }}</p>
            <div class="flex flex-wrap gap-x-2 gap-y-1 mt-1.5 text-xs text-slate-500">
              <span>{{ requestTypeLabel(nr.request_type) }}</span>
              <span v-if="nr.department_name || nr.requesting_department">· {{ nr.department_name || nr.requesting_department }}</span>
              <span v-if="nr.priority_class">· {{ priorityBadge(nr.priority_class) }}</span>
              <span v-if="nr.tco_5y">· {{ formatVnd(nr.tco_5y) }}</span>
              <span v-if="nr.is_overdue" class="nr-age-overdue">· Quá hạn {{ nr.age_days }} ngày ⚠</span>
              <span v-else-if="nr.age_days != null">· {{ nr.age_days }} ngày</span>
            </div>
          </div>
        </div>

        <!-- Desktop table -->
        <div class="hidden sm:block overflow-x-auto animate-fade-in">
          <table class="w-full">
            <thead>
              <tr>
                <th class="table-header">Mã phiếu</th>
                <th class="table-header">Loại đề xuất</th>
                <th class="table-header">Khoa đề xuất</th>
                <th class="table-header">Mẫu thiết bị</th>
                <th class="table-header text-right">Số lượng</th>
                <th class="table-header">Mức ưu tiên</th>
                <th class="table-header text-right">Tổng chi phí 5 năm</th>
                <th class="table-header">Trạng thái</th>
                <th class="table-header text-right">Số ngày treo</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(nr, idx) in store.needsRequests"
                :key="nr.name"
                class="table-row animate-fade-in"
                :class="[`stagger-${Math.min(idx + 1, 8)}`, { 'nr-overdue-row': nr.is_overdue }]"
                @click="goDetail(nr.name)"
              >
                <td class="table-cell">
                  <span class="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded text-slate-700">{{ nr.name }}</span>
                </td>
                <td class="table-cell">
                  <button
  class="link-cell" :title="`Lọc: ${requestTypeLabel(nr.request_type)}`"
                          @click.stop="quickFilter('request_type', nr.request_type)">
                    {{ requestTypeLabel(nr.request_type) }}
                  </button>
                </td>
                <td class="table-cell">
                  <button
  v-if="nr.requesting_department" class="link-cell"
                          :title="`Lọc: ${nr.requesting_department}`"
                          @click.stop="quickFilter('requesting_department', nr.requesting_department)">
                    {{ nr.department_name || nr.requesting_department }}
                  </button>
                  <span v-else class="text-slate-400">—</span>
                </td>
                <td class="table-cell">{{ nr.device_model_name || nr.device_model_ref }}</td>
                <td class="table-cell text-right">{{ nr.quantity }}</td>
                <td class="table-cell">
                  <button
                    v-if="nr.priority_class"
                    type="button"
                    :class="['priority-pill', `priority-${nr.priority_class}`]"
                    :title="`Lọc: ${nr.priority_class}`"
                    @click.stop="quickFilter('priority_class', nr.priority_class)"
                  >
  {{ priorityBadge(nr.priority_class) }}
  </button>
                  <span v-else class="text-slate-400">—</span>
                </td>
                <td class="table-cell text-right">{{ formatVnd(nr.tco_5y) }}</td>
                <td class="table-cell">
                  <button
                    type="button"
                    class="bg-transparent border-0 p-0 cursor-pointer"
                    :title="`Lọc trạng thái: ${stateLabel(nr.workflow_state)}`"
                    @click.stop="quickFilter('workflow_state', nr.workflow_state)"
                  >
                    <StatusBadge :state="nr.workflow_state" />
                  </button>
                </td>
                <td class="table-cell text-right">
                  <span
                    v-if="nr.age_days != null"
                    :class="nr.is_overdue ? 'nr-age-overdue' : 'text-slate-500'"
                    :title="nr.is_overdue ? 'Quá hạn xử lý (treo > 30 ngày ở Đã gửi/Đang rà soát)' : ''"
                  >
                    {{ nr.age_days }} ngày<span v-if="nr.is_overdue" aria-hidden="true"> ⚠</span>
                  </span>
                  <span v-else class="text-slate-400">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

      <template #pagination>
        <BasePagination :pagination="{ page: store.page, total_pages: totalPages, total: store.total, page_size: store.pageSize }" @page-change="goPage" />
      </template>
    </ListPageShell>
  </div>
</template>

<style scoped>
.link-cell { background: none; border: none; padding: 0; color: #333e48; cursor: pointer; text-align: left; font: inherit; }
.link-cell:hover { color: #0b7468; text-decoration: underline; text-decoration-style: dotted; text-underline-offset: 2px; }

/* Priority pills (4 levels) — DS semantic palette */
.priority-pill {
  display: inline-flex; align-items: center;
  padding: 2px 8px; border-radius: 9999px;
  font-size: 11px; font-weight: 600;
  border: 0; cursor: pointer;
  transition: box-shadow 120ms;
}
.priority-pill:hover { box-shadow: 0 0 0 2px rgba(0,0,0,0.06); }
.priority-P1 { background: #fef2f2; color: #b91c1c; }
.priority-P2 { background: #fffbeb; color: #a16207; }
.priority-P3 { background: #e6faf7; color: #095c53; }
.priority-P4 { background: #eef2f4; color: #4a5661; }

/* Phiếu quá hạn (> 30 ngày ở Đã gửi/Đang rà soát) — cảnh báo trực quan */
.nr-overdue-row { background: #fffbeb; }
.nr-overdue-row:hover { background: #fef3c7; }
.nr-age-overdue { color: #b45309; font-weight: 600; }
</style>

