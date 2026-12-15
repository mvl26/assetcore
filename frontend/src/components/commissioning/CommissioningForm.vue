<script setup lang="ts">
import DateInput from '@/components/common/DateInput.vue'
import { bytDeviceClassLabel, COMMISSIONING_SOURCE_DONATION } from '@/constants/labels'
import { ref, computed, watch, reactive } from 'vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import WorkflowActions from '@/components/commissioning/WorkflowActions.vue'
import BaselineTestTable from '@/components/commissioning/BaselineTestTable.vue'
import BaselineChecklistEditor from '@/components/commissioning/BaselineChecklistEditor.vue'
import DocumentChecklist from '@/components/commissioning/DocumentChecklist.vue'
import DocumentDossierCard from '@/components/commissioning/DocumentDossierCard.vue'
import QRLabel from '@/components/commissioning/QRLabel.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { useCommissioningStore } from '@/stores/imm04'
import type { CommissioningDoc, WorkflowState, DocumentRecord, BaselineTest } from '@/types/imm04'
import type { AssetDossierDocItem } from '@/api/imm05'
import { formatDatetime } from '@/utils/docUtils'
import { resolveG04Applicable } from '@/components/commissioning/g04Gate'

const props = defineProps<{
  doc: CommissioningDoc
  /** Khi false (mặc định): hiển thị read-only. Khi true: cho phép chỉnh sửa. */
  editMode?: boolean
  // Hồ sơ pháp lý IMM-05 (CR-75) — optional để graceful khi BE chưa deploy.
  // `imm05IsCompliant` do view cha suy ra từ khoá SỐ `is_compliant`; `undefined`
  // = CHƯA BIẾT (không kết luận "không tuân thủ").
  imm05DocStatus?: string | null
  imm05Pct?: number
  imm05Missing?: string[]
  imm05IsCompliant?: boolean
  /**
   * Khoá SỐ `is_compliant` NGUYÊN BẢN (0|1); `null` = server chưa nói. Tách khỏi
   * `imm05IsCompliant` (đã "làm tròn" unknown→true để KHÔNG chặn workflow) vì thẻ
   * hồ sơ phải phân biệt "chưa biết" với "đủ" — nói dối là lỗi CR-75 đang khử.
   */
  imm05CompliantFlag?: number | null
  imm05ExpiredRequired?: string[]
  imm05ExpiringRequired?: string[]
  imm05RequiredTotal?: number | null
  imm05RequiredSatisfied?: number | null
  imm05HiddenCount?: number
  /**
   * Dòng hồ sơ đã LỌC QUYỀN, nhóm theo `doc_category` (AC-CR-81) — để thẻ hồ sơ
   * phơi TỆP THẬT (nút «Mở tệp» / nhãn «Chưa đính kèm tệp»). Vắng ⇒ thẻ chỉ hiện
   * phần tổng hợp như trước (0 regress cho consumer cũ).
   */
  imm05Documents?: Record<string, AssetDossierDocItem[]>
  /**
   * AC-CR-85 — cổng G04 có áp dụng cho phiếu này không (khoá `g04_applicable`
   * của `getGateStatus`, tính bằng chính predicate mà VR-07 dùng để chặn).
   * `undefined` = backend chưa nạp phiên bản mới ⇒ rơi về hành vi cũ (suy từ
   * `doc.is_radiation_device`). Cảnh báo «bắt buộc giấy phép» PHẢI theo cờ này,
   * KHÔNG theo nguồn thứ hai — nếu không, phiếu Class C không phát bức xạ bị đòi
   * giấy phép Cục An toàn Bức xạ Hạt nhân không thể tồn tại.
   */
  g04Applicable?: boolean
}>()

const emit = defineEmits<{
  (e: 'transition', action: string): void
  (e: 'submit'): void
  (e: 'saved'): void
  (e: 'refresh-imm05'): void
  (e: 'baseline-submitted'): void
}>()

const store = useCommissioningStore()

// ─── Local edits tracking ───────────────────────────────────────────────────

const pendingChanges = reactive<Record<string, unknown>>({})
const hasPendingChanges = computed(() => Object.keys(pendingChanges).length > 0)
const saving = ref(false)
const saveMessage = ref<{ type: 'success' | 'error'; text: string } | null>(null)

// BUG-009: QR generation state
const qrGenerating = ref(false)
async function handleGenerateQr() {
  if (qrGenerating.value) return
  qrGenerating.value = true
  try {
    const qr = await store.generateInternalQr(props.doc.name)
    if (qr) {
      saveMessage.value = { type: 'success', text: `Đã sinh QR: ${qr}` }
      emit('saved')
    } else {
      saveMessage.value = { type: 'error', text: store.error ?? 'Không thể sinh QR' }
    }
  } finally {
    qrGenerating.value = false
  }
}

// BUG-010: MoH code inline-edit (always editable when not submitted)
const mohLocal = ref<string>(props.doc.custom_moh_code || '')
const mohSaving = ref(false)
const mohSaved = ref(false)
watch(
  () => props.doc.custom_moh_code,
  (v) => {
    if (!mohSaving.value) mohLocal.value = v || ''
  },
)
async function handleMohBlur() {
  const next = (mohLocal.value || '').trim()
  const current = (props.doc.custom_moh_code || '').trim()
  if (next === current) return
  if (props.doc.docstatus === 1) return
  mohSaving.value = true
  mohSaved.value = false
  const ok = await store.saveDoc(props.doc.name, { custom_moh_code: next })
  mohSaving.value = false
  if (ok) {
    mohSaved.value = true
    setTimeout(() => { mohSaved.value = false }, 2000)
    emit('saved')
  } else {
    saveMessage.value = { type: 'error', text: store.error ?? 'Lỗi khi lưu mã BYT' }
    mohLocal.value = current
  }
}

function trackChange(field: string, value: unknown) {
  pendingChanges[field] = value
}

async function handleSave() {
  if (!hasPendingChanges.value) return
  saving.value = true
  saveMessage.value = null

  const ok = await store.saveDoc(props.doc.name, { ...pendingChanges })
  if (ok) {
    // Clear pending
    Object.keys(pendingChanges).forEach((k) => delete pendingChanges[k])
    saveMessage.value = { type: 'success', text: 'Đã lưu thành công' }
    emit('saved')
  } else {
    saveMessage.value = { type: 'error', text: store.error ?? 'Lỗi khi lưu' }
  }
  saving.value = false
  setTimeout(() => { saveMessage.value = null }, 4000)
}

// ─── Document checklist updates ─────────────────────────────────────────────

// Hiển thị: nếu có pending edits → dùng pending; ngược lại dùng props (read-from-server)
const displayDocs = computed<DocumentRecord[]>(() => {
  const pending = pendingChanges.commissioning_documents as DocumentRecord[] | undefined
  if (pending && pending.length) return pending
  return props.doc.commissioning_documents || []
})

function _currentDocList(): Record<string, unknown>[] {
  // Lấy snapshot hiện tại — ưu tiên pending edits, fallback về props
  const fromPending = pendingChanges.commissioning_documents as Record<string, unknown>[] | undefined
  if (fromPending && fromPending.length) return [...fromPending]
  return (props.doc.commissioning_documents || []).map(d => ({ ...d }))
}

function onDocUpdate(idx: number, field: keyof DocumentRecord, value: string | number) {
  const list = _currentDocList()
  const row = list.find(r => r.idx === idx)
  if (row) {
    row[field as string] = value
  } else {
    // Hàng mới chưa có ở pending — chỉ gửi delta theo idx
    list.push({ idx, [field]: value })
  }
  pendingChanges.commissioning_documents = list
}

function onDocAdd() {
  const list = _currentDocList()
  const maxIdx = list.reduce((m, r) => Math.max(m, Number(r.idx) || 0), 0)
  list.push({
    idx: maxIdx + 1,
    doc_type: 'Other',
    is_mandatory: 0,
    status: 'Pending',
    doc_number: '',
    received_date: '',
    expiry_date: '',
    file_url: '',
    remarks: '',
  })
  pendingChanges.commissioning_documents = list
}

function onDocRemove(idx: number) {
  const list = _currentDocList().filter(r => r.idx !== idx)
  pendingChanges.commissioning_documents = list
}

// ─── Baseline test updates ──────────────────────────────────────────────────

function onTestUpdate(idx: number, field: keyof BaselineTest, value: string | number) {
  const existing = (pendingChanges.baseline_tests as Record<string, unknown>[] | undefined) ?? []
  const row = existing.find((r: Record<string, unknown>) => r.idx === idx) ?? { idx }
  ;(row as Record<string, unknown>)[field] = value
  pendingChanges.baseline_tests = [...existing.filter((r: Record<string, unknown>) => r.idx !== idx), row]
}

// ─── File upload ─────────────────────────────────────────────────────────────

const uploading = ref(false)

async function handleFileUpload(event: Event, fieldName: string) {
  const input = event.target as HTMLInputElement
  const file = input?.files?.[0]
  if (!file) return

  uploading.value = true
  try {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('doctype', 'Asset Commissioning')
    formData.append('docname', props.doc.name)
    formData.append('fieldname', fieldName)
    formData.append('is_private', '1')

    const res = await fetch('/api/method/upload_file', {
      method: 'POST',
      body: formData,
      credentials: 'include',
    })
    const data = await res.json()
    if (data.message?.file_url) {
      trackChange(fieldName, data.message.file_url)
      saveMessage.value = { type: 'success', text: `File "${file.name}" đã upload. Nhấn Lưu để hoàn tất.` }
    }
  } catch {
    saveMessage.value = { type: 'error', text: 'Lỗi upload file' }
  } finally {
    uploading.value = false
  }
}

// ─── Tabs ────────────────────────────────────────────────────────────────────

type TabId = 'general' | 'documents' | 'safety' | 'output'

interface Tab {
  id: TabId
  label: string
  visibleStates: WorkflowState[] | 'all'
}

const TABS: Tab[] = [
  { id: 'general', label: 'Thông tin chung', visibleStates: 'all' },
  {
    id: 'documents',
    label: 'Hồ sơ đi kèm',
    visibleStates: ['Draft', 'Identification', 'Installing', 'Initial Inspection', 'Clinical Hold', 'Re Inspection', 'Clinical Release'],
  },
  {
    id: 'safety',
    label: 'Kiểm tra an toàn',
    visibleStates: ['Installing', 'Initial Inspection', 'Clinical Hold', 'Re Inspection', 'Clinical Release'],
  },
  {
    id: 'output',
    label: 'Kết quả triển khai',
    visibleStates: ['Clinical Release'],
  },
]

const activeTab = ref<TabId>('general')

const visibleTabs = computed(() => {
  return TABS.filter((tab) => {
    if (tab.visibleStates === 'all') return true
    return tab.visibleStates.includes(props.doc.workflow_state)
  })
})

watch(
  () => props.doc.workflow_state,
  () => {
    const visible = visibleTabs.value.map((t) => t.id)
    if (!visible.includes(activeTab.value)) {
      activeTab.value = 'general'
    }
  },
)

// ─── Computed ────────────────────────────────────────────────────────────────

const isReadonly = computed(() => props.doc.is_locked || !props.editMode)
const hasAsset = computed(() => Boolean(props.doc.final_asset))

/** AC-CR-85 — CÙNG nguồn với thẻ cổng G04 (`g04_applicable`), không suy nguồn thứ hai. */
const g04Applicable = computed(() =>
  resolveG04Applicable({ g04_applicable: props.g04Applicable }, props.doc),
)

/** Cảnh báo đỏ «bắt buộc giấy phép» chỉ hiện khi cổng G04 THẬT SỰ áp dụng. */
const showLicenseRequired = computed(
  () => g04Applicable.value && !props.doc.qa_license_doc,
)

const showRadiationWarning = computed(
  () =>
    g04Applicable.value &&
    !['Clinical Release', 'Return To Vendor'].includes(props.doc.workflow_state),
)

const showDOAAlert = computed(() => props.doc.doa_incident)

const isHighRisk = computed(() =>
  ['C', 'D'].includes(props.doc?.risk_class ?? '') ||
  props.doc?.is_radiation_device === 1
)

const showBoardApprover = computed(() =>
  ['Initial Inspection', 'Clinical Hold', 'Re Inspection', 'Clinical Release']
    .includes(props.doc?.workflow_state ?? '')
)

const showOverallInspectionResult = computed(() => {
  if (props.doc?.overall_inspection_result) return true
  return ['Initial Inspection', 'Re Inspection', 'Clinical Hold', 'Clinical Release']
    .includes(props.doc?.workflow_state ?? '')
})

const showQaOfficer = computed(() => isHighRisk.value)

// Gate nộp bảng kiểm baseline: 'Initial Inspection' (nghiệm thu lần đầu) VÀ
// 'Re Inspection' (đo lại sau khi báo lỗi — CR-54 §2), phiếu chưa khoá. Mirror BE
// `_BASELINE_ENTRY_STATES` trong services/imm04.py: thiếu 'Re Inspection' thì phiếu
// vào Kiểm tra lại là KẸT VĨNH VIỄN (không màn nào sửa được baseline_tests).
// Ngoài 2 trạng thái này → bảng chỉ đọc.
const BASELINE_SUBMIT_STATES = ['Initial Inspection', 'Re Inspection']
const canRecordBaseline = computed(
  () => !props.doc.is_locked && BASELINE_SUBMIT_STATES.includes(props.doc.workflow_state ?? ''),
)
</script>

<template>
  <div class="space-y-6">
    <!-- Header bar: name + state + actions -->
    <div class="card">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div class="flex items-center gap-3 mb-1">
            <h2 class="text-xl font-bold text-gray-900 font-mono">{{ doc.name }}</h2>
            <StatusBadge :state="doc.workflow_state" size="md" />
            <span
              v-if="doc.docstatus === 1"
              class="inline-flex items-center gap-1 text-xs bg-emerald-100 text-emerald-800 px-2 py-1 rounded-full font-medium"
            >
              Submitted
            </span>
          </div>
          <p class="text-sm text-gray-500">
            Cập nhật: {{ formatDatetime(doc.modified) }}
            <span class="mx-1">&middot;</span>
            Bởi: {{ doc.owner }}
          </p>
        </div>

        <div class="flex items-center gap-3">
          <!-- Save button -->
          <button
            v-if="!isReadonly && hasPendingChanges"
            class="btn-primary px-4 py-2 text-sm"
            :disabled="saving"
            @click="handleSave"
          >
            <svg v-if="saving" class="w-4 h-4 animate-spin mr-1" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
            {{ saving ? 'Đang lưu...' : 'Lưu thay đổi' }}
          </button>

          <!-- Workflow actions -->
          <WorkflowActions
            :current-state="doc.workflow_state"
            :allowed-transitions="doc.allowed_transitions"
            :is-locked="doc.is_locked"
            :can-submit="store.canSubmitDoc"
            :loading="store.loading"
            :imm05-is-compliant="imm05IsCompliant ?? true"
            @transition="emit('transition', $event)"
            @submit="emit('submit')"
          />
        </div>
      </div>

      <!-- Save toast -->
      <Transition name="fade">
        <div
          v-if="saveMessage"
          class="mt-3 p-3 rounded-lg text-sm flex items-center gap-2"
          :class="saveMessage.type === 'success' ? 'bg-green-50 text-green-800 border border-green-200' : 'bg-red-50 text-red-800 border border-red-200'"
        >
          <svg v-if="saveMessage.type === 'success'" class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
          <svg v-else class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01" />
          </svg>
          {{ saveMessage.text }}
        </div>
      </Transition>
    </div>

    <!-- Alerts -->
    <div v-if="showRadiationWarning" class="flex items-start gap-3 p-4 bg-yellow-50 border border-yellow-300 rounded-lg">
      <svg class="w-5 h-5 text-yellow-600 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
      </svg>
      <div>
        <p class="text-sm font-semibold text-yellow-800">Thiết bị phát bức xạ / tia X</p>
        <p class="text-xs text-yellow-700 mt-0.5">Bắt buộc upload Giấy phép Cục An toàn Bức xạ trước khi Phát hành.</p>
      </div>
    </div>

    <div v-if="showDOAAlert" class="flex items-start gap-3 p-4 bg-red-50 border border-red-300 rounded-lg">
      <svg class="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
      </svg>
      <div>
        <p class="text-sm font-semibold text-red-800">Sự cố hỏng khi nhận đã được báo cáo</p>
        <p class="text-xs text-red-700 mt-0.5">Thiết bị này đã có Phiếu không phù hợp hỏng khi nhận. Vui lòng xử lý trước khi tiếp tục.</p>
      </div>
    </div>

    <!-- Tab Navigation -->
    <div class="border-b border-gray-200">
      <nav class="-mb-px flex gap-6 overflow-x-auto" aria-label="Tabs">
        <button
          v-for="tab in visibleTabs"
          :key="tab.id"
          :class="[
            'whitespace-nowrap pb-3 px-1 text-sm font-medium border-b-2 transition-colors',
            activeTab === tab.id
              ? 'border-blue-600 text-blue-600'
              : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300',
          ]"
          @click="activeTab = tab.id"
        >
          {{ tab.label }}
        </button>
      </nav>
    </div>

    <!-- Tab Content -->

    <!-- Tab: Thông tin chung -->
    <div v-show="activeTab === 'general'" class="card space-y-6">
      <h3 class="text-base font-semibold text-gray-900 pb-2 border-b">Thông tin Mua sắm & Lắp đặt</h3>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div v-if="doc.source_type === COMMISSIONING_SOURCE_DONATION">
          <label class="form-label">Nguồn</label>
          <div class="form-input bg-slate-50 flex items-center gap-2" data-testid="commissioning-form-donation-source">
            <span class="text-sm text-slate-700">Tài trợ, viện trợ, tặng cho</span>
            <router-link
              v-if="doc.donation_offer"
              :to="{ name: 'DonationOfferDetail', params: { id: doc.donation_offer } }"
              class="ml-auto text-xs text-blue-600 hover:underline shrink-0"
              @click.stop
            >
Xem đề nghị tài trợ →
</router-link>
          </div>
        </div>
        <div v-else>
          <label class="form-label">Đơn hàng mua (AC Purchase)</label>
          <div class="form-input bg-slate-50 flex items-center gap-2">
            <span class="font-mono text-sm text-slate-700">{{ doc.po_reference || '—' }}</span>
            <router-link
v-if="doc.po_reference"
              :to="`/purchases/${doc.po_reference}`"
              class="ml-auto text-xs text-blue-600 hover:underline shrink-0"
              @click.stop
            >
Xem đơn hàng →
</router-link>
          </div>
        </div>
        <div>
          <label class="form-label">Mẫu thiết bị</label>
          <SmartSelect
            v-if="!isReadonly"
            :model-value="doc.master_item || ''"
            doctype="IMM Device Model"
            placeholder="Tìm theo tên model hoặc nhà sản xuất"
            @update:model-value="trackChange('master_item', $event)"
          />
          <input v-else type="text" :value="doc.master_item_name || doc.master_item" :title="doc.master_item" class="form-input" readonly />
        </div>
        <div>
          <label class="form-label">Nhà cung cấp</label>
          <SmartSelect
            v-if="!isReadonly"
            :model-value="doc.vendor || ''"
            doctype="AC Supplier"
            placeholder="Tìm theo tên nhà cung cấp"
            @update:model-value="trackChange('vendor', $event)"
          />
          <input v-else type="text" :value="doc.vendor_name || doc.vendor || '—'" :title="doc.vendor" class="form-input" readonly />
        </div>
        <div>
          <label class="form-label">Khoa / Phòng nhận</label>
          <SmartSelect
            v-if="!isReadonly"
            :model-value="doc.clinical_dept || ''"
            doctype="AC Department"
            placeholder="Tìm theo tên khoa/phòng"
            @update:model-value="trackChange('clinical_dept', $event)"
          />
          <input v-else type="text" :value="doc.clinical_dept_name || doc.clinical_dept" :title="doc.clinical_dept" class="form-input" readonly />
        </div>
        <div>
          <ApproverSelect
            :model-value="doc.clinical_head || ''"
            role="IMM Workshop Lead"
            label="Trưởng khoa"
            placeholder="Tìm theo tên hoặc email..."
            :disabled="isReadonly"
            @update:model-value="trackChange('clinical_head', $event)"
          />
        </div>
        <div>
          <label class="form-label">Ngày hẹn lắp đặt</label>
          <DateInput
            :model-value="doc.expected_installation_date || ''"
            :disabled="isReadonly"
            class="form-input"
            @change="(v: string) => trackChange('expected_installation_date', v)"
          />
        </div>
        <div>
          <label class="form-label">Ngày nhận hàng</label>
          <DateInput :model-value="doc.reception_date || ''" :disabled="isReadonly" class="form-input" @change="(v: string) => trackChange('reception_date', v)" />
        </div>
        <div>
          <label class="form-label">Ngày giờ Bắt đầu Lắp đặt</label>
          <input type="text" :value="doc.installation_date || 'Chưa bắt đầu'" class="form-input" readonly />
        </div>
        <div>
          <label class="form-label">Tên Kỹ sư Hãng</label>
          <input
            type="text"
            :value="doc.vendor_engineer_name || ''"
            class="form-input"
            :readonly="isReadonly"
            placeholder="Nhập tên kỹ sư lắp đặt..."
            @change="trackChange('vendor_engineer_name', ($event.target as HTMLInputElement).value)"
          />
        </div>
      </div>

      <!-- Kết quả kiểm tra tổng thể (chỉ hiện ở các trạng thái kiểm tra) -->
      <div v-if="showOverallInspectionResult" class="form-row">
        <label for="field-overall-inspection-result" class="form-label">Kết quả Kiểm tra Tổng thể</label>
        <select
          id="field-overall-inspection-result"
          :value="doc.overall_inspection_result || ''"
          class="form-select"
          disabled
        >
          <option value="">-- Chưa có --</option>
          <option value="Pass">Đạt</option>
          <option value="Fail">Không đạt</option>
          <option value="Conditional">Có điều kiện</option>
        </select>
        <small class="form-hint text-gray-500">Được tính tự động từ kết quả kiểm tra an toàn</small>
      </div>

      <h3 class="text-base font-semibold text-gray-900 pb-2 border-b pt-4">Định danh Thiết bị</h3>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <label class="form-label">Số serial Hãng (NSX)</label>
          <input
            type="text"
            :value="doc.vendor_serial_no || ''"
            class="form-input font-mono"
            :readonly="isReadonly"
            placeholder="Nhập số serial của nhà sản xuất..."
            @change="trackChange('vendor_serial_no', ($event.target as HTMLInputElement).value)"
          />
        </div>
        <div>
          <label class="form-label">Mã QR Nội bộ Bệnh viện</label>
          <div class="flex gap-2">
            <input type="text" :value="doc.internal_tag_qr || 'Chưa sinh'" class="form-input font-mono flex-1" readonly />
            <button
              v-if="!doc.internal_tag_qr && doc.docstatus !== 2"
              class="btn-secondary px-3 whitespace-nowrap"
              :disabled="qrGenerating"
              title="Sinh mã QR nội bộ ngay"
              @click="handleGenerateQr"
            >
              {{ qrGenerating ? 'Đang sinh...' : 'Sinh QR' }}
            </button>
            <button
              v-if="doc.internal_tag_qr"
              class="btn-secondary px-3"
              title="Xem nhãn QR"
              @click="activeTab = 'output'"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v1m6 11h2m-6 0h-2v4m0-11v3m0 0h.01M12 12h4.01M16 20h4M4 12h4m12 0h.01M5 8h2a1 1 0 001-1V5a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1zm12 0h2a1 1 0 001-1V5a1 1 0 00-1-1h-2a1 1 0 00-1 1v2a1 1 0 001 1zM5 20h2a1 1 0 001-1v-2a1 1 0 00-1-1H5a1 1 0 00-1 1v2a1 1 0 001 1z" />
              </svg>
            </button>
          </div>
        </div>
        <div>
          <label class="form-label">
            Mã đăng ký Bộ Y tế
            <span v-if="mohSaving" class="text-xs text-gray-500 ml-1">(đang lưu...)</span>
            <span v-else-if="mohSaved" class="text-xs text-emerald-600 ml-1">(đã lưu)</span>
          </label>
          <input
            v-model="mohLocal"
            type="text"
            class="form-input"
            placeholder="Nhập mã đăng ký Bộ Y tế (NĐ98)..."
            :readonly="doc.docstatus === 1"
            @blur="handleMohBlur"
            @keydown.enter.prevent="handleMohBlur"
          />
        </div>
      </div>

      <!-- File upload section -->
      <h3 class="text-base font-semibold text-gray-900 pb-2 border-b pt-4">Tệp đính kèm</h3>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div>
          <label class="form-label">Ảnh mặt bằng lắp đặt</label>
          <div v-if="doc.site_photo" class="text-sm text-blue-600 mb-1">
            <a :href="doc.site_photo" target="_blank" class="underline">{{ doc.site_photo.split('/').pop() }}</a>
          </div>
          <input
            v-if="!isReadonly"
            type="file"
            accept="image/*"
            class="form-input text-sm"
            :disabled="uploading"
            @change="handleFileUpload($event, 'site_photo')"
          />
        </div>
        <div>
          <label class="form-label">Giấy phép Bộ Y tế / Cục An toàn Bức xạ Hạt nhân</label>
          <div v-if="doc.qa_license_doc" class="text-sm text-blue-600 mb-1">
            <a :href="doc.qa_license_doc" target="_blank" class="underline">{{ doc.qa_license_doc.split('/').pop() }}</a>
          </div>
          <input
            v-if="!isReadonly"
            type="file"
            accept=".pdf,.jpg,.png"
            class="form-input text-sm"
            :disabled="uploading"
            @change="handleFileUpload($event, 'qa_license_doc')"
          />
          <p v-if="showLicenseRequired" data-test="g04-license-required" class="text-xs text-red-600 mt-1">
            Bắt buộc cho thiết bị bức xạ
          </p>
        </div>
      </div>

      <!-- Phân loại rủi ro -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6 pt-2">
        <div class="form-row">
          <label class="form-label">Loại TTBYT (NĐ98) <span class="text-xs font-normal text-gray-400">— theo model, chỉ đọc</span></label>
          <!-- P1-E1 BR-05-28/29: suy từ IMM Device Model.byt_device_class; bức xạ do cờ riêng. -->
          <div class="form-input bg-gray-50 text-gray-700" data-testid="commissioning-risk-class">
            {{ bytDeviceClassLabel(doc.risk_class) }}
          </div>
        </div>
      </div>

      <!-- Flags -->
      <div class="flex flex-wrap gap-4 pt-2">
        <label class="flex items-center gap-2 cursor-default">
          <input type="checkbox" :checked="Boolean(doc.is_radiation_device)" disabled class="rounded text-yellow-600" />
          <span class="text-sm text-gray-700">Thiết bị phát bức xạ / tia X</span>
          <!-- AC-CR-85 + P1-E1 (BR-05-29): ô này lấy theo model thiết bị và là nguồn DUY
               NHẤT của cổng G04 — `risk_class` không còn giá trị «Phóng xạ». -->
        </label>
        <label class="flex items-center gap-2 cursor-default">
          <input type="checkbox" :checked="Boolean(doc.doa_incident)" disabled class="rounded text-red-600" />
          <span class="text-sm text-gray-700">Sự cố hỏng khi nhận</span>
        </label>
        <label class="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            :checked="!!doc.facility_checklist_pass"
            :disabled="isReadonly"
            class="form-checkbox"
            @change="trackChange('facility_checklist_pass', ($event.target as HTMLInputElement).checked ? 1 : 0)"
          />
          <span class="text-sm text-gray-700">Cơ sở hạ tầng đạt yêu cầu (điện, nước, không gian)</span>
        </label>
      </div>

      <!-- QA Officer (chỉ hiện với thiết bị rủi ro cao) -->
      <div v-if="showQaOfficer">
        <ApproverSelect
          :model-value="doc.qa_officer || ''"
          role="IMM QA Officer"
          label="Nhân viên đảm bảo chất lượng"
          placeholder="Tìm theo tên hoặc email..."
          :required="true"
          :disabled="isReadonly"
          @update:model-value="trackChange('qa_officer', $event)"
        />
        <p class="form-hint text-orange-600">Bắt buộc với thiết bị Class C/D/Phóng xạ</p>
      </div>

      <!-- Board Approver (chỉ hiện gần Clinical Release) -->
      <div v-if="showBoardApprover">
        <ApproverSelect
          :model-value="doc.board_approver || ''"
          role="IMM Operations Manager"
          label="Người phê duyệt BGĐ"
          placeholder="Tìm theo tên hoặc email..."
          :required="true"
          :disabled="isReadonly"
          @update:model-value="trackChange('board_approver', $event)"
        />
        <p class="form-hint text-red-600">BR-04-08: Bắt buộc trước khi phát hành lâm sàng</p>
      </div>
    </div>

    <!-- Tab: Hồ sơ đi kèm -->
    <div v-show="activeTab === 'documents'" class="card">
      <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Bảng kiểm Hồ sơ Đi kèm</h3>
      <DocumentChecklist
        :documents="displayDocs"
        :readonly="isReadonly"
        :commissioning-name="doc.name || ''"
        :incomplete-flag="doc.documents_incomplete"
        @update="onDocUpdate"
        @add="onDocAdd"
        @remove="onDocRemove"
      />

      <!-- Cờ "thiếu hồ sơ — vẫn cho phép duyệt" -->
      <div class="mt-5 pt-4 border-t border-slate-100 space-y-2">
        <label class="flex items-start gap-2 text-sm cursor-pointer" :class="{ 'cursor-not-allowed opacity-60': isReadonly }">
          <input
            type="checkbox"
            :checked="doc.documents_incomplete === 1"
            :disabled="isReadonly"
            class="mt-0.5 rounded"
            @change="trackChange('documents_incomplete', ($event.target as HTMLInputElement).checked ? 1 : 0)"
          />
          <span>
            <strong class="text-orange-700">Thiếu hồ sơ — vẫn cho phép duyệt</strong>
            <p class="text-xs text-slate-500 mt-0.5">
              Đánh dấu khi hồ sơ bắt buộc chưa đủ nhưng cần tiếp tục quy trình. Phải ghi rõ kế hoạch bổ sung.
            </p>
          </span>
        </label>
        <div v-if="doc.documents_incomplete">
          <label class="block text-xs font-medium text-slate-600 mb-1">
            Ghi chú thiếu hồ sơ <span class="text-red-500">*</span>
          </label>
          <textarea
            :value="doc.documents_incomplete_note || ''"
            :disabled="isReadonly"
            rows="2"
            class="form-input text-sm w-full"
            placeholder="VD: CO/CQ chưa về, nhà cung cấp cam kết gửi trong 7 ngày — sẽ bổ sung trước ngày DD/MM/YYYY"
            @change="trackChange('documents_incomplete_note', ($event.target as HTMLTextAreaElement).value)"
          />
        </div>
      </div>
    </div>

    <!-- Tab: Kiểm tra an toàn -->
    <div v-show="activeTab === 'safety'" class="card">
      <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Lưới Đo kiểm An toàn Điện</h3>
      <!-- Ở 'Nghiệm thu ban đầu': editor cho phép ghi/THÊM phép đo + Nộp bảng kiểm (gate). -->
      <BaselineChecklistEditor
        v-if="canRecordBaseline"
        :commissioning="doc.name"
        :tests="doc.baseline_tests"
        @submitted="emit('baseline-submitted')"
      />
      <!-- Ngoài trạng thái nộp: bảng chỉ đọc (display). -->
      <BaselineTestTable
        v-else
        :tests="doc.baseline_tests"
        :readonly="isReadonly"
        @update="onTestUpdate"
      />
    </div>

    <!-- Tab: Kết quả triển khai -->
    <div v-show="activeTab === 'output'" class="space-y-6">
      <!-- Asset created -->
      <div class="card">
        <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Tài sản được tạo ra</h3>
        <div v-if="hasAsset" class="flex items-center gap-3 p-4 bg-green-50 rounded-lg border border-green-200">
          <svg class="w-8 h-8 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <div class="flex-1">
            <p class="font-semibold text-green-800">Tài sản đã được tạo thành công</p>
            <p class="text-sm text-green-700 font-mono">{{ doc.final_asset }}</p>
          </div>
          <div class="flex flex-col gap-2">
            <!-- Nút xem thiết bị -->
            <router-link
              :to="`/assets/${doc.final_asset}`"
              class="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium rounded-md transition-colors"
            >
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18" />
              </svg>
              Xem thiết bị
            </router-link>
            <!-- Nút chuyển sang -->
            <a
              :href="`/documents?asset=${doc.final_asset}`"
              class="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium rounded-md transition-colors"
            >
              <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              Cập nhật hồ sơ
            </a>
          </div>
        </div>
        <div v-else class="text-sm text-gray-500 italic p-4 bg-gray-50 rounded-lg">
          Tài sản sẽ được tạo tự động sau khi phiếu được Duyệt ở trạng thái Phát hành lâm sàng.
        </div>

        <!-- Hồ sơ pháp lý thiết bị (IMM-05 · CR-75) — mọi kết luận từ server -->
        <div v-if="hasAsset && imm05DocStatus !== undefined" class="mt-4">
          <DocumentDossierCard
            :document-status="imm05DocStatus"
            :is-compliant="imm05CompliantFlag == null ? null : imm05CompliantFlag === 1"
            :completeness-pct="imm05Pct ?? 0"
            :required-total="imm05RequiredTotal ?? null"
            :required-satisfied="imm05RequiredSatisfied ?? null"
            :missing-required="imm05Missing ?? []"
            :expired-required="imm05ExpiredRequired ?? []"
            :expiring-required="imm05ExpiringRequired ?? []"
            :hidden-count="imm05HiddenCount ?? 0"
            :documents="imm05Documents ?? {}"
            @refresh="emit('refresh-imm05')"
          />
        </div>
      </div>

      <!-- Commissioning date & commissioned_by -->
      <div v-if="doc.commissioning_date || doc.commissioned_by" class="card">
        <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Thông tin Phát hành</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div v-if="doc.commissioning_date">
            <label for="field-commissioning-date" class="form-label">Ngày Phát hành</label>
            <input id="field-commissioning-date" type="text" :value="doc.commissioning_date" class="form-input" readonly />
          </div>
          <div v-if="doc.commissioned_by">
            <label for="field-commissioned-by" class="form-label">Người Phát hành</label>
            <input id="field-commissioned-by" type="text" :value="doc.commissioned_by" class="form-input" readonly />
          </div>
        </div>
      </div>

      <!-- QR Label -->
      <div v-if="doc.internal_tag_qr" class="card">
        <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Nhãn QR Thiết bị</h3>
        <QRLabel :name="doc.name" />
      </div>

      <!-- Amend reason -->
      <div v-if="doc.amended_from" class="card">
        <h3 class="text-base font-semibold text-gray-900 pb-2 border-b mb-4">Thông tin Sửa đổi</h3>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label class="form-label">Sửa đổi từ phiếu</label>
            <input type="text" :value="doc.amended_from" class="form-input font-mono" readonly />
          </div>
          <div>
            <label class="form-label">Lý do Sửa đổi</label>
            <textarea :value="doc.amend_reason" class="form-input" rows="3" readonly />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
