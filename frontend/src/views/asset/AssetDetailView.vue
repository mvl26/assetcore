<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAssetStore } from '@/stores/imm00'
import {
  getAssetTimeline, getAssetKpi, verifyChain, deleteAsset,
  markLabelPrinted, regenerateAssetQrToken,
  printAssetLabelsPdf,
  LABEL_PDF_PRESETS, LABEL_PDF_PRESET, labelPdfPresetLabel, type LabelPdfPreset,
} from '@/api/imm00'
import { usePdfLabelPrint } from '@/composables/usePdfLabelPrint'
import { detailRouteForDoctype } from '@/api/connections'
import { getCommissioningOrigin, type CommissioningOrigin } from '@/api/imm04'
import {
  createDecommission, approveDecommission,
  type DisposalMethod, type DisposalType, type CreateDecommissionResult,
} from '@/api/imm14'
import {
  showDecommissionButton, canSubmitDecommission, requiresPatientDataConfirm as needsPhiConfirm,
  DECOM_REASON_MIN_LEN,
} from '@/api/decommissionGate'
import type { AssetOwnershipInfo } from '@/types/imm03'
import { OWNERSHIP_THIRD_PARTY } from '@/constants/labels'
import AssetDowntimeWidget from '@/components/asset/AssetDowntimeWidget.vue'
import AssetServiceHolds from '@/components/asset/AssetServiceHolds.vue'
import AssetInspectionPanel from '@/components/asset/AssetInspectionPanel.vue'
import AssetDepreciationSchedule from '@/components/asset/AssetDepreciationSchedule.vue'
import AssetLifecycleCost from '@/components/asset/AssetLifecycleCost.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { type DetailTab } from '@/components/common/DetailTabBar.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import RelatedRecords from '@/components/common/RelatedRecords.vue'
import AssetOperationalHistory from '@/components/asset/AssetOperationalHistory.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import DisposalRulesPreview from '@/components/eol/DisposalRulesPreview.vue'
import type {
  AssetLifecycleEvent, AssetKpi, ChainVerifyResult, HoldReasonCode, LifecycleStatus, PaginatedResponse,
} from '@/types/imm00'
import { translateFrequency, translateDepreciationMethod, translateLifecycleEvent, translateStatus } from '@/utils/formatters'
import { bytDeviceClassLabel, HOLD_REASON_OPTIONS } from '@/constants/labels'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { toApiError } from '@/api/errors'

const props = defineProps<{ id: string }>()
const router = useRouter()
const store = useAssetStore()
const { can } = useCapabilities()
const notify = useNotify()
const toast = useToast()
const auth = useAuthStore()

// ── AC-CR-96 — dòng thời gian vòng đời: TỔNG THẬT + «Tải thêm» ────────────────
// `timelineTotal` là TỔNG của SERVER (`pagination.total`) — KHÔNG bao giờ suy ra
// từ `timeline.length` (đó chính là lỗi "cắt im lặng"). `timelinePage` = trang
// CUỐI đã nạp thành công (0 = chưa nạp) ⇒ «Tải thêm» xin trang kế, KHÔNG nạp lại
// trang 1 và KHÔNG reset mảng.
const timeline = ref<AssetLifecycleEvent[]>([])
const timelineTotal = ref(0)
const timelinePage = ref(0)
const timelineLoading = ref(false)
const timelineError = ref<string | null>(null)
// Server đã hết dòng để trả dù `total` còn lớn hơn (lệch count/rows) → ngừng mời
// «Tải thêm» thay vì để nút bấm-mãi-không-đổi (dead control).
const timelineExhausted = ref(false)
// Trần trang của BE (`utils/pagination.py:11 _MAX_PAGE_SIZE = 100`). Gửi lớn hơn thì
// BE CLAMP im lặng về 100 ⇒ FE tưởng "đã lấy hết" trong khi còn dữ liệu. Giữ ĐÚNG 100
// và GIỮ NGUYÊN giữa các trang (offset của BE tính từ page_size này).
const TIMELINE_PAGE_SIZE = 100
const TIMELINE_ERROR_MSG = 'Không tải được dòng thời gian, thử lại sau'
const kpi = ref<AssetKpi | null>(null)
const origin = ref<CommissioningOrigin | null>(null)
const chain = ref<ChainVerifyResult | null>(null)
const transitioning = ref(false)
const showTransitionModal = ref(false)
const targetStatus = ref<LifecycleStatus | ''>('')
const transitionReason = ref('')
// ── Thanh tab — markup do SSoT `DetailTabBar` vẽ (AC-UX-068, docs/ui-ux/07 §4.1) ──
// Thứ tự mảng CŨNG là hợp đồng: người dùng nhớ vị trí tab, đổi thứ tự là đổi UI.
// P1-E5: +'cost' «Chi phí vòng đời» sau «Khấu hao» — chỉ hiện khi có cap `cost.read`.
const ASSET_TAB_KEYS = ['info', 'depreciation', 'cost', 'timeline', 'kpi', 'audit', 'related'] as const
type AssetTabKey = (typeof ASSET_TAB_KEYS)[number]
const ASSET_TAB_LABEL: Record<AssetTabKey, string> = {
  info: 'Thông tin',
  depreciation: 'Khấu hao',
  cost: 'Chi phí vòng đời',
  timeline: 'Lịch sử',
  kpi: 'Chỉ số hiệu suất',
  audit: 'Nhật ký truy vết',
  related: 'Bản ghi liên quan',
}
const ASSET_TABS = computed<DetailTab[]>(() => ASSET_TAB_KEYS
  .filter(k => k !== 'cost' || can('cost.read'))
  .map(k => ({ key: k, label: ASSET_TAB_LABEL[k] })))
function isAssetTabKey(v: string): v is AssetTabKey {
  return (ASSET_TAB_KEYS as readonly string[]).includes(v)
}
const activeTab = ref<AssetTabKey>('info')

// ── A3-PDF (ADR-IMM00-LABEL-PDF): in nhãn QR PDF khổ tem 60×100mm (phương án A) ──
// Vòng 24: đường in nhãn HTML legacy (modal preview HTML + in qua trình duyệt) ĐÃ
// KHAI TỬ. Chỉ còn DUY NHẤT lối in = đường PDF khổ tem bên dưới (openPdfLabelPrint).
// Đường ƯU TIÊN cho 60×100mm: server sinh PDF đúng khổ → FE tải Blob → iframe ẩn →
// iframe.print() → hộp thoại in (chọn máy in tem LAN) → ra CHÍNH XÁC 60×100mm.
// Preview modal embed CHÍNH file PDF đó (WYSIWYG thật). label_printed CHỈ ghi sau
// khi in xong (nút 'Đã in xong' / onafterprint) — KHÔNG ghi khi mở-rồi-huỷ.
const showPdfModal = ref(false)
const pdfLoading = ref(false)
const pdfError = ref<string | null>(null)
const labelMarked = ref(false)

// Khổ tem chọn = preset PDF (SSoT @/api/imm00 — KHỚP KEY BE; parity AssetLabelPrintView).
// 3 preset whitelist (tem-60x100 mặc định / tem-70x40 / tem-50x30). Selector hiện
// TRƯỚC khi bấm in (user chọn khổ trước khi mở hộp thoại in). KHÔNG khai lại danh sách.
const selectedPreset = ref<LabelPdfPreset>(LABEL_PDF_PRESET)
// Nhãn VI khổ đang chọn — tiêu đề modal + badge + microcopy (hết hardcode '60×100mm').
const selectedPresetLabel = computed(() => labelPdfPresetLabel(selectedPreset.value))

// Fetcher đọc selectedPreset.value tại THỜI ĐIỂM in (ref) → PDF ra ĐÚNG khổ user chọn
// (parity AssetLabelPrintView:138 — KHÔNG ép cứng 60×100).
const pdfPrint = usePdfLabelPrint((names) => printAssetLabelsPdf(names, selectedPreset.value))
const { previewUrl: pdfPreviewUrl, printing: pdfPrinting } = pdfPrint

// Ghi label_printed cho asset này — gọi onafterprint (bổ trợ) + nút 'Đã in xong'
// (chính). Idempotent qua labelMarked → KHÔNG double-ghi khi cả 2 cùng fire.
async function markPrintedOnce() {
  if (labelMarked.value) return
  labelMarked.value = true
  try {
    await markLabelPrinted([props.id])
    toast.show('Đã ghi nhận in nhãn QR.', 'success')
  } catch (e: unknown) {
    labelMarked.value = false // cho phép thử lại (giấy đã in nhưng audit lỗi)
    notify.fromError(toApiError(e))
  }
}

// Mở modal PDF → tải Blob → preview + iframe.print(). onafterprint → markPrintedOnce.
async function openPdfLabelPrint() {
  if (pdfLoading.value) return
  showPdfModal.value = true
  pdfError.value = null
  labelMarked.value = false
  pdfLoading.value = true
  const blob = await pdfPrint.printLabels([props.id], { onAfterPrint: markPrintedOnce })
  pdfLoading.value = false
  if (!blob) {
    // Lỗi nghiệp vụ (403/413/422) → toast VI bucket (defense-in-depth) + đóng modal.
    if (pdfPrint.error.value) {
      pdfError.value = pdfPrint.error.value.message
      notify.fromError(pdfPrint.error.value)
    }
  }
}

// Đóng modal PDF → revoke Blob URL (chống leak). KHÔNG ghi audit (huỷ ≠ in xong).
function closePdfModal() {
  showPdfModal.value = false
  pdfError.value = null
  pdfPrint.revoke()
}

// ── B (hardening): cấp lại (rotate) mã QR — vô hiệu hoá nhãn cũ + token mới ──────
// D6 (ADR-IMM00-QR-SCAN-ACTION, phương án B): gate nút = can('asset.qr.rotate')
// (rotate = thao tác GHI; BE gate asset.qr.rotate→write). Nút "In nhãn QR" gate
// asset.print riêng (persona vận hành in được, KHÔNG rotate được).
// Cảnh báo qua BaseModal (KHÔNG window.confirm). Xác nhận → regenerateAssetQrToken
// → refetch asset (qr_url/nhãn phản ánh token mới) → toast VI. Huỷ → no-op (đóng modal).
const showRegenModal = ref(false)
const regenerating = ref(false)

function openRegenModal() {
  showRegenModal.value = true
}

async function confirmRegenQr() {
  if (regenerating.value) return
  regenerating.value = true
  try {
    await regenerateAssetQrToken(props.id)
    // Refetch asset → nhãn/qr_url phản ánh token MỚI; token cũ vô hiệu.
    await store.fetchOne(props.id)
    showRegenModal.value = false
    toast.success('Đã cấp lại mã QR. Nhãn QR đã in trước đó không còn hiệu lực.')
  } catch (e: unknown) {
    // Gate-error (403/404/IDOR) + rate-limit (429, Vòng 27 B / BR-00-38): notify VI
    // verbatim. 429 → axios interceptor (handle429) đã dựng ApiError code=RATE_LIMITED
    // + message VI cố định 'Bạn thao tác quá nhanh...' (SSoT, KHÔNG EN-leak/raw-code);
    // notify.fromError render đúng bucket. KHÔNG leak EN/raw-code, KHÔNG trang trắng.
    // GIỮ modal Sinh-lại MỞ (chỉ đóng khi thành công) → user thử lại/huỷ.
    notify.fromError(toApiError(e))
  } finally {
    regenerating.value = false   // double-submit guard reset (cho phép thử lại sau 429)
  }
}

// CR-WF-00-LIFECYCLE-SURFACE (Trục A): các trạng-thái-đích của nút "Chuyển trạng thái"
// dựng THUẦN từ server field `allowed_transitions` (get_asset emit — SSoT BE
// asset_allowed_transitions). ĐÃ XOÁ bảng TRANSITION_MAP hardcode client-side để
// KHÔNG có bản sao thứ 2 nào drift khỏi _VALID_ASSET_TRANSITIONS. Server ĐÃ:
//   • loại 'Decommissioned' (carve-out IMM-14 — thanh lý đi qua "Hồ sơ giải nhiệm"
//     riêng, KHÔNG phải CTA chuyển-trạng-thái tự do), VÀ
//   • lọc theo capability caller (thiếu asset.write → []).
// Rỗng ([]) → ẩn hẳn khối CTA (không có state đích khả dụng / read-only / terminal).
const availableTransitions = computed<LifecycleStatus[]>(
  () => store.currentAsset?.allowed_transitions ?? [],
)

const statusColor: Record<string, string> = {
  'Draft': 'bg-slate-100 text-slate-700',
  'Active': 'bg-green-100 text-green-800',
  'Commissioned': 'bg-blue-100 text-blue-800',
  'Under Maintenance': 'bg-amber-100 text-amber-800',
  'Under Repair': 'bg-yellow-100 text-yellow-800',
  'Calibrating': 'bg-purple-100 text-purple-800',
  'Out of Service': 'bg-red-100 text-red-800',
  'Decommissioned': 'bg-gray-200 text-gray-500',
}

const lifecycleLabel: Record<string, string> = {
  'Draft': 'Nháp',
  'Active': 'Đang hoạt động',
  'Commissioned': 'Đã tiếp nhận',
  'Under Maintenance': 'Đang bảo trì',
  'Under Repair': 'Đang sửa chữa',
  'Calibrating': 'Đang hiệu chuẩn',
  'Out of Service': 'Ngừng hoạt động',
  'Decommissioned': 'Đã thanh lý',
}

function formatDate(d?: string | null) {
  if (!d) return '—'
  return new Date(d).toLocaleDateString('vi-VN')
}

function formatDateTime(d?: string) {
  if (!d) return '—'
  return new Date(d).toLocaleString('vi-VN')
}

function isPmOverdue(date?: string) {
  if (!date) return false
  return new Date(date) < new Date()
}

// AC-CR-96 — tab «Lịch sử» HẾT CẮT IM LẶNG.
//
// Trước đây hàm này CAST MÙ (ép sang kiểu ẩn danh `{ items?: … }`) và VỨT `pagination`:
// asset 137 sự kiện chỉ render 100 dòng mà không dấu hiệu nào ⇒ người dùng kết
// luận "thiết bị chỉ có 100 sự kiện" (hồ sơ NĐ98 thiếu vết mà không ai biết).
// Nay dùng ĐÚNG kiểu `PaginatedResponse<AssetLifecycleEvent>` (`api/imm00.ts:71`)
// và công bố TỔNG THẬT từ SERVER + phân trang «Tải thêm».
//
// page 1 ⇒ GÁN; page > 1 ⇒ APPEND (KHÔNG reset) + dedupe theo `name`: khi có event
// mới chèn đầu giữa 2 lần gọi, cửa sổ trượt 1 dòng ⇒ trang sau trả lại dòng cuối
// của trang trước; không dedupe sẽ nhân bản dòng.
async function loadTimeline(page = 1) {
  if (timelineLoading.value) return
  timelineLoading.value = true
  timelineError.value = null
  try {
    const res: PaginatedResponse<AssetLifecycleEvent> =
      await getAssetTimeline(props.id, page, TIMELINE_PAGE_SIZE)
    const items = res?.items ?? []
    if (page <= 1) {
      timeline.value = items
      timelineExhausted.value = false
    } else {
      const seen = new Set(timeline.value.map((e) => e.name))
      timeline.value = [...timeline.value, ...items.filter((e) => !seen.has(e.name))]
      // Trang kế trả 0 dòng (hoặc chỉ dòng đã có) trong khi `total` còn lớn hơn ⇒
      // lệch count/rows ở BE (COUNT không lọc quyền mà rows có lọc — đúng lớp bug
      // "count != drill"). Đánh dấu ĐÃ HẾT để «Tải thêm» KHÔNG thành nút chết bấm
      // mãi không đổi (LL-FE-47); dải "Đang xem X/Y" vẫn giữ TỔNG THẬT, không giả
      // vờ đã xem hết.
      if (!items.length) timelineExhausted.value = true
    }
    // TỔNG THẬT = COUNT không phân trang của SERVER (guard BE: total ≠ len(items)).
    // Fallback CHỈ khi envelope không có `pagination` — giữ dải tổng khớp số dòng
    // đang render thay vì tự tin báo 0 khi đang hiện dữ liệu.
    timelineTotal.value = res?.pagination?.total ?? timeline.value.length
    timelinePage.value = res?.pagination?.page ?? page
  } catch {
    // "chưa tải được" ≠ "chưa có": báo dải lỗi tiếng Việt trung tính (KHÔNG leak
    // traceback/mã lỗi thô) và GIỮ NGUYÊN dữ liệu đã tải để «Thử lại» tiếp được.
    timelineError.value = TIMELINE_ERROR_MSG
  } finally {
    timelineLoading.value = false
  }
}

// CR-60: người thực hiện — ưu tiên full_name (actor_name), fallback raw actor (email).
// Cả hai rỗng (event hệ thống) → '' → dòng "bởi …" ẩn (v-if). KHÔNG lộ email thô.
function eventActor(event: AssetLifecycleEvent): string {
  return event.actor_name || event.actor || ''
}

// CR-60: deep-link chạm sự kiện → hồ sơ gốc. Chỉ trả path khi có ĐỦ root_doctype +
// root_record VÀ doctype có màn chi tiết; event legacy (root rỗng) → null → ẩn link.
function rootPath(event: AssetLifecycleEvent): string | null {
  if (!event.root_doctype || !event.root_record) return null
  return detailRouteForDoctype(event.root_doctype, event.root_record)
}

async function loadKpi() {
  const res = await getAssetKpi(props.id) as unknown as typeof kpi.value
  if (res) kpi.value = res
}

async function loadChain() {
  const res = await verifyChain(props.id) as unknown as typeof chain.value
  if (res) chain.value = res
}

function openTransitionModal(status: LifecycleStatus) {
  targetStatus.value = status
  transitionReason.value = ''
  transitionReasonCode.value = ''
  showTransitionModal.value = true
}

// #30a — vào «Ngừng hoạt động» phải chọn lý do có cấu trúc (HoldReason) để đếm/báo cáo.
const transitionReasonCode = ref<HoldReasonCode | ''>('')
const needsReasonCode = computed(() => targetStatus.value === 'Out of Service')
const canConfirmTransition = computed(
  () => !transitioning.value && (!needsReasonCode.value || !!transitionReasonCode.value),
)

async function confirmTransition() {
  if (!targetStatus.value || !canConfirmTransition.value) return
  transitioning.value = true
  try {
    const res = await store.transition(
      props.id, targetStatus.value, transitionReason.value,
      needsReasonCode.value ? transitionReasonCode.value : '',
    )
    if (res.success) {
      showTransitionModal.value = false
      await Promise.all([store.fetchOne(props.id), loadTimeline(), loadKpi()])
      toast.success(`Đã chuyển trạng thái sang "${translateStatus(res.data.lifecycle_status)}".`)
    }
  } catch (e: unknown) {
    // CR-WF-00-TRANSITION-AUTHZ (Trục A): BE nay siết endpoint transition_status bằng
    // rbac.require('asset.write') + assert_vendor_can_access (mirror get_asset). Caller
    // thiếu DocPerm asset.write / vendor NGOÀI scope → 403 (frappe.PermissionError → _err
    // ServiceError). Trước đây confirmTransition chỉ có try/finally (KHÔNG catch) → 403
    // thành unhandled rejection: modal treo im lặng, user (read-only bypass qua URL /
    // vendor out-of-scope) KHÔNG nhận phản hồi. Nay notify.fromError render bucket VI
    // verbatim (title + action_hint từ registry, KHÔNG leak EN/raw-code, KHÔNG trang
    // trắng). GIỮ modal MỞ (chỉ đóng khi success) → user đọc lỗi rồi huỷ/thử lại.
    notify.fromError(toApiError(e))
  } finally {
    transitioning.value = false
  }
}

async function onDepreciationUpdated() {
  // Khấu hao vừa thực thi/sinh lại → current_book_value + accumulated_depreciation
  // trên asset đã đổi (BE ghi read-only). Refetch để header (tab Thông tin +
  // tab Khấu hao summary) hiển thị giá trị mới, không stale.
  await store.fetchOne(props.id)
}

async function remove() {
  if (!store.currentAsset || !confirm(`Xóa thiết bị "${store.currentAsset.asset_name}"?`)) return
  try {
    await deleteAsset(props.id)
    router.push('/assets')
  } catch (e: unknown) {
    store.error = (e as Error).message || 'Không thể xóa'
  }
}

// ── IMM-14: Cổng "Hồ sơ giải nhiệm" (Decommission closure record) ──────────────
// Naming contract: api/imm14.ts → assetcore.api.imm14.create_decommission/approve_decommission
// Gate hiển thị nút: capability THẬT 'decommission.approve'/'decommission.create'
// (khớp BE rbac.py CAPABILITY_MAP → Asset Decommission submit/create; cap có thật, tránh
// empty-array trap LL-FE-22) + asset CHƯA terminal (đọc lifecycle_status, KHÔNG hardcode).
// NEG-09 (đang bảo trì/sửa/hiệu chuẩn) KHÔNG disable cứng ở FE — BE là SoT, bấm sẽ nhận
// lỗi gate VI → toast cảnh báo (doc §11.2).

const DISPOSAL_OPTIONS: { value: DisposalMethod; label: string }[] = [
  { value: 'Huỷ', label: 'Huỷ (tiêu huỷ vật lý)' },
  { value: 'Điều chuyển/Donation', label: 'Điều chuyển / Hiến tặng' },
  { value: 'Bán/Trade-in', label: 'Bán / Đổi cũ lấy mới' },
  { value: 'Lưu trữ', label: 'Lưu trữ' },
]
const REASON_MIN_LEN = DECOM_REASON_MIN_LEN

const showDecommissionModal = ref(false)
// P1-E4 #20 — phương thức cũ → hình thức xử lý (khớp BE imm14_disposal.LEGACY_METHOD_MAP)
// để xem trước quy tắc; «Lưu trữ» không còn là hình thức xử lý ⇒ không xem trước.
const LEGACY_TO_DISPOSAL_TYPE: Partial<Record<DisposalMethod, DisposalType>> = {
  'Huỷ': 'Tiêu hủy', 'Điều chuyển/Donation': 'Điều chuyển', 'Bán/Trade-in': 'Bán',
}
const decommissioning = ref(false)
const decomForm = ref<{
  disposal_method: DisposalMethod | ''
  patient_data_sanitized: boolean
  sanitization_note: string
  decommission_reason: string
  responsible: string
  confirm_name: string
}>({
  disposal_method: '',
  patient_data_sanitized: false,
  sanitization_note: '',
  decommission_reason: '',
  responsible: '',
  confirm_name: '',
})

// Risk class C/D (WHO §3.6) = High/Critical trên AC Asset → bắt buộc xác nhận xử lý
// dữ liệu bệnh nhân trước khi duyệt. Dùng predicate CHUNG với test (no drift).
const requiresPatientDataConfirm = computed(
  () => needsPhiConfirm(store.currentAsset?.risk_classification),
)

const isDecommissioned = computed(
  () => store.currentAsset?.lifecycle_status === 'Decommissioned',
)

// P1-E6b (BR-03-15/17/18): thiết bị bên thứ ba — server phát `can_create_decommission=0`
// (không thanh lý, chỉ trả chủ sở hữu) + `can_create_return` (lập phiếu trả lại).
const ownershipInfo = computed<AssetOwnershipInfo>(() => (store.currentAsset ?? {}) as NonNullable<typeof store.currentAsset> & AssetOwnershipInfo)
const isThirdParty = computed(() => ownershipInfo.value.ownership === OWNERSHIP_THIRD_PARTY)
// P1-E5 — trường kê khai tài sản công (AC Asset; get_asset trả qua as_dict()).
interface AssetPublicInfo {
  asset_origin?: string | null
  funding_source?: string | null
  is_public_asset?: 0 | 1
  national_db_code?: string | null
  /** P1-E7 — hồ sơ tài trợ sinh ra tài sản (BR-04-41/42); rỗng với tài sản mua sắm. */
  donation_offer?: string | null
}
const publicInfo = computed<AssetPublicInfo>(() => (store.currentAsset ?? {}) as AssetPublicInfo)

// Nút chỉ hiện khi có quyền duyệt giải nhiệm (Department Head) + asset chưa terminal.
// Capability THẬT khớp BE rbac.py: 'decommission.approve' → ("Asset Decommission","submit").
// KHÔNG hardcode role-name, KHÔNG dùng cap rỗng (LL-FE-12/22). Chấp nhận create-cap như
// fallback OR (luồng MVP create→approve liên tiếp; người mở modal cần ít nhất quyền tạo).
const canDecommission = computed(
  () => showDecommissionButton(
    !!store.currentAsset,
    store.currentAsset?.lifecycle_status,
    can(['decommission.approve', 'decommission.create']),
  ) && ownershipInfo.value.can_create_decommission !== 0,
)

// Disable nút "Xác nhận giải nhiệm" trong modal nếu chưa đủ field (mirror BE BR).
const decomReasonLen = computed(() => decomForm.value.decommission_reason.trim().length)
const decomCanSubmit = computed(
  () => canSubmitDecommission(
    decomForm.value,
    store.currentAsset?.name ?? '',
    store.currentAsset?.risk_classification,
  ),
)

function openDecommissionModal() {
  decomForm.value = {
    disposal_method: '',
    patient_data_sanitized: false,
    sanitization_note: '',
    decommission_reason: '',
    responsible: auth.user?.email ?? '',
    confirm_name: '',
  }
  showDecommissionModal.value = true
}

async function confirmDecommission() {
  if (!store.currentAsset || !decomCanSubmit.value) return
  decommissioning.value = true
  // 2-call tuần tự (doc §11.3): create_decommission (docstatus=0) → approve_decommission.
  // TÁCH create ≠ approve: nếu create THÀNH CÔNG nhưng approve LỖI (vd 403 create-only /
  // gate), hồ sơ draft KHÔNG được để mồ côi câm → điều hướng tới biên bản để
  // user/approver mở lại duyệt hoặc thu hồi (GATE-8/LL-FE-51).
  // Không khởi tạo null: nhánh catch đầu `return` nên `created` chắc chắn đã gán
  // ở mọi đường đi tới đây (bỏ luôn `| null` để không phải null-check giả).
  let created: CreateDecommissionResult
  try {
    created = await createDecommission({
      asset: store.currentAsset.name,
      disposal_method: decomForm.value.disposal_method as DisposalMethod,
      decommission_reason: decomForm.value.decommission_reason.trim(),
      patient_data_sanitized: decomForm.value.patient_data_sanitized,
      responsible: decomForm.value.responsible,
      sanitization_note: decomForm.value.sanitization_note.trim() || undefined,
    })
  } catch (e: unknown) {
    // Lỗi ngay ở bước tạo (duplicate/terminal/field) → toast cảnh báo VI, dừng.
    notify.fromError(toApiError(e))
    decommissioning.value = false
    return
  }
  try {
    await approveDecommission(created.name)
    showDecommissionModal.value = false
    // Refresh asset → badge đổi 'Đã thanh lý' qua label map SSoT, nút tự ẩn.
    await Promise.all([store.fetchOne(props.id), loadTimeline()])
    toast.success('Đã giải nhiệm thiết bị thành công.')
  } catch (e: unknown) {
    // Gate-error khi DUYỆT: toast CẢNH BÁO message VI verbatim (KHÔNG 'Lỗi hệ thống',
    // KHÔNG leak EN/raw status) rồi mở biên bản draft vừa tạo (không mồ côi câm).
    notify.fromError(toApiError(e))
    showDecommissionModal.value = false
    router.push(`/decommissions/${created.name}`)
  } finally {
    decommissioning.value = false
  }
}

// SSoT thanh tab phát ra `string` (nó không biết miền khoá của từng màn) ⇒ chặn đầu
// bằng type-guard, KHÔNG `as AssetTabKey` (cast mù là nợ đã ghi sổ AC-CR-101).
//
// Đây là NƠI DUY NHẤT ghi `activeTab` khi bấm tab — vì thế template truyền
// `:model-value` + `@update:model-value` chứ KHÔNG `v-model`: `v-model` sẽ ghi state
// một lần trước rồi hàm này ghi lần nữa, và nạp lười trở nên khó lần vết.
async function onTabChange(tab: string) {
  if (!isAssetTabKey(tab)) return
  activeTab.value = tab
  if (tab === 'timeline' && !timeline.value.length) await loadTimeline()
  if (tab === 'kpi' && !kpi.value) await loadKpi()
  if (tab === 'audit' && !chain.value) await loadChain()
}

// Lỗi của LƯỢT NẠP (lô 2, nhóm N4). `stores/imm00` chỉ giữ `error` dạng CHUỖI ⇒ 403, 404
// và mất mạng trước đây ra CÙNG một dải `.alert-error` không lối thoát — không nút «Thử lại»,
// không lối về danh sách. View tự `try/catch` và giữ ref riêng (KHÔNG sửa `stores/`, §13.3).
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

async function loadAsset(): Promise<void> {
  loadError.value = null                         // INV-UX4-7 — xoá lỗi ở DÒNG ĐẦU
  try {
    await store.fetchOne(props.id)
  } catch (e: unknown) {
    loadError.value = e
    return
  }
  if (!store.currentAsset && store.error) loadError.value = new Error(store.error)
  // Nguồn PHỤ: nguồn gốc tiếp nhận. Hỏng ở đây KHÔNG được làm trắng cả màn (LL-FE-45).
  try { origin.value = await getCommissioningOrigin(props.id) } catch { origin.value = null }
}

onMounted(loadAsset)
</script>

<template>
  <DetailPageShell
    :loading="store.loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="store.currentAsset"
    entity-label="hồ sơ thiết bị"
    :record-id="props.id"
    back-label="Về danh sách thiết bị"
    :tabs="ASSET_TABS"
    :active-tab="activeTab"
    @update:active-tab="onTabChange"
    @retry="loadAsset()"
    @back="router.push('/assets')">
    <template #title>
      <PageHeader
        back-to="/assets"
        back-label="← Danh sách thiết bị"
        :title="store.currentAsset?.asset_name || 'Chi tiết thiết bị'"
        :subtitle="store.currentAsset ? `Mã: ${store.currentAsset.asset_code || store.currentAsset.name}` : ''"
        :breadcrumb="[
          { label: 'Thiết bị', to: '/assets' },
          { label: store.currentAsset?.asset_name || id },
        ]"
      />
    </template>

    <!-- CTA — CHỈ tồn tại ở trạng thái content (AC-UX-053). Thanh tab đi qua cặp
         `:active-tab` + `@update:active-tab` (KHÔNG `v-model`): `onTabChange` phải là
         NƠI DUY NHẤT ghi state, nếu không nạp lười chạy hai lần và khó lần vết. -->
    <template #actions>
      <!-- Nút Chỉnh sửa gate asset.write (sửa asset). In nhãn gate asset.print,
           Sinh-lại QR gate asset.qr.rotate (D6 phương án B — tách quyền). -->
      <button v-if="store.currentAsset && can('asset.write')" data-testid="cta-edit" class="btn-ghost text-sm" @click="router.push(`/assets/${id}/edit`)">Chỉnh sửa</button>
      <!-- asset.delete là DocPerm delete RIÊNG — KHÔNG dùng chung asset.write. -->
      <button v-if="store.currentAsset && can('asset.delete')" data-testid="cta-delete" class="text-red-600 hover:text-red-800 text-sm font-medium px-3 py-1.5" @click="remove">Xóa</button>
    </template>

    <template v-if="store.currentAsset">
      <!-- P1-E8 (IMM-10, BR-10-12): cảnh báo thu hồi — cờ do server tính. -->
      <div v-if="store.currentAsset.recall_block_use" class="card p-3 mb-4 bg-red-50 text-red-800 border border-red-200"
        role="alert" data-testid="recall-block-banner">
        <b>Đang bị thu hồi — tạm ngừng sử dụng.</b>
        Thiết bị nằm trong thông báo thu hồi đang hiệu lực; không đưa vào sử dụng tới khi xử lý xong.
        <a class="link ml-1" @click="router.push('/recalls/my-department')">Xem việc cần xử lý</a>
      </div>
      <div v-else-if="store.currentAsset.open_recall" class="card p-3 mb-4 bg-amber-50 text-amber-800 border border-amber-200"
        role="status" data-testid="recall-open-banner">
        Thiết bị có thông báo thu hồi / cảnh báo an toàn đang mở.
        <a class="link ml-1" @click="router.push('/recalls/my-department')">Xem việc cần xử lý</a>
      </div>
      <!-- Asset Header -->
      <div class="card p-5 mb-5">
        <div class="flex items-start justify-between">
          <div>
            <p class="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-1">Tài sản</p>
            <h1 class="text-xl font-bold text-slate-900">{{ store.currentAsset.asset_name }}</h1>
            <p class="text-sm text-slate-400 mt-0.5">{{ store.currentAsset.name }}</p>
            <p v-if="isThirdParty" class="mt-2 text-sm" data-testid="badge-third-party">
              <span class="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                Thiết bị bên thứ ba — {{ ownershipInfo.placed_agreement_supplier_name || 'chưa gắn hợp đồng' }}
              </span>
              <router-link v-if="ownershipInfo.placed_agreement" class="ml-2 text-emerald-700 hover:underline"
                :to="{ name: 'PlacedAgreementDetail', params: { id: ownershipInfo.placed_agreement } }">
                Hợp đồng {{ ownershipInfo.placed_agreement_contract_no }}
              </router-link>
              <span v-if="ownershipInfo.placed_agreement_end_date" class="ml-2 text-xs text-slate-500">
                hết hạn {{ formatDate(ownershipInfo.placed_agreement_end_date) }}
              </span>
            </p>
          </div>
          <div class="flex items-center gap-3 flex-wrap justify-end">
            <!-- Selector khổ tem = preset PDF (SSoT, KHỚP KEY BE). Hiện TRƯỚC khi in →
                 user chọn khổ trước khi mở hộp thoại in. Gate can('asset.print') —
                 parity với nút In nhãn QR (persona thiếu quyền KHÔNG thấy cả 2). -->
            <label v-if="can('asset.print')" class="flex items-center gap-1.5 text-sm text-slate-600">
              <span>Khổ tem</span>
              <select
                v-model="selectedPreset"
                class="border border-slate-300 rounded px-2 py-1 text-sm"
                aria-label="Chọn khổ tem in nhãn"
                data-testid="label-preset-select"
              >
                <option v-for="p in LABEL_PDF_PRESETS" :key="p.key" :value="p.key">
                  {{ p.label }}
                </option>
              </select>
            </label>
            <!-- Badge tĩnh: hiện khổ ĐANG CHỌN TRƯỚC khi in — labelPdfPresetLabel (no hardcode). -->
            <span
              v-if="can('asset.print')"
              class="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700"
              data-testid="label-preset-badge"
            >
              Khổ: {{ selectedPresetLabel }}
            </span>
            <button
              v-if="can('asset.print')"
              class="btn-ghost text-sm inline-flex items-center gap-1.5"
              :title="`Xem trước & in nhãn QR khổ ${selectedPresetLabel} cho thiết bị này`"
              @click="openPdfLabelPrint"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round"
                  d="M4 4h6v6H4V4zm10 0h6v6h-6V4zM4 14h6v6H4v-6zm13 0h3m-3 3h3m-3 3h3" />
              </svg>
              In nhãn QR
            </button>
            <button
              v-if="can('asset.qr.rotate')"
              class="btn-ghost text-sm inline-flex items-center gap-1.5"
              title="Cấp lại mã QR — vô hiệu hoá mọi nhãn QR đã in trước đó"
              data-testid="btn-regen-qr"
              @click="openRegenModal"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round"
                  d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
              </svg>
              Sinh lại mã QR
            </button>
            <span
              class="inline-flex items-center px-3 py-1 rounded-full text-sm font-medium"
              :class="statusColor[store.currentAsset.lifecycle_status] || 'bg-gray-100 text-gray-600'"
            >
              {{ lifecycleLabel[store.currentAsset.lifecycle_status] || store.currentAsset.lifecycle_status }}
            </span>
          </div>
        </div>

        <!-- Transition buttons — server-driven CTA (CR-WF-00-LIFECYCLE-SURFACE):
             dựng TỪ availableTransitions (= asset.allowed_transitions). Server đã lọc
             capability (thiếu asset.write → []) NHƯNG giữ thêm can('asset.write') ở FE
             (defense-in-depth: ẩn cả label lẫn nút cho user read-only ngay cả khi
             payload cache còn field). Rỗng → ẩn hẳn khối (terminal / read-only / không
             còn state đích). Nhãn hiển thị qua lifecycleLabel (chỉ display). -->
        <div v-if="can('asset.write') && availableTransitions.length" class="mt-4 flex flex-wrap gap-2">
          <span class="text-xs text-slate-400 self-center">Chuyển trạng thái:</span>
          <button
            v-for="s in availableTransitions"
            :key="s"
            class="px-3 py-1 text-xs rounded-md border border-slate-300 text-slate-600 hover:bg-slate-100 transition-colors focus-visible:ring-2 focus-visible:ring-emerald-500"
            :aria-label="`Chuyển trạng thái sang ${lifecycleLabel[s] || s}`"
            @click="openTransitionModal(s)"
          >
            → {{ lifecycleLabel[s] || s }}
          </button>
        </div>
      </div>

      <!-- Nguồn gốc: Purchase → Commissioning → Asset trail -->
      <div v-if="origin?.commissioning" class="card p-4 mb-5 bg-gradient-to-r from-blue-50 to-emerald-50 border border-blue-200">
        <p class="text-xs font-semibold text-slate-500 uppercase tracking-widest mb-3">Nguồn gốc tài sản</p>
        <div class="flex flex-wrap items-center gap-3 text-sm">
          <template v-if="publicInfo.donation_offer">
            <router-link
              v-if="can('donation.read')"
              :to="`/donations/${publicInfo.donation_offer}`"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white rounded-lg border border-amber-300 hover:border-amber-500 hover:shadow-sm transition-all"
              data-testid="origin-donation-link"
            >
              <span class="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-semibold">Tài trợ</span>
              <span class="text-xs text-slate-400">Hồ sơ tài trợ:</span>
              <span class="font-mono text-xs font-semibold text-amber-800">{{ publicInfo.donation_offer }}</span>
            </router-link>
            <span
              v-else
              class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white rounded-lg border border-amber-300"
              data-testid="origin-donation-label"
            >
              <span class="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-semibold">Tài trợ</span>
              <span class="text-xs text-slate-400">Hồ sơ tài trợ:</span>
              <span class="font-mono text-xs font-semibold text-amber-800">{{ publicInfo.donation_offer }}</span>
            </span>
          </template>
          <router-link
            v-else-if="origin.commissioning.po_reference"
            :to="`/purchases/${origin.commissioning.po_reference}`"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white rounded-lg border border-slate-200 hover:border-blue-400 hover:shadow-sm transition-all"
          >
            <span class="text-xs text-slate-400">Đơn mua:</span>
            <span class="font-mono text-xs font-semibold text-blue-700">{{ origin.commissioning.po_reference }}</span>
          </router-link>
          <svg class="w-4 h-4 text-slate-300" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
          </svg>
          <router-link
            :to="`/commissioning/${origin.commissioning.name}`"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white rounded-lg border border-slate-200 hover:border-blue-400 hover:shadow-sm transition-all"
          >
            <span class="text-xs text-slate-400">Phiếu tiếp nhận:</span>
            <span class="font-mono text-xs font-semibold text-indigo-700">{{ origin.commissioning.name }}</span>
            <span class="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 ml-1">
              {{ translateStatus(origin.commissioning.workflow_state) }}
            </span>
          </router-link>
          <svg class="w-4 h-4 text-slate-300" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
          </svg>
          <span class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-emerald-600 rounded-lg text-white text-xs font-semibold">
            ✓ Tài sản đã hình thành
          </span>
        </div>
        <div class="flex flex-wrap gap-x-5 gap-y-1 mt-3 text-xs text-slate-600">
          <span v-if="origin.commissioning.vendor_serial_no">
            S/N: <span class="font-mono font-medium">{{ origin.commissioning.vendor_serial_no }}</span>
          </span>
          <span v-if="origin.commissioning.reception_date">
            Nhận hàng: <b>{{ origin.commissioning.reception_date }}</b>
          </span>
          <span v-if="origin.commissioning.commissioning_date">
            Nghiệm thu: <b>{{ origin.commissioning.commissioning_date }}</b>
          </span>
          <span v-if="origin.commissioning.transferred_doc_count !== undefined">
            Hồ sơ: <b>{{ origin.commissioning.transferred_doc_count }}</b> tài liệu tự động chuyển
          </span>
        </div>
      </div>

      <!-- Cross-module quick actions — liên kết trực tiếp đến IMM-05/08/09/11/00 -->
      <div class="card p-3 mb-5">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-xs font-semibold text-slate-400 uppercase tracking-wider px-2">Hành động</span>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-blue-50 text-blue-700 hover:bg-blue-100 transition-colors"
            title="Xem hồ sơ NĐ98 của thiết bị"
            @click="router.push(`/documents?asset=${id}`)"
          >
📋 Hồ sơ
</button>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-emerald-50 text-emerald-700 hover:bg-emerald-100 transition-colors"
            title="Lịch sử bảo trì định kỳ"
            @click="router.push(`/pm/work-orders?asset=${id}`)"
          >
🛠️ Bảo trì định kỳ
</button>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-amber-50 text-amber-700 hover:bg-amber-100 transition-colors"
            title="Lịch sử sửa chữa"
            @click="router.push(`/cm/work-orders?asset=${id}`)"
          >
🔧 Sửa chữa
</button>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-purple-50 text-purple-700 hover:bg-purple-100 transition-colors"
            title="Lịch sử hiệu chuẩn"
            @click="router.push(`/calibration?asset=${id}`)"
          >
📐 Hiệu chuẩn
</button>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-slate-100 text-slate-700 hover:bg-slate-200 transition-colors"
            title="Lịch sử luân chuyển"
            @click="router.push(`/asset-transfers?asset=${id}`)"
          >
🔄 Luân chuyển
</button>
          <button
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-red-50 text-red-700 hover:bg-red-100 transition-colors"
            title="Báo cáo sự cố mới cho thiết bị này"
            @click="router.push(`/incidents/new?asset=${id}`)"
          >
⚠️ Báo sự cố
</button>
          <!-- P1-E6b: thiết bị bên thứ ba kết thúc bằng phiếu trả lại (Asset Transfer loại Return) -->
          <button
            v-if="ownershipInfo.can_create_return === 1"
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-amber-50 text-amber-800 hover:bg-amber-100 transition-colors"
            title="Lập phiếu trả thiết bị cho chủ sở hữu (nhà cung cấp)"
            data-testid="btn-create-return"
            @click="router.push({ path: '/asset-transfers/new', query: { asset: id, type: 'Return' } })"
          >
↩️ Lập phiếu trả lại
</button>
          <!-- IMM-14: Giải nhiệm thiết bị — chỉ hiện khi có quyền + asset chưa terminal -->
          <button
            v-if="canDecommission"
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-gray-100 text-gray-700 hover:bg-gray-200 transition-colors"
            title="Lập hồ sơ giải nhiệm thiết bị (cần đóng phiếu bảo trì/sửa/hiệu chuẩn đang mở trước)"
            data-testid="btn-decommission"
            @click="openDecommissionModal"
          >
🗑️ Giải nhiệm thiết bị
</button>
          <span
            v-else-if="isDecommissioned"
            class="flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md bg-gray-200 text-gray-500"
            data-testid="badge-decommissioned"
          >
✓ Đã giải nhiệm
</span>
        </div>
      </div>

      <!-- Thanh tab HOISTING lên prop shell (ADR-UX-25): a11y + cuộn ngang mobile
           (TC-RWD-07) sống ở MỘT nơi, và nó nằm trong nhánh `content` ⇒ hồ sơ 403/404
           KHÔNG còn dải tab bấm-không-tới-đâu. Nạp lười vẫn qua `onTabChange`. -->

      <!-- Tab: Info -->
      <div v-if="activeTab === 'info'" class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <AssetDowntimeWidget class="md:col-span-2" :asset-name="store.currentAsset.name" />
        <!-- #30 (§10.1): khoá ngừng sử dụng theo nguồn + lý do có cấu trúc (BE get_asset.service_holds). -->
        <AssetServiceHolds v-if="store.currentAsset.service_holds?.length" class="md:col-span-2"
          :holds="store.currentAsset.service_holds" />
        <!-- #8 (P1-E2): trạng thái + cảnh báo kiểm định pháp lý (tự ẩn khi không thuộc danh mục). -->
        <AssetInspectionPanel class="md:col-span-2" :asset="store.currentAsset.name" />
        <div class="card p-4">
          <h3 class="text-sm font-semibold text-slate-700 mb-3">Thông tin chung</h3>
          <dl class="space-y-2 text-sm">
            <div class="flex justify-between gap-2">
              <dt class="text-slate-400 shrink-0">Danh mục</dt>
              <dd class="text-slate-800 text-right">
                <div>{{ store.currentAsset.category_name || store.currentAsset.asset_category || '—' }}</div>
                <div v-if="store.currentAsset.asset_category && store.currentAsset.category_name" class="text-xs text-slate-400">{{ store.currentAsset.asset_category }}</div>
              </dd>
            </div>
            <div class="flex justify-between gap-2">
              <dt class="text-slate-400 shrink-0">Nhà cung cấp</dt>
              <dd class="text-slate-800 text-right">
                <div>{{ store.currentAsset.supplier_name || store.currentAsset.supplier || '—' }}</div>
                <div v-if="store.currentAsset.supplier && store.currentAsset.supplier_name" class="text-xs text-slate-400">{{ store.currentAsset.supplier }}</div>
              </dd>
            </div>
            <div class="flex justify-between gap-2">
              <dt class="text-slate-400 shrink-0">Khoa/Phòng</dt>
              <dd class="text-slate-800 text-right">
                <div>{{ store.currentAsset.department_name || store.currentAsset.department || '—' }}</div>
                <div v-if="store.currentAsset.department && store.currentAsset.department_name" class="text-xs text-slate-400">{{ store.currentAsset.department }}</div>
              </dd>
            </div>
            <div class="flex justify-between gap-2">
              <dt class="text-slate-400 shrink-0">Vị trí</dt>
              <dd class="text-slate-800 text-right">
                <div>{{ store.currentAsset.location_name || store.currentAsset.location || '—' }}</div>
                <div v-if="store.currentAsset.location && store.currentAsset.location_name" class="text-xs text-slate-400">{{ store.currentAsset.location }}</div>
              </dd>
            </div>
            <div class="flex justify-between gap-2">
              <dt class="text-slate-400 shrink-0">Kỹ thuật viên</dt>
              <dd class="text-slate-800 text-right">
                <div>{{ store.currentAsset.responsible_technician_name || store.currentAsset.responsible_technician || '—' }}</div>
                <div v-if="store.currentAsset.responsible_technician && store.currentAsset.responsible_technician_name" class="text-xs text-slate-400">{{ store.currentAsset.responsible_technician }}</div>
              </dd>
            </div>
            <div class="flex justify-between"><dt class="text-slate-400">Ngày mua</dt><dd class="text-slate-800">{{ formatDate(store.currentAsset.purchase_date) }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Giá mua</dt><dd class="text-slate-800">{{ store.currentAsset.gross_purchase_amount?.toLocaleString('vi-VN') || '—' }} VND</dd></div>
          </dl>
        </div>
        <div class="card p-4">
          <h3 class="text-sm font-semibold text-slate-700 mb-3">Thông tin thiết bị y tế</h3>
          <dl class="space-y-2 text-sm">
            <!-- V1-E / ADR-IMM00-ASSETCODE §D1/D4: Mã tài sản (asset_code = PK) TÁCH BẠCH với Số serial NSX.
                 Fallback name khi asset_code rỗng (invariant asset_code == name cho legacy). -->
            <div class="flex justify-between"><dt class="text-slate-400">Mã tài sản</dt><dd class="text-slate-800 font-mono text-xs">{{ store.currentAsset.asset_code || store.currentAsset.name || '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Số serial NSX</dt><dd class="text-slate-800 font-mono text-xs">{{ store.currentAsset.manufacturer_sn || '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Mã UDI</dt><dd class="text-slate-800 font-mono text-xs">{{ store.currentAsset.udi_code || '—' }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">GMDN</dt><dd class="text-slate-800">{{ store.currentAsset.gmdn_code || '—' }}</dd></div>
            <!-- P1-E1: loại TTBYT (BR-05-28, theo model) + điểm EM/IPM (BR-08-31) — chỉ đọc. -->
            <div class="flex justify-between"><dt class="text-slate-400">Loại TTBYT (NĐ98)</dt><dd class="text-slate-800" data-testid="asset-detail-byt-class">{{ bytDeviceClassLabel(store.currentAsset.byt_device_class) }}</dd></div>
            <div class="flex justify-between">
              <dt class="text-slate-400">Điểm EM</dt>
              <dd class="text-slate-800" data-testid="asset-detail-em">
                <template v-if="store.currentAsset.em_number">
                  {{ store.currentAsset.em_number }} · {{ store.currentAsset.in_ipm_program ? 'Thuộc chương trình IPM' : 'Chỉ sửa khi hỏng' }}
                </template>
                <span v-else class="text-amber-600">Chưa chấm điểm EM</span>
              </dd>
            </div>
            <div class="flex justify-between items-center">
              <dt class="text-slate-400 shrink-0">Phiếu nghiệm thu</dt>
              <dd class="text-right">
                <router-link
                  v-if="store.currentAsset.commissioning_ref"
                  :to="`/commissioning/${store.currentAsset.commissioning_ref}`"
                  class="font-mono text-xs text-blue-600 hover:underline"
                >
{{ store.currentAsset.commissioning_ref }}
</router-link>
                <span v-else class="text-slate-400">—</span>
              </dd>
            </div>
            <div class="flex justify-between"><dt class="text-slate-400">Ngày nghiệm thu</dt><dd class="text-slate-800">{{ formatDate(store.currentAsset.commissioning_date) }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Số đăng ký Bộ Y tế</dt><dd class="text-slate-800">{{ store.currentAsset.byt_reg_no || '—' }}</dd></div>
            <div class="flex justify-between">
              <dt class="text-slate-400">Hạn đăng ký Bộ Y tế</dt>
              <dd :class="isPmOverdue(store.currentAsset.byt_reg_expiry) ? 'text-red-600 font-semibold' : 'text-slate-800'">
                {{ formatDate(store.currentAsset.byt_reg_expiry) }}
              </dd>
            </div>
            <div class="flex justify-between">
              <dt class="text-slate-400">Bảo trì tiếp theo</dt>
              <!-- SSoT: đọc cờ server pm_overdue (KHÔNG so ngày client) — đồng bộ màn quét-QR -->
              <dd :class="store.currentAsset.pm_overdue ? 'text-red-600 font-semibold' : 'text-slate-800'">
                {{ formatDate(store.currentAsset.next_pm_date) }}
              </dd>
            </div>
            <div class="flex justify-between">
              <dt class="text-slate-400">Hiệu chuẩn tiếp theo</dt>
              <!-- SSoT: đọc cờ server calibration_overdue (KHÔNG so ngày client) — exempt Out of Service -->
              <dd :class="store.currentAsset.calibration_overdue ? 'text-red-600 font-semibold' : 'text-slate-800'">
                {{ formatDate(store.currentAsset.next_calibration_date) }}
              </dd>
            </div>
            <div class="flex justify-between items-center gap-2">
              <dt class="text-slate-400 shrink-0">Bảo hành</dt>
              <!-- CR-38: badge server-flag warranty_expired (SSoT get_asset_scan_info) —
                   CHỈ render cờ, TUYỆT ĐỐI KHÔNG so ngày client. date null → placeholder. -->
              <dd class="text-right">
                <span
                  v-if="store.currentAsset.warranty_expiry_date"
                  data-testid="warranty-badge"
                  :class="[
                    'inline-flex items-center rounded px-2 py-0.5 text-xs font-medium',
                    store.currentAsset.warranty_expired
                      ? 'bg-red-100 text-red-700'
                      : 'bg-emerald-100 text-emerald-700',
                  ]"
                >
                  {{ store.currentAsset.warranty_expired
                    ? `Hết hạn (${formatDate(store.currentAsset.warranty_expiry_date)})`
                    : `Còn hạn (${formatDate(store.currentAsset.warranty_expiry_date)})` }}
                </span>
                <span v-else class="text-slate-400">—</span>
              </dd>
            </div>
          </dl>
        </div>

        <!-- P1-E5 §P1-E5.3c — Kê khai tài sản công (chỉ đọc; is_public_asset do server tính) -->
        <div v-if="publicInfo.is_public_asset || publicInfo.asset_origin || publicInfo.donation_offer" class="card p-4 md:col-span-2" data-testid="public-asset-block">
          <h3 class="text-sm font-semibold text-slate-700 mb-3">Kê khai tài sản công</h3>
          <dl class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div><dt class="text-xs text-slate-400">Nguồn hình thành</dt><dd class="font-medium">
              {{ publicInfo.asset_origin || (publicInfo.donation_offer ? 'Tài trợ, viện trợ, tặng cho' : '—') }}
              <router-link
                v-if="publicInfo.donation_offer && can('donation.read')"
                :to="`/donations/${publicInfo.donation_offer}`"
                class="ml-1 text-xs font-normal text-blue-600 hover:underline"
                data-testid="public-donation-link"
              >Xem hồ sơ {{ publicInfo.donation_offer }}</router-link>
            </dd></div>
            <div><dt class="text-xs text-slate-400">Nguồn vốn</dt><dd class="font-medium">{{ publicInfo.funding_source || '—' }}</dd></div>
            <div><dt class="text-xs text-slate-400">Là tài sản công</dt><dd class="font-medium">{{ publicInfo.is_public_asset ? 'Có' : 'Không' }}</dd></div>
            <div><dt class="text-xs text-slate-400">Mã cơ sở dữ liệu quốc gia</dt><dd class="font-medium">{{ publicInfo.national_db_code || 'Chưa đồng bộ' }}</dd></div>
          </dl>
        </div>

        <!-- Depreciation summary card (Tier 1 rules) -->
        <div class="card p-4 md:col-span-2">
          <div class="flex items-center justify-between mb-3">
            <h3 class="text-sm font-semibold text-slate-700">Khấu hao</h3>
            <button class="text-xs text-blue-600 hover:underline" @click="activeTab = 'depreciation'">
              Xem chi tiết →
            </button>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p class="text-xs text-slate-400 mb-0.5">Phương pháp</p>
              <p class="font-medium text-slate-800">{{ translateDepreciationMethod(store.currentAsset.depreciation_method) }}</p>
              <p v-if="store.currentAsset.total_depreciation_months" class="text-xs text-slate-400 mt-0.5">
                {{ store.currentAsset.total_depreciation_months }} tháng · {{ translateFrequency(store.currentAsset.depreciation_frequency) }}
              </p>
            </div>
            <div>
              <p class="text-xs text-slate-400 mb-0.5">Nguyên giá</p>
              <p class="font-semibold text-slate-900">
                {{ store.currentAsset.gross_purchase_amount?.toLocaleString('vi-VN') || '—' }}
              </p>
              <p class="text-xs text-slate-400 mt-0.5">VND</p>
            </div>
            <div>
              <p class="text-xs text-slate-400 mb-0.5">Đã khấu hao</p>
              <p class="font-semibold text-red-600">
                −{{ store.currentAsset.accumulated_depreciation?.toLocaleString('vi-VN') || '0' }}
              </p>
              <p class="text-xs text-slate-400 mt-0.5">VND</p>
            </div>
            <div>
              <p class="text-xs text-slate-400 mb-0.5">Giá trị còn lại</p>
              <p class="font-semibold text-emerald-600">
                {{ store.currentAsset.current_book_value?.toLocaleString('vi-VN')
                   || store.currentAsset.gross_purchase_amount?.toLocaleString('vi-VN')
                   || '—' }}
              </p>
              <p class="text-xs text-slate-400 mt-0.5">VND</p>
            </div>
          </div>
        </div>
      </div>

      <!-- Tab: Chi phí vòng đời (P1-E5, BR-00-65…68) -->
      <div v-if="activeTab === 'cost'">
        <AssetLifecycleCost :asset="store.currentAsset.name" />
      </div>

      <!-- Tab: Depreciation -->
      <div v-if="activeTab === 'depreciation'">
        <p v-if="isThirdParty" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" data-testid="dep-third-party">
          Không tính hao mòn (thiết bị bên thứ ba).
        </p>
        <!-- @updated: sau khi chạy/sinh lại khấu hao, refetch asset để header
             "Giá trị còn lại" (current_book_value) khớp ngay dòng schedule cuối
             (INV-DEP-3) — không hiển thị giá trị cũ stale. -->
        <AssetDepreciationSchedule
          :asset-name="store.currentAsset.name"
          @updated="onDepreciationUpdated"
        />
      </div>

      <!-- Tab: Timeline — AC-CR-96: TỔNG THẬT (pagination.total) + «Tải thêm» phân trang.
           3 trạng thái TÁCH BẠCH, không lẫn: dải LỖI (chưa tải được) ≠ empty-state
           (chưa có sự kiện) ≠ dải "Đang xem X/Y" (đã tải một phần). -->
      <div v-if="activeTab === 'timeline'">
        <!-- Dải lỗi ĐỘC LẬP với danh sách: lỗi khi tải trang 2 KHÔNG được xoá
             100 dòng đã tải (dữ liệu giữ nguyên, chỉ báo phần chưa tải được). -->
        <div
          v-if="timelineError"
          data-testid="timeline-error"
          role="alert"
          class="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-md border-l-4 border-red-400 bg-red-50 px-4 py-3"
        >
          <p class="text-sm text-red-700">{{ timelineError }}</p>
          <button
            type="button"
            data-testid="timeline-retry"
            class="rounded px-2.5 py-1 text-xs font-medium text-red-700 underline hover:text-red-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500"
            :disabled="timelineLoading"
            @click="loadTimeline(timelinePage + 1)"
          >
            Thử lại
          </button>
        </div>

        <!-- TỔNG THẬT của SERVER. Ẩn khi vừa chưa tải được vừa chưa có dòng nào
             (không khẳng định "0 sự kiện" khi thực ra CHƯA BIẾT). -->
        <div
          v-if="timelineTotal > 0 || timeline.length > 0"
          class="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1"
        >
          <span data-testid="timeline-total" class="text-sm font-medium text-slate-700">
            {{ timelineTotal }} sự kiện
          </span>
          <span
            v-if="timeline.length < timelineTotal"
            data-testid="timeline-viewing"
            class="text-xs text-slate-500"
          >
            Đang xem {{ timeline.length }}/{{ timelineTotal }}
          </span>
        </div>

        <div v-if="timelineLoading && !timeline.length" data-testid="timeline-loading" class="card p-8 text-center text-slate-400 text-sm">
          Đang tải dòng thời gian…
        </div>
        <div
          v-else-if="!timelineError && timelineTotal === 0 && !timeline.length"
          class="card p-8 text-center text-slate-400 text-sm"
        >
          Chưa có sự kiện vòng đời
        </div>
        <div v-else-if="timeline.length" class="relative">
          <div class="absolute left-5 top-0 bottom-0 w-0.5 bg-slate-200"></div>
          <div
            v-for="event in timeline"
            :key="event.name"
            data-testid="timeline-event"
            :data-name="event.name"
            class="relative flex gap-4 mb-4"
          >
            <div class="shrink-0 w-10 h-10 rounded-full bg-blue-100 flex items-center justify-center z-10">
              <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <div class="card flex-1 p-3">
              <div class="flex justify-between items-start">
                <span class="font-semibold text-sm text-slate-800" data-testid="ale-event-type">{{ translateLifecycleEvent(event.event_type) }}</span>
                <span class="text-xs text-slate-400">{{ formatDateTime(event.timestamp ?? event.event_timestamp) }}</span>
              </div>
              <p v-if="event.from_status || event.to_status" class="text-xs text-slate-500 mt-1" data-testid="ale-status-transition">
                {{ translateStatus(event.from_status) }} → {{ translateStatus(event.to_status) }}
              </p>
              <p v-if="event.notes" class="text-xs text-slate-600 mt-1">{{ event.notes }}</p>
              <p v-if="eventActor(event)" class="text-xs text-slate-400 mt-1" data-testid="ale-actor">bởi {{ eventActor(event) }}</p>
              <!-- CR-60: deep-link chạm sự kiện → hồ sơ gốc (chỉ hiện khi có nguồn resolvable) -->
              <router-link
                v-if="rootPath(event)"
                :to="rootPath(event)!"
                data-testid="ale-root-link"
                class="mt-1.5 inline-flex items-center gap-1 rounded text-xs font-medium text-blue-600 hover:text-blue-700 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500"
                :aria-label="`Mở hồ sơ gốc ${event.root_record}`"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" aria-hidden="true">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M14 5l7 7m0 0l-7 7m7-7H3" />
                </svg>
                Xem hồ sơ gốc
                <span class="font-mono text-slate-500">{{ event.root_record }}</span>
              </router-link>
            </div>
          </div>
        </div>

        <!-- «Tải thêm» tồn tại ⟺ CÒN dữ liệu (length < total). Đã tải hết ⇒ nút
             biến mất ⇒ số dòng render == tổng ⇒ bất biến count == drill giữ.
             `timelineExhausted`: server hết dòng dù total lớn hơn ⇒ ẩn nút (không
             để nút chết) nhưng GIỮ dải "Đang xem X/Y" để không che phần thiếu. -->
        <div v-if="timeline.length < timelineTotal && !timelineExhausted" class="mt-1 text-center">
          <button
            type="button"
            data-testid="timeline-load-more"
            class="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500"
            :disabled="timelineLoading"
            :aria-label="`Tải thêm sự kiện vòng đời (đang xem ${timeline.length} trên ${timelineTotal})`"
            @click="loadTimeline(timelinePage + 1)"
          >
            {{ timelineLoading ? 'Đang tải…' : 'Tải thêm' }}
          </button>
        </div>
      </div>

      <!-- Tab: KPI -->
      <div v-if="activeTab === 'kpi'">
        <div v-if="!kpi" class="card p-8 text-center text-slate-400 text-sm">Đang tải chỉ số hiệu suất...</div>
        <div v-else class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4">
          <div class="card p-4 text-center">
            <p class="text-xs text-slate-400 mb-1">Thời gian hoạt động</p>
            <p class="text-2xl font-bold text-green-600">{{ kpi.uptime_pct != null ? kpi.uptime_pct.toFixed(1) + '%' : '—' }}</p>
          </div>
          <div class="card p-4 text-center">
            <p class="text-xs text-slate-400 mb-1">Thời gian giữa 2 lần hỏng (ngày)</p>
            <p class="text-2xl font-bold text-blue-600">{{ kpi.mtbf_days ?? '—' }}</p>
          </div>
          <div class="card p-4 text-center">
            <p class="text-xs text-slate-400 mb-1">Thời gian sửa TB (giờ)</p>
            <p class="text-2xl font-bold text-yellow-600">{{ kpi.mttr_hours ?? '—' }}</p>
          </div>
          <div class="card p-4 text-center">
            <p class="text-xs text-slate-400 mb-1">Bảo trì đúng hạn</p>
            <p class="text-2xl font-bold text-purple-600">{{ kpi.pm_compliance_pct != null ? kpi.pm_compliance_pct.toFixed(1) + '%' : '—' }}</p>
          </div>
          <div class="card p-4 text-center col-span-2 md:col-span-4">
            <p class="text-xs text-slate-400 mb-1">Tổng chi phí sửa chữa</p>
            <p class="text-xl font-bold text-red-600">{{ kpi.total_repair_cost?.toLocaleString('vi-VN') ?? '—' }} VND</p>
          </div>
        </div>
      </div>

      <!-- Tab: Audit Trail -->
      <div v-if="activeTab === 'audit'">
        <div v-if="chain" class="card p-3 mb-4 flex items-center gap-3">
          <span
            class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium"
            :class="chain.valid ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'"
          >
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path v-if="chain.valid" stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
              <path v-else stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
            {{ chain.valid ? 'Chuỗi hợp lệ' : 'Chuỗi bị phá vỡ' }}
          </span>
          <span class="text-xs text-slate-500">{{ chain.count }} bản ghi</span>
          <span v-if="!chain.valid" class="text-xs text-red-600">Tại: {{ chain.broken_at }}</span>
        </div>
        <p v-else class="text-xs text-slate-400 mb-3">Chưa xác minh chuỗi</p>
        <button v-if="!chain" class="btn-ghost text-xs mb-4" @click="loadChain">Xác minh chuỗi kiểm toán</button>
        <p class="text-sm text-slate-500 italic">Xem nhật ký truy vết chi tiết tại tab Lịch sử hoặc truy vấn API.</p>
      </div>

      <!-- Tab: Bản ghi liên quan — mount LƯỜI (v-if) ⇒ mở thiết bị KHÔNG còn bắn
           `get_connections`. Nội dung do đồ thị liên kết ở backend quyết định
           (ac_asset_dashboard.py) — KHÔNG khai lại danh sách doctype ở FE. -->
      <div v-if="activeTab === 'related'" data-testid="tab-panel-related">
        <!-- KHỐI 1 — BẢN GHI THẬT của chính thiết bị (bảo trì · sửa chữa · sự cố).
             Đứng TRƯỚC khối ô chức năng (AC-CR-115 · D-OPH-18): đây là câu người dùng
             hỏi trước («máy này bảo trì ra sao / đã sửa mấy lần / từng gây sự cố gì»),
             còn ô đếm chỉ là LỐI ĐI tới chức năng — đặt lối đi lên trước dữ liệu chính
             là hình dạng bố cục của khiếu nại gốc. THU mặc định ⇒ vào tab KHÔNG phát
             sinh request nào; bung nhánh nào mới gọi API của nhánh đó. Tiêu đề khối
             nằm TRONG component. KHÔNG thêm tab mới. -->
        <AssetOperationalHistory :asset="store.currentAsset.name" />

        <!-- KHỐI 2 — LỐI ĐI tới chức năng (ô đếm + «Xem tất cả»). Tiêu đề đặt Ở ĐÂY,
             KHÔNG trong RelatedRecords.vue: component đó dùng chung 5 màn chi tiết ⇒
             tiêu đề là thuộc tính của CHỖ ĐẶT, không phải của component (4 màn kia sẽ
             nhận tiêu đề sai ngữ cảnh). Đường kẻ trên nằm GIỮA hai khối. -->
        <div class="mt-6 border-t border-slate-200 pt-4 dark:border-slate-700">
          <h3
            data-testid="related-block-heading"
            class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400"
          >
            Liên kết nhanh theo chức năng
          </h3>
          <RelatedRecords doctype="AC Asset" :name="store.currentAsset.name" />
        </div>
      </div>
    </template>

    <!-- A3-PDF (ADR-IMM00-LABEL-PDF): Modal in nhãn QR PDF khổ tem 60×100mm.
         Preview embed CHÍNH file PDF (WYSIWYG thật — preview == bản in). Hộp thoại
         in đã tự bật qua iframe.print(); nút 'Đã in xong' ghi label_printed (audit).
         Đóng/huỷ → revoke Blob URL, KHÔNG ghi audit. -->
    <BaseModal
      v-if="showPdfModal"
      :title="`In nhãn QR — ${selectedPresetLabel}`"
      size="lg"
      @close="closePdfModal"
    >
      <div class="space-y-3 text-sm">
        <!-- Loading -->
        <div v-if="pdfLoading" class="py-12 text-center text-slate-400" aria-busy="true">
          Đang tạo PDF nhãn QR…
        </div>
        <!-- Error (403/413/422) — message VI từ ApiError (KHÔNG raw EN). -->
        <div v-else-if="pdfError" class="alert-error flex items-center gap-3" role="alert">
          <span class="flex-1">{{ pdfError }}</span>
          <button class="text-sm underline" @click="openPdfLabelPrint">Thử lại</button>
        </div>
        <!-- Preview = CHÍNH file PDF Blob (WYSIWYG). -->
        <template v-else-if="pdfPreviewUrl">
          <p class="text-xs text-slate-500">
            Hộp thoại in đã mở — chọn máy in tem (khổ {{ selectedPresetLabel }}). Sau khi in xong,
            bấm “Đã in xong” để ghi nhận.
          </p>
          <iframe
            :src="pdfPreviewUrl"
            title="Xem trước PDF nhãn QR"
            class="w-full rounded-lg border border-slate-200"
            style="height: 60vh"
            data-testid="pdf-preview-iframe"
          ></iframe>
        </template>
      </div>
      <template #footer>
        <button class="btn-ghost text-sm" @click="closePdfModal">Đóng</button>
        <button
          class="btn-primary text-sm"
          :disabled="pdfPrinting || pdfLoading || !pdfPreviewUrl || labelMarked"
          data-testid="btn-pdf-printed"
          @click="markPrintedOnce"
        >
          {{ labelMarked ? 'Đã ghi nhận' : 'Đã in xong' }}
        </button>
      </template>
    </BaseModal>

    <!-- B (hardening): Modal cảnh báo cấp lại (rotate) mã QR -->
    <BaseModal
      v-if="showRegenModal"
      title="Cấp lại mã QR thiết bị"
      size="md"
      danger
      @close="showRegenModal = false"
    >
      <div class="space-y-3 text-sm">
        <div class="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2.5 text-amber-800" role="alert">
          Thao tác này sẽ <strong>vô hiệu hoá mọi nhãn QR đã in</strong> trước đó cho thiết bị này.
          Mã QR cũ sẽ không còn quét được — bạn cần in lại nhãn mới sau khi cấp lại.
        </div>
        <p class="text-slate-600">
          Chỉ thực hiện khi mã QR hiện tại bị lộ hoặc nhãn cũ thất lạc. Bạn có chắc chắn?
        </p>
      </div>
      <template #footer>
        <button class="btn-ghost text-sm" @click="showRegenModal = false">Huỷ</button>
        <button
          class="text-sm px-4 py-2 rounded-lg font-medium text-white transition-colors"
          :class="regenerating ? 'bg-slate-300 cursor-not-allowed' : 'bg-red-600 hover:bg-red-700'"
          :disabled="regenerating"
          data-testid="regen-confirm"
          @click="confirmRegenQr"
        >
          {{ regenerating ? 'Đang xử lý...' : 'Xác nhận cấp lại' }}
        </button>
      </template>
    </BaseModal>

    <!-- Transition Modal -->
    <div v-if="showTransitionModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-white rounded-xl shadow-xl p-6 w-full max-w-md mx-4">
        <h3 class="font-semibold text-slate-900 mb-1">Chuyển trạng thái</h3>
        <p class="text-sm text-slate-500 mb-4" data-testid="transition-modal-summary">
          {{ lifecycleLabel[store.currentAsset?.lifecycle_status ?? ''] || store.currentAsset?.lifecycle_status }}
          → <strong>{{ lifecycleLabel[targetStatus ?? ''] || targetStatus }}</strong>
        </p>
        <template v-if="needsReasonCode">
          <label for="transition-reason-code" class="block text-xs font-medium text-slate-600 mb-1">
            Lý do ngừng sử dụng <span class="text-danger-500">*</span>
          </label>
          <select
            id="transition-reason-code" v-model="transitionReasonCode"
            class="form-input w-full text-sm mb-3" data-testid="transition-reason-code"
          >
            <option value="" disabled>— Chọn lý do —</option>
            <option v-for="o in HOLD_REASON_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
        </template>
        <label class="block text-xs font-medium text-slate-600 mb-1">
          {{ needsReasonCode ? 'Diễn giải thêm (tùy chọn)' : 'Lý do (tùy chọn)' }}
        </label>
        <textarea
          v-model="transitionReason"
          rows="3"
          class="form-input w-full text-sm mb-4"
          placeholder="Mô tả lý do chuyển trạng thái..."
        />
        <div class="flex gap-2 justify-end">
          <button class="btn-ghost text-sm" @click="showTransitionModal = false">Huỷ</button>
          <button class="btn-primary text-sm" :disabled="!canConfirmTransition" data-testid="transition-confirm" @click="confirmTransition">
            {{ transitioning ? 'Đang xử lý...' : 'Xác nhận' }}
          </button>
        </div>
      </div>
    </div>

    <!-- IMM-14: Modal Hồ sơ giải nhiệm (closure record) -->
    <BaseModal
      v-if="showDecommissionModal"
      title="Hồ sơ giải nhiệm thiết bị"
      size="lg"
      danger
      @close="showDecommissionModal = false"
    >
      <div class="space-y-4 text-sm">
        <div class="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800">
          Hành động <strong>không thể đảo ngược</strong>. Sau khi duyệt, thiết bị chuyển sang
          trạng thái <strong>Đã thanh lý</strong> và không thể thao tác tiếp.
        </div>

        <!-- Phương thức xử lý -->
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">
            Phương thức xử lý <span class="text-danger-500">*</span>
          </label>
          <select
            v-model="decomForm.disposal_method"
            class="form-input w-full text-sm"
            data-testid="decom-disposal-method"
          >
            <option value="" disabled>— Chọn phương thức xử lý —</option>
            <option v-for="o in DISPOSAL_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
          <p class="text-xs text-slate-400 mt-1">Theo WHO §3.8 / NĐ98.</p>
        </div>

        <DisposalRulesPreview
          v-if="store.currentAsset"
          :asset="store.currentAsset.name"
          :disposal-type="decomForm.disposal_method ? (LEGACY_TO_DISPOSAL_TYPE[decomForm.disposal_method] ?? null) : null"
        />

        <!-- Xác nhận xử lý dữ liệu bệnh nhân -->
        <div
          class="rounded-lg px-3 py-2.5"
          :class="requiresPatientDataConfirm ? 'bg-red-50 border border-red-200' : 'bg-slate-50 border border-slate-200'"
        >
          <label class="flex items-start gap-2 cursor-pointer">
            <input
              v-model="decomForm.patient_data_sanitized"
              type="checkbox"
              class="mt-0.5"
              data-testid="decom-patient-data"
            />
            <span class="text-xs text-slate-700">
              Đã xoá / xử lý dữ liệu bệnh nhân trên thiết bị.
              <span v-if="requiresPatientDataConfirm" class="block text-red-600 font-medium mt-0.5">
                Thiết bị phân loại nguy cơ C/D — bắt buộc xác nhận (WHO §3.6).
              </span>
            </span>
          </label>
          <input
            v-model="decomForm.sanitization_note"
            type="text"
            class="form-input w-full text-xs mt-2"
            placeholder="Ghi chú cách xử lý dữ liệu (tuỳ chọn)..."
            data-testid="decom-sanitization-note"
          />
        </div>

        <!-- Lý do giải nhiệm -->
        <div>
          <label class="block text-xs font-medium text-slate-600 mb-1">
            Lý do giải nhiệm <span class="text-danger-500">*</span>
          </label>
          <textarea
            v-model="decomForm.decommission_reason"
            rows="3"
            class="form-input w-full text-sm"
            placeholder="Mô tả lý do giải nhiệm (hết khấu hao, sửa chữa không kinh tế, có quyết định thanh lý...)"
            data-testid="decom-reason"
          />
          <p class="text-xs mt-1" :class="decomReasonLen < REASON_MIN_LEN ? 'text-danger-500' : 'text-slate-400'">
            {{ decomReasonLen }}/{{ REASON_MIN_LEN }} ký tự tối thiểu
          </p>
        </div>

        <!-- Người chịu trách nhiệm -->
        <div>
          <label for="decom-responsible" class="block text-xs font-medium text-slate-600 mb-1">
            Người chịu trách nhiệm <span class="text-danger-500">*</span>
          </label>
          <ApproverSelect
            id="decom-responsible"
            v-model="decomForm.responsible"
            context="user"
            placeholder="Tìm người chịu trách nhiệm theo tên hoặc email..."
            data-testid="decom-responsible"
          />
        </div>

        <!-- Xác nhận 2 bước: gõ đúng mã thiết bị -->
        <div class="pt-2 border-t border-slate-100">
          <label class="block text-xs font-medium text-slate-600 mb-1">
            Gõ mã thiết bị <span class="font-mono text-slate-800">{{ store.currentAsset?.name }}</span>
            để xác nhận <span class="text-danger-500">*</span>
          </label>
          <input
            v-model="decomForm.confirm_name"
            type="text"
            class="form-input w-full text-sm font-mono"
            :placeholder="store.currentAsset?.name"
            data-testid="decom-confirm-name"
          />
        </div>
      </div>

      <template #footer>
        <button class="btn-ghost text-sm" @click="showDecommissionModal = false">Huỷ</button>
        <button
          class="text-sm px-4 py-2 rounded-lg font-medium text-white transition-colors"
          :class="decomCanSubmit && !decommissioning ? 'bg-red-600 hover:bg-red-700' : 'bg-slate-300 cursor-not-allowed'"
          :disabled="!decomCanSubmit || decommissioning"
          data-testid="decom-submit"
          @click="confirmDecommission"
        >
          {{ decommissioning ? 'Đang xử lý...' : 'Xác nhận giải nhiệm' }}
        </button>
      </template>
    </BaseModal>
  </DetailPageShell>
</template>
