<script setup lang="ts">
import { onMounted, computed, nextTick, reactive, ref, onUnmounted } from 'vue'
import { useImm09Store } from '@/stores/imm09'
import { attachRepairChecklistPhoto, type SparePartRow, type AvailableAction } from '@/api/imm09'
import { ApiError, toApiError } from '@/api/errors'
import { useRouter } from 'vue-router'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import { cmStatusLabel, priorityLabel, priorityClass, rootCauseLabel, repairTypeLabel, lifecycleStatusLabel, lifecycleStatusClass, riskClassificationLabel } from '@/constants/labels'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import { useCapabilities } from '@/composables/useCapabilities'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { useRepairForm, type MissingItem } from '@/composables/useRepairForm'
import { formatCurrency, formatDateTime } from '@/utils/formatters'

import RelatedRecords from '@/components/common/RelatedRecords.vue'
import SourceCostPanel from '@/components/finance/SourceCostPanel.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import ActionBar from '@/components/common/ActionBar.vue'
import { newRequestId } from '@/utils/requestId'
import RepairStepper from '@/components/cm/RepairStepper.vue'
import RepairQueue from '@/components/cm/RepairQueue.vue'
import RepairDiagnosisForm from '@/components/cm/RepairDiagnosisForm.vue'
import RepairChecklist from '@/components/cm/RepairChecklist.vue'
import RepairCostPanel from '@/components/cm/RepairCostPanel.vue'

const props = defineProps<{ id: string }>()
const store = useImm09Store()
const router = useRouter()
const notify = useNotify()
const { can } = useCapabilities()

/** Sau mỗi action store: success → toast chuẩn; fail → notify.fromError(ApiError đã hydrate). */
function notifyResult(ok: boolean, successCode: string, ctx: Record<string, unknown> = {}): void {
  if (ok) notify.show({ code: successCode, ctx })
  else notify.fromError(store.lastApiError)
}

// Tab màn chi tiết — «Bản ghi liên quan» mount LƯỜI (panel v-if) nên mở phiếu KHÔNG
// còn bắn `get_connections`; panel chính dùng v-show để giữ nguyên dữ liệu đang nhập.
// `ref<string>` (bẫy 13.9.3): prop/emit `active-tab` của shell khai `string`.
const activeTab = ref<string>('detail')
const DETAIL_TABS = [
  { key: 'detail', label: 'Chi tiết' },
  { key: 'related', label: 'Bản ghi liên quan' },
]

// Chẩn đoán và kiểm tra sau sửa làm ngay trên phiếu; chỉ phân công và «không thể
// sửa» mở hộp thoại, xin phụ tùng mở màn vật tư.
const showAssignModal = ref(false)
const showCannotRepairModal = ref(false)

// Form state for remaining modals
const assignEmail = ref('')
const assignPriority = ref('')
const cannotReason = ref('')
const submitting = ref(false)
// Busy riêng cho «Bắt đầu sửa chữa» (AC-CR-82) — không khoá lây các CTA khác.
const starting = ref(false)

// Realtime elapsed timer
const elapsed = ref(0)
let timer: ReturnType<typeof setInterval> | null = null

onMounted(async () => {
  await store.fetchWorkOrder(props.id)
  startTimer()
})

onUnmounted(() => { if (timer) clearInterval(timer) })

function startTimer() {
  const wo = store.currentWO
  if (!wo?.open_datetime) return
  const startMs = new Date(wo.open_datetime).getTime()
  const isClosed = ['Completed', 'Cannot Repair', 'Cancelled'].includes(wo.status)
  if (isClosed) {
    // Đã đóng: dùng mttr_hours (BE-authoritative, = completion - open) — KHÔNG dùng Date.now()
    if (wo.mttr_hours != null) {
      elapsed.value = Math.max(0, Math.floor(wo.mttr_hours * 3600))
    } else if (wo.completion_datetime) {
      const endMs = new Date(wo.completion_datetime).getTime()
      elapsed.value = Math.max(0, Math.floor((endMs - startMs) / 1000))
    } else {
      elapsed.value = 0
    }
    return
  }
  const update = () => { elapsed.value = Math.floor((Date.now() - startMs) / 1000) }
  update()
  timer = setInterval(update, 1000)
}

const wo = computed(() => store.currentWO)
const form = useRepairForm(props.id, wo)
const { rootCause, diagnosis, needsParts, majorRepair, summary, deptHead, rows, setRow } = form
const queue = ref<{ reload: () => Promise<void> } | null>(null)

// ─── CR-74 · quyền ĐỌC phiếu (403 in-envelope, HTTP-200) ────────────────────────
// get_repair_work_order nay gate bằng CÙNG predicate với list_work_orders và
// attach_repair_checklist_photo (invariant read⇔write): KTV không được giao phiếu
// nhận {success:false, code:'FORBIDDEN'} ⇒ trang hiện message THẬT của server, ẩn
// TOÀN BỘ CTA (không còn cảnh "mở được phiếu, bấm đính ảnh mới báo không có quyền").
// KHÔNG logout/redirect — đó là dispatcher-403 (axios interceptor), khác loại.
// Destructure ĐỔI TÊN (bẫy 13.9.1). `blocked` không còn cần ở template: nhánh `content`
// của shell CHÍNH LÀ điều kiện đó ⇒ «0 nút chết» đúng bằng CẤU TRÚC.
const {
  kind: loadErrorKindRef,
  message: loadErrMsg,
} = useDetailAccess(() => (store.currentWO ? null : store.lastApiError))

// ─── Phân loại rủi ro thiết bị (NĐ98) — nhãn VN, KHÔNG leak raw code ─────────────
// Nguồn = `risk_classification` verbatim của AC Asset ∈ {Low,Medium,High,Critical,''}
// (CR-51: BE flatten top-level qua get_repair_work_order; fallback `asset_info.
// risk_classification` = CÙNG giá trị nguồn, robust khi BE chưa flatten). Map sang VI
// qua SSoT `riskClassificationLabel` (Thấp/Trung bình/Cao/Nghiêm trọng) — KHÔNG dùng
// `risk_class` (Class I/II/III = đầu vào ma trận SLA, KHÔNG phải nhãn người dùng).
// Presence-aware (parity CMCreate/CalibrationCreate/AssetScanInfo): rỗng/whitespace/
// absent → 'Chưa phân loại' (phân biệt 'chưa phân loại' vs Class B — KHÔNG '—', KHÔNG
// default); drift ngoài enum → 'Khác' (riskClassificationLabel — KHÔNG leak EN thô).
const riskText = computed(() => {
  const raw = (wo.value?.risk_classification ?? wo.value?.asset_info?.risk_classification ?? '').trim()
  return raw ? riskClassificationLabel(raw) : 'Chưa phân loại'
})

// ─── SSoT server-driven CTA (GATE-8 / LL-FE-51 · mirror IncidentDetailView R3 +
// CalibrationDetailView) ──────────────────────────────────────────────────────
// Mọi nút chuyển-trạng-thái gate theo `allowed_transitions` do BE emit
// (_REPAIR_VALID_TRANSITIONS trong imm09.py) — KHÔNG hardcode `wo.status === 'X'`
// (hardcode = trộn luồng + lộ nút sai pha; đây chính là bug divergence RED của nút
// "Không thể sửa chữa" trước đây render ở MỌI state non-terminal). Mỗi canXxx =
// (capability && allowedTransitions.includes('<trạng-thái-đích>')). Capability khớp
// EXACT rbac.require BE: assign/diagnose/parts/complete-nav/cannot-repair =
// repair.create; xác nhận nghiệm thu (dept-head/QA) = repair.submit. Terminal
// (Completed/Cannot Repair/Cancelled) → allowed=[] → 0 nút CTA (chỉ còn nhãn tĩnh).
const allowedTransitions = computed<string[]>(() => wo.value?.allowed_transitions ?? [])
const canExecuteRepair = computed(() => can('repair.create'))
const canApproveRepair = computed(() => can('repair.submit'))

// ─── AC-CR-82 · CTA SERVER-DRIVEN (`available_actions`) ─────────────────────────
// Hợp đồng: `docs/imm-09/05_API_Specification.md §15` (ADR-IMM09-CTA-01/02/03) —
// `get_repair_work_order` phơi ĐÚNG 6 phần tử, thứ tự CỐ ĐỊNH [assign_technician,
// submit_diagnosis, request_spare_parts, start_repair, close_work_order,
// confirm_inspection], shape {key,label,route,enabled,reason} (route="").
// `enabled` = transition_allowed ∩ has_cap ∩ business_gate do SERVER quyết; `reason`
// là chuỗi VI SERVER trả (bất biến D9: enabled=false ⟺ reason≠""). FE CHỈ RENDER:
// nhãn/disabled/tooltip đều từ payload — KHÔNG bịa chuỗi, KHÔNG tự tính quyền, KHÔNG
// áp thêm điều kiện client cho 6 khoá này (MỘT TRỤC duy nhất).
//   • hết "nút chết": thiếu capability / sai pha ⇒ server trả enabled=false + lý do,
//     nút HIỆN nhưng KHÔNG bấm được (thay vì bấm rồi ăn 403/422 câm).
//   • hết "CTA ma": 'Cancelled' không có endpoint ⇒ server không phát ⇒ FE không vẽ
//     được nút huỷ phiếu.
// Thiếu khoá (worker BE chưa reload) hoặc mảng rỗng ⇒ null ⇒ rơi về FALLBACK
// (`allowed_transitions` ∩ `can()`) — KHÔNG nút nào biến mất, KHÔNG màn trắng.
const serverActions = computed<AvailableAction[] | null>(() => {
  const list = wo.value?.available_actions
  return Array.isArray(list) && list.length > 0 ? list : null
})
const isServerDriven = computed(() => serverActions.value !== null)
const actionMap = computed<Record<string, AvailableAction>>(() =>
  Object.fromEntries((serverActions.value ?? []).map((a) => [a.key, a])),
)

// Nhãn dự phòng CHỈ dùng khi server trả label rỗng (hợp đồng nói luôn có) — KHÔNG
// phải nguồn nhãn chính: nhãn hiển thị lấy từ `label` của server.
const CTA_LABEL_FALLBACK: Record<string, string> = {
  assign_technician: 'Phân công kỹ thuật viên',
  submit_diagnosis: 'Chẩn đoán',
  request_spare_parts: 'Quản lý vật tư',
  start_repair: 'Bắt đầu sửa chữa',
  close_work_order: 'Hoàn thành sửa chữa',
  confirm_inspection: 'Xác nhận nghiệm thu — Hoàn thành',
}
/** enabled server-quyết. `!!` chịu được cả bool lẫn 0|1 (quirk envelope Frappe). */
function srvEnabled(key: string): boolean {
  return !!actionMap.value[key]?.enabled
}
/** Lý do khoá — CHỈ khi server disable (D9 bảo đảm reason ≠ "" khi enabled=false). */
function srvReason(key: string): string {
  const a = actionMap.value[key]
  return a && !a.enabled ? (a.reason ?? '') : ''
}
function srvLabel(key: string): string {
  return actionMap.value[key]?.label?.trim() || CTA_LABEL_FALLBACK[key] || key
}
/** Nút "không thể sửa" DÙNG CHUNG khoá close_work_order (cùng endpoint, cannot_repair=1). */
const CTA_CANNOT_REPAIR_KEY = 'close_work_order'
// Danh sách lý do khoá dạng CHỮ (a11y: nút disabled KHÔNG nhận focus nên `title` một
// mình không đủ; WCAG 1.4.1 cũng cấm chỉ dựa màu). Dedupe theo key ⇒ close_work_order
// (2 nút) chỉ liệt kê 1 lần.
const blockedActions = computed<AvailableAction[]>(() =>
  (serverActions.value ?? []).filter((a) => !a.enabled && (a.reason ?? '') !== ''),
)
const hasEnabledServerAction = computed(() => (serverActions.value ?? []).some((a) => !!a.enabled))

// ─── FALLBACK: CTA gate theo (capability ∩ allowed_transitions) ─────────────────
// CHỈ chạy khi payload THIẾU `available_actions` (`!isServerDriven`) — worker BE chưa
// reload / client cũ. Khi BE phát available_actions, cụm server-driven thay thế TOÀN BỘ.
const canAssign = computed(() => !isServerDriven.value && canExecuteRepair.value && allowedTransitions.value.includes('Assigned'))
// Trang chẩn đoán khả dụng khi BE cho phép VÀO pha chẩn đoán: Assigned→'Diagnosing'
// hoặc đang Diagnosing (BE cho phép rời sang 'Pending Parts'). KHÔNG hiện ở Pending
// Inspection — allowed ở đó có 'In Repair' nhưng là đường TRẢ VỀ (nghiệm thu-fail),
// không phải chẩn đoán → dùng dấu hiệu riêng 'Diagnosing'/'Pending Parts'.
const canDiagnose = computed(() =>
  !isServerDriven.value &&
  canExecuteRepair.value &&
  (allowedTransitions.value.includes('Diagnosing') ||
    allowedTransitions.value.includes('Pending Parts')),
)
// "Bắt đầu" (Assigned→Diagnosing) vs "Cập nhật" (Diagnosing→…). CHỈ dùng cho đường
// FALLBACK — ở chế độ server-driven nhãn lấy TỪ `label` của server (hết suy diễn client).
const diagnoseLabel = computed(() =>
  allowedTransitions.value.includes('Diagnosing') ? 'Bắt đầu chẩn đoán' : 'Cập nhật chẩn đoán',
)
// Quản lý vật tư khả dụng khi BE cho phép VÀO 'In Repair' (từ Diagnosing / Pending
// Parts) — TRỪ pha Pending Inspection (nhận diện bằng có 'Completed' trong allowed)
// nơi hành động chính là nghiệm thu, không phải cấp vật tư.
const canManageParts = computed(() =>
  !isServerDriven.value &&
  canExecuteRepair.value &&
  allowedTransitions.value.includes('In Repair') &&
  !allowedTransitions.value.includes('Completed'),
)
const canCompleteRepair = computed(() => !isServerDriven.value && canExecuteRepair.value && allowedTransitions.value.includes('Pending Inspection'))
const canConfirmInspection = computed(() => !isServerDriven.value && canApproveRepair.value && allowedTransitions.value.includes('Completed'))
const canCannotRepair = computed(() => !isServerDriven.value && canExecuteRepair.value && allowedTransitions.value.includes('Cannot Repair'))

// `status` CHỈ dùng cho nhãn/banner hiển thị (display-only) — KHÔNG gate nút CTA nào.
const isTerminal = computed(() => ['Completed', 'Cannot Repair', 'Cancelled'].includes(wo.value?.status ?? ''))
const hasAnyCta = computed(() =>
  canAssign.value || canDiagnose.value || canManageParts.value ||
  canCompleteRepair.value || canConfirmInspection.value || canCannotRepair.value,
)
// Terminal ⇒ BE phát đủ 6 phần tử enabled=false ⇒ ẩn CẢ cụm (tránh 6 nút xám vô
// nghĩa), giữ nhãn tĩnh "Đã hoàn thành"/"Không thể sửa chữa"/"Đã huỷ". Vế
// `hasEnabledServerAction` là chốt an toàn: nếu server VẪN bật một hành động ở trạng
// thái terminal thì KHÔNG được nuốt nút (server là trục quyết định, không phải status).
const showServerCtaBar = computed(
  () => isServerDriven.value && (!isTerminal.value || hasEnabledServerAction.value),
)
// Gợi ý "không có hành động khả dụng" chỉ hiện khi màn KHÔNG nói gì khác: ở chế độ
// server-driven, danh sách `blockedActions` đã giải thích từng nút bị khoá.
const showNoCtaHint = computed(() =>
  !isTerminal.value &&
  (isServerDriven.value
    ? !hasEnabledServerAction.value && blockedActions.value.length === 0
    : !hasAnyCta.value),
)

// ─── Phiếu xuất kho của dòng vật tư (AC-CR-78 / INV-PARTS-1) ──────────────────
// BE là SSoT: `stock_entry_status` derive bằng CÙNG helper với validator BR-09-02
// (`services/imm09.py::validate_spare_parts_stock_entries`) ⇒ badge trên bảng LÀ TẤM
// GƯƠNG của điều kiện chặn submit, không phải một cách diễn giải thứ hai.
// FE KHÔNG tự suy diễn: từ phía client, mã phiếu TREO (bản ghi đã bị xoá) trông y hệt
// mã hợp lệ — trước vòng này dòng treo hiển thị XANH như hợp lệ rồi mới nổ 422 lúc submit.
// 'UNKNOWN' = worker BE chưa reload (2 khoá derived vắng mặt) → GIỮ NGUYÊN hành vi cũ.
type PartStockStatus = 'OK' | 'MISSING' | 'NOT_FOUND' | 'UNKNOWN'
function partStockStatus(p: SparePartRow): PartStockStatus {
  const s = p.stock_entry_status
  return s === 'OK' || s === 'MISSING' || s === 'NOT_FOUND' ? s : 'UNKNOWN'
}

// Số dòng vật tư chưa có phiếu xuất kho hợp lệ (BE aggregate; > 0 ⟺ BR-09-02 chặn submit).
// Khoá vắng mặt / không phải số / ≤ 0 → 0 ⇒ dải cảnh báo ẩn hoàn toàn.
const partsPendingStockEntry = computed(() => {
  const n = wo.value?.parts_pending_stock_entry
  return typeof n === 'number' && Number.isFinite(n) && n > 0 ? Math.trunc(n) : 0
})

// ─── AC-CR-84 · CỔNG ẢNH BẰNG CHỨNG NĐ98 (thiết bị nguy cơ cao) ────────────────
// Hợp đồng: `docs/imm-09/05_API_Specification.md §16` · FE spec `06_Frontend_Design.md
// §CMEvidencePhoto (U1/U2) · INV-CMEVID-1. SERVER là nơi CHẶN (`close_work_order` +
// `confirm_inspection` đọc CÙNG predicate SSoT `repair_evidence_missing_idxs`); màn này
// chỉ là TẤM GƯƠNG — FE KHÔNG dựng predicate thứ hai:
//   • KHÔNG suy "nguy cơ cao" từ `risk_class` (Class I/II/III — ánh xạ MẤT MÁT, chính là
//     lý do cổng ảnh từng là CODE CHẾT ở client mobile — CR-51/LL-BE-58) và cũng KHÔNG
//     tự đọc `risk_classification` để bật cổng: chỉ đọc cờ `evidence_photo_required`.
//   • KHÔNG đếm lại số mục thiếu ảnh từ `repair_checklist[].photo` — dùng NGUYÊN VĂN
//     `evidence_photo_missing_idxs` (đúng tập server từ chối) làm mẫu số/tử số.
//   • KHÔNG gate nút «Hoàn thành sửa chữa» ở client (xem cụm CTA server-driven AC-CR-82):
//     nút bật/tắt 100% theo `available_actions` — thêm điều kiện ảnh ở đây sẽ tạo GATE
//     THỨ HAI lệch pha với server.
// Vắng cả 3 khoá (worker BE chưa reload / client cũ) ⇒ `undefined` ⇒ ẩn TOÀN BỘ khối,
// KHÔNG khẳng định "đã đủ ảnh" và cũng KHÔNG suy "không có cổng" (chống lặp bug CR-51).
const evidenceGateApplies = computed(() => wo.value?.evidence_photo_required === 1)
const evidenceMissingIdxs = computed<number[]>(() => {
  const raw = wo.value?.evidence_photo_missing_idxs
  return Array.isArray(raw)
    ? raw.filter((n): n is number => typeof n === 'number' && Number.isFinite(n))
    : []
})
const evidenceTotalRequired = computed(() => {
  const n = wo.value?.evidence_photo_total_required
  return typeof n === 'number' && Number.isFinite(n) && n > 0 ? Math.trunc(n) : 0
})
/** Tử số = mẫu số − số mục thiếu (SSoT server, KHÔNG đếm lại phía client). */
const evidenceDoneCount = computed(() =>
  Math.max(0, evidenceTotalRequired.value - evidenceMissingIdxs.value.length),
)
const checklistPassed = computed(() => rows.value.filter((r) => r.result === 'Pass').length)
const evidenceComplete = computed(
  () => evidenceGateApplies.value && evidenceMissingIdxs.value.length === 0,
)
/**
 * Mục thiếu ảnh hiển thị bằng `test_description` của ĐÚNG dòng `repair_checklist` khớp
 * `idx` — KHÔNG in số thứ tự kỹ thuật ra giao diện (idx là khoá máy, không phải ngôn ngữ
 * người dùng). Dòng không tra được mô tả (phiếu legacy) → nhãn trung tính tiếng Việt.
 */
const evidenceMissingItems = computed<{ idx: number; label: string }[]>(() =>
  evidenceMissingIdxs.value.map((idx) => {
    const row = wo.value?.repair_checklist?.find((r) => Number(r.idx) === idx)
    const desc = (row?.test_description ?? '').trim()
    return { idx, label: desc || 'Mục nghiệm thu chưa có mô tả' }
  }),
)
/** Mục thiếu ảnh hiện trên danh mục — chỉ khi máy chủ nói cổng ảnh áp dụng. */
const checklistMissingPhotos = computed(() => (evidenceGateApplies.value ? evidenceMissingIdxs.value : []))

// ─── Trạng thái vòng đời THỰC của thiết bị (BR-09-09 / INV-09-RESTORE-1) ───────
// Bind theo `asset_info.lifecycle_status` THẬT từ response — KHÔNG hardcode 'Active'.
// Sau khi đóng WO (complete_repair), asset CHỈ về 'Active' khi trước đó là 'Under
// Repair'; nếu đang giữ hold governance khác (vd 'Out of Service' do calib-fail/CAPA/
// incident) thì WO=Completed NHƯNG asset KHÔNG về Active → badge phải phản ánh đúng.
const assetLifecycleStatus = computed<string | null>(() => wo.value?.asset_info?.lifecycle_status ?? null)

// WO đã đóng (Completed) nhưng thiết bị KHÔNG ở 'Active' → còn hold hạng mục khác.
// Hiện note phụ nhắc xử lý riêng (không để user tưởng "đóng phiếu = thiết bị trở lại").
const showHoldNote = computed(() =>
  wo.value?.status === 'Completed' &&
  !!assetLifecycleStatus.value &&
  assetLifecycleStatus.value !== 'Active',
)

const elapsedDisplay = computed(() => {
  const h = Math.floor(elapsed.value / 3600)
  const m = Math.floor((elapsed.value % 3600) / 60)
  const s = elapsed.value % 60
  return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`
})

const slaPercent = computed(() => {
  const w = wo.value
  if (!w?.open_datetime || !w.sla_target_hours) return 0
  const elapsedH = elapsed.value / 3600
  return Math.min(100, Math.round((elapsedH / w.sla_target_hours) * 100))
})

const slaBarColor = computed(() => {
  if (slaPercent.value >= 100) return 'bg-danger-500'
  if (slaPercent.value >= 75) return 'bg-warning-500'
  return 'bg-brand-600'
})

// ─── BR-09-10 / INV-CM-HOLD: đồng hồ SLA TẠM DỪNG khi WO chờ phụ tùng ──────────
// Khi `status === 'Pending Parts'` (chờ phụ tùng hết kho — blocker cung ứng ngoài
// tầm đội sửa), BE KHÔNG cộng khoảng này vào elapsed (SoT repair_elapsed_hours).
// FE phản ánh đúng: thay vì để live-timer chạy gây hiểu nhầm "đang trễ SLA", hiện
// badge VI giải thích đồng hồ đang dừng. KHÔNG tự tính lại — chỉ trình bày trạng thái.
const isOnPartsHold = computed(() => wo.value?.status === 'Pending Parts')

// ─── LIVE vượt SLA (CR-37 · BR-09-07 LIVE, INV parity list↔detail) ─────────────
// Badge/indicator đọc cờ LIVE `is_sla_breached ?? sla_breached` (live ưu tiên,
// fallback cờ thô STORED — forward-compat, đối xứng list CM đã dùng LIVE +
// cmSlaBreachedDivergence.test.ts case (C)). Chặn badge "Cam kết dịch vụ vi phạm"
// đọc cờ STORED `sla_breached` trễ 1 nhịp scheduler khi WO open-overdue vượt hạn
// nhưng cron chưa stamp (cận an-toàn người bệnh). WO đã đóng: live == cờ thô (equiv).
const isSlaBreached = computed(() => wo.value?.is_sla_breached ?? !!wo.value?.sla_breached)

// Actions
async function doAssign() {
  submitting.value = true
  const ok = await store.doAssignTechnician(wo.value!.name, assignEmail.value, assignPriority.value || undefined)
  submitting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'phân công kỹ thuật viên' })
  if (ok) showAssignModal.value = false
}

async function doCannotRepair() {
  submitting.value = true
  // CR-24 idempotency: khoá 1 lần cho mỗi lần bấm "Không thể sửa" (cùng endpoint
  // close_work_order). Ổn định qua auto-retry, đổi khi user chủ động thử lại.
  const clientRequestId = newRequestId()
  const ok = await store.doCloseWorkOrder({
    name: wo.value!.name,
    repair_summary: '',
    root_cause_category: '',
    dept_head_name: '',
    checklist_results: [],
    cannot_repair: true,
    cannot_repair_reason: cannotReason.value,
    client_request_id: clientRequestId,
  })
  submitting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'trạng thái “Không thể sửa”' })
  if (ok) showCannotRepairModal.value = false
}

function navigateParts() {
  router.push(`/cm/work-orders/${props.id}/parts`)
}

function navigateChecklist() {
  router.push(`/cm/work-orders/${props.id}/checklist`)
}

async function doConfirmInspection() {
  submitting.value = true
  const ok = await store.doConfirmInspection(wo.value!.name)
  submitting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'nghiệm thu sửa chữa' })
}

// AC-CR-82 / D-CM-3 — «Bắt đầu sửa chữa» (endpoint `api/imm09.py:136` LIVE nhưng màn
// Chi tiết trước đây KHÔNG có đường vào: chỉ tới được từ CMPartsView). Nút này CHỈ
// render ở chế độ server-driven (đường fallback giữ nguyên hành vi cũ — không nút mới).
async function doStartRepairAction() {
  if (!wo.value) return
  starting.value = true
  const ok = await store.doStartRepair(wo.value.name)
  starting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'bắt đầu sửa chữa' })
}

// ─── Làm việc ngay trên phiếu ────────────────────────────────────────────────
// Biểu mẫu mở theo ĐÚNG quyền thao tác máy chủ trả (hoặc nhánh dự phòng khi máy chủ
// cũ chưa trả `available_actions`), không suy từ `status`.
const diagnosing = computed(() => (isServerDriven.value ? srvEnabled('submit_diagnosis') : canDiagnose.value))
const closing = computed(() => (isServerDriven.value ? srvEnabled('close_work_order') : canCompleteRepair.value))
/** Phiếu cũ chưa có danh mục kiểm tra ⇒ giữ đường đi qua màn nghiệm thu riêng. */
const closingInline = computed(() => closing.value && rows.value.length > 0)
const missing = computed<MissingItem[]>(() => {
  if (diagnosing.value) return form.diagnosisMissing.value
  if (closingInline.value) return form.closeMissing.value
  return []
})
const showMissing = ref(false)

/** Đưa người dùng tới đúng chỗ còn thiếu thay vì để nút mờ không giải thích. */
async function goToMissing(): Promise<void> {
  showMissing.value = true
  await nextTick()
  const el = document.getElementById(missing.value[0]?.target ?? '')
  el?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
  el?.focus({ preventScroll: true })
}

async function doDiagnose(): Promise<void> {
  if (form.diagnosisMissing.value.length) return goToMissing()
  submitting.value = true
  const ok = await store.doSubmitDiagnosis(
    diagnosis.value.trim(), needsParts.value, majorRepair.value, rootCause.value || undefined,
  )
  submitting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'chẩn đoán sửa chữa' })
  if (ok) finishStep()
}

async function doComplete(): Promise<void> {
  if (!closingInline.value) return navigateChecklist()
  if (form.closeMissing.value.length) return goToMissing()
  submitting.value = true
  checklistError.value = ''
  const ok = await store.doCloseWorkOrder({
    name: props.id,
    repair_summary: summary.value.trim(),
    root_cause_category: wo.value?.root_cause_category ?? '',
    dept_head_name: deptHead.value.trim(),
    checklist_results: rows.value,
    // Mỗi lần bấm một khoá: gửi lại do mạng không tạo hai lần chuyển trạng thái.
    client_request_id: newRequestId(),
  })
  submitting.value = false
  notifyResult(ok, MSG.UI_SAVE_SUCCESS, { entity: 'hoàn thành sửa chữa' })
  if (ok) finishStep()
  else checklistError.value = store.lastApiError?.fields?.repair_checklist ?? ''
}

function finishStep(): void {
  form.reset()
  showMissing.value = false
  void queue.value?.reload()
}

const checklistError = ref('')
const uploadingIdx = ref<number | null>(null)
const photoErrors = reactive<Record<number, string>>({})
async function onChecklistPhoto(idx: number, file: File): Promise<void> {
  photoErrors[idx] = ''
  uploadingIdx.value = idx
  try {
    await attachRepairChecklistPhoto(props.id, idx, file)
    await store.fetchWorkOrder(props.id)
    notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'ảnh bằng chứng' } })
  } catch (e: unknown) {
    const err = toApiError(e)
    photoErrors[idx] = (e instanceof ApiError && e.fields?.file) || err.message
  } finally {
    uploadingIdx.value = null
  }
}

/** Mốc thời gian có thật trên phiếu, mới nhất ở trên. */
const timeline = computed(() => {
  const w = wo.value
  if (!w) return []
  return [
    { at: w.completion_datetime, text: 'Hoàn thành sửa chữa' },
    { at: w.parts_hold_started, text: 'Bắt đầu chờ phụ tùng' },
    { at: w.assigned_datetime, text: `Giao cho ${w.assigned_to_name || w.assigned_to || 'kỹ thuật viên'}` },
    { at: w.open_datetime, text: w.requested_by_name ? `${w.requested_by_name} mở phiếu` : 'Mở phiếu' },
  ].filter((t) => !!t.at)
})

// ─── Thanh hành động ─────────────────────────────────────────────────────────
// Bảy nút ứng với sáu khoá máy chủ. `close_work_order` có hai lối vào khác nghĩa
// (hoàn thành / không thể sửa, khác cờ `cannot_repair`) nên mỗi lối giữ nhãn riêng;
// bật tắt vẫn theo cùng một khoá. Thứ tự: nút sau cùng là việc chính của bước.
interface Cta {
  testid: string
  key: string
  label: string
  enabled: boolean
  reason: string
  busy: boolean
  run: () => void
}
const ctas = computed<Cta[]>(() => {
  const defs: { testid: string; key: string; fallback: boolean; label?: string; fallbackLabel?: string; busy?: boolean; run: () => void }[] = [
    { testid: 'cta-cannot-repair', key: CTA_CANNOT_REPAIR_KEY, fallback: canCannotRepair.value, label: 'Không thể sửa chữa', run: () => { showCannotRepairModal.value = true } },
    { testid: 'cta-parts', key: 'request_spare_parts', fallback: canManageParts.value, run: navigateParts },
    { testid: 'cta-assign', key: 'assign_technician', fallback: canAssign.value, run: () => { showAssignModal.value = true } },
    { testid: 'cta-start-repair', key: 'start_repair', fallback: false, busy: starting.value, run: () => { void doStartRepairAction() } },
    { testid: 'cta-diagnose', key: 'submit_diagnosis', fallback: canDiagnose.value, fallbackLabel: diagnoseLabel.value, busy: submitting.value, run: () => { void doDiagnose() } },
    { testid: 'cta-complete', key: 'close_work_order', fallback: canCompleteRepair.value, label: 'Hoàn thành sửa chữa', busy: submitting.value, run: () => { void doComplete() } },
    { testid: 'cta-confirm-inspection', key: 'confirm_inspection', fallback: canConfirmInspection.value, busy: submitting.value, run: () => { void doConfirmInspection() } },
  ]
  if (isServerDriven.value) {
    if (!showServerCtaBar.value) return []
    return defs.map((d) => ({
      testid: d.testid, key: d.key, run: d.run, busy: !!d.busy,
      label: d.label ?? srvLabel(d.key), enabled: srvEnabled(d.key), reason: srvReason(d.key),
    }))
  }
  return defs.filter((d) => d.fallback).map((d) => ({
    testid: d.testid, key: d.key, run: d.run, busy: !!d.busy,
    label: d.label ?? d.fallbackLabel ?? CTA_LABEL_FALLBACK[d.key], enabled: true, reason: '',
  }))
})
const enabledCtas = computed(() => ctas.value.filter((c) => c.enabled))
const blockedCtas = computed(() => ctas.value.filter((c) => !c.enabled))

/** Bấm = không làm gì khi máy chủ khoá hoặc đang bận (phòng thủ kép với `:disabled`). */
function runCta(c: Cta): void {
  if (!c.enabled || c.busy) return
  c.run()
}
</script>

<template>
  <DetailPageShell
    :loading="store.loading && !wo"
    :error-kind="loadErrorKindRef"
    :error-message="loadErrMsg"
    :doc="wo"
    entity-label="lệnh sửa chữa"
    :record-id="props.id"
    back-label="Về danh sách sửa chữa"
    :tabs="DETAIL_TABS"
    v-model:active-tab="activeTab"
    @retry="store.fetchWorkOrder(props.id)"
    @back="router.push('/cm/work-orders')">
    <template #title>
      <div>
        <button type="button" class="back-link" @click="router.push('/cm/work-orders')">← Danh sách phiếu sửa</button>
        <div class="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div class="min-w-0">
            <h1 class="text-3xl font-bold text-slate-900">{{ wo?.asset_name || wo?.asset_ref || 'Phiếu sửa' }}</h1>
            <p class="mt-1 text-base text-slate-600">
              {{ [wo?.name ?? props.id, wo?.department_name, wo?.location_name].filter(Boolean).join(' · ') }}
            </p>
          </div>
          <div v-if="wo" class="flex flex-wrap items-center gap-2 text-sm font-semibold">
            <span :class="['rounded px-2.5 py-1', priorityClass(wo.priority)]">{{ priorityLabel(wo.priority) }}</span>
            <span v-if="wo.is_repeat_failure" class="rounded bg-warning-50 px-2.5 py-1 text-warning-700">Tái hỏng</span>
            <span v-if="isSlaBreached" data-testid="cm-sla-breach-badge" class="rounded bg-danger-50 px-2.5 py-1 text-danger-700">Cam kết dịch vụ vi phạm</span>
            <!-- Trạng thái vòng đời THẬT của thiết bị (BR-09-09), không suy từ phiếu -->
            <span
              v-if="assetLifecycleStatus"
              :class="['rounded px-2.5 py-1', lifecycleStatusClass(assetLifecycleStatus)]"
              data-testid="asset-lifecycle-badge"
            >
              Thiết bị: {{ lifecycleStatusLabel(assetLifecycleStatus) }}
            </span>
          </div>
        </div>
      </div>
    </template>

    <template v-if="wo">
      <div v-show="activeTab === 'detail'" data-testid="tab-panel-detail">
        <RepairStepper :status="wo.status" :parts-hold-hours="wo.parts_hold_hours" />

        <div class="layout">
          <RepairQueue ref="queue" class="area-queue" :current-id="wo.name" @open="router.push(`/cm/work-orders/${$event}`)" />

          <div class="area-main space-y-5">
            <section v-if="wo.failure_description || wo.incident_report || wo.source_pm_wo" class="card">
              <h2 class="panel-title">Khoa báo hỏng</h2>
              <p v-if="wo.failure_description" class="whitespace-pre-wrap text-base text-slate-800">{{ wo.failure_description }}</p>
              <a v-if="wo.fault_image" :href="wo.fault_image" target="_blank" rel="noopener" class="mt-3 inline-block overflow-hidden rounded-card border border-slate-200" aria-label="Xem ảnh khoa gửi">
                <img :src="wo.fault_image" alt="Ảnh khoa gửi khi báo hỏng" class="h-28 w-auto object-cover">
              </a>
              <p class="mt-2 flex flex-wrap gap-x-5 text-base">
                <router-link v-if="wo.incident_report" :to="`/incidents/${wo.incident_report}`" class="text-brand-600 underline">Mở báo cáo sự cố {{ wo.incident_report }}</router-link>
                <router-link v-if="wo.source_pm_wo" :to="`/pm/work-orders/${wo.source_pm_wo}`" class="text-brand-600 underline">Mở phiếu bảo trì {{ wo.source_pm_wo }}</router-link>
              </p>
            </section>

            <section v-if="diagnosing" class="card">
              <h2 class="panel-title">Chẩn đoán</h2>
              <RepairDiagnosisForm
                v-model:root-cause="rootCause"
                v-model:diagnosis="diagnosis"
                v-model:needs-parts="needsParts"
                v-model:major-repair="majorRepair"
              />
            </section>
            <section v-else-if="wo.diagnosis_notes" class="card">
              <h2 class="panel-title">Đã tìm ra gì</h2>
              <p v-if="wo.root_cause_category" class="text-base font-semibold text-slate-900">Nguyên nhân: {{ rootCauseLabel(wo.root_cause_category) }}</p>
              <p class="mt-1 whitespace-pre-wrap text-base text-slate-800">{{ wo.diagnosis_notes }}</p>
              <p v-if="wo.major_repair" class="note-warn mt-3" data-testid="cm-major-repair-badge">
                Sửa chữa lớn: thiết bị phải kiểm định đạt sau sửa chữa mới được dùng lại (nếu thuộc danh mục phải kiểm định).
              </p>
            </section>

            <!-- Ảnh bằng chứng NĐ98: chỉ hiện khi máy chủ nói cổng áp dụng; số liệu lấy
                 nguyên từ máy chủ, không đếm lại từ danh mục. -->
            <section
              v-if="evidenceGateApplies"
              data-testid="cm-evidence-card"
              aria-labelledby="cm-evidence-title"
              :class="['rounded-card border p-5', evidenceComplete ? 'border-success-500 bg-success-50 text-success-700' : 'border-warning-500 bg-warning-50 text-warning-700']"
            >
              <h2 id="cm-evidence-title" class="text-lg font-semibold">Ảnh bằng chứng (NĐ98)</h2>
              <p data-testid="cm-evidence-headline" class="mt-1 text-base font-medium">
                <template v-if="evidenceComplete">Bằng chứng NĐ98: đã có ảnh {{ evidenceDoneCount }}/{{ evidenceTotalRequired }} mục</template>
                <template v-else>Bằng chứng NĐ98: còn {{ evidenceMissingIdxs.length }}/{{ evidenceTotalRequired }} mục chưa có ảnh, cần đính đủ trước khi hoàn thành sửa chữa</template>
              </p>
              <p v-if="!evidenceComplete" data-testid="cm-evidence-progress" class="mt-1 text-base">Đã có {{ evidenceDoneCount }}/{{ evidenceTotalRequired }} mục có ảnh.</p>
              <ul v-if="evidenceMissingItems.length" data-testid="cm-evidence-missing-list" class="mt-2 list-disc space-y-1 pl-5 text-base">
                <li v-for="m in evidenceMissingItems" :key="m.idx">{{ m.label }}</li>
              </ul>
              <button v-if="!evidenceComplete" type="button" data-testid="cm-evidence-attach-cta" class="btn-secondary mt-3" @click="navigateChecklist">
                Đính ảnh bằng chứng
              </button>
            </section>

            <section v-if="rows.length" class="card">
              <div class="flex flex-wrap items-baseline justify-between gap-2">
                <h2 class="panel-title">Checklist nghiệm thu</h2>
                <span class="text-sm text-slate-600">{{ checklistPassed }}/{{ rows.length }} đạt</span>
              </div>
              <RepairChecklist
                :rows="rows"
                :editable="closingInline"
                :missing-photo-idxs="checklistMissingPhotos"
                :uploading-idx="uploadingIdx"
                :photo-errors="photoErrors"
                @update="setRow"
                @photo="onChecklistPhoto"
              />
              <p v-if="checklistError" role="alert" class="mt-3 text-base text-danger-500">{{ checklistError }}</p>
            </section>

            <section v-if="closingInline" class="card space-y-4">
              <h2 class="panel-title">Kết quả sửa</h2>
              <div>
                <label for="repair-summary" class="form-label">Đã làm gì</label>
                <textarea id="repair-summary" v-model="summary" rows="3" class="form-textarea" placeholder="Thay, chỉnh hay làm sạch bộ phận nào" />
              </div>
              <div>
                <label for="repair-dept-head" class="form-label">Trưởng khoa xác nhận</label>
                <input id="repair-dept-head" v-model="deptHead" type="text" class="form-input" placeholder="Họ tên, chức danh">
              </div>
            </section>
            <section v-else-if="wo.repair_summary || wo.dept_head_name" class="card">
              <h2 class="panel-title">Kết quả sửa</h2>
              <p v-if="wo.repair_summary" class="whitespace-pre-wrap text-base text-slate-800">{{ wo.repair_summary }}</p>
              <p v-if="wo.dept_head_name" class="mt-1 text-base text-slate-600">Trưởng khoa xác nhận: {{ wo.dept_head_name }}</p>
            </section>
          </div>

          <aside class="area-side space-y-5" aria-label="Phụ tùng, thời hạn, diễn biến">
            <section class="card">
              <div class="flex items-baseline justify-between gap-2">
                <h2 class="panel-title">Phụ tùng</h2>
                <span class="text-sm text-slate-600" data-testid="parts-summary">
                  {{ wo.spare_parts_used?.length || 0 }} mục<span v-if="partsPendingStockEntry > 0" class="font-semibold text-danger-500"> ({{ partsPendingStockEntry }} chưa xuất kho)</span>
                </span>
              </div>
              <!-- Số dòng do máy chủ đếm; > 0 thì máy chủ sẽ chặn hoàn tất phiếu (BR-09-02) -->
              <p v-if="partsPendingStockEntry > 0" role="alert" data-testid="parts-pending-banner" class="mb-3 rounded-card bg-danger-50 p-3 text-sm text-danger-700">
                Còn {{ partsPendingStockEntry }} dòng vật tư chưa có phiếu xuất kho hợp lệ — chưa thể hoàn tất phiếu sửa chữa.
              </p>
              <p v-if="!wo.spare_parts_used?.length" class="text-base text-slate-600">Chưa lấy phụ tùng nào.</p>
              <ul v-else class="divide-y divide-slate-200">
                <li v-for="p in wo.spare_parts_used" :key="p.idx" class="py-2.5 first:pt-0">
                  <div class="flex justify-between gap-3 text-base">
                    <span class="min-w-0 font-medium text-slate-900">{{ p.item_name }}</span>
                    <span class="shrink-0">{{ formatCurrency(p.total_cost) }}</span>
                  </div>
                  <p class="text-sm text-slate-600">{{ p.qty }} {{ p.uom }} · {{ p.item_code }}</p>
                  <!-- Ba trạng thái theo máy chủ; mã treo KHÔNG được hiện như hợp lệ (AC-CR-78) -->
                  <p class="text-sm" data-testid="part-stock-cell">
                    <template v-if="partStockStatus(p) === 'MISSING'"><span class="text-danger-500">Chưa có phiếu xuất kho</span></template>
                    <template v-else-if="partStockStatus(p) === 'NOT_FOUND'">
                      <span class="font-semibold text-danger-500">Phiếu xuất kho không tồn tại</span>
                      <span class="line-through"> {{ p.stock_entry_ref }}</span>
                    </template>
                    <template v-else-if="p.stock_entry_ref"><span class="text-success-500">Phiếu xuất kho {{ p.stock_entry_ref }}</span></template>
                    <template v-else><span class="text-danger-500">Chưa có</span></template>
                  </p>
                </li>
              </ul>
              <p v-if="wo.total_parts_cost" class="mt-2 flex justify-between border-t border-slate-300 pt-3 text-base font-semibold">
                <span>Tổng tiền phụ tùng</span><span>{{ formatCurrency(wo.total_parts_cost) }}</span>
              </p>
            </section>

            <RepairCostPanel :repair="wo.name" :version="`${wo.status}|${wo.total_parts_cost}`" />

            <section class="card">
              <h2 class="panel-title">Thời hạn cam kết</h2>
              <template v-if="isTerminal">
                <p class="text-base text-slate-700">Thời gian sửa chữa <b>{{ wo.mttr_hours != null ? `${wo.mttr_hours}h` : '—' }}</b>, mục tiêu {{ wo.sla_target_hours ?? '—' }}h</p>
                <p v-if="wo.status === 'Completed'" class="mt-1 text-base font-semibold" :class="isSlaBreached ? 'text-danger-500' : 'text-success-500'">
                  {{ isSlaBreached ? '✗ Vi phạm cam kết dịch vụ' : '✓ Đạt cam kết dịch vụ' }}
                </p>
                <p v-else-if="isSlaBreached" class="mt-1 text-base font-semibold text-danger-500">✗ Vi phạm cam kết dịch vụ</p>
              </template>
              <div v-else-if="isOnPartsHold" role="alert" aria-live="polite" data-testid="parts-hold-banner" class="note-warn">
                <p class="font-semibold">Chờ phụ tùng — cam kết dịch vụ tạm dừng</p>
                <p class="mt-1 text-sm">Thời gian chờ không tính vào thời gian sửa chữa. Mục tiêu {{ wo.sla_target_hours ?? '—' }}h.</p>
              </div>
              <template v-else>
                <p class="flex justify-between text-base text-slate-700">
                  <span>Đã trôi: {{ elapsedDisplay }}</span><span>Mục tiêu {{ wo.sla_target_hours || '—' }}h</span>
                </p>
                <div class="mt-2 h-2 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
                  <div class="h-2 rounded-full" :class="slaBarColor" :style="{ width: `${slaPercent}%` }" />
                </div>
              </template>
            </section>

            <section class="card">
              <h2 class="panel-title">Diễn biến</h2>
              <ol class="space-y-3">
                <li v-for="t in timeline" :key="t.text" class="border-l-2 border-brand-600 pl-3">
                  <p class="text-base text-slate-900">{{ t.text }}</p>
                  <p class="text-sm text-slate-600">{{ formatDateTime(t.at) }}</p>
                </li>
              </ol>
              <div v-if="showHoldNote" class="note-warn mt-3" data-testid="asset-hold-note">
                Thiết bị giữ trạng thái <b>{{ lifecycleStatusLabel(assetLifecycleStatus!) }}</b>
                do hạng mục khác, cần xử lý riêng dù phiếu sửa đã hoàn thành.
              </div>
            </section>

            <section class="card">
              <h2 class="panel-title">Thiết bị</h2>
              <dl class="facts">
                <dt>Mã thiết bị</dt><dd>{{ wo.asset_ref }}</dd>
                <dt>Số máy</dt><dd>{{ wo.serial_no || '—' }}</dd>
                <dt>Phân loại rủi ro</dt><dd data-testid="wo-risk-classification">{{ riskText }}</dd>
                <dt>Loại sửa chữa</dt><dd>{{ repairTypeLabel(wo.repair_type) }}</dd>
              </dl>
            </section>

            <details v-if="blockedCtas.length" class="card" :open="!enabledCtas.length">
              <summary class="cursor-pointer text-base font-semibold text-slate-700">Thao tác chưa dùng được ở bước này</summary>
              <div class="mt-3 flex flex-wrap gap-2">
                <button
                  v-for="c in blockedCtas"
                  :key="c.testid"
                  type="button"
                  :data-testid="c.testid"
                  :data-action-key="c.key"
                  class="btn-secondary"
                  disabled
                  aria-disabled="true"
                  :title="c.reason || undefined"
                  :aria-describedby="c.reason ? `cm-cta-reason-${c.key}` : undefined"
                  @click="runCta(c)"
                >
                  {{ c.label }}
                </button>
              </div>
              <!-- Lý do bằng CHỮ: nút khoá không nhận tiêu điểm nên chú thích nổi không đủ -->
              <ul data-testid="cm-cta-reasons" class="mt-3 space-y-1 text-sm text-slate-600">
                <li v-for="a in blockedActions" :id="`cm-cta-reason-${a.key}`" :key="a.key"><b>{{ srvLabel(a.key) }}:</b> {{ a.reason }}</li>
              </ul>
            </details>

            <!-- P1-E5 (BR-00-68/69): chi phí phiếu → sổ chi phí vòng đời khi hoàn thành -->
            <SourceCostPanel doctype="Asset Repair" :name="wo.name" />
          </aside>
        </div>

        <ActionBar label="Thao tác trên phiếu">
          <template #message>
            <template v-if="isTerminal && !enabledCtas.length">
              <b v-if="wo.status === 'Completed'">Đã hoàn thành</b>
              <b v-else-if="wo.status === 'Cannot Repair'">Không thể sửa chữa</b>
              <b v-else>Đã huỷ</b>
            </template>
            <template v-else-if="showNoCtaHint">Không có hành động khả dụng cho vai trò hiện tại. Liên hệ quản trị để cấp quyền sửa chữa phù hợp.</template>
            <template v-else-if="!enabledCtas.length">Bạn chưa thể thao tác ở bước này. Lý do ghi ở mục «Thao tác chưa dùng được».</template>
            <template v-else-if="missing.length">
              <b :class="{ 'text-warning-50': showMissing }">Còn thiếu:</b> {{ missing.map((m) => m.label).join(', ') }}
            </template>
            <template v-else>Bước hiện tại: <b>{{ cmStatusLabel(wo.status) }}</b></template>
          </template>
          <div v-if="enabledCtas.length || showServerCtaBar" class="bar-buttons" :data-testid="showServerCtaBar ? 'cm-cta-bar' : undefined">
            <button
              v-for="(c, i) in enabledCtas"
              :key="c.testid"
              type="button"
              :data-testid="c.testid"
              :data-action-key="c.key"
              :class="i === enabledCtas.length - 1 ? 'bar-main' : undefined"
              :disabled="c.busy"
              @click="runCta(c)"
            >
              {{ c.busy ? 'Đang xử lý…' : c.label }}
            </button>
          </div>
        </ActionBar>
      </div>

      <!-- Bản ghi liên quan: mount lười, 0 yêu cầu mạng trước khi mở tab -->
      <div v-if="activeTab === 'related'" data-testid="tab-panel-related">
        <RelatedRecords doctype="Asset Repair" :name="wo.name" />
      </div>
    </template>

    <!-- Assign Modal -->
    <Transition name="fade">
    <div v-if="showAssignModal" class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div class="bg-white rounded-2xl p-6 w-full max-w-md mx-4 shadow-2xl">
        <h3 class="font-bold text-lg mb-4">Phân công kỹ thuật viên</h3>
        <div class="space-y-3 mb-5">
          <div>
            <!-- Picker user AssetCore ĐỦ NĂNG LỰC sửa chữa (Repair Manager/User + admin),
                 lọc server-side theo capability — thay free-text email tránh gán nhầm. -->
            <ApproverSelect
              v-model="assignEmail"
              context="repair"
              label="Kỹ thuật viên"
              required
              placeholder="Tìm KTV theo tên hoặc email..."
            />
          </div>
          <div>
            <label for="assign-priority" class="block text-sm text-slate-600 mb-1">Ưu tiên</label>
            <select id="assign-priority" v-model="assignPriority" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm">
              <option value="">Giữ nguyên</option>
              <option value="Normal">Bình thường</option>
              <option value="Urgent">Gấp</option>
              <option value="Emergency">Khẩn cấp</option>
            </select>
          </div>
        </div>
        <div class="flex justify-end gap-3">
          <button class="btn-secondary" @click="showAssignModal = false">Hủy</button>
          <button :disabled="!assignEmail || submitting" class="btn-primary" @click="doAssign">
            {{ submitting ? 'Đang xử lý...' : 'Phân công' }}
          </button>
        </div>
      </div>
    </div>
    </Transition>

    <!-- Cannot Repair Modal -->
    <Transition name="fade">
    <div v-if="showCannotRepairModal" class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div class="bg-white rounded-2xl p-6 w-full max-w-md mx-4 shadow-2xl">
        <h3 class="font-bold text-lg text-red-700 mb-2">Không thể sửa chữa</h3>
        <p class="text-sm text-slate-600 mb-4">Thiết bị sẽ được đặt trạng thái "Ngừng hoạt động".</p>
        <textarea v-model="cannotReason" rows="3" class="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm mb-4" placeholder="Lý do không thể sửa chữa..." />
        <div class="flex justify-end gap-3">
          <button class="btn-secondary" @click="showCannotRepairModal = false">Hủy</button>
          <button :disabled="!cannotReason || submitting" class="btn-danger" @click="doCannotRepair">
            {{ submitting ? 'Đang xử lý...' : 'Xác nhận' }}
          </button>
        </div>
      </div>
    </div>
    </Transition>
  </DetailPageShell>
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.2s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

.slide-up-enter-active { transition: all 0.3s ease-out; }
.slide-up-enter-from { transform: translateY(8px); opacity: 0; }
</style>

<style scoped>
.back-link { min-height: 36px; font-size: 0.9375rem; color: var(--color-primary); }
.back-link:hover { text-decoration: underline; }
.panel-title { margin-bottom: 0.75rem; font-size: 1.1875rem; font-weight: 600; line-height: 1.35; color: var(--color-text-primary); }
.note-warn { padding: 0.75rem; font-size: 0.9375rem; color: var(--ac-color-warning-700); background: var(--ac-color-warning-50); border-radius: var(--radius-card); }
.facts { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 0.4rem 1rem; font-size: 0.9375rem; }
.facts dt { color: var(--color-text-secondary); }
.facts dd { text-align: right; overflow-wrap: anywhere; }

/* Màn hẹp: việc đang làm lên đầu, hàng việc xuống cuối */
.layout { display: grid; gap: 1.25rem; margin-top: 1.25rem; grid-template-columns: minmax(0, 1fr); grid-template-areas: 'main' 'side' 'queue'; }
.area-main { grid-area: main; min-width: 0; }
.area-side { grid-area: side; min-width: 0; }
.area-queue { grid-area: queue; min-width: 0; }
@media (min-width: 900px) {
  .layout { grid-template-columns: minmax(0, 1fr) 320px; grid-template-areas: 'main side' 'queue side'; grid-template-rows: auto 1fr; }
}
@media (min-width: 1240px) {
  .layout { grid-template-columns: 240px minmax(0, 1fr) 330px; grid-template-areas: 'queue main side'; grid-template-rows: auto; }
}
</style>
