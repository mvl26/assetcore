<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  listPmSchedules, getPmSchedule, createPmSchedule, updatePmSchedule, deletePmSchedule,
  type PmSchedule,
} from '@/api/imm00'
import { translateStatus, getStatusColor, formatDate, translatePmType } from '@/utils/formatters'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import DateInput from '@/components/common/DateInput.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import FilterToggleButton from '@/components/common/FilterToggleButton.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { useMasterDataStore } from '@/stores/masterData'
import { useAcUserStore } from '@/stores/acUsers'
import { useApi } from '@/composables/useApi'
import { useAuthStore } from '@/stores/auth'

const masterStore = useMasterDataStore()
const acUsers = useAcUserStore()
const apiCall = useApi()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
// Quyền tạo lịch PM — chỉ phụ thuộc capability từ auth store, KHÔNG phụ thuộc sidebar/module-context hydration.
const canCreatePm = computed(() => auth.can('pm.create'))
const showFilters = ref(false)
// AC-CR-94 — deep-link «Xem tất cả» từ tab «Bản ghi liên quan» của một thiết bị:
// `/pm/schedules?asset=<mã>`. Khoá `asset` là khoá màn ĐÍCH đọc (khớp
// `DOCTYPE_LIST_TARGET['PM Schedule'].queryKey`, khoá bằng
// `router/connectionsListParity.test.ts`); BE `list_pm_schedules` dịch sang cột
// `asset_ref`. TUYỆT ĐỐI KHÔNG kèm status/pm_type mặc định — ô liên quan đếm MỌI
// lịch của thiết bị (kể cả Paused/Suspended); thêm lọc ẩn ⇒ ô báo 3 mà bảng ra 2.
const filters = ref({ pm_type: '', status: '', search: '', asset: (route.query.asset as string) || '' })

const PM_TYPES = ['Quarterly', 'Tri-Annual', 'Semi-Annual', 'Annual', 'Ad-hoc']
// Nhãn pm_type: dùng SSoT translatePmType (@/utils/formatters) — không map cục bộ.
const STATUS_OPTIONS = ['Active', 'Paused', 'Suspended']

// Lọc SERVER-SIDE: BE list_pm_schedules áp pm_type/status/search + phân trang.
// KHÔNG lọc client trên trang bị cắt (bug cũ: chỉ lọc 30 dòng đầu).
interface FilterChip { key: 'pm_type' | 'status' | 'search' | 'asset'; label: string }
// Nhãn chip thiết bị: tên đọc được của dòng đầu khớp mã (BE list_pm_schedules đã enrich
// `asset_name`), lùi về MÃ khi chưa có tên — không bao giờ để chip rỗng/lộ fieldname.
const assetChipLabel = computed(() => {
  const code = filters.value.asset
  if (!code) return ''
  const hit = items.value.find(s => s.asset_ref === code)
  return hit?.asset_name || hit?.asset_code || code
})
const activeChips = computed<FilterChip[]>(() => {
  const chips: FilterChip[] = []
  if (filters.value.asset) chips.push({ key: 'asset', label: `Thiết bị: ${assetChipLabel.value}` })
  if (filters.value.pm_type) chips.push({ key: 'pm_type', label: translatePmType(filters.value.pm_type) })
  if (filters.value.status) chips.push({ key: 'status', label: translateStatus(filters.value.status) })
  if (filters.value.search.trim()) chips.push({ key: 'search', label: `"${filters.value.search.trim()}"` })
  return chips
})
const activeFilterCount = computed(() => activeChips.value.length)
function quickFilter(key: 'pm_type' | 'status', value: string) {
  if (!value || filters.value[key] === value) return
  filters.value[key] = value
  showFilters.value = false
}
/** Xoá khoá `asset` khỏi URL — nếu để lại, F5 (hoặc back) là lọc lại đúng cái user vừa bỏ. */
function dropAssetQuery() {
  if (!route.query.asset) return
  const query = { ...route.query }
  delete query.asset
  router.replace({ query })
}
function clearChip(key: string) {
  (filters.value as Record<string, string>)[key] = ''
  if (key === 'asset') dropAssetQuery()
}
function resetFilters() {
  filters.value = { pm_type: '', status: '', search: '', asset: '' }
  dropAssetQuery()
}

// Default chu kỳ (ngày) theo loại PM — gợi ý cho form, user có thể override.
const PM_TYPE_INTERVAL: Record<string, number> = {
  Quarterly: 90,
  'Tri-Annual': 122, // P1-E1: EM ≥ 19 ⇒ 4 tháng
  'Semi-Annual': 180,
  Annual: 365,
  'Ad-hoc': 0,
}

const items = ref<PmSchedule[]>([])
const total = ref(0)
const page = ref(1)
const PAGE_SIZE = 30
const loading = ref(false)
const showForm = ref(false)
const editingName = ref<string | null>(null)
const form = ref<Partial<PmSchedule> & Record<string, unknown>>({})
const err = ref('')

const loadError = ref<string | null>(null)

async function load() {
  loading.value = true
  loadError.value = null
  // Lỗi load list render fallback "Thử lại" inline; vẫn toast nhẹ.
  // DỮ LIỆU CHÍNH tách khỏi prefetch phụ (LL-FE-45): trước đây cả 4 lời gọi nằm trong
  // MỘT `Promise.all` ⇒ một nhánh phụ 403 (vd người dùng đến từ deep-link «Xem tất cả»
  // không có quyền đọc `PM Checklist Template`) làm `run()` trả null ⇒ trang trắng kèm
  // "Thử lại" DÙ danh sách đã tải xong. Đúng lúc bất biến count == drill cần bảng hiện
  // ra nhất thì nó biến mất.
  const res = await apiCall.run(() => listPmSchedules({
    page: page.value, page_size: PAGE_SIZE,
    asset: filters.value.asset || undefined,
    pm_type: filters.value.pm_type || undefined,
    status: filters.value.status || undefined,
    search: filters.value.search.trim() || undefined,
  }), { errorMessage: 'Không tải được danh sách lịch bảo trì định kỳ' })
  // Tham chiếu PHỤ (nhãn KTV + danh mục cho form): allSettled ⇒ hỏng một nhánh chỉ mất
  // nhãn/gợi ý, KHÔNG mất danh sách.
  await Promise.allSettled([
    masterStore.fetchDoctype('AC Asset'),
    acUsers.prefetch(),
    masterStore.fetchDoctype('PM Checklist Template'),
  ])
  loading.value = false

  if (res === null) {
    loadError.value = apiCall.lastError.value?.message || 'Không tải được dữ liệu'
    return
  }
  // BE trả envelope phẳng { items, total } (KHÔNG { data, pagination }).
  items.value = res.items || []
  total.value = res.total || 0
}
// Đổi filter (asset/pm_type/status/search) → về trang 1 + reload server (debounce search).
let filterTimer: ReturnType<typeof setTimeout>
watch(filters, () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => { page.value = 1; load() }, 300)
}, { deep: true })
// Điều hướng deep-link tới CÙNG route (bấm «Xem tất cả» ở thiết bị khác) không remount
// component ⇒ phải đồng bộ query → ref, giống 3 watch drill của màn lịch hiệu chuẩn.
watch(() => route.query.asset, (v) => { filters.value.asset = (v as string) || '' })
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value * PAGE_SIZE < total.value) { page.value++; load() } }

function openCreate() {
  editingName.value = null
  form.value = {
    asset_ref: '', pm_type: 'Quarterly', status: 'Active',
    pm_interval_days: 90, alert_days_before: 7, notes: '',
    checklist_template: '', responsible_technician: '', last_pm_date: '',
  }
  err.value = ''; showForm.value = true
}

// Khi đổi loại PM → gợi ý chu kỳ tương ứng (giữ nguyên nếu user đã đổi thủ công).
watch(() => form.value.pm_type, (newType, oldType) => {
  if (!newType || !oldType) return
  const oldDefault = PM_TYPE_INTERVAL[oldType as string]
  if (form.value.pm_interval_days === oldDefault) {
    const next = PM_TYPE_INTERVAL[newType as string]
    if (next) form.value.pm_interval_days = next
  }
})

// Tên KTV lấy từ danh bạ AssetCore (base role) — KHÔNG qua masterData/
// search_link doctype=User (xổ toàn bộ user của site).
function technicianLabel(id?: string): string {
  return acUsers.label(id)
}

const fieldErrors = ref<Record<string, string>>({})

async function openEdit(name: string) {
  err.value = ''
  fieldErrors.value = {}
  editingName.value = name
  const r = await apiCall.run(() => getPmSchedule(name),
    { errorMessage: 'Không tải được lịch bảo trì định kỳ' })
  if (r) {
    form.value = { ...(r as unknown as PmSchedule) }
    showForm.value = true
  }
}

const saving = ref(false)

async function save() {
  err.value = ''
  fieldErrors.value = {}
  if (!form.value.asset_ref) { err.value = 'Vui lòng chọn thiết bị.'; return }
  if (!form.value.checklist_template) { err.value = 'Vui lòng chọn template checklist.'; return }
  if (!form.value.pm_interval_days || (form.value.pm_interval_days as number) < 0) {
    err.value = 'Chu kỳ (ngày) phải lớn hơn hoặc bằng 0.'; return
  }
  saving.value = true
  const ok = await apiCall.run(
    () => editingName.value
      ? updatePmSchedule(editingName.value, form.value)
      : createPmSchedule(form.value),
    {
      successMessage: editingName.value ? 'Đã cập nhật lịch bảo trì định kỳ' : 'Đã tạo lịch bảo trì định kỳ mới',
      onFieldError: (fields) => { fieldErrors.value = fields },
    },
  )
  saving.value = false
  if (ok) {
    showForm.value = false
    await load()
  } else {
    err.value = apiCall.lastError.value?.message || 'Lỗi lưu'
  }
}

async function remove(name: string) {
  if (!confirm(`Xóa lịch bảo trì định kỳ "${name}"?`)) return
  await apiCall.run(() => deletePmSchedule(name), {
    successMessage: `Đã xóa lịch bảo trì định kỳ "${name}"`,
    errorMessage: 'Không thể xóa lịch bảo trì định kỳ',
  })
  if (apiCall.lastError.value === null) await load()
}

function overdueColor(d?: string) {
  if (!d) return 'text-slate-400'
  const days = Math.ceil((new Date(d).getTime() - Date.now()) / 86400000)
  return days < 0 ? 'text-red-600 font-semibold' : days < 14 ? 'text-yellow-600' : 'text-slate-600'
}

// Chữ trạng thái rỗng — SSoT là bảng copy 02 §14.4 (LL-FE-53: 100% tiếng Việt).
const emptyTitle = computed(() =>
  activeFilterCount.value > 0
    ? 'Không có lịch bảo trì định kỳ nào phù hợp với bộ lọc'
    : 'Chưa có lịch bảo trì định kỳ nào',
)
const emptyHint =
  'Lịch bảo trì định kỳ quyết định khi nào phiếu bảo trì được sinh cho từng thiết bị.'

// `err` (lỗi HỘP THOẠI tạo/sửa) và `loadError` (lỗi NẠP) phải TÁCH BẠCH — chỉ `loadError`
// được nối vào `:error-message` (INV-UX3-13/28). Phơi `err` cho test khẳng định tách bạch.
defineExpose({ err })

onMounted(load)
</script>

<template>
  <div>
    <ListPageShell
      :loading="loading"
      :error-message="loadError"
      :is-empty="!items.length"
      :empty-title="emptyTitle"
      :empty-hint="emptyHint"
      @retry="load">
      <template #header>
    <PageHeader
      title="Lịch bảo trì định kỳ"
      :subtitle="`Tổng ${total} lịch`"
      :breadcrumb="[{ label: 'IMM-08 · Bảo trì', to: '/pm/dashboard' }, { label: 'Lịch bảo trì định kỳ' }]"
    >
      <template #actions>
        <FilterToggleButton v-model="showFilters" :count="activeFilterCount" />
        <button
          class="btn-primary"
          :disabled="!canCreatePm"
          :title="canCreatePm ? 'Tạo lịch bảo trì định kỳ mới' : 'Bạn không có quyền tạo lịch bảo trì định kỳ'"
          @click="openCreate"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
          </svg>
          Thêm lịch bảo trì định kỳ
        </button>
      </template>
    </PageHeader>
      </template>

      <template #filters>
    <ListFilterBar
      :show="showFilters"
      :chips="activeChips"
      v-model:search="filters.search"
      search-placeholder="Tìm theo mã, tên thiết bị..."
      @reset="resetFilters"
      @clear-chip="clearChip"
    >
      <template #fields>
        <div class="form-group">
          <label class="form-label">Loại bảo trì định kỳ</label>
          <select v-model="filters.pm_type" class="form-select">
            <option value="">Tất cả loại bảo trì định kỳ</option>
            <option v-for="t in PM_TYPES" :key="t" :value="t">{{ translatePmType(t) }}</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label">Trạng thái</label>
          <select v-model="filters.status" class="form-select">
            <option value="">Tất cả trạng thái</option>
            <option v-for="s in STATUS_OPTIONS" :key="s" :value="s">{{ translateStatus(s) }}</option>
          </select>
        </div>
      </template>
    </ListFilterBar>
      </template>

      <template #skeleton>
        <SkeletonLoader v-for="i in 5" :key="i" class="h-10 mb-3" />
      </template>

      <template #empty-action>
        <button v-if="activeFilterCount > 0" class="btn-ghost" @click="resetFilters">Xóa bộ lọc</button>
        <button v-else class="btn-primary" :disabled="!canCreatePm" @click="openCreate">+ Thêm lịch bảo trì định kỳ</button>
      </template>

      <template #toolbar>
      <div class="flex items-center justify-between px-4 py-3 border-b border-slate-100 bg-slate-50/60 text-xs text-slate-500">
        <span v-if="activeFilterCount > 0">
          Kết quả lọc: <strong class="text-slate-700">{{ items.length }}</strong> / {{ total }} lịch
        </span>
        <span v-else>
          Hiển thị <strong class="text-slate-700">{{ items.length }}</strong> / {{ total }} lịch
        </span>
        <button v-if="activeFilterCount > 0" class="text-red-500 hover:text-red-700 font-medium" @click="resetFilters">Xóa tất cả</button>
      </div>
      </template>

        <!-- Mobile cards -->
        <div class="mobile-card-list sm:hidden">
          <div
            v-for="s in items"
            :key="s.name"
            class="mobile-card"
          >
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-sm font-semibold text-brand-700">{{ s.name }}</span>
              <span
                v-if="s.status"
                :class="['text-xs px-2 py-0.5 rounded-full font-medium', getStatusColor(s.status)]"
              >{{ translateStatus(s.status) }}</span>
            </div>
            <p class="text-sm font-medium text-slate-900 truncate">{{ s.asset_name || s.asset_code || s.asset_ref }}</p>
            <div class="flex flex-wrap gap-x-2 gap-y-1 mt-1.5 text-xs text-slate-500">
              <span>{{ translatePmType(s.pm_type) }}</span>
              <span :class="overdueColor(s.next_due_date)">· {{ formatDate(s.next_due_date) }}</span>
            </div>
            <div class="mt-2 flex gap-2">
              <button class="text-blue-600 hover:text-blue-800 text-xs font-medium" @click="openEdit(s.name)">Sửa</button>
              <button class="text-red-600 hover:text-red-800 text-xs font-medium" @click="remove(s.name)">Xóa</button>
            </div>
          </div>
        </div>

        <!-- Desktop table -->
        <div class="hidden sm:block overflow-x-auto">
<table class="w-full text-sm">
        <thead class="bg-slate-50 border-b border-slate-200">
          <tr>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Mã</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Thiết bị</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Loại bảo trì định kỳ</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Chu kỳ (ngày)</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Kỹ thuật viên</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Lần trước</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Kế tiếp</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Trạng thái</th>
            <th class="px-4 py-3 text-right"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="s in items" :key="s.name" class="hover:bg-slate-50">
            <td class="px-4 py-3 font-mono text-xs text-slate-500">{{ s.name }}</td>
            <td class="px-4 py-3">
              <div class="font-medium text-slate-900 truncate max-w-[240px]">
                {{ s.asset_name || s.asset_code || s.asset_ref }}
              </div>
              <div v-if="s.asset_name && (s.asset_code || s.asset_ref)" class="text-xs text-slate-500 font-mono">
                {{ s.asset_code || s.asset_ref }}
              </div>
            </td>
            <td class="px-4 py-3">
              <button
                v-if="s.pm_type"
                class="text-xs px-2 py-0.5 rounded-full font-medium bg-slate-100 text-slate-700 hover:ring-2 hover:ring-slate-400"
                :title="`Lọc: ${translatePmType(s.pm_type)}`"
                @click="quickFilter('pm_type', s.pm_type!)"
              >{{ translatePmType(s.pm_type) }}</button>
              <span v-else class="text-slate-400">—</span>
            </td>
            <td class="px-4 py-3">{{ s.pm_interval_days }}</td>
            <td class="px-4 py-3 text-xs text-slate-600">{{ technicianLabel(s.responsible_technician) }}</td>
            <td class="px-4 py-3 text-xs text-slate-600">{{ formatDate(s.last_pm_date) }}</td>
            <td class="px-4 py-3 text-xs" :class="overdueColor(s.next_due_date)">{{ formatDate(s.next_due_date) }}</td>
            <td class="px-4 py-3">
              <button
                v-if="s.status"
                :class="['inline-block px-2 py-0.5 rounded-full text-xs font-medium hover:ring-2 hover:ring-current/50', getStatusColor(s.status)]"
                :title="`Lọc: ${translateStatus(s.status)}`"
                @click="quickFilter('status', s.status!)"
              >{{ translateStatus(s.status) }}</button>
              <span v-else class="text-slate-400">—</span>
            </td>
            <td class="px-4 py-3 text-right space-x-2 whitespace-nowrap">
              <button class="text-blue-600 hover:text-blue-800 text-xs font-medium" @click="openEdit(s.name)">Sửa</button>
              <button class="text-red-600 hover:text-red-800 text-xs font-medium" @click="remove(s.name)">Xóa</button>
            </td>
          </tr>
        </tbody>
      </table>
        </div>

      <template #pagination>
      <div v-if="total > PAGE_SIZE" class="flex items-center justify-between px-4 py-3 border-t border-slate-100 text-sm text-slate-500">
        <span>{{ (page - 1) * PAGE_SIZE + 1 }}–{{ Math.min(page * PAGE_SIZE, total) }} / {{ total }}</span>
        <div class="flex gap-2">
          <button :disabled="page === 1" class="px-3 py-1 rounded border border-slate-300 disabled:opacity-40 hover:bg-slate-50" aria-label="Trang trước" @click="prevPage">‹</button>
          <button :disabled="page * PAGE_SIZE >= total" class="px-3 py-1 rounded border border-slate-300 disabled:opacity-40 hover:bg-slate-50" aria-label="Trang sau" @click="nextPage">›</button>
        </div>
      </div>
      </template>
    </ListPageShell>

    <!-- Hộp thoại tạo/sửa — NGOÀI ListPageShell (02 §14.3) -->
    <div v-if="showForm" class="fixed inset-0 bg-black/40 flex items-center justify-center z-50" @click.self="showForm = false">
      <div class="bg-white rounded-xl p-6 w-[560px] max-w-full space-y-4">
        <h2 class="text-lg font-semibold">{{ editingName ? 'Sửa' : 'Thêm' }} lịch bảo trì</h2>
        <div v-if="err" class="bg-red-50 text-red-700 text-sm p-3 rounded">{{ err }}</div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div class="sm:col-span-2">
            <label class="block text-sm font-medium text-slate-700 mb-1">Thiết bị (AC Asset) *</label>
            <SmartSelect
              v-model="(form.asset_ref as string)"
              doctype="AC Asset"
              :has-error="!!fieldErrors.asset_ref"
              placeholder="Tìm theo tên / mã / serial..."
            />
            <p v-if="fieldErrors.asset_ref" class="text-xs text-red-600 mt-1">{{ fieldErrors.asset_ref }}</p>
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">Loại bảo trì định kỳ *</label>
            <select v-model="form.pm_type" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm">
              <option value="Quarterly">{{ translatePmType('Quarterly') }} — 3 tháng</option>
              <option value="Tri-Annual">{{ translatePmType('Tri-Annual') }}</option>
              <option value="Semi-Annual">{{ translatePmType('Semi-Annual') }} — 6 tháng</option>
              <option value="Annual">{{ translatePmType('Annual') }} — 12 tháng</option>
              <option value="Ad-hoc">{{ translatePmType('Ad-hoc') }}</option>
            </select>
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">Chu kỳ (ngày) *</label>
            <input v-model.number="form.pm_interval_days" type="number" min="0" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </div>
          <div class="col-span-2">
            <label class="block text-sm font-medium text-slate-700 mb-1">Template checklist *</label>
            <SmartSelect
              v-model="(form.checklist_template as string)"
              doctype="PM Checklist Template"
              :has-error="!!fieldErrors.checklist_template"
              placeholder="Chọn template (PMCT-...)"
            />
            <p v-if="fieldErrors.checklist_template" class="text-xs text-red-600 mt-1">{{ fieldErrors.checklist_template }}</p>
          </div>
          <div class="col-span-2">
            <label class="block text-sm font-medium text-slate-700 mb-1">Kỹ thuật viên phụ trách</label>
            <ApproverSelect
              v-model="(form.responsible_technician as string)"
              context="pm"
              placeholder="Tìm theo tên / email..."
            />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">Ngày bảo trì định kỳ gần nhất</label>
            <DateInput v-model="(form.last_pm_date as string)" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">Cảnh báo trước (ngày)</label>
            <input v-model.number="form.alert_days_before" type="number" min="0" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 mb-1">Trạng thái</label>
            <!-- Nhãn qua SSoT translateStatus: form và badge/ô lọc cùng màn KHÔNG được
                 nói hai giọng cho cùng một giá trị (trước đây Suspended = "Đình chỉ" ở
                 form nhưng "Tạm ngưng" ở badge). Value giữ nguyên chuỗi DocType. -->
            <select v-model="form.status" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm">
              <option v-for="s in STATUS_OPTIONS" :key="s" :value="s">{{ translateStatus(s) }}</option>
            </select>
          </div>
          <div class="col-span-2">
            <label class="block text-sm font-medium text-slate-700 mb-1">Ghi chú</label>
            <textarea v-model="form.notes" rows="2" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"></textarea>
          </div>
        </div>
        <div class="flex justify-end gap-2">
          <button class="px-4 py-2 text-sm border border-slate-300 rounded-lg" :disabled="saving" @click="showForm = false">Hủy</button>
          <button
            class="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg inline-flex items-center gap-2"
            :disabled="saving"
            @click="save"
          >
            <svg v-if="saving" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" class="opacity-25" />
              <path fill="currentColor" class="opacity-75" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
            </svg>
            {{ saving ? 'Đang lưu...' : 'Lưu' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
