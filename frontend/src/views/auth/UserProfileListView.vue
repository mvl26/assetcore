<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { listUsers, getAvailableImmRoles, type IMMUserListItem, type ImmRoleOption } from '@/api/user'
import { useImportWizard } from '@/composables/useImportWizard'
import ImportWizardModal from '@/components/import/ImportWizardModal.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import FilterToggleButton from '@/components/common/FilterToggleButton.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

/**
 * Core Doc §9.3 — đọc route.query (drill-down từ dashboard admin §9.4.9) → áp vào
 * filter trước khi load. Keys: approval_status, role, department, search.
 * Canonical code (Pending / Vendor Engineer) khớp filter list (KHÔNG nhãn VI).
 */
function applyQueryToFilters(): boolean {
  const q = route.query
  let touched = false
  const pick = (v: unknown): string => {
    const s = Array.isArray(v) ? v[0] : v
    return typeof s === 'string' ? s : ''
  }
  const ap = pick(q.approval_status)
  const rl = pick(q.role)
  const dp = pick(q.department)
  const se = pick(q.search)
  if (ap) { filters.value.approval_status = ap; touched = true }
  if (rl) { filters.value.role = rl; touched = true }
  if (dp) { filters.value.department = dp; touched = true }
  if (se) { filters.value.search = se; touched = true }
  if (touched) showFilters.value = true
  return touched
}

const users = ref<IMMUserListItem[]>([])
const loading = ref(false)
// AC-UX-041 — trước đây view có 0 nhánh `error|catch`: API hỏng ⇒ khung xương quay
// mãi (cờ loading hạ SAU await) + unhandled rejection. Nay lỗi có trạng thái riêng.
const errorMessage = ref<string | null>(null)
const page = ref(1)
const total = ref(0)
const PAGE_SIZE = 20

// Filter state
const showFilters = ref(false)
const filters = ref({ search: '', approval_status: '', department: '', role: '' })
const availableRoles = ref<ImmRoleOption[]>([])

interface FilterChip { key: 'search' | 'approval_status' | 'department' | 'role'; label: string }
const activeChips = computed<FilterChip[]>(() => {
  const chips: FilterChip[] = []
  if (filters.value.approval_status) {
    chips.push({ key: 'approval_status', label: APPROVAL_LABELS[filters.value.approval_status] || filters.value.approval_status })
  }
  if (filters.value.department) chips.push({ key: 'department', label: filters.value.department })
  if (filters.value.role) {
    chips.push({ key: 'role', label: availableRoles.value.find(r => r.name === filters.value.role)?.label || filters.value.role })
  }
  if (filters.value.search.trim()) chips.push({ key: 'search', label: `"${filters.value.search.trim()}"` })
  return chips
})
const activeFilterCount = computed(() => activeChips.value.length)
function clearChip(key: string) { (filters.value as Record<string, string>)[key] = ''; load() }
function resetFilters() { filters.value = { search: '', approval_status: '', department: '', role: '' }; load() }
function quickFilter(key: 'approval_status', value: string) {
  if (!value || filters.value[key] === value) return
  filters.value[key] = value
  showFilters.value = false
  load()
}

const APPROVAL_COLORS: Record<string, string> = {
  Approved: 'bg-green-100 text-green-700',
  Pending: 'bg-amber-100 text-amber-700',
  Rejected: 'bg-red-100 text-red-700',
}
const APPROVAL_LABELS: Record<string, string> = {
  Approved: 'Đã duyệt', Pending: 'Chờ duyệt', Rejected: 'Từ chối',
}
const ROLE_GROUP_COLORS: Record<string, string> = {
  Governance:  'bg-purple-100 text-purple-700',
  Department:  'bg-blue-100 text-blue-700',
  Engineering: 'bg-emerald-100 text-emerald-700',
  Support:     'bg-amber-100 text-amber-700',
}

async function load() {
  loading.value = true
  errorMessage.value = null          // INV-UX3-4 — xoá lỗi ĐẦU lượt nạp
  try {
    const res = await listUsers({
      search: filters.value.search,
      approval_status: filters.value.approval_status,
      department: filters.value.department || undefined,
      role: filters.value.role || undefined,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    users.value = res?.items ?? []
    total.value = res?.pagination?.total ?? 0
  } catch (e: unknown) {
    errorMessage.value = e instanceof Error ? e.message : String(e)
    users.value = []                 // INV-UX3-5 — không giữ số cũ dưới dải lỗi
    total.value = 0
  } finally {
    loading.value = false            // INV-UX3-3 — luôn hạ cờ
  }
}

function applyFilters() { page.value = 1; load() }
function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value * PAGE_SIZE < total.value) { page.value++; load() } }

onMounted(async () => {
  // Danh sách vai trò là dữ liệu PHỤ cho bộ lọc — hỏng thì bộ lọc thiếu tuỳ chọn,
  // KHÔNG được chặn lượt nạp danh sách người dùng (LL-FE-45).
  try {
    availableRoles.value = (await getAvailableImmRoles()) ?? []
  } catch {
    availableRoles.value = []
  }
  applyQueryToFilters() // §9.3 pre-apply drill query trước load
  await load()
})

// Drill-down lần 2 (cùng route, query khác) → re-apply + reload (§9.3).
watch(() => route.query, () => {
  if (applyQueryToFilters()) { page.value = 1; load() }
})

// ── Import / Export ──────────────────────────────────────────────────────────

const importWizard = useImportWizard('User', () => load())
const openImport = importWizard.open
const doExport = importWizard.doExport

const IMPORT_NOTICE = [
  'Email là khóa — đã tồn tại sẽ <strong>cập nhật</strong> thông tin (ghi đè).',
  'Khoa/Phòng (ac_department) điền theo tên hoặc mã hệ thống — hệ thống tự đối chiếu.',
  'Cột Vai trò phân cách bằng dấu phẩy (vd: <code>Asset Manager, Maintenance Technician</code>).',
  'Chế độ "Bỏ qua dòng lỗi" <strong>không áp dụng</strong> khi nhập người dùng — phải sửa tệp trước.',
]
</script>

<template>
  <ListPageShell
    :loading="loading"
    :error-message="errorMessage"
    :is-empty="users.length === 0"
    empty-title="Chưa có người dùng nào"
    empty-hint="Hãy đổi bộ lọc hoặc thêm người dùng mới."
    @retry="load"
  >
    <template #header>
      <PageHeader title="Quản lý người dùng" :subtitle="`Tổng ${total} người dùng`">
        <template #actions>
          <FilterToggleButton v-model="showFilters" :count="activeFilterCount" />
          <button
            v-if="auth.isSystemAdmin"
            class="btn-secondary"
            title="Xuất danh sách người dùng về Excel"
            @click="doExport"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            Xuất Excel
          </button>
          <button
            v-if="auth.isSystemAdmin"
            class="btn-secondary"
            title="Nhập danh sách người dùng từ tệp Excel"
            @click="openImport"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
            </svg>
            Nhập từ Excel
          </button>
          <button
            v-if="auth.isSystemAdmin"
            class="btn-primary shrink-0"
            @click="router.push('/user-profiles/new')"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
            </svg>
            Thêm người dùng
          </button>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <ListFilterBar
        :show="showFilters"
        :chips="activeChips"
        v-model:search="filters.search"
        search-placeholder="Tìm theo tên, email..."
        @reset="resetFilters"
        @clear-chip="clearChip"
        @apply="applyFilters"
      >
        <template #fields>
          <div class="form-group">
            <label class="form-label" for="user-filter-approval">Trạng thái duyệt</label>
            <select id="user-filter-approval" v-model="filters.approval_status" class="form-select text-sm" @change="applyFilters">
              <option value="">Tất cả trạng thái</option>
              <option value="Approved">Đã duyệt</option>
              <option value="Pending">Chờ duyệt</option>
              <option value="Rejected">Từ chối</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label">Khoa / Phòng</label>
            <SmartSelect
              v-model="filters.department"
              doctype="AC Department"
              placeholder="Tất cả khoa/phòng..."
              @select="applyFilters"
              @clear="applyFilters"
            />
          </div>
          <div class="form-group">
            <label class="form-label" for="user-filter-role">Vai trò</label>
            <select id="user-filter-role" v-model="filters.role" class="form-select text-sm" @change="applyFilters">
              <option value="">Tất cả vai trò</option>
              <option v-for="r in availableRoles" :key="r.name" :value="r.name">{{ r.label }}</option>
            </select>
          </div>
        </template>
      </ListFilterBar>
    </template>

    <template #skeleton>
      <SkeletonLoader v-for="i in 5" :key="i" class="h-10 mb-3" />
    </template>

    <template #empty-action>
      <div v-if="activeFilterCount > 0" class="space-y-2">
        <p class="text-sm text-slate-500">Không có người dùng nào phù hợp với bộ lọc hiện tại.</p>
        <button class="btn-ghost text-sm" @click="resetFilters">Xóa bộ lọc để xem tất cả</button>
      </div>
    </template>

    <template #toolbar>
      <div class="flex items-center justify-between px-4 py-3 border-b border-slate-100 bg-slate-50/60 text-xs text-slate-500">
        <span v-if="activeFilterCount > 0">
          Kết quả lọc: <strong class="text-slate-700">{{ users.length }}</strong> / {{ total }} người dùng
        </span>
        <span v-else>
          Hiển thị <strong class="text-slate-700">{{ users.length }}</strong> / {{ total }} người dùng
        </span>
        <button v-if="activeFilterCount > 0" class="text-red-500 hover:text-red-700 font-medium" @click="resetFilters">Xóa tất cả</button>
      </div>
    </template>

    <!-- Mobile cards -->
        <div class="mobile-card-list sm:hidden">
          <div
            v-for="u in users"
            :key="u.name"
            class="mobile-card"
            @click="router.push(`/user-profiles/${encodeURIComponent(u.name)}`)"
          >
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-sm font-semibold text-brand-700 truncate max-w-[60%]">{{ u.name }}</span>
              <span
                class="text-xs px-2 py-0.5 rounded-full font-medium"
                :class="APPROVAL_COLORS[u.imm_approval_status ?? ''] ?? 'bg-gray-100 text-gray-600'"
              >{{ APPROVAL_LABELS[u.imm_approval_status ?? ''] ?? u.imm_approval_status ?? '—' }}</span>
            </div>
            <p class="text-sm font-medium text-slate-900 truncate">{{ u.full_name || u.name }}</p>
            <div class="flex flex-wrap gap-x-2 gap-y-1 mt-1.5 text-xs text-slate-500">
              <span>{{ u.email || u.name }}</span>
              <span v-if="u.department_name">· {{ u.department_name }}</span>
            </div>
          </div>
        </div>

        <!-- Desktop table -->
        <div class="hidden sm:block overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="bg-gray-50 border-b border-gray-200">
            <tr>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Họ và tên</th>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Email</th>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase hidden md:table-cell">Khoa/Phòng</th>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Vai trò</th>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Trạng thái</th>
              <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100">
            <tr
v-for="u in users" :key="u.name"
                class="hover:bg-gray-50 cursor-pointer"
                @click="router.push(`/user-profiles/${encodeURIComponent(u.name)}`)">
              <td class="px-4 py-3 font-medium text-gray-900">
                {{ u.full_name || u.name }}
              </td>
              <td class="px-4 py-3 text-gray-600 text-xs">{{ u.email || u.name }}</td>
              <td class="px-4 py-3 text-gray-600 text-xs hidden md:table-cell">
                {{ u.department_name || '—' }}
              </td>
              <td class="px-4 py-3">
                <div v-if="u.imm_roles?.length" class="flex flex-wrap gap-1">
                  <span
v-for="r in u.imm_roles" :key="r.name"
                        :title="r.name"
                        class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium"
                        :class="ROLE_GROUP_COLORS[r.group] ?? 'bg-gray-100 text-gray-600'">
                    {{ r.label }}
                  </span>
                </div>
                <span v-else class="text-xs text-gray-300">Chưa gán</span>
              </td>
              <td class="px-4 py-3">
                <button
                  class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium hover:ring-2 hover:ring-current/50"
                  :class="APPROVAL_COLORS[u.imm_approval_status ?? ''] ?? 'bg-gray-100 text-gray-600'"
                  :title="`Lọc: ${APPROVAL_LABELS[u.imm_approval_status ?? ''] ?? u.imm_approval_status}`"
                  @click.stop="u.imm_approval_status && quickFilter('approval_status', u.imm_approval_status)"
                >
                  {{ APPROVAL_LABELS[u.imm_approval_status ?? ''] ?? u.imm_approval_status ?? '—' }}
                </button>
              </td>
              <td class="px-4 py-3">
                <button
class="text-blue-600 hover:underline text-xs"
                        @click.stop="router.push(`/user-profiles/${encodeURIComponent(u.name)}`)">
                  Xem / Sửa
                </button>
              </td>
            </tr>
          </tbody>
        </table>
        </div>

    <template #pagination>
      <div v-if="total > PAGE_SIZE" class="flex items-center justify-between px-4 py-3 border-t border-gray-200 text-sm text-gray-600">
        <span>Trang {{ page }} · {{ total }} người dùng</span>
        <div class="flex gap-2">
          <button :disabled="page === 1" class="px-3 py-1 rounded border border-gray-300 disabled:opacity-40" @click="prevPage">← Trước</button>
          <button :disabled="page * PAGE_SIZE >= total" class="px-3 py-1 rounded border border-gray-300 disabled:opacity-40" @click="nextPage">Sau →</button>
        </div>
      </div>
    </template>
  </ListPageShell>

  <!-- Modal nằm NGOÀI khuôn danh sách (template nhiều gốc) — mở được ở mọi trạng thái. -->
  <ImportWizardModal :ctx="importWizard" title="Nhập người dùng từ Excel" unit="người dùng" :notice="IMPORT_NOTICE" />
</template>
