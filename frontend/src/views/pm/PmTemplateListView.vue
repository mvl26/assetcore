<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import DateInput from '@/components/common/DateInput.vue'
import { ref, computed, onMounted } from 'vue'
import {
  listPmTemplates, getPmTemplate, createPmTemplate, updatePmTemplate, deletePmTemplate,
  applyPmTemplateToCategory,
  type PmTemplate, type PmChecklistItem,
} from '@/api/imm00'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import FilterToggleButton from '@/components/common/FilterToggleButton.vue'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { translatePmType } from '@/utils/formatters'
// AC-UX-065 (ADR-UX-16, docs/ui-ux/06 §5): hộp thoại xác nhận SSoT thay `confirm()`
// trần — `confirm()` chặn vòng lặp sự kiện (từng treo trình duyệt khi tự động hoá),
// không bẫy focus và nhãn nút do TRÌNH DUYỆT vẽ nên không Việt hoá được (LL-FE-53).
// View gọi hàng đợi qua `useNotify().confirm()` — KHÔNG gọi tầng hàng đợi trực tiếp.
import { useNotify } from '@/composables/useNotify'
// Nhập/xuất hàng loạt mẫu bảng kiểm — file PHẲNG (mỗi hàng = 1 hạng mục kiểm
// tra), BE gộp theo Danh mục + Loại bảo trì. Dùng chung khuôn wizard với các màn
// dữ liệu tham chiếu khác (số hàng thật + tên cột tiếng Việt + bỏ qua dòng lỗi).
import ImportWizardModal from '@/components/import/ImportWizardModal.vue'
import { useImportWizard } from '@/composables/useImportWizard'
const toast = useToast()
const notify = useNotify()

const items = ref<PmTemplate[]>([])
const total = ref(0)
const loading = ref(false)
const showForm = ref(false)
const editingName = ref<string | null>(null)
const form = ref<Partial<PmTemplate> & { checklist_items: PmChecklistItem[] }>({
  checklist_items: [],
})
// `err` = lỗi HỘP THOẠI lưu mẫu — KHÔNG nối vào khuôn danh sách (INV-UX3-13).
const err = ref('')
// AC-UX-047 (lô 1) — lỗi của LƯỢT NẠP danh sách (trước đây `load()` không có `catch`
// ⇒ API hỏng in «Chưa có template.»).
const loadError = ref<string | null>(null)

// Filter state
const showFilters = ref(false)
const filters = ref({ pm_type: '', asset_category: '', search: '' })

const PM_TYPES = ['Quarterly', 'Semi-Annual', 'Annual', 'Ad-hoc']
// Nhãn pm_type: dùng SSoT translatePmType (@/utils/formatters) — không map cục bộ.

interface FilterChip { key: 'pm_type' | 'asset_category' | 'search'; label: string }
const filteredItems = computed(() => {
  let arr = items.value
  if (filters.value.pm_type) arr = arr.filter(t => t.pm_type === filters.value.pm_type)
  if (filters.value.asset_category) {
    const q = filters.value.asset_category.toLowerCase()
    arr = arr.filter(t => (t.asset_category || '').toLowerCase().includes(q))
  }
  if (filters.value.search.trim()) {
    const q = filters.value.search.trim().toLowerCase()
    arr = arr.filter(t =>
      (t.name || '').toLowerCase().includes(q)
      || (t.template_name || '').toLowerCase().includes(q)
      || (t.display_template_name || '').toLowerCase().includes(q)
      || (t.version || '').toLowerCase().includes(q),
    )
  }
  return arr
})
const activeChips = computed<FilterChip[]>(() => {
  const chips: FilterChip[] = []
  if (filters.value.pm_type) chips.push({ key: 'pm_type', label: translatePmType(filters.value.pm_type) })
  if (filters.value.asset_category) chips.push({ key: 'asset_category', label: `Danh mục: ${filters.value.asset_category}` })
  if (filters.value.search.trim()) chips.push({ key: 'search', label: `"${filters.value.search.trim()}"` })
  return chips
})
const activeFilterCount = computed(() => activeChips.value.length)
function quickFilter(key: 'pm_type' | 'asset_category', value: string) {
  if (!value || filters.value[key] === value) return
  filters.value[key] = value
  showFilters.value = false
}
function clearChip(key: string) { (filters.value as Record<string, string>)[key] = '' }
function resetFilters() { filters.value = { pm_type: '', asset_category: '', search: '' } }

function newItem(): PmChecklistItem {
  return {
    description: '',
    measurement_type: 'Pass/Fail',
    unit: '',
    expected_min: null,
    expected_max: null,
    is_critical: 0,
    reference_section: '',
  }
}

const emptyTitle = computed(() =>
  activeFilterCount.value > 0 ? 'Không có mẫu bảo trì nào phù hợp' : 'Chưa có mẫu bảo trì nào')
const EMPTY_HINT = 'Hãy tạo mẫu bảo trì mới hoặc xoá bộ lọc để xem tất cả.'

async function load() {
  loading.value = true
  loadError.value = null                       // INV-UX3-4 — xoá lỗi ĐẦU lượt
  try {
    const r = await listPmTemplates()
    // BẪY: endpoint này trả `{ data, pagination }` (KHÔNG phải `items`) — giữ nguyên
    // phép đọc, chỉ bọc thêm try/catch.
    const d = r as unknown as { data: PmTemplate[]; pagination: { total: number } }
    if (d) { items.value = d.data || []; total.value = d.pagination?.total || 0 }
  } catch (e: unknown) {
    loadError.value = e instanceof Error ? e.message : String(e)
    items.value = []; total.value = 0          // INV-UX3-5
  } finally { loading.value = false }
}

function openCreate() {
  editingName.value = null
  form.value = {
    template_name: '', asset_category: '', pm_type: 'Quarterly',
    version: '1.0', effective_date: new Date().toISOString().slice(0, 10),
    checklist_items: [newItem()],
  }
  err.value = ''; showForm.value = true
}

async function openEdit(name: string) {
  editingName.value = name
  const r = await getPmTemplate(name)
  const d = r as unknown as PmTemplate
  if (d) form.value = { ...d, checklist_items: (d.checklist_items as PmChecklistItem[]) || [] }
  if (!form.value.checklist_items.length) form.value.checklist_items = [newItem()]
  err.value = ''; showForm.value = true
}

function addItem() { form.value.checklist_items.push(newItem()) }
function removeItem(i: number) { form.value.checklist_items.splice(i, 1) }

async function save() {
  err.value = ''
  if (!form.value.template_name || !form.value.asset_category || !form.value.pm_type) {
    err.value = 'Tên mẫu, Danh mục tài sản, Loại bảo trì là bắt buộc'
    return
  }
  const cleanItems = form.value.checklist_items
    .filter(it => (it.description || '').trim())
    .map(it => ({
      description: it.description.trim(),
      measurement_type: it.measurement_type || 'Pass/Fail',
      unit: it.unit || '',
      expected_min: it.expected_min ?? null,
      expected_max: it.expected_max ?? null,
      is_critical: it.is_critical ? 1 : 0,
      reference_section: it.reference_section || '',
    }))
  if (cleanItems.length === 0) { err.value = 'Phải có ít nhất 1 hạng mục checklist'; return }

  try {
    const payload = {
      template_name: form.value.template_name,
      asset_category: form.value.asset_category,
      pm_type: form.value.pm_type,
      version: form.value.version,
      effective_date: form.value.effective_date,
      checklist_items: JSON.stringify(cleanItems),
    } as unknown as Partial<PmTemplate>
    if (editingName.value) await updatePmTemplate(editingName.value, payload)
    else await createPmTemplate(payload)
    showForm.value = false; await load()
  } catch (e: unknown) { err.value = (e as Error).message || 'Lỗi lưu' }
}

async function remove(name: string) {
  const ok = await notify.confirm({
    title: 'Xoá mẫu bảo trì',
    body: `Xoá mẫu bảo trì "${name}"?`,
    tone: 'error',
    confirmText: 'Xoá',
  })
  if (!ok) return
  try { await deletePmTemplate(name); await load() }
  catch (e: unknown) { toast.error((e as Error).message || 'Không thể xóa') }
}

const applying = ref(false)
async function applyToCategoryAssets() {
  if (!editingName.value) return
  const cat = form.value.asset_category
  if (!cat) { toast.error('Danh mục tài sản chưa chọn'); return }
  // LL-FE-53: «template» là từ kỹ thuật tiếng Anh ⇒ hiển thị «mẫu».
  const msg = `Tạo lịch bảo trì định kỳ cho mọi thiết bị thuộc danh mục "${cat}" theo mẫu "${editingName.value}"?\n\n`
    + 'Thiết bị đã có lịch cùng loại bảo trì định kỳ sẽ được giữ nguyên.'
  const ok = await notify.confirm({
    title: 'Áp mẫu cho danh mục',
    body: msg,
    tone: 'warning',
    confirmText: 'Áp dụng',
  })
  if (!ok) return
  applying.value = true
  try {
    const r = await applyPmTemplateToCategory(editingName.value)
    toast.success(
      `Đã tạo ${r.created} lịch trên ${r.total_assets} thiết bị. `
      + `Bỏ qua ${r.skipped_existing} (đã có lịch). Lỗi: ${r.errors}.`,
    )
  } catch (e: unknown) {
    toast.error((e as Error).message || 'Không thể áp dụng template')
  } finally {
    applying.value = false
  }
}

const importWizard = useImportWizard('PM Checklist Template', () => load())

const IMPORT_NOTICE = [
  '<strong>Mỗi hàng = 1 hạng mục kiểm tra</strong>; 5 cột đầu (tên mẫu, danh mục, loại bảo trì, phiên bản, ngày hiệu lực) lặp lại y hệt ở mọi hàng cùng một mẫu.',
  '<strong>Nhiều mẫu trong cùng một file</strong>: điền tiếp xuống dưới với Danh mục / Loại bảo trì khác — không cần file riêng, các hàng cùng mẫu không cần nằm liền nhau. Xem sheet «Ví dụ minh hoạ» trong file mẫu.',
  'Hệ thống gộp theo <strong>Danh mục tài sản + Loại bảo trì định kỳ</strong> — mỗi danh mục chỉ có một mẫu cho mỗi loại.',
  'Mẫu <strong>đã có sẵn</strong> trong hệ thống: ở bước kiểm tra, bật «Cập nhật mẫu bảng kiểm đã có» để thay toàn bộ hạng mục bằng nội dung file.',
  'Danh mục tài sản điền <strong>TÊN</strong> (vd «Máy chẩn đoán hình ảnh»), không điền mã.',
]

onMounted(load)
</script>

<template>
  <!-- AC-UX-047 (lô 1) — khuôn 4 trạng thái loại trừ (ui/ListPageShell). -->
  <ListPageShell
    :loading="loading"
    :error-message="loadError"
    :is-empty="!filteredItems.length"
    :empty-title="emptyTitle"
    :empty-hint="EMPTY_HINT"
    @retry="load">
    <template #header>
      <PageHeader
        title="Template checklist bảo trì định kỳ"
        :subtitle="`Tổng ${total} template`"
        :breadcrumb="[{ label: 'IMM-08 · Bảo trì', to: '/pm/dashboard' }, { label: 'Template bảo trì định kỳ' }]"
      >
        <template #actions>
          <FilterToggleButton v-model="showFilters" :count="activeFilterCount" />
          <button
            class="btn-secondary"
            title="Tải mẫu bảng kiểm hiện có về Excel"
            data-testid="pm-template-export"
            @click="importWizard.doExport"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
            </svg>
            Xuất Excel
          </button>
          <button
            class="btn-secondary"
            data-testid="pm-template-import"
            @click="importWizard.open"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
            </svg>
            Nhập Excel
          </button>
          <button class="btn-primary" @click="openCreate">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 4v16m8-8H4" />
            </svg>
            Thêm template
          </button>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <ListFilterBar
      :show="showFilters"
      :chips="activeChips"
      v-model:search="filters.search"
      search-placeholder="Tìm theo mã, tên template, phiên bản..."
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
          <label class="form-label">Danh mục tài sản</label>
          <SmartSelect v-model="filters.asset_category" doctype="AC Asset Category" placeholder="Chọn danh mục..." />
        </div>
      </template>
      </ListFilterBar>
    </template>

    <template #skeleton>
      <SkeletonLoader v-for="i in 5" :key="i" class="h-10 mb-3" />
    </template>

    <template #empty-action>
      <button v-if="activeFilterCount > 0" class="text-xs text-blue-500 hover:text-blue-700 underline" @click="resetFilters">
        Xóa bộ lọc để xem tất cả
      </button>
    </template>

    <template #toolbar>
      <div class="flex items-center justify-between px-4 py-3 border-b border-slate-100 bg-slate-50/60 text-xs text-slate-500">
        <span v-if="activeFilterCount > 0">
          Kết quả lọc: <strong class="text-slate-700">{{ filteredItems.length }}</strong> / {{ total }} template
        </span>
        <span v-else>
          Hiển thị <strong class="text-slate-700">{{ filteredItems.length }}</strong> / {{ total }} template
        </span>
        <button v-if="activeFilterCount > 0" class="text-red-500 hover:text-red-700 font-medium" @click="resetFilters">Xóa tất cả</button>
      </div>
    </template>

    <!-- Mobile cards -->
        <div class="mobile-card-list sm:hidden">
          <div
            v-for="t in filteredItems"
            :key="t.name"
            class="mobile-card cursor-pointer"
            @click="openEdit(t.name)"
          >
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-sm font-semibold text-brand-700">{{ t.name }}</span>
              <span
                v-if="t.pm_type"
                class="text-xs px-2 py-0.5 rounded-full font-medium bg-slate-100 text-slate-700"
              >{{ translatePmType(t.pm_type) }}</span>
            </div>
            <p class="text-sm font-medium text-slate-900 truncate">{{ t.display_template_name || t.template_name }}</p>
            <div class="flex flex-wrap gap-x-2 gap-y-1 mt-1.5 text-xs text-slate-500">
              <span v-if="t.asset_category">{{ t.category_name || t.asset_category }}</span>
              <span>· v{{ t.version || '—' }}</span>
            </div>
            <div class="mt-2 flex gap-2">
              <button class="text-blue-600 hover:text-blue-800 text-xs font-medium" @click.stop="openEdit(t.name)">Sửa</button>
              <button class="text-red-600 hover:text-red-800 text-xs font-medium" @click.stop="remove(t.name)">Xóa</button>
            </div>
          </div>
        </div>

        <!-- Desktop table -->
        <table class="hidden sm:table w-full text-sm">
        <thead class="bg-slate-50 border-b border-slate-200">
          <tr>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Mã</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Tên template</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Danh mục tài sản</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Loại bảo trì định kỳ</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Phiên bản</th>
            <th class="px-4 py-3 text-left text-xs font-medium text-slate-500">Hiệu lực</th>
            <th class="px-4 py-3 text-right"></th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="t in filteredItems" :key="t.name" class="hover:bg-slate-50">
            <td class="px-4 py-3 font-mono text-xs text-slate-500">
              <button class="hover:text-blue-600 hover:underline" @click="openEdit(t.name)">{{ t.name }}</button>
            </td>
            <td class="px-4 py-3 font-medium text-slate-800">
              <button class="text-left hover:text-blue-600 hover:underline decoration-dotted underline-offset-2" @click="openEdit(t.name)">
                {{ t.display_template_name || t.template_name }}
              </button>
            </td>
            <td class="px-4 py-3">
              <button
                v-if="t.asset_category"
                class="text-left text-slate-700 hover:text-blue-600 hover:underline decoration-dotted underline-offset-2"
                :title="t.asset_category"
                @click="quickFilter('asset_category', t.asset_category!)"
              >{{ t.category_name || t.asset_category }}</button>
              <span v-else class="text-slate-400">—</span>
            </td>
            <td class="px-4 py-3">
              <button
                v-if="t.pm_type"
                class="text-xs px-2 py-0.5 rounded-full font-medium bg-slate-100 text-slate-700 hover:ring-2 hover:ring-slate-400"
                :title="`Lọc: ${translatePmType(t.pm_type)}`"
                @click="quickFilter('pm_type', t.pm_type!)"
              >{{ translatePmType(t.pm_type) }}</button>
              <span v-else class="text-slate-400">—</span>
            </td>
            <td class="px-4 py-3 text-slate-600">{{ t.version || '—' }}</td>
            <td class="px-4 py-3 text-xs text-slate-600">{{ t.effective_date || '—' }}</td>
            <td class="px-4 py-3 text-right space-x-2 whitespace-nowrap">
              <button class="text-blue-600 hover:text-blue-800 text-xs font-medium" @click="openEdit(t.name)">Sửa</button>
              <button class="text-red-600 hover:text-red-800 text-xs font-medium" @click="remove(t.name)">Xóa</button>
            </td>
          </tr>
        </tbody>
      </table>
  </ListPageShell>

  <!-- Hộp thoại đặt NGOÀI khuôn: mở được ở CẢ 4 trạng thái (INV-UX3-17). -->
  <div v-if="showForm" class="fixed inset-0 bg-black/40 flex items-center justify-center z-50 overflow-y-auto py-6" @click.self="showForm = false">
      <div class="bg-white rounded-xl p-6 w-[860px] max-w-full space-y-4 my-auto">
        <h2 class="text-lg font-semibold">{{ editingName ? 'Sửa' : 'Thêm' }} Template Checklist bảo trì định kỳ</h2>
        <div v-if="err" class="bg-red-50 text-red-700 text-sm p-3 rounded">{{ err }}</div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label class="sm:col-span-2 block">
            <span class="block text-sm font-medium text-slate-700 mb-1">Tên template *</span>
            <input v-model="form.template_name" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </label>
          <label class="block">
            <span class="block text-sm font-medium text-slate-700 mb-1">Danh mục tài sản *</span>
            <SmartSelect v-model="(form.asset_category as string)" doctype="AC Asset Category" placeholder="Chọn danh mục..." />
            <span class="block text-[11px] text-slate-400 mt-1">
              Mọi tài sản thuộc danh mục này sẽ áp dụng template khi tạo lịch bảo trì định kỳ.
            </span>
          </label>
          <label class="block">
            <span class="block text-sm font-medium text-slate-700 mb-1">Loại bảo trì *</span>
            <select v-model="form.pm_type" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm">
              <option value="Quarterly">Hàng quý</option>
              <option value="Semi-Annual">Nửa năm</option>
              <option value="Annual">Hàng năm</option>
              <option value="Ad-hoc">Đột xuất</option>
            </select>
          </label>
          <label class="block">
            <span class="block text-sm font-medium text-slate-700 mb-1">Phiên bản</span>
            <input v-model="form.version" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </label>
          <label class="block">
            <span class="block text-sm font-medium text-slate-700 mb-1">Ngày hiệu lực</span>
            <DateInput v-model="form.effective_date" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm" />
          </label>
        </div>

        <div class="border-t pt-4">
          <div class="flex items-center justify-between mb-2">
            <span class="text-sm font-semibold text-slate-700">Hạng mục kiểm tra *</span>
            <button type="button" class="text-blue-600 text-xs font-medium" @click="addItem">+ Thêm hạng mục</button>
          </div>
          <div class="space-y-2">
            <div v-for="(it, i) in form.checklist_items" :key="i" class="grid grid-cols-12 gap-2 items-center">
              <input v-model="it.description" placeholder="Mô tả *" class="col-span-4 border border-slate-300 rounded px-2 py-1.5 text-sm" />
              <select v-model="it.measurement_type" class="col-span-2 border border-slate-300 rounded px-2 py-1.5 text-sm">
                <option>Pass/Fail</option><option>Numeric</option><option>Text</option>
              </select>
              <input v-model="it.unit" placeholder="Đơn vị" class="col-span-1 border border-slate-300 rounded px-2 py-1.5 text-sm" />
              <input v-model.number="it.expected_min" type="number" placeholder="Tối thiểu" class="col-span-1 border border-slate-300 rounded px-2 py-1.5 text-sm" />
              <input v-model.number="it.expected_max" type="number" placeholder="Tối đa" class="col-span-1 border border-slate-300 rounded px-2 py-1.5 text-sm" />
              <label class="col-span-2 flex items-center gap-1 text-xs text-slate-600">
                <input v-model="it.is_critical" type="checkbox" /> Trọng yếu
              </label>
              <button type="button" class="col-span-1 text-red-500 hover:text-red-700" aria-label="Xoá mục" @click="removeItem(i)">
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>
              </button>
            </div>
          </div>
        </div>

        <div v-if="editingName" class="pt-2 border-t">
          <button
            :disabled="applying || !form.asset_category"
            class="btn-secondary btn-sm w-full"
            @click="applyToCategoryAssets"
          >
            {{ applying ? 'Đang áp dụng...' : '🔄 Tạo lịch bảo trì định kỳ cho mọi thiết bị thuộc danh mục này' }}
          </button>
          <p class="text-[10px] text-slate-500 mt-1 text-center">
            Thiết bị đã có lịch cùng loại bảo trì định kỳ sẽ được giữ nguyên (bảo vệ lịch hiện hữu).
          </p>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <button class="btn-secondary" @click="showForm = false">Hủy</button>
          <button class="btn-primary" @click="save">Lưu</button>
        </div>
      </div>
  </div>

  <!-- Wizard nhập Excel — cũng đặt NGOÀI khuôn để mở được ở cả 4 trạng thái. -->
  <ImportWizardModal
    :ctx="importWizard"
    title="Nhập mẫu bảng kiểm bảo trì"
    unit="hạng mục"
    group-unit="mẫu bảng kiểm"
    :notice="IMPORT_NOTICE"
    :preview-columns="4"
  />
</template>
