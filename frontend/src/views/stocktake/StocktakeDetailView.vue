<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-02, S-04, S-05, S-08…S-12) — Chi tiết phiên kiểm kê: tổng quan + nút
// workflow, dòng kiểm kê, chênh lệch (xử lý / kế toán duyệt / xuất Excel), tiến độ theo khoa.
// Mọi nút do server lái: `allowed_transitions`, cờ `can_*`, `close_blocker` (GATE-8 / LL-FE-51).
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import type { DetailTab } from '@/components/common/DetailTabBar.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import StocktakeLinesTable from '@/components/stocktake/StocktakeLinesTable.vue'
import StocktakeResolveDialog from '@/components/stocktake/StocktakeResolveDialog.vue'
import StocktakeMinutesDialog from '@/components/stocktake/StocktakeMinutesDialog.vue'
import {
  STOCKTAKE_DISCREPANCY_TYPES, STOCKTAKE_SCAN_STATUSES, stocktakeStateClass, stocktakeStateLabel,
} from '@/constants/labels'
import { formatDate } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'
import type { StocktakeLine, StocktakeLineFilters, StocktakeMinutes } from '@/types/imm05'

const props = defineProps<{ id: string }>()
const store = useStocktakeStore()
const router = useRouter()
const notify = useNotify()

const DT = 'IMM Asset Stocktake'
const CLOSE_ACTION = 'Đóng phiên'
const doc = computed(() => store.current)
const state = computed(() => doc.value?.workflow_state || doc.value?.status || 'Draft')

const tab = ref('overview')
const tabs = computed<DetailTab[]>(() => [
  { key: 'overview', label: 'Tổng quan' },
  { key: 'lines', label: 'Dòng kiểm kê' },
  { key: 'discrepancy', label: 'Chênh lệch' },
  { key: 'progress', label: 'Tiến độ khoa' },
])

const loading = ref(false)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

async function load(): Promise<void> {
  loadError.value = null
  loading.value = true
  try {
    const res = await store.fetchOne(props.id)
    if (!res) loadError.value = store.lastApiError
    else minutesFile.value = res.minutes_file || ''
  } finally {
    loading.value = false
  }
}

// ── Workflow ──
const confirmAction = ref<string | null>(null)
const actionError = ref('')
function openConfirm(action: string): void {
  actionError.value = ''
  confirmAction.value = action
}
/** Lý do chưa đóng được (BE chỉ trả khi Reconciling) — fail-safe khi thiếu `message`. */
const closeBlockerText = computed(() => {
  const b = doc.value?.close_blocker
  return b ? (b.message || b.title || 'Phiên chưa đủ điều kiện đóng.') : ''
})
const closeBlocked = (action: string) => action === CLOSE_ACTION && !!closeBlockerText.value
async function runAction(action: string): Promise<void> {
  actionError.value = ''
  const res = await store.transition(props.id, action)
  if (!res) {
    actionError.value = store.lastApiError?.message || 'Không thực hiện được thao tác.'
    return
  }
  confirmAction.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `trạng thái «${stocktakeStateLabel(res.workflow_state)}»` } })
  await store.refreshOne(props.id)
}

// ── Biên bản đã ký (S-03 minutes_file) ──
const minutesFile = ref('')
async function saveMinutesFile(): Promise<void> {
  const res = await store.update(props.id, { minutes_file: minutesFile.value || null })
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'biên bản kiểm kê đã ký' } })
  await store.refreshOne(props.id)
}

// ── Xem biên bản (S-11) + xuất Excel chênh lệch (S-12) ──
const minutesDept = ref('')
const minutes = ref<StocktakeMinutes | null>(null)
async function openMinutes(): Promise<void> {
  const res = await store.fetchMinutes(props.id, minutesDept.value)
  if (!res) { notify.fromError(store.lastApiError); return }
  minutes.value = res
}
async function exportExcel(): Promise<void> {
  const file = await store.exportDiscrepancies(props.id)
  if (!file) { notify.fromError(store.lastApiError); return }
  saveBlob(file.blob, file.filename)
}

// ── Dòng kiểm kê (S-05) — phân trang server ──
const PAGE_SIZE = 50
const linePage = ref(1)
const lineFilters = reactive({ scan_status: '', discrepancy_type: '', department: '', search: '', unresolved_only: false })

function currentLineFilters(): StocktakeLineFilters {
  const f: StocktakeLineFilters = {}
  if (lineFilters.search) f.search = lineFilters.search
  if (lineFilters.department) f.department = lineFilters.department
  if (tab.value === 'lines' && lineFilters.scan_status) f.scan_status = lineFilters.scan_status
  if (tab.value === 'discrepancy') {
    f.discrepancy_only = 1
    if (lineFilters.discrepancy_type) f.discrepancy_type = lineFilters.discrepancy_type
    if (lineFilters.unresolved_only) f.unresolved_only = 1
  }
  return f
}
function loadLines(): void {
  store.fetchLines(props.id, currentLineFilters(), linePage.value, PAGE_SIZE)
}
function applyLineFilter(): void {
  linePage.value = 1
  loadLines()
}

// ── Xử lý dòng (S-09) / kế toán duyệt (S-10) / chuyển chưa kiểm (S-08) ──
const resolving = ref<StocktakeLine | null>(null)
const resolveError = ref('')
async function doResolve(resolution: string, note: string, payload: Record<string, unknown>): Promise<void> {
  if (!resolving.value) return
  resolveError.value = ''
  const res = await store.resolveLine(resolving.value.name, resolution, note, payload)
  if (!res) {
    resolveError.value = store.lastApiError?.message || 'Không xử lý được dòng này.'
    return
  }
  resolving.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `hướng xử lý «${resolution}»` } })
  loadLines()
  store.refreshOne(props.id)
}
async function approve(line: StocktakeLine): Promise<void> {
  const res = await store.approveAdjustment(line.name)
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'duyệt điều chỉnh giá trị' } })
  loadLines()
}
const showMarkMissing = ref(false)
const markError = ref('')
async function doMarkMissing(): Promise<void> {
  markError.value = ''
  const res = await store.markMissing(props.id)
  if (!res) {
    markError.value = store.lastApiError?.message || 'Không chuyển được.'
    return
  }
  showMarkMissing.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `${res.marked} thiết bị «Không tìm thấy»` } })
  await store.refreshOne(props.id)
  if (tab.value !== 'overview' && tab.value !== 'progress') loadLines()
}

// ── Tiến độ khoa: tự làm mới 30 giây khi đang kiểm kê (§P1-E3.6) ──
let timer: ReturnType<typeof setInterval> | null = null
function stopTimer(): void {
  if (timer) { clearInterval(timer); timer = null }
}
watch([tab, state], ([t, s]) => {
  stopTimer()
  if (t === 'progress' && s === 'In Progress') timer = setInterval(() => store.refreshOne(props.id), 30_000)
})
watch(tab, (t) => {
  if (t === 'lines' || t === 'discrepancy') applyLineFilter()
})

function pct(a?: number | null, b?: number | null): number {
  return b ? Math.round((100 * (a || 0)) / b) : 0
}

watch(() => props.id, load)
onMounted(load)
onBeforeUnmount(stopTimer)
</script>

<template>
  <DetailPageShell
    v-model:active-tab="tab"
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="doc"
    :tabs="tabs"
    entity-label="phiên kiểm kê"
    :record-id="props.id"
    back-label="Về danh sách phiên kiểm kê"
    @retry="load()"
    @back="router.push({ name: 'StocktakeList' })">
    <template #title>
      <PageHeader
        :back-to="{ name: 'StocktakeList' }" back-label="← Danh sách phiên kiểm kê"
        :title="doc?.title || props.id"
        :subtitle="doc ? `${doc.stocktake_type} · chốt sổ ${formatDate(doc.reference_date)}` : ''">
        <template #actions>
          <span v-if="doc" class="rounded px-2 py-0.5 text-xs font-medium" :class="stocktakeStateClass(state)">
            {{ stocktakeStateLabel(state) }}
          </span>
          <router-link
            v-if="doc?.can_scan" :to="{ name: 'StocktakeScan', params: { id: props.id } }"
            class="btn-primary text-sm">Quét thiết bị</router-link>
        </template>
      </PageHeader>
    </template>

    <div
      v-if="closeBlockerText" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800"
      role="status" data-testid="stk-close-blocker">
      <span class="font-medium">{{ doc?.close_blocker?.title || 'Chưa đóng được phiên' }}:</span> {{ closeBlockerText }}
    </div>

    <!-- Tổng quan -->
    <section v-if="tab === 'overview' && doc" data-testid="stk-overview">
      <div class="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div class="card p-3"><p class="text-xs text-slate-500">Theo sổ</p><p class="text-lg font-semibold">{{ doc.book_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Đã kiểm</p><p class="text-lg font-semibold">{{ doc.checked_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Có</p><p class="text-lg font-semibold">{{ doc.found_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Không tìm thấy</p><p class="text-lg font-semibold">{{ doc.missing_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Thừa</p><p class="text-lg font-semibold">{{ doc.surplus_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Sai vị trí</p><p class="text-lg font-semibold">{{ doc.mislocated_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Sai tình trạng</p><p class="text-lg font-semibold">{{ doc.wrong_condition_count || 0 }}</p></div>
        <div class="card p-3"><p class="text-xs text-slate-500">Tỷ lệ định vị</p><p class="text-lg font-semibold">{{ doc.location_rate || 0 }}%</p></div>
      </div>

      <dl class="card mb-4 grid gap-2 p-4 text-sm sm:grid-cols-2">
        <div><dt class="text-xs text-slate-500">Thời gian</dt><dd>{{ doc.start_date ? formatDate(doc.start_date) : '—' }} – {{ doc.end_date ? formatDate(doc.end_date) : '—' }}</dd></div>
        <div><dt class="text-xs text-slate-500">Quyết định thành lập</dt><dd>{{ doc.decision_no || '—' }}</dd></div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-slate-500">Phạm vi khoa</dt>
          <dd>{{ doc.scope_departments?.length ? doc.scope_departments.map(d => d.department_name).join(', ') : 'Toàn viện' }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-slate-500">Phạm vi nhóm thiết bị</dt>
          <dd>{{ doc.scope_categories?.length ? doc.scope_categories.map(c => c.category_name).join(', ') : 'Mọi nhóm' }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-slate-500">Hội đồng kiểm kê</dt>
          <dd>
            <span v-if="!doc.committee?.length">—</span>
            <ul v-else class="list-inside list-disc">
              <li v-for="(m, i) in doc.committee" :key="i">{{ m.full_name || m.user }} — {{ m.committee_role }}</li>
            </ul>
          </dd>
        </div>
        <div v-if="doc.notes" class="sm:col-span-2"><dt class="text-xs text-slate-500">Ghi chú</dt><dd>{{ doc.notes }}</dd></div>
      </dl>

      <div class="card mb-4 p-4">
        <h2 class="mb-2 text-sm font-medium">Biên bản kiểm kê</h2>
        <div class="flex flex-wrap items-end gap-2">
          <div class="min-w-56 text-sm">Khoa (trống = toàn viện)
            <SmartSelect id="stk-minutes-dept" v-model="minutesDept" doctype="AC Department" placeholder="Toàn viện" />
          </div>
          <button class="btn-secondary text-sm" :disabled="store.saving" @click="openMinutes">Xem / in biên bản</button>
        </div>
        <div v-if="doc.can_upload_minutes || doc.minutes_file" class="mt-3">
          <FileUploadField
            v-model="minutesFile" :doctype="DT" fieldname="minutes_file" :docname="props.id"
            label="Biên bản đã ký (bắt buộc để đóng phiên)" :disabled="!doc.can_upload_minutes" />
          <button
            v-if="doc.can_upload_minutes" class="btn-secondary mt-2 text-sm"
            :disabled="store.saving || minutesFile === (doc.minutes_file || '')" @click="saveMinutesFile">
            Lưu biên bản đã ký
          </button>
        </div>
      </div>
    </section>

    <!-- Dòng kiểm kê + Chênh lệch -->
    <section v-if="tab === 'lines' || tab === 'discrepancy'" :data-testid="`stk-${tab}-tab`">
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Tìm thiết bị</span>
          <input v-model="lineFilters.search" class="form-input" aria-label="Tìm theo tên thiết bị" @keydown.enter="applyLineFilter" />
        </label>
        <label v-if="tab === 'lines'" class="text-sm">
          <span class="block text-xs text-slate-500">Kết quả</span>
          <select v-model="lineFilters.scan_status" class="form-input" aria-label="Lọc kết quả quét" @change="applyLineFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STOCKTAKE_SCAN_STATUSES" :key="s" :value="s">{{ s }}</option>
          </select>
        </label>
        <template v-else>
          <label class="text-sm">
            <span class="block text-xs text-slate-500">Loại chênh lệch</span>
            <select v-model="lineFilters.discrepancy_type" class="form-input" aria-label="Lọc loại chênh lệch" @change="applyLineFilter">
              <option value="">Tất cả</option>
              <option v-for="d in STOCKTAKE_DISCREPANCY_TYPES" :key="d" :value="d">{{ d }}</option>
            </select>
          </label>
          <label class="flex items-center gap-1 text-sm">
            <input v-model="lineFilters.unresolved_only" type="checkbox" @change="applyLineFilter" /> Chỉ dòng chưa xử lý
          </label>
        </template>
        <div class="min-w-48 text-sm">
          <span class="block text-xs text-slate-500">Khoa theo sổ</span>
          <SmartSelect id="stk-line-dept" v-model="lineFilters.department" doctype="AC Department" placeholder="Tất cả" @update:model-value="applyLineFilter" />
        </div>
        <span class="flex-1" />
        <template v-if="tab === 'discrepancy'">
          <button v-if="doc?.can_mark_missing" class="btn-secondary text-sm" @click="markError = ''; showMarkMissing = true">
            Chuyển chưa kiểm thành không tìm thấy
          </button>
          <button class="btn-secondary text-sm" :disabled="store.saving" @click="exportExcel">Xuất Excel chênh lệch</button>
        </template>
      </div>

      <div v-if="store.linesLoading" class="py-6 text-center text-sm text-slate-500" aria-busy="true">Đang tải dòng kiểm kê…</div>
      <div v-else-if="store.linesError" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
        {{ store.linesError }}
        <button class="btn-ghost ml-2 text-sm" @click="loadLines">Thử lại</button>
      </div>
      <p v-else-if="!store.lines.length" class="py-6 text-center text-sm text-slate-500">
        {{ tab === 'discrepancy' ? 'Không có dòng chênh lệch nào khớp bộ lọc.' : 'Không có dòng nào khớp bộ lọc.' }}
      </p>
      <template v-else>
        <StocktakeLinesTable
          :lines="store.lines" :mode="tab === 'discrepancy' ? 'discrepancy' : 'all'"
          :can-resolve="!!doc?.can_resolve" :can-approve="!!doc?.can_approve_adjustment" :busy="store.saving"
          @resolve="(l: StocktakeLine) => { resolveError = ''; resolving = l }" @approve="approve" />
        <div class="flex items-center justify-between px-1 py-2 text-sm text-slate-500">
          <span>Tổng {{ store.linesTotal }} dòng</span>
          <span class="flex gap-2">
            <button class="btn-ghost text-sm" :disabled="linePage <= 1" @click="linePage--; loadLines()">← Trước</button>
            <button class="btn-ghost text-sm" :disabled="linePage * PAGE_SIZE >= store.linesTotal" @click="linePage++; loadLines()">Sau →</button>
          </span>
        </div>
      </template>
    </section>

    <!-- Tiến độ khoa -->
    <section v-if="tab === 'progress' && doc" data-testid="stk-progress-tab">
      <p v-if="!doc.progress_by_department?.length" class="py-6 text-center text-sm text-slate-500">
        Chưa mở quét — tiến độ hiện khi phiên bắt đầu kiểm kê.
      </p>
      <ul v-else class="space-y-2">
        <li v-for="p in doc.progress_by_department" :key="p.department || '—'" class="card p-3 text-sm">
          <div class="flex justify-between">
            <span class="font-medium">{{ p.department_name || p.department || 'Chưa gán khoa' }}</span>
            <span>{{ p.checked }} / {{ p.total }} · có {{ p.found }} · không tìm thấy {{ p.missing }}</span>
          </div>
          <div
            class="mt-1 h-2 rounded bg-slate-100" role="progressbar" :aria-valuenow="pct(p.checked, p.total)"
            aria-valuemin="0" aria-valuemax="100" :aria-label="`Tiến độ ${p.department_name || p.department}`">
            <div class="h-2 rounded bg-emerald-600" :style="{ width: `${pct(p.checked, p.total)}%` }" />
          </div>
        </li>
      </ul>
    </section>

    <!-- Nút workflow (server lái) -->
    <div class="mt-4 flex flex-wrap justify-end gap-2">
      <button
        v-for="t in doc?.allowed_transitions || []" :key="t.action" class="btn-secondary text-sm"
        :disabled="store.saving || closeBlocked(t.action)"
        :title="closeBlocked(t.action) ? closeBlockerText : ''"
        @click="openConfirm(t.action)">
        {{ t.action }}
      </button>
    </div>

    <BaseModal v-if="confirmAction" :title="`Xác nhận: ${confirmAction}`" size="sm" :error="actionError" @close="confirmAction = null">
      <p class="text-sm">Thực hiện «{{ confirmAction }}» cho phiên «{{ doc?.title }}»?</p>
      <p v-if="confirmAction === 'Bắt đầu kiểm kê'" class="mt-2 text-xs text-slate-500">
        Hệ thống chụp sổ tài sản trong phạm vi tại thời điểm này để làm dòng kiểm kê.
      </p>
      <template #footer>
        <button class="btn-ghost text-sm" @click="confirmAction = null">Huỷ</button>
        <button class="btn-primary text-sm" :disabled="store.saving" @click="runAction(confirmAction)">Đồng ý</button>
      </template>
    </BaseModal>

    <BaseModal v-if="showMarkMissing" title="Chuyển chưa kiểm thành không tìm thấy" size="sm" :error="markError" @close="showMarkMissing = false">
      <p class="text-sm">
        Hội đồng xác nhận {{ doc?.unchecked_count || 0 }} thiết bị chưa kiểm là «Không tìm thấy»? Các dòng này sẽ
        cần hướng xử lý trước khi đóng phiên.
      </p>
      <template #footer>
        <button class="btn-ghost text-sm" @click="showMarkMissing = false">Huỷ</button>
        <button class="btn-primary text-sm" :disabled="store.saving" @click="doMarkMissing">Xác nhận</button>
      </template>
    </BaseModal>

    <StocktakeResolveDialog
      v-if="resolving" :line="resolving" :busy="store.saving" :error="resolveError"
      @close="resolving = null" @confirm="doResolve" />
    <StocktakeMinutesDialog
      v-if="minutes" :minutes="minutes" :department-label="minutesDept ? 'Khoa đã chọn' : 'Toàn viện'"
      @close="minutes = null" />
  </DetailPageShell>
</template>
