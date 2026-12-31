// Copyright (c) 2026, AssetCore Team
// Từ điển nhãn tiếng Việt dùng chung cho toàn bộ UI.
// Các giá trị khóa khớp với enum trong backend (giữ nguyên để gửi lên API),
// nhưng hiển thị ra UI luôn phải dùng hàm tLabel() từ file này.
import type { HoldReasonCode } from '@/types/imm00'

// ─── Trạng thái Work Order (IMM-08 / IMM-09) ──────────────────────────────────
export const WO_STATUS_LABELS: Record<string, string> = {
  Open: 'Mới',
  Assigned: 'Đã phân công',
  'In Progress': 'Đang thực hiện',
  In_Progress: 'Đang thực hiện',
  Scheduled: 'Đã lên lịch',
  'Pending–Device Busy': 'Tạm dừng — Thiết bị đang dùng',
  Pending_Parts: 'Chờ linh kiện',
  Diagnosing: 'Đang chẩn đoán',
  In_Repair: 'Đang sửa chữa',
  Pending_Inspection: 'Chờ kiểm tra',
  Overdue: 'Quá hạn',
  Completed: 'Hoàn thành',
  'Halted–Major Failure': 'Tạm dừng — Lỗi nghiêm trọng',
  Cancelled: 'Đã hủy',
  Cannot_Repair: 'Không sửa được',
}

// ─── Trạng thái phiếu nghiệm thu IMM-04 ───────────────────────────────────────
export const COMMISSIONING_STATE_LABELS: Record<string, string> = {
  Draft: 'Nháp',
  Draft_Reception: 'Nháp tiếp nhận',
  'Draft Reception': 'Nháp tiếp nhận',
  Reception: 'Tiếp nhận',
  Pending_Doc_Verify: 'Chờ kiểm tra hồ sơ',
  'Pending Doc Verify': 'Chờ kiểm tra hồ sơ',
  Site_Preparation: 'Chuẩn bị hiện trường',
  'Site Preparation': 'Chuẩn bị hiện trường',
  To_Be_Installed: 'Chờ lắp đặt',
  'To Be Installed': 'Chờ lắp đặt',
  Installing: 'Đang lắp đặt',
  Identification: 'Nhận dạng',
  Initial_Inspection: 'Kiểm tra ban đầu',
  'Initial Inspection': 'Kiểm tra ban đầu',
  Baseline_Safety: 'Kiểm tra an toàn',
  'Baseline Safety': 'Kiểm tra an toàn',
  Pending_Release: 'Chờ phê duyệt',
  'Pending Release': 'Chờ phê duyệt',
  Clinical_Hold: 'Tạm giữ lâm sàng',
  'Clinical Hold': 'Tạm giữ lâm sàng',
  Clinical_Release: 'Phát hành lâm sàng',
  'Clinical Release': 'Phát hành lâm sàng',
  Commissioned: 'Đã đưa vào sử dụng',
  Return_To_Vendor: 'Trả nhà cung cấp',
  'Return To Vendor': 'Trả nhà cung cấp',
  Re_Inspection: 'Kiểm tra lại',
  'Re Inspection': 'Kiểm tra lại',
  Radiation_Hold: 'Tạm giữ phóng xạ',
  'Radiation Hold': 'Tạm giữ phóng xạ',
  Non_Conformance: 'Không phù hợp',
  'Non Conformance': 'Không phù hợp',
}

// ─── Trạng thái tài liệu IMM-05 ────────────────────────────────────────────────
export const DOC_STATUS_LABELS: Record<string, string> = {
  Active: 'Hiệu lực',
  Draft: 'Nháp',
  'Pending Review': 'Chờ duyệt',
  Pending_Approval: 'Chờ phê duyệt',
  Expired: 'Hết hạn',
  Expiring_Soon: 'Sắp hết hạn',
  Archived: 'Lưu trữ',
  Rejected: 'Từ chối',
  Exempt: 'Miễn đăng ký',
}

// ─── Loại đo lường trong bảng kiểm (IMM-04 / IMM-08) ─────────────────────────
// Value giữ NGUYÊN chuỗi DocType Select (`Numeric` / `Pass/Fail` / `Visual` /
// `Text`) — chỉ đổi lớp HIỂN THỊ (LL-FE-52/53).
export const MEASUREMENT_TYPE_LABELS: Record<string, string> = {
  Numeric: 'Số đo',
  'Pass/Fail': 'Đạt/Không đạt',
  Pass_Fail: 'Đạt/Không đạt',
  Visual: 'Quan sát',
  Text: 'Ghi chú',
}

export function measurementTypeLabel(v?: string | null): string {
  if (!v) return '—'
  return MEASUREMENT_TYPE_LABELS[v] ?? v.replaceAll('_', ' ')
}

// ─── Mức đầy đủ hồ sơ pháp lý của THIẾT BỊ (IMM-05 · CR-75) ───────────────────
// Khác `DOC_STATUS_LABELS` (trạng thái của MỘT tài liệu): đây là trạng thái tổng
// hợp của cả bộ hồ sơ một thiết bị, do BE `_compute_document_status()` phát ra —
// enum SSoT ĐÚNG 5 giá trị (docs/imm-05/05_API_Specification.md §2.7).
export const ASSET_DOSSIER_STATUS_LABELS: Record<string, string> = {
  Compliant: 'Đầy đủ',
  'Compliant (Exempt)': 'Đầy đủ (miễn đăng ký lưu hành)',
  Expiring_Soon: 'Sắp hết hạn',
  'Non-Compliant': 'Hết hiệu lực',
  Incomplete: 'Thiếu hồ sơ bắt buộc',
}

/**
 * Nhãn tiếng Việt cho `document_status` của bộ hồ sơ thiết bị (LL-FE-53).
 *
 * KHÔNG dùng `tLabel()` cho enum này: `tLabel` fallback về chính chuỗi gốc nên
 * giá trị lạ (vd `"Complete"` của hợp đồng cũ trước CR-75) sẽ RÒ tiếng Anh ra UI.
 * Ở đây degrade an toàn về "Chưa có dữ liệu" — thà nói "chưa biết" còn hơn nói sai.
 */
export function dossierStatusLabel(status?: string | null): string {
  if (!status) return 'Chưa có dữ liệu'
  return ASSET_DOSSIER_STATUS_LABELS[status] ?? 'Chưa có dữ liệu'
}

// ─── Nhóm hồ sơ tài liệu (`Asset Document.doc_category`) ─────────────────────
// SSoT cho nhãn nhóm hồ sơ; khớp EXACT `options` của DocType (giá trị kỹ thuật
// GIỮ NGUYÊN, chỉ đổi lớp hiển thị — LL-FE-52/53).
export const DOC_CATEGORY_LABEL: Record<string, string> = {
  Legal: 'Pháp lý',
  Technical: 'Kỹ thuật',
  Certification: 'Kiểm định',
  Training: 'Đào tạo',
  QA: 'Chất lượng',
}

/** Nhãn tiếng Việt của nhóm hồ sơ; giá trị lạ → giữ nguyên để không mất thông tin. */
export function docCategoryLabel(v?: string | null): string {
  if (!v) return 'Khác'
  return DOC_CATEGORY_LABEL[v] ?? v
}

// ─── Trạng thái tài sản (AC Asset lifecycle_status) ───────────────────────────
export const ASSET_STATUS_LABELS: Record<string, string> = {
  Draft: 'Nháp',
  Commissioned: 'Đã đưa vào sử dụng',
  Active: 'Đang hoạt động',
  'Under Maintenance': 'Đang bảo trì',
  Under_Maintenance: 'Đang bảo trì',
  'Under Repair': 'Đang sửa chữa',
  Under_Repair: 'Đang sửa chữa',
  Calibrating: 'Đang hiệu chuẩn',
  'Out of Service': 'Ngừng sử dụng',
  Out_of_Service: 'Ngừng sử dụng',
  Decommissioned: 'Đã thanh lý',
}

// ─── Trạng thái hiệu chuẩn (IMM-11) ───────────────────────────────────────────
export const CALIBRATION_STATUS_LABELS: Record<string, string> = {
  Scheduled: 'Đã lên lịch',
  'Sent to Lab': 'Đã gửi phòng hiệu chuẩn',
  Sent_to_Lab: 'Đã gửi phòng hiệu chuẩn',
  'In Progress': 'Đang thực hiện',
  In_Progress: 'Đang thực hiện',
  'Certificate Received': 'Đã nhận chứng nhận',
  Certificate_Received: 'Đã nhận chứng nhận',
  Passed: 'Đạt',
  Failed: 'Không đạt',
  'Conditionally Passed': 'Đạt có điều kiện',
  Cancelled: 'Đã hủy',
}

// ─── Mức độ ưu tiên / nghiêm trọng ────────────────────────────────────────────
export const PRIORITY_LABELS: Record<string, string> = {
  Low: 'Thấp',
  Medium: 'Trung bình',
  Normal: 'Bình thường',
  High: 'Cao',
  Urgent: 'Khẩn',
  Critical: 'Khẩn cấp',
  Emergency: 'Cấp cứu',
}

// IMM-09 Asset Repair.priority — KHỚP DocType enum (asset_repair.json: Normal|Urgent|Emergency).
// Single source of truth cho filter dropdown CM list. KHÔNG dùng Critical/High/Medium/Low
// (giá trị cũ sai → filter không bao giờ khớp record). Thứ tự ưu tiên giảm dần.
export const REPAIR_PRIORITY_OPTIONS: ReadonlyArray<{ value: string; label: string }> = [
  { value: 'Emergency', label: 'Cấp cứu' },
  { value: 'Urgent', label: 'Khẩn' },
  { value: 'Normal', label: 'Bình thường' },
]

export const SEVERITY_LABELS: Record<string, string> = {
  Minor: 'Nhỏ',
  Major: 'Nghiêm trọng',
  Critical: 'Khẩn cấp',
}

// ─── Loại sửa chữa / nguyên nhân hỏng ─────────────────────────────────────────
export const REPAIR_TYPE_LABELS: Record<string, string> = {
  Corrective: 'Sửa chữa khắc phục',
  Emergency: 'Cấp cứu',
  'Warranty Repair': 'Bảo hành',
  Warranty_Repair: 'Bảo hành',
}

export const ROOT_CAUSE_LABELS: Record<string, string> = {
  Electrical: 'Lỗi điện',
  Mechanical: 'Lỗi cơ khí',
  Software: 'Lỗi phần mềm',
  'User Error': 'Lỗi người dùng',
  User_Error: 'Lỗi người dùng',
  'Wear and Tear': 'Hao mòn',
  Wear_and_Tear: 'Hao mòn',
  Unknown: 'Chưa xác định',
}

// ─── Loại NC (Non-Conformance) ────────────────────────────────────────────────
export const NC_TYPE_LABELS: Record<string, string> = {
  DOA: 'Hỏng ngay khi nhận',
  'DOA (Dead on Arrival)': 'Hỏng ngay khi nhận',
  Missing_Accessory: 'Thiếu phụ kiện',
  Physical_Damage: 'Hỏng vật lý',
  Technical_Fault: 'Lỗi kỹ thuật',
  Missing_Document: 'Thiếu tài liệu',
  Other: 'Khác',
}

// ─── Trạng thái phê duyệt tài khoản ───────────────────────────────────────────
export const APPROVAL_STATUS_LABELS: Record<string, string> = {
  Pending: 'Chờ phê duyệt',
  Approved: 'Đã phê duyệt',
  Rejected: 'Từ chối',
}

// ─── Trạng thái CAPA ──────────────────────────────────────────────────────────
export const CAPA_STATUS_LABELS: Record<string, string> = {
  Draft: 'Nháp',
  Open: 'Đang mở',
  'In Progress': 'Đang xử lý',
  In_Progress: 'Đang xử lý',
  Pending_Approval: 'Chờ phê duyệt',
  Closed: 'Đã đóng',
  Cancelled: 'Đã hủy',
}

// ─── Trạng thái hợp đồng dịch vụ ─────────────────────────────────────────────
export const CONTRACT_STATUS_LABELS: Record<string, string> = {
  Draft: 'Nháp',
  Submitted: 'Đã gửi',
  Active: 'Đang hiệu lực',
  Expired: 'Hết hạn',
  Terminated: 'Đã chấm dứt',
  Cancelled: 'Đã hủy',
}

// ─── Trạng thái chứng chỉ nhà cung cấp (Vendor Cert.status) ──────────────────
export const CERT_STATUS_LABELS: Record<string, string> = {
  Active: 'Còn hiệu lực',
  Expiring: 'Sắp hết hạn',
  Expired: 'Đã hết hạn',
}

// ─── Helper tra cứu chung ─────────────────────────────────────────────────────
/**
 * Tra cứu nhãn tiếng Việt cho một giá trị enum.
 * Nếu không có nhãn phù hợp, trả về chuỗi gốc (đã bỏ dấu gạch dưới).
 */
export function tLabel(dict: Record<string, string>, value?: string | null): string {
  if (!value) return '—'
  return dict[value] ?? value.replaceAll('_', ' ')
}

// ═══════════════════════════════════════════════════════════════════════════
// Per-domain helpers + class maps (merged from utils/labels.ts)
// ═══════════════════════════════════════════════════════════════════════════
// ─── Frappe docstatus ─────────────────────────────────────────────────────────
export const DOC_STATUS_LABEL: Record<number, string> = {
  0: 'Bản nháp',
  1: 'Đã chốt',
  2: 'Đã hủy',
}
export const DOC_STATUS_CLASS: Record<number, string> = {
  0: 'bg-gray-100 text-gray-600',
  1: 'bg-blue-100 text-blue-800',
  2: 'bg-red-100 text-red-600 line-through',
}
export function docStatusLabel(v: number) { return DOC_STATUS_LABEL[v] ?? String(v) }
export function docStatusClass(v: number) { return DOC_STATUS_CLASS[v] ?? 'bg-gray-100 text-gray-600' }

// ─── AC Asset lifecycle ───────────────────────────────────────────────────────
export const LIFECYCLE_STATUS_LABEL: Record<string, string> = {
  // Đồng bộ wording với formatters.translateStatus + AssetListView (chống drift).
  // Phủ ĐỦ 7 mã canonical BE phát cho AC Asset.lifecycle_status (ADR-001):
  // Active / Commissioned / Under Maintenance / Under Repair / Calibrating /
  // Out of Service / Decommissioned — không mã nào rơi fallback raw-EN trên màn quét QR.
  'Commissioned':       'Đã đưa vào sử dụng',
  'Active':             'Đang hoạt động',
  'Under Maintenance':  'Đang bảo trì',   // khớp formatters.STATUS_MAP:96 (single wording)
  'Under Repair':       'Đang sửa chữa',
  'Calibrating':        'Đang hiệu chuẩn',
  'Out of Service':     'Ngừng hoạt động',
  'Decommissioned':     'Đã thanh lý',
}
export const LIFECYCLE_STATUS_CLASS: Record<string, string> = {
  'Commissioned':       'bg-indigo-100 text-indigo-800',
  'Active':             'bg-green-100 text-green-800',
  'Under Maintenance':  'bg-orange-100 text-orange-800',   // cam — đồng bộ COLOR_ORANGE (formatters STATUS_COLORS:399) & 'Under Repair'
  'Under Repair':       'bg-orange-100 text-orange-800',
  'Calibrating':        'bg-cyan-100 text-cyan-800',
  'Out of Service':     'bg-red-100 text-red-800',
  'Decommissioned':     'bg-gray-200 text-gray-500',
}
// Nhãn VI fallback an toàn cho lifecycle_status KHÔNG thuộc 7 mã canonical HOẶC
// rỗng/null/undefined. CONTRACT no-EN/raw-code-leak: BE phát mã legacy/drift
// ('In Use'/'Retired'/'active') hoặc rỗng (services/imm00.py:317/597 `or ""`,
// đối xứng BR-00-41) → status pill màn quét QR KHÔNG bao giờ rò mã English/code
// thô hay box trống. Wording phải đồng bộ với BE `_lifecycle_vi` (chống drift
// tương lai); class fallback gray trung tính của lifecycleStatusClass parity với
// nhãn này (FR-00-93 + BR-00-42 · 06 §status-pill-safe II.3e-PILLNOLEAK).
export const LIFECYCLE_STATUS_UNKNOWN_LABEL = 'Không xác định'
// Fallback an toàn no-EN/raw-code/empty leak: mã ∉ 7 canonical HOẶC rỗng/null/
// undefined → 'Không xác định' (KHÔNG `?? v` trả mã thô). Dùng `||` (KHÔNG `??`)
// để `''` BE phát cho legacy asset cũng rơi fallback, không hiện pill box trống.
export function lifecycleStatusLabel(v: string) { return LIFECYCLE_STATUS_LABEL[v] || LIFECYCLE_STATUS_UNKNOWN_LABEL }
export function lifecycleStatusClass(v: string) { return LIFECYCLE_STATUS_CLASS[v] ?? 'bg-gray-100 text-gray-600' }

// ─── Hành động màn quét QR (R1 — ADR-IMM00-QR-SCAN-ACTION §D1) ────────────────
// SSoT nhãn VI cho 4 CTA màn quét QR (AssetScanInfoView). Key = action.key BE
// emit trong available_actions (build_asset_scan_info → _scan_action_specs). FE
// render nhãn TỪ map này (KHÔNG hardcode nhãn trong .vue) — no-drift parity với
// label BE (_SCAN_ACTION_SPECS imm00.py: 'Báo hỏng'/'Yêu cầu bảo trì'/
// 'Yêu cầu sửa chữa'/'Hiệu chuẩn'). BE vẫn là nguồn enabled/reason/route; map
// này CHỈ là nhãn hiển thị, khoá wording VI một chỗ.
export const SCAN_ACTION_LABELS: Record<string, string> = {
  report_failure:      'Báo hỏng',
  request_pm:          'Yêu cầu bảo trì',
  request_cm:          'Yêu cầu sửa chữa',
  request_calibration: 'Hiệu chuẩn',
}
// Nhãn VI fallback an toàn cho action key LẠ/drift (BE thêm action mới chưa map ở
// FE — vd 'request_inspection'). no-raw-key-leak (parity vòng 8/17): KHÔNG `?? key`
// (rò mã thô lên màn quét QR / aria-label). Wording trung tính — KHÔNG khẳng định
// loại thao tác chưa biết. Bất biến: scanActionLabel KHÔNG bao giờ trả lại key thô.
export const SCAN_ACTION_FALLBACK_LABEL = 'Thao tác khác'
export function scanActionLabel(key: string) {
  return SCAN_ACTION_LABELS[key] ?? SCAN_ACTION_FALLBACK_LABEL
}

// ─── Số ĐK lưu hành Bộ Y tế — drill NĐ98 (BR-00-17) ───────────────────────────
// SSoT nhãn tiếng Việt cho 2 bucket byt_status. KHÔNG hardcode chuỗi rải rác
// (chống drift tile↔chip). Key khớp param BE list_assets(byt_status) + drill query.
//   BYT_EXPIRY_LABEL      — nhãn đầy đủ cho tile dashboard admin (label_vi).
//   BYT_EXPIRY_CHIP_LABEL — nhãn rút gọn cho chip filter AssetListView.
export const BYT_EXPIRY_LABEL: Record<'expiring' | 'expired', string> = {
  expiring: 'ĐK Bộ Y tế sắp hết hạn (30 ngày)',
  expired:  'ĐK Bộ Y tế đã hết hạn',
}
export const BYT_EXPIRY_CHIP_LABEL: Record<'expiring' | 'expired', string> = {
  expiring: 'ĐK BYT sắp hết hạn',
  expired:  'ĐK BYT đã hết hạn',
}
export function bytExpiryLabel(v?: string | null): string {
  if (v === 'expiring' || v === 'expired') return BYT_EXPIRY_LABEL[v]
  return v ?? '—'
}

// ─── Calibration status ───────────────────────────────────────────────────────
// AC Asset.calibration_status (rollup-cache) — KHỚP byte-for-byte với BE
// services.shared.constants.CalibrationStatus: On Schedule / Due Soon / Overdue /
// Calibration Failed / Not Required (+ '' neutral reset → render rỗng, không leak EN).
export const CALIBRATION_STATUS_LABEL: Record<string, string> = {
  'Calibrated':         'Đã hiệu chuẩn',
  'On Schedule':        'Đúng lịch hiệu chuẩn',
  'Due Soon':           'Sắp đến hạn',
  'Overdue':            'Quá hạn',
  'Not Required':       'Không yêu cầu',
  'In Progress':        'Đang hiệu chuẩn',
  'Failed':             'Không đạt',
  'Calibration Failed': 'Không đạt hiệu chuẩn',
}
export const CALIBRATION_STATUS_CLASS: Record<string, string> = {
  'Calibrated':         'bg-green-100 text-green-800',
  'On Schedule':        'bg-green-100 text-green-800',
  'Due Soon':           'bg-yellow-100 text-yellow-800',
  'Overdue':            'bg-red-100 text-red-800',
  'Not Required':       'bg-gray-100 text-gray-500',
  'In Progress':        'bg-blue-100 text-blue-800',
  'Failed':             'bg-red-200 text-red-900 font-semibold',
  'Calibration Failed': 'bg-red-200 text-red-900 font-semibold',
}
export function calibrationStatusLabel(v: string) {
  // Ưu tiên workflow-state của phiếu hiệu chuẩn (Scheduled/Sent to Lab/Passed/...)
  // — đây là tập state mà WorkflowStepper truyền vào. Fallback sang map sức khoẻ
  // hiệu chuẩn của tài sản (Calibrated/Due Soon/Overdue/...) rồi mới về nguyên văn.
  return CALIBRATION_STATUS_LABELS[v] ?? CALIBRATION_STATUS_LABEL[v] ?? v
}
export function calibrationStatusClass(v: string) { return CALIBRATION_STATUS_CLASS[v] ?? 'bg-gray-100 text-gray-600' }

// ─── Dữ liệu tham chiếu: khu vực lâm sàng · kiểm soát nhiễm khuẩn ─────────────
// SSoT nhãn cho các cột Select của AC Location. Trước đây MÀN HÌNH in nguyên
// "ICU"/"Standard" trong khi FILE nhập/xuất hỏi bằng tiếng Việt ⇒ người dùng đọc
// hai nơi ra hai thứ. Khoá parity BE↔FE: `tests/test_import_enum_labels.py`.
export const CLINICAL_AREA_TYPE_LABEL: Record<string, string> = {
  'ICU':          'Hồi sức tích cực',
  'OR':           'Phòng mổ',
  'Lab':          'Xét nghiệm',
  'Imaging':      'Chẩn đoán hình ảnh',
  'General Ward': 'Khoa lâm sàng thường',
  'Storage':      'Kho',
  'Office':       'Văn phòng',
}
export function clinicalAreaTypeLabel(v?: string | null) {
  return v ? (CLINICAL_AREA_TYPE_LABEL[v] ?? v) : '—'
}

export const INFECTION_CONTROL_LEVEL_LABEL: Record<string, string> = {
  'Standard':  'Tiêu chuẩn',
  'Enhanced':  'Tăng cường',
  'Isolation': 'Cách ly',
}
export function infectionControlLevelLabel(v?: string | null) {
  return v ? (INFECTION_CONTROL_LEVEL_LABEL[v] ?? v) : '—'
}

// ─── Loại phụ tùng (AC Spare Part.part_category) ──────────────────────────────
// Gom từ map cục bộ của SparePartListView về SSoT — map cục bộ là mầm drift với
// file nhập/xuất (guard parity BE↔FE sẽ đỏ nếu lệch).
export const SPARE_PART_CATEGORY_LABEL: Record<string, string> = {
  'Electrical':  'Điện',
  'Mechanical':  'Cơ khí',
  'Consumable':  'Tiêu hao',
  'Filter':      'Bộ lọc',
  'Battery':     'Pin/Ắc-quy',
  'Sensor':      'Cảm biến',
  'Other':       'Khác',
}
export function sparePartCategoryLabel(v?: string | null) {
  return v ? (SPARE_PART_CATEGORY_LABEL[v] ?? v) : '—'
}

// ─── Nhóm / loại nhà cung cấp ─────────────────────────────────────────────────
// ⚠️ AC Supplier có HAI field khác tập lựa chọn: `supplier_group` kết thúc bằng
// 'Service Provider', `vendor_type` bằng 'Service'. Map này phủ CẢ HAI để không
// field nào rơi ra chữ tiếng Anh; trước đây 2 view tự khai bản sao giống hệt.
export const VENDOR_TYPE_LABEL: Record<string, string> = {
  'Manufacturer':    'Nhà sản xuất',
  'Distributor':     'Nhà phân phối',
  'Calibration Lab': 'Phòng hiệu chuẩn',
  'Service Provider': 'Dịch vụ',
  'Service':         'Dịch vụ',
}
export function vendorTypeLabel(v?: string | null) {
  return v ? (VENDOR_TYPE_LABEL[v] ?? v) : '—'
}

// ─── Loại TTBYT theo NĐ 98/2021 (P1-E1, BR-05-26) ─────────────────────────────
// SSoT nhãn A–D — guard BE `test_import_enum_labels` đối chiếu từng chữ với
// `utils/import_helpers.ENUM_DISPLAY_BY_DOCTYPE['IMM Device Model']['byt_device_class']`.
export const BYT_DEVICE_CLASS_LABEL: Record<string, string> = {
  A: 'Loại A — Rủi ro thấp',
  B: 'Loại B — Rủi ro trung bình thấp',
  C: 'Loại C — Rủi ro trung bình cao',
  D: 'Loại D — Rủi ro cao',
}
export const BYT_DEVICE_CLASS_OPTIONS = ['A', 'B', 'C', 'D'] as const
export const BYT_DEVICE_CLASS_COLOR: Record<string, string> = {
  A: 'bg-green-100 text-green-700',
  B: 'bg-yellow-100 text-yellow-700',
  C: 'bg-orange-100 text-orange-700',
  D: 'bg-red-100 text-red-700',
}
export function bytDeviceClassLabel(v?: string | null) {
  return v ? (BYT_DEVICE_CLASS_LABEL[v] ?? v) : 'Chưa phân loại'
}
/** Loại C, D bắt buộc tệp kết quả phân loại (BR-05-27). */
export function bytClassNeedsDoc(v?: string | null) { return v === 'C' || v === 'D' }

// ─── Chấm điểm EM / chương trình IPM (P1-E1, IMM-08 BR-08-21…34) ──────────────
export const EM_STATE_LABEL: Record<string, string> = {
  'Draft':            'Nháp',
  'Pending Approval': 'Chờ duyệt',
  'Approved':         'Đã duyệt',
  'Superseded':       'Đã thay thế',
}
export const EM_STATE_CLASS: Record<string, string> = {
  'Draft':            'bg-gray-100 text-gray-700',
  'Pending Approval': 'bg-amber-100 text-amber-700',
  'Approved':         'bg-green-100 text-green-700',
  'Superseded':       'bg-slate-100 text-slate-500',
}
export function emStateLabel(v?: string | null) { return v ? (EM_STATE_LABEL[v] ?? v) : '—' }
export const EM_FUNCTION_SCORE_LABEL: Record<string, string> = {
  '10': '10 — Hỗ trợ sự sống',
  '9':  '9 — Phẫu thuật và hồi sức',
  '8':  '8 — Vật lý trị liệu và điều trị',
  '7':  '7 — Theo dõi phẫu thuật, hồi sức',
  '6':  '6 — Theo dõi sinh lý và chẩn đoán khác',
  '5':  '5 — Xét nghiệm phân tích',
  '4':  '4 — Phụ kiện xét nghiệm',
  '3':  '3 — Máy tính và liên quan',
  '2':  '2 — Liên quan người bệnh và khác',
}
export const EM_RISK_SCORE_LABEL: Record<string, string> = {
  '5': '5 — Có thể gây tử vong',
  '4': '4 — Có thể gây thương tích',
  '3': '3 — Điều trị sai hoặc chẩn đoán sai',
  '2': '2 — Hỏng thiết bị',
  '1': '1 — Không có rủi ro đáng kể',
}
export const EM_MAINTENANCE_SCORE_LABEL: Record<string, string> = {
  '5': '5 — Rất nhiều (hiệu chuẩn, thay thế định kỳ)',
  '4': '4 — Trên trung bình',
  '3': '3 — Trung bình (kiểm tra tính năng, an toàn)',
  '2': '2 — Dưới trung bình',
  '1': '1 — Tối thiểu (kiểm tra bằng mắt)',
}
export const EM_HISTORY_FACTOR_LABEL: Record<string, string> = {
  '2':  '+2 — Hỏng hơn 1 lần / 6 tháng',
  '1':  '+1 — Một lần / 6–9 tháng',
  '0':  '0 — Một lần / 9–18 tháng',
  '-1': '−1 — Một lần / 18–30 tháng',
  '-2': '−2 — Dưới 1 lần / 30 tháng',
}
export const PM_INTERVAL_SOURCE_LABEL: Record<string, string> = {
  em:           'Điểm EM đã duyệt',
  asset:        'Chu kỳ riêng của thiết bị',
  category:     'Danh mục tài sản',
  manufacturer: 'Khuyến cáo nhà sản xuất',
  model:        'Chu kỳ của model',
  default:      'Mặc định hệ thống',
}

// ─── Medical device class (Class I–III quốc tế — CHỈ tham chiếu, đã ẩn) ──────
export const MEDICAL_DEVICE_CLASS_LABEL: Record<string, string> = {
  'Class I':   'Loại I — Rủi ro thấp',
  'Class II':  'Loại II — Rủi ro trung bình',
  'Class III': 'Loại III — Rủi ro cao',
}
export function medicalDeviceClassLabel(v: string) { return MEDICAL_DEVICE_CLASS_LABEL[v] ?? v }

// ─── Incident severity ────────────────────────────────────────────────────────
export const INCIDENT_SEVERITY_LABEL: Record<string, string> = {
  'Low':      'Thấp',
  'Medium':   'Trung bình',
  'High':     'Cao',
  'Critical': 'Nghiêm trọng',
}
export const INCIDENT_SEVERITY_CLASS: Record<string, string> = {
  'Low':      'bg-gray-100 text-gray-600',
  'Medium':   'bg-yellow-100 text-yellow-800',
  'High':     'bg-orange-100 text-orange-800',
  'Critical': 'bg-red-200 text-red-900 font-semibold',
}
export function incidentSeverityLabel(v: string) { return INCIDENT_SEVERITY_LABEL[v] ?? v }
export function incidentSeverityClass(v: string) { return INCIDENT_SEVERITY_CLASS[v] ?? 'bg-gray-100 text-gray-600' }

// ─── Risk classification (AC Asset.risk_classification — Low/Medium/High/Critical) ──
// SSoT nhãn VI cho enum EN 'Low/Medium/High/Critical' của AC Asset (read-only,
// fetch_from device_model). BE GIỮ raw enum làm SSoT contract (KHÔNG dịch) → FE map
// sang VI tại đây. KHÔNG nhầm với risk_class (A/B/C/D — WHO/NĐ98 letter class của
// asset_commissioning/asset_repair) — đó là field KHÁC.
//
// riskClassificationLabel(v): giá trị NGOÀI 4 enum (drift/legacy) → nhãn VI an toàn
// 'Khác' (KHÔNG leak chuỗi EN thô). Trường hợp RỖNG ('' / whitespace / null) caller
// XỬ LÝ TRƯỚC → 'Chưa phân loại' (helper này CHỈ map giá trị ĐÃ-CÓ-MẶT; rỗng đi tới
// 'Khác' nếu lọt vào đây, nhưng caller chuẩn không truyền rỗng).
export const RISK_CLASSIFICATION_LABEL: Record<string, string> = {
  'Low':      'Thấp',
  'Medium':   'Trung bình',
  'High':     'Cao',
  'Critical': 'Nghiêm trọng',
}
export function riskClassificationLabel(v: string) { return RISK_CLASSIFICATION_LABEL[v] ?? 'Khác' }

// ─── Phân loại rủi ro CAO (urgency) — SSoT tập enum high-risk (vòng 47) ───────
// Tập con enum risk_classification được coi là "rủi ro cao" → mang affordance
// cảnh báo trực quan ở UI (vd dòng 'Phân loại rủi ro' màn quét QR). Derive THUẦN
// presentation bằng enum-equality trên giá trị server đã .trim() — KHÔNG so
// client-clock, KHÔNG nghiệp vụ FE (parity nguyên tắc overdue SSoT vòng 21).
// Khoá literal 'High'/'Critical' MỘT chỗ — KHÔNG rải rác trong .vue (parity
// SSoT RISK_CLASSIFICATION_LABEL). NHÃN hiển thị vẫn qua RISK_CLASSIFICATION_LABEL
// (riskText 'Cao'/'Nghiêm trọng') — tập này CHỈ phân loại urgency, KHÔNG render.
export const HIGH_RISK_CLASSIFICATIONS: ReadonlySet<string> = new Set(['High', 'Critical'])
// isHighRiskClassification(v): enum-equality sau .trim() (defensive whitespace từ
// payload stale/drift). rỗng / null / undefined / ngoài-4-enum (Low/Medium hoặc
// drift) → false (no false-alarm). CHỈ 'High'/'Critical' (đã trim) → true.
export function isHighRiskClassification(v?: string | null): boolean {
  return HIGH_RISK_CLASSIFICATIONS.has((v ?? '').trim())
}

// ─── Vi phạm SLA sự cố (IMM-12, BR-12-09) ─────────────────────────────────────
// Khớp field BE Incident Report.response_breached / resolution_breached (0|1).
// SSoT cho nhãn tiếng Việt — KHÔNG hardcode trong component, KHÔNG leak "breached".
export const SLA_BREACH_LABEL = {
  response:   'Vi phạm cam kết mức dịch vụ tiếp nhận',
  resolution: 'Vi phạm cam kết mức dịch vụ xử lý',
} as const
export const SLA_BREACH_BADGE_CLASS = 'bg-red-100 text-red-700 ring-1 ring-red-200'

// Nhãn trạng thái SLA cho màn Chi tiết (section 'Tình trạng SLA') — mỗi dòng
// Phản hồi/Xử lý hiển thị 1 badge trạng thái theo cờ DERIVED của BE (0|1). Text
// đầy đủ tiếng Việt (KHÔNG chỉ phân biệt bằng màu — WCAG 2.1 AA).
export const SLA_STATUS_LABEL = {
  breached: 'Quá hạn',
  within:   'Trong hạn',
} as const
export const SLA_WITHIN_BADGE_CLASS = 'bg-emerald-100 text-emerald-700 ring-1 ring-emerald-200'

// ─── Incident type (khớp INCIDENT_TYPES trong IncidentCreateView + BE) ─────────
export const INCIDENT_TYPE_LABEL: Record<string, string> = {
  'Failure':      'Hỏng hóc',
  'Safety Event': 'Sự kiện an toàn',
  'Near Miss':    'Suýt xảy ra',
  'Malfunction':  'Hoạt động sai',
}
export function incidentTypeLabel(v: string) { return INCIDENT_TYPE_LABEL[v] ?? v }

// ─── Incident status (khớp _STATUS_* trong services/imm12.py) ──────────────────
export const INCIDENT_STATUS_LABEL: Record<string, string> = {
  'Open':         'Mới mở',
  'Acknowledged': 'Đã tiếp nhận',
  'In Progress':  'Đang điều tra',
  'RCA Required': 'Cần phân tích nguyên nhân gốc',
  'Resolved':     'Đã giải quyết',
  'Closed':       'Đã đóng',
  'Cancelled':    'Đã hủy',
}
export const INCIDENT_STATUS_CLASS: Record<string, string> = {
  'Open':         'bg-blue-100 text-blue-700',
  'Acknowledged': 'bg-blue-100 text-blue-800',
  'In Progress':  'bg-yellow-100 text-yellow-800',
  'RCA Required': 'bg-orange-100 text-orange-800',
  'Resolved':     'bg-purple-100 text-purple-700',
  'Closed':       'bg-green-100 text-green-700',
  'Cancelled':    'bg-slate-100 text-slate-500',
}
export function incidentStatusLabel(v: string) { return INCIDENT_STATUS_LABEL[v] ?? v }
export function incidentStatusClass(v: string) { return INCIDENT_STATUS_CLASS[v] ?? 'bg-slate-100 text-slate-600' }

// SSoT nhãn filter ảo "incident đang mở" (open=1, SoT BE open_incident_filter:
// status IN Open/Acknowledged/In Progress/RCA Required). KHÔNG hardcode literal
// 'Đang mở' rải rác — chip drill-down + dashboard cùng dùng nhãn này.
export const INCIDENT_OPEN_FILTER_LABEL = 'Đang mở'

// ─── RCA status (khớp _RCA_* trong services/imm12.py) ─────────────────────────
export const RCA_STATUS_LABEL: Record<string, string> = {
  'RCA Required':    'Cần phân tích',
  'RCA In Progress': 'Đang phân tích',
  'Completed':       'Đã hoàn tất',
  'Cancelled':       'Đã hủy',
}
export const RCA_STATUS_CLASS: Record<string, string> = {
  'RCA Required':    'bg-red-100 text-red-700',
  'RCA In Progress': 'bg-yellow-100 text-yellow-800',
  'Completed':       'bg-green-100 text-green-700',
  'Cancelled':       'bg-slate-100 text-slate-500',
}
export function rcaStatusLabel(v: string) { return RCA_STATUS_LABEL[v] ?? v }
export function rcaStatusClass(v: string) { return RCA_STATUS_CLASS[v] ?? 'bg-slate-100 text-slate-600' }

// RCA trigger_type (BE: "Major Incident"/"Critical Incident"/"Chronic Failure"/"Manual")
export const RCA_TRIGGER_LABEL: Record<string, string> = {
  'Critical Incident': 'Sự cố nghiêm trọng',
  'Major Incident':    'Sự cố mức cao',
  'Chronic Failure':   'Lỗi lặp lại (mãn tính)',
  'Manual':            'Thủ công',
}
export function rcaTriggerLabel(v: string) { return RCA_TRIGGER_LABEL[v] ?? v }

// ─── CAPA status ──────────────────────────────────────────────────────────────
export const CAPA_STATUS_LABEL: Record<string, string> = {
  'Open':                'Đang mở',
  'In Progress':         'Đang xử lý',
  'Pending Verification':'Chờ xác minh',
  'Closed':              'Đã đóng',
  'Overdue':             'Quá hạn',
}
export const CAPA_STATUS_CLASS: Record<string, string> = {
  'Open':                'bg-blue-100 text-blue-800',
  'In Progress':         'bg-indigo-100 text-indigo-800',
  'Pending Verification':'bg-yellow-100 text-yellow-800',
  'Closed':              'bg-green-100 text-green-800',
  'Overdue':             'bg-red-100 text-red-800',
}
export function capaStatusLabel(v: string) { return CAPA_STATUS_LABEL[v] ?? v }
export function capaStatusClass(v: string) { return CAPA_STATUS_CLASS[v] ?? 'bg-gray-100 text-gray-600' }

// ─── CAPA workflow_state (máy trạng thái — khớp CapaWorkflowState api/imm16.ts +
//     _CAPA_TRANSITIONS services/imm16.py). Khác CAPA_STATUS_LABEL (chỉ phủ
//     status tổng hợp). Dùng cho confirm-modal + stepper trên CAPADetailView. ──
export const CAPA_WORKFLOW_LABEL: Record<string, string> = {
  'Open':           'Đang mở',
  'Investigating':  'Đang điều tra',
  'Action Plan':    'Lập kế hoạch hành động',
  'Implementation': 'Đang thực thi',
  'Verification':   'Đang xác minh',
  'Closed':         'Đã đóng',
  'Re-opened':      'Mở lại',
}
export function capaWorkflowLabel(v: string) { return CAPA_WORKFLOW_LABEL[v] ?? v }

// ─── Transfer type ────────────────────────────────────────────────────────────
export const TRANSFER_TYPE_LABEL: Record<string, string> = {
  'Internal': 'Điều chuyển nội bộ',
  'Loan':     'Cho mượn',
  'External': 'Điều chuyển ngoài',
  'Return':   'Hoàn trả',
}
export function transferTypeLabel(v: string) { return TRANSFER_TYPE_LABEL[v] ?? v }

// ─── Service contract type ────────────────────────────────────────────────────
export const CONTRACT_TYPE_LABEL: Record<string, string> = {
  'Preventive Maintenance': 'Bảo trì định kỳ',
  'Calibration':            'Hiệu chuẩn',
  'Repair':                 'Sửa chữa',
  'Full Service':           'Toàn diện',
  'Warranty Extension':     'Gia hạn bảo hành',
}
export function contractTypeLabel(v: string) { return CONTRACT_TYPE_LABEL[v] ?? v }

// ─── CM Work Order ────────────────────────────────────────────────────────────
export const CM_STATUS_LABEL: Record<string, string> = {
  'Open':               'Tiếp nhận',
  'Assigned':           'Đã phân công',
  'Diagnosing':         'Đang chẩn đoán',
  'Pending Parts':      'Chờ vật tư',
  'In Repair':          'Đang sửa chữa',
  'Pending Inspection': 'Chờ nghiệm thu',
  'Completed':          'Hoàn thành',
  'Cannot Repair':      'Không thể sửa',
  'Cancelled':          'Đã hủy',
}

export const CM_STATUS_CLASS: Record<string, string> = {
  'Open':               'bg-blue-100 text-blue-800',
  'Assigned':           'bg-indigo-100 text-indigo-800',
  'Diagnosing':         'bg-violet-100 text-violet-800',
  'Pending Parts':      'bg-orange-100 text-orange-800',
  'In Repair':          'bg-purple-100 text-purple-800',
  'Pending Inspection': 'bg-cyan-100 text-cyan-800',
  'Completed':          'bg-green-100 text-green-800',
  'Cannot Repair':      'bg-red-200 text-red-900 font-semibold',
  'Cancelled':          'bg-gray-100 text-gray-500',
}

// ─── PM Work Order ────────────────────────────────────────────────────────────
export const PM_STATUS_LABEL: Record<string, string> = {
  'Open':                'Mở',
  'In Progress':         'Đang thực hiện',
  'Overdue':             'Quá hạn',
  'Completed':           'Hoàn thành',
  'Halted–Major Failure':'Dừng — Lỗi nặng',
  'Pending–Device Busy': 'Chờ — Thiết bị bận',
  'Cancelled':           'Đã hủy',
}

export const PM_STATUS_CLASS: Record<string, string> = {
  'Open':                'bg-blue-100 text-blue-800',
  'In Progress':         'bg-indigo-100 text-indigo-800',
  'Overdue':             'bg-red-100 text-red-800',
  'Completed':           'bg-green-100 text-green-800',
  'Halted–Major Failure':'bg-red-200 text-red-900 font-semibold',
  'Pending–Device Busy': 'bg-orange-100 text-orange-800',
  'Cancelled':           'bg-gray-100 text-gray-500',
}

// ─── Priority ─────────────────────────────────────────────────────────────────
export const PRIORITY_LABEL: Record<string, string> = {
  'Emergency': 'Khẩn cấp',
  'Urgent':    'Gấp',
  'High':      'Cao',
  'Medium':    'Trung bình',
  'Low':       'Thấp',
  'Routine':   'Định kỳ',
  'Normal':    'Bình thường',
}

export const PRIORITY_CLASS: Record<string, string> = {
  'Emergency': 'bg-red-100 text-red-800 font-semibold',
  'Urgent':    'bg-orange-100 text-orange-800 font-medium',
  'High':      'bg-amber-100 text-amber-800',
  'Medium':    'bg-yellow-100 text-yellow-800',
  'Low':       'bg-gray-100 text-gray-600',
  'Routine':   'bg-green-100 text-green-700',
  'Normal':    'bg-gray-100 text-gray-600',
}

// ─── Checklist Results ────────────────────────────────────────────────────────
export const RESULT_LABEL: Record<string, string> = {
  'Pass':       'Đạt',
  'Fail':       'Không đạt',
  'Fail–Minor': 'Không đạt — Nhẹ',
  'Fail–Major': 'Không đạt — Nặng',
  'N/A':        'Không áp dụng',
}

export const RESULT_CLASS: Record<string, string> = {
  'Pass':       'bg-green-100 text-green-800',
  'Fail':       'bg-red-100 text-red-800',
  'Fail–Minor': 'bg-yellow-100 text-yellow-800',
  'Fail–Major': 'bg-red-200 text-red-900 font-semibold',
  'N/A':        'bg-gray-100 text-gray-500',
}

// ─── Repair Type ──────────────────────────────────────────────────────────────
export const REPAIR_TYPE_LABEL: Record<string, string> = {
  'Corrective':  'Sửa chữa khắc phục',
  'Preventive':  'Phòng ngừa',
  'Emergency':   'Sửa chữa khẩn cấp',
  'Breakdown':   'Hỏng hóc',
  'DOA':         'Hỏng khi nhận',
}

// ─── Lý do ngừng sử dụng (#30a) ────────────────────────────────────────────────
/** Mirror `HoldReason.LABELS` (assetcore/services/shared/constants.py) — guard parity
 *  `src/guards/holdReasonLabels.guard.test.ts`. Value = mã BE gửi lại `reason_code`. */
export const HOLD_REASON_LABEL: Record<HoldReasonCode, string> = {
  'Breakdown': 'Sự cố, hỏng hóc',
  'Repair': 'Đang sửa chữa',
  'Preventive Maintenance': 'Bảo trì định kỳ',
  'Calibration': 'Hiệu chuẩn không đạt',
  'Inspection': 'Kiểm định chưa đạt hoặc quá hạn',
  'Recall': 'Thu hồi của nhà sản xuất',
  'Pending Disposal': 'Chờ thanh lý, xử lý tài sản',
  'Manual': 'Khoá thủ công',
  'Other': 'Khác',
}
export const HOLD_REASON_OPTIONS: ReadonlyArray<{ value: HoldReasonCode; label: string }> =
  (Object.entries(HOLD_REASON_LABEL) as Array<[HoldReasonCode, string]>)
    .map(([value, label]) => ({ value, label }))

// ─── Root Cause ───────────────────────────────────────────────────────────────
export const ROOT_CAUSE_LABEL: Record<string, string> = {
  'Mechanical':  'Cơ học',
  'Electrical':  'Điện',
  'Software':    'Phần mềm',
  'User Error':  'Lỗi người dùng',
  'Wear and Tear': 'Hao mòn',
  'Unknown':     'Chưa xác định',
  'Other':       'Khác',
}

/** Lựa chọn nguyên nhân khi chẩn đoán, khớp options của Asset Repair.root_cause_category. */
export const ROOT_CAUSE_OPTIONS: ReadonlyArray<{ value: string; label: string }> =
  ['Electrical', 'Mechanical', 'Software', 'User Error', 'Wear and Tear', 'Unknown']
    .map((value) => ({ value, label: ROOT_CAUSE_LABEL[value] }))

// ─── Helpers ──────────────────────────────────────────────────────────────────
export function cmStatusLabel(v: string)  { return CM_STATUS_LABEL[v]  ?? v }
export function cmStatusClass(v: string)  { return CM_STATUS_CLASS[v]  ?? 'bg-gray-100 text-gray-600' }
export function pmStatusLabel(v: string)  { return PM_STATUS_LABEL[v]  ?? v }
export function pmStatusClass(v: string)  { return PM_STATUS_CLASS[v]  ?? 'bg-gray-100 text-gray-600' }
export function priorityLabel(v: string)  { return PRIORITY_LABEL[v]   ?? v }
export function priorityClass(v: string)  { return PRIORITY_CLASS[v]   ?? 'bg-gray-100 text-gray-600' }
export function resultLabel(v: string)    { return RESULT_LABEL[v]     ?? v }
export function resultClass(v: string)    { return RESULT_CLASS[v]     ?? 'bg-gray-100 text-gray-600' }
export function repairTypeLabel(v: string){ return REPAIR_TYPE_LABEL[v]?? v }
export function rootCauseLabel(v: string) { return ROOT_CAUSE_LABEL[v] ?? v }

// ─── Nhóm phép đo checklist nghiệm thu sửa chữa (Repair Checklist.test_category) ──
export const REPAIR_TEST_CATEGORY_LABEL: Record<string, string> = {
  'Electrical':  'Điện',
  'Mechanical':  'Cơ khí',
  'Software':    'Phần mềm',
  'Safety':      'An toàn',
  'Performance': 'Hiệu năng',
}
export function repairTestCategoryLabel(v?: string | null) { return tLabel(REPAIR_TEST_CATEGORY_LABEL, v) }

// ═══ Enum hiển thị thô → nhãn VI (wiring binding; value gốc giữ nguyên) ═══════
// Kết quả tổng thể PM / hiệu chuẩn / đánh giá — gộp mọi biến thể value BE phát.
export const OVERALL_RESULT_LABEL: Record<string, string> = {
  'Pass': 'Đạt',
  'Passed': 'Đạt',
  'Pass with Minor Issues': 'Đạt (lỗi nhỏ)',
  'Conditional': 'Có điều kiện',
  'Conditionally Passed': 'Đạt có điều kiện',
  'Fail': 'Không đạt',
  'Failed': 'Không đạt',
}
export function overallResultLabel(v?: string | null) { return v ? (OVERALL_RESULT_LABEL[v] ?? v) : '—' }

// Loại PM (pm_schedule / pm_work_order.pm_type).
export const PM_TYPE_LABEL: Record<string, string> = {
  'Quarterly': 'Hàng quý',
  'Tri-Annual': '4 tháng/lần',
  'Semi-Annual': 'Nửa năm',
  'Annual': 'Hàng năm',
  'Ad-hoc': 'Đột xuất',
}
export function pmTypeLabel(v?: string | null) { return v ? (PM_TYPE_LABEL[v] ?? v) : '—' }

// #30 (QT4, BR-08-25) — nhãn nguồn chu kỳ PM mà resolver chọn (`imm08.resolve_pm_interval_detail`).
export function pmIntervalSourceLabel(v?: string | null) {
  return v ? (PM_INTERVAL_SOURCE_LABEL[v] ?? v) : '—'
}

// Loại lệnh công việc PM (pm_work_order.wo_type).
export const WO_TYPE_LABEL: Record<string, string> = {
  'Preventive': 'Bảo trì định kỳ',
  'Corrective': 'Sửa chữa',
}
export function woTypeLabel(v?: string | null) { return v ? (WO_TYPE_LABEL[v] ?? v) : '—' }

// Hình thức hiệu chuẩn (imm_asset_calibration.calibration_type).
export const CALIBRATION_TYPE_LABEL: Record<string, string> = {
  'External': 'Bên ngoài',
  'In-House': 'Nội bộ',
}
export function calibrationTypeLabel(v?: string | null) { return v ? (CALIBRATION_TYPE_LABEL[v] ?? v) : '—' }

// Trạng thái AVL nhà cung cấp (imm_avl_status).
export const AVL_STATUS_LABEL: Record<string, string> = {
  'Approved': 'Đã duyệt',
  'Conditional': 'Có điều kiện',
  'Suspended': 'Tạm đình chỉ',
  'Expired': 'Hết hạn',
  'Not Applicable': 'Không áp dụng',
}
export function avlStatusLabel(v?: string | null) { return v ? (AVL_STATUS_LABEL[v] ?? v) : '—' }

// Loại bản ghi nguồn phiếu điều chuyển kho (ac_stock_movement.reference_type = tên doctype).
export const STOCK_REFERENCE_TYPE_LABEL: Record<string, string> = {
  'Asset Repair': 'Phiếu sửa chữa',
  'PM Work Order': 'Lệnh bảo trì',
  'AC Purchase': 'Đơn mua hàng',
  'Manual': 'Thủ công',
}
export function stockReferenceTypeLabel(v?: string | null) { return v ? (STOCK_REFERENCE_TYPE_LABEL[v] ?? v) : '—' }

// Loại không phù hợp QA (asset_qa_non_conformance.nc_type) — KHÁC NC_TYPE_LABELS (IMM-04).
export const QA_NC_TYPE_LABEL: Record<string, string> = {
  'DOA': 'Hỏng khi nhận',
  'Missing': 'Thiếu hàng',
  'Crash': 'Hư hỏng vật lý',
  'Technical': 'Lỗi kỹ thuật',
  'Documentation': 'Thiếu hồ sơ',
  'Other': 'Khác',
}
export function qaNcTypeLabel(v?: string | null) { return v ? (QA_NC_TYPE_LABEL[v] ?? v) : '—' }

// ─── Generic helpers (must stay after all maps) ───────────────────────────────
export function formatStatus(v: string | undefined | null): string {
  if (!v) return '—'
  const maps = [
    CM_STATUS_LABEL, PM_STATUS_LABEL, PRIORITY_LABEL, RESULT_LABEL,
    REPAIR_TYPE_LABEL, ROOT_CAUSE_LABEL,
    LIFECYCLE_STATUS_LABEL, CALIBRATION_STATUS_LABEL,
    INCIDENT_SEVERITY_LABEL, CAPA_STATUS_LABEL,
    TRANSFER_TYPE_LABEL, CONTRACT_TYPE_LABEL, MEDICAL_DEVICE_CLASS_LABEL,
    EM_STATE_LABEL,
    // R24: phủ thêm các state máy chưa có trong formatStatus (chống raw "Open"
    // leak ở RecordHistory dùng chung).
    INCIDENT_STATUS_LABEL, RCA_STATUS_LABEL, CAPA_WORKFLOW_LABEL,
    COMMISSIONING_STATE_LABELS, DOC_STATUS_LABELS, WO_STATUS_LABELS,
  ]
  for (const map of maps) {
    if (v in map) return map[v]
  }
  // Fallback: bỏ gạch dưới (Pending_Doc_Verify -> Pending Doc Verify) thay vì
  // trả nguyên văn raw code.
  return v.replaceAll('_', ' ')
}

// ─── R24: doctype-aware label resolver cho audit-trail/history dùng chung ─────
// RecordHistory hiển thị from_status → to_status cho NHIỀU doctype. Map theo
// ref_doctype để chọn đúng từ điển; fallback formatStatus() rồi raw-debar.
// AC-UX-003: vòng đời Soát xét lãnh đạo (IMM-16 Management Review). Thiếu doctype này
// ⇒ chip «from → to» của `RecordHistory` in nguyên «Held → Minutes Approved» ngay dưới
// badge trạng thái vừa được Việt hoá (phát hiện khi render-verify /compliance/mr/<id>).
// Nhãn TRÙNG TUYỆT ĐỐI `STATUS_MAP` (utils/formatters.ts) — khoá bằng parity test.
export const MANAGEMENT_REVIEW_STATUS_LABEL: Record<string, string> = {
  Draft:               'Bản nháp',
  Held:                'Đã họp',
  'Minutes Approved':  'Biên bản đã duyệt',
  Minutes_Approved:    'Biên bản đã duyệt',
  Closed:              'Đã đóng',
}

const _HISTORY_STATE_MAP: Record<string, Record<string, string>> = {
  'Incident Report':        INCIDENT_STATUS_LABEL,
  'IMM RCA Record':         RCA_STATUS_LABEL,
  'IMM CAPA Record':        CAPA_WORKFLOW_LABEL,
  'Asset Commissioning':    COMMISSIONING_STATE_LABELS,
  'PM Work Order':          PM_STATUS_LABEL,
  'Asset Repair':           CM_STATUS_LABEL,
  'IMM Asset Calibration':  CALIBRATION_STATUS_LABELS,
  'IMM Management Review':  MANAGEMENT_REVIEW_STATUS_LABEL,
}
export function historyStateLabel(refDoctype: string | undefined | null, v?: string | null): string {
  if (!v) return '—'
  const map = refDoctype ? _HISTORY_STATE_MAP[refDoctype] : undefined
  if (map && v in map) return map[v]
  return formatStatus(v)
}

export function formatStatusClass(v: string | undefined | null): string {
  if (!v) return 'bg-gray-100 text-gray-500'
  const classMaps: Array<Record<string, string>> = [
    CM_STATUS_CLASS, PM_STATUS_CLASS, PRIORITY_CLASS, RESULT_CLASS,
    LIFECYCLE_STATUS_CLASS, CALIBRATION_STATUS_CLASS, INCIDENT_SEVERITY_CLASS,
    CAPA_STATUS_CLASS,
  ]
  for (const map of classMaps) {
    if (v in map) return map[v]
  }
  return 'bg-gray-100 text-gray-600'
}

// ─── IMM-14 · Giải nhiệm thiết bị (Asset Decommission) — SSoT nhãn hiển thị ───
// Chỉ ĐỔI LỚP HIỂN THỊ; VALUE gửi BE (disposal_method / workflow_state) GIỮ NGUYÊN
// (LL-FE-52/53 — display layer only). disposal_method: dịch phần EN lẫn trong enum
// DocType (Donation/Trade-in) sang tiếng Việt, GIỮ phần đã VN (Huỷ, Lưu trữ).
export const DISPOSAL_METHOD_LABEL: Record<string, string> = {
  'Huỷ': 'Huỷ',
  'Điều chuyển/Donation': 'Điều chuyển/Hiến tặng',
  'Bán/Trade-in': 'Bán/Thu cũ đổi mới',
  'Lưu trữ': 'Lưu trữ',
}
export function disposalMethodLabel(v?: string | null): string {
  if (!v) return '—'
  return DISPOSAL_METHOD_LABEL[v] ?? v
}

// Trạng thái hồ sơ xử lý tài sản (P1-E4, 15 trạng thái — khớp DecomState BE byte-by-byte).
// Value giữ nguyên tiếng Anh (workflow_state); chỉ đổi lớp hiển thị.
export const DECOMMISSION_STATE_LABEL: Record<string, string> = {
  Draft: 'Nháp đề nghị',
  'Technical Assessment': 'Đánh giá kỹ thuật',
  'Committee Review': 'Hội đồng xem xét',
  'Proposal Submitted': 'Đã gửi hồ sơ đề nghị',
  'Awaiting Superior Decision': 'Chờ cấp trên quyết định',
  Decided: 'Đã có quyết định',
  Approved: 'Đã duyệt nội bộ',
  Executing: 'Đang thực hiện',
  'Radiation Clearance': 'Chờ xác nhận an toàn bức xạ',
  Executed: 'Đã thực hiện',
  'Written Off': 'Đã ghi giảm',
  Completed: 'Hoàn tất',
  Rejected: 'Không chấp thuận',
  Withdrawn: 'Đã rút',
  Cancelled: 'Đã hủy',
}
export const DECOMMISSION_STATE_CLASS: Record<string, string> = {
  Draft: 'bg-slate-100 text-slate-700',
  'Technical Assessment': 'bg-amber-100 text-amber-700',
  'Committee Review': 'bg-amber-100 text-amber-700',
  'Proposal Submitted': 'bg-sky-100 text-sky-700',
  'Awaiting Superior Decision': 'bg-sky-100 text-sky-700',
  Decided: 'bg-emerald-100 text-emerald-700',
  Approved: 'bg-emerald-100 text-emerald-700',
  Executing: 'bg-blue-100 text-blue-700',
  'Radiation Clearance': 'bg-orange-100 text-orange-700',
  Executed: 'bg-blue-100 text-blue-700',
  'Written Off': 'bg-indigo-100 text-indigo-700',
  Completed: 'bg-gray-200 text-gray-700',
  Rejected: 'bg-red-100 text-red-700',
  Withdrawn: 'bg-gray-100 text-gray-500',
  Cancelled: 'bg-red-100 text-red-700',
}
/** Thứ tự hiển thị bộ lọc trạng thái (theo tiến trình hồ sơ). */
export const DECOMMISSION_STATE_ORDER = Object.keys(DECOMMISSION_STATE_LABEL)

/** Mốc quá hạn BE trả trong `overdue[]` (BR-14-37). */
export const DISPOSAL_OVERDUE_LABEL: Record<string, string> = {
  decision: 'Quá hạn quyết định',
  execution: 'Quá hạn thực hiện',
  writeoff: 'Quá hạn ghi giảm',
}
export function disposalOverdueLabel(v: string): string {
  return DISPOSAL_OVERDUE_LABEL[v] ?? v
}

/** Hình thức xử lý (disposal_type) — value đã tiếng Việt ⇒ nhãn = value. */
export const DISPOSAL_TYPE_OPTIONS = [
  'Thanh lý', 'Tiêu hủy', 'Bán', 'Điều chuyển', 'Chuyển giao nguồn bức xạ',
] as const

export function decommissionStateLabel(v?: string | null): string {
  if (!v) return '—'
  return DECOMMISSION_STATE_LABEL[v] ?? v
}
export function decommissionStateClass(v?: string | null): string {
  if (!v) return 'bg-gray-100 text-gray-500'
  return DECOMMISSION_STATE_CLASS[v] ?? 'bg-gray-100 text-gray-600'
}

// ─── IMM-03 · Phân nhóm TBYT theo TT 57/2025/TT-BYT (BR-03-TT57) ─────────────
// Value = `options` DocType `IMM Procurement Item` (đã là tiếng Việt ⇒ nhãn = value).
export const TT57_GROUP_OPTIONS = [
  'Nhóm 1', 'Nhóm 2', 'Nhóm 3', 'Nhóm 4', 'Nhóm 5', 'Nhóm 6', 'Không phân nhóm',
] as const
export const TT57_EVIDENCE_OPTIONS = [
  'Chứng nhận hợp chuẩn', 'Kết quả đánh giá sự phù hợp', 'Tài liệu của chủ sở hữu',
] as const
export const PROCUREMENT_CONTRACT_MODEL_OPTIONS = [
  'Mua đứt', 'Đặt thiết bị', 'Hợp đồng theo khối lượng dịch vụ', 'Thuê',
] as const
export const TT57_UNGROUPED = 'Không phân nhóm'
/**
 * Loại tài liệu chứng minh chấp nhận theo nhóm — GỢI Ý hiển thị, mirror
 * `services/imm03._TT57_EVIDENCE_BY_GROUP`. BE `validate_decision` là chốt chặn.
 */
export const TT57_EVIDENCE_BY_GROUP: Readonly<Record<string, readonly string[]>> = {
  'Nhóm 1': ['Chứng nhận hợp chuẩn'],
  'Nhóm 2': ['Chứng nhận hợp chuẩn'],
  'Nhóm 3': ['Chứng nhận hợp chuẩn', 'Kết quả đánh giá sự phù hợp'],
  'Nhóm 4': ['Chứng nhận hợp chuẩn', 'Kết quả đánh giá sự phù hợp'],
  'Nhóm 5': TT57_EVIDENCE_OPTIONS,
  'Nhóm 6': TT57_EVIDENCE_OPTIONS,
}

// ─── IMM-11 P1-E2 · Kiểm định thiết bị (pháp lý) — 06 §P1-E2.4 ───────────────
// Trạng thái workflow là slug tiếng Anh ⇒ PHẢI qua nhãn; `result`, `inspection_type`,
// `inspection_status`, `regime` đã là tiếng Việt (nhãn = value) — chỉ cần màu badge.
export const INSPECTION_STATE_LABEL: Record<string, string> = {
  Planned: 'Kế hoạch',
  Scheduled: 'Đã đặt lịch',
  Performed: 'Đã có kết quả',
  Rejected: 'Bị trả lại',
  Verified: 'Đã xác nhận',
  Cancelled: 'Đã huỷ',
}
export const INSPECTION_STATE_CLASS: Record<string, string> = {
  Planned: 'bg-gray-100 text-gray-700',
  Scheduled: 'bg-blue-100 text-blue-700',
  Performed: 'bg-amber-100 text-amber-700',
  Rejected: 'bg-red-100 text-red-700',
  Verified: 'bg-green-100 text-green-700',
  Cancelled: 'bg-gray-200 text-gray-500',
}
export function inspectionStateLabel(v?: string | null): string {
  if (!v) return '—'
  return INSPECTION_STATE_LABEL[v] ?? v
}
export function inspectionStateClass(v?: string | null): string {
  return (v && INSPECTION_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
export const INSPECTION_TYPE_OPTIONS = ['Lần đầu', 'Định kỳ', 'Sau sửa chữa', 'Đột xuất'] as const
export const INSPECTION_RESULT_OPTIONS = ['Đạt', 'Không đạt'] as const
export const INSPECTION_REGIME_OPTIONS = [
  'TTBYT (TT05)', 'Bức xạ (NLNT)', 'Phương tiện đo (TT54)',
] as const
export const INSPECTION_DEADLINE_TYPE_OPTIONS = [
  'Trước khi đưa vào sử dụng', 'Trước ngày cố định',
] as const
export const INSPECTION_RESULT_CLASS: Record<string, string> = {
  'Đạt': 'bg-green-100 text-green-700',
  'Không đạt': 'bg-red-100 text-red-700',
}
export const ASSET_INSPECTION_STATUS_CLASS: Record<string, string> = {
  'Đạt': 'bg-green-100 text-green-700',
  'Chưa kiểm định': 'bg-amber-100 text-amber-700',
  'Quá hạn': 'bg-red-100 text-red-700',
  'Không đạt': 'bg-red-100 text-red-700',
  'Không áp dụng': 'bg-gray-100 text-gray-500',
}
export function inspectionResultClass(v?: string | null): string {
  return (v && INSPECTION_RESULT_CLASS[v]) || 'bg-gray-100 text-gray-500'
}
export function assetInspectionStatusClass(v?: string | null): string {
  return (v && ASSET_INSPECTION_STATUS_CLASS[v]) || 'bg-gray-100 text-gray-500'
}

// ─── IMM-01 · Tiêu chuẩn định mức TT 10/2026/TT-BYT (P1-E5) ──────────────────
// Key = `workflow_state` của «IMM-01 Equipment Norm Workflow» (KHÔNG dùng STATUS_MAP
// chung: «Issued» ở đó là «Đã xuất kho» của kho vật tư).
export const NORM_STATE_LABEL: Readonly<Record<string, string>> = {
  Draft: 'Nháp',
  'Pending Approval': 'Chờ ban hành',
  Issued: 'Đã ban hành',
  Published: 'Đã công khai',
  Superseded: 'Đã bị thay thế',
  Expired: 'Hết hiệu lực',
}
const NORM_STATE_CLASS: Readonly<Record<string, string>> = {
  Draft: 'bg-gray-100 text-gray-700',
  'Pending Approval': 'bg-amber-100 text-amber-800',
  Issued: 'bg-emerald-100 text-emerald-800',
  Published: 'bg-sky-100 text-sky-800',
  Superseded: 'bg-slate-200 text-slate-700',
  Expired: 'bg-red-100 text-red-700',
}
export function normStateLabel(v?: string | null): string {
  return v ? (NORM_STATE_LABEL[v] ?? v) : '—'
}
export function normStateClass(v?: string | null): string {
  return (v && NORM_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
/** Phạm vi dòng định mức (BR-01-18). */
export function normScopeLabel(v?: string | null): string {
  return v === 'department' ? 'Theo khoa' : v === 'hospital' ? 'Toàn viện' : '—'
}

// ─── IMM-03 · Hợp đồng đặt, mượn, thuê thiết bị (P1-E6b) ──────────────────────
// Key = `workflow_state` của «IMM-03 Placed Agreement Workflow» (services/imm03_placed.py
// PEAState). Loại hợp đồng / trách nhiệm / dòng thiết bị: value BE đã là tiếng Việt.
export const PLACED_STATE_LABEL: Readonly<Record<string, string>> = {
  Draft: 'Nháp',
  'Pending Approval': 'Chờ duyệt',
  Active: 'Đang hiệu lực',
  Expiring: 'Sắp hết hạn',
  Expired: 'Đã hết hạn',
  Returned: 'Đã trả thiết bị',
  Transferred: 'Đã chuyển giao cho bệnh viện',
  Renewed: 'Đã gia hạn',
  Terminated: 'Đã chấm dứt',
}
const PLACED_STATE_CLASS: Readonly<Record<string, string>> = {
  Draft: 'bg-gray-100 text-gray-700',
  'Pending Approval': 'bg-amber-100 text-amber-800',
  Active: 'bg-emerald-100 text-emerald-800',
  Expiring: 'bg-orange-100 text-orange-800',
  Expired: 'bg-red-100 text-red-700',
  Returned: 'bg-slate-200 text-slate-700',
  Transferred: 'bg-sky-100 text-sky-800',
  Renewed: 'bg-slate-200 text-slate-700',
  Terminated: 'bg-red-100 text-red-700',
}
export function placedStateLabel(v?: string | null): string {
  return v ? (PLACED_STATE_LABEL[v] ?? v) : '—'
}
export function placedStateClass(v?: string | null): string {
  return (v && PLACED_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
/** Options select — value = chuỗi BE (DocType Select), nhãn giống value. */
export const PLACED_AGREEMENT_TYPES = [
  'Đặt máy theo hợp đồng hóa chất, vật tư', 'Hợp đồng theo khối lượng dịch vụ',
  'Mượn', 'Thuê', 'Liên doanh, liên kết',
] as const
export const PLACED_SERVICE_VOLUME_TYPE = 'Hợp đồng theo khối lượng dịch vụ'
export const PLACED_JOINT_VENTURE_TYPE = 'Liên doanh, liên kết'
export const PLACED_RESPONSIBILITIES = ['Nhà cung cấp', 'Bệnh viện', 'Chia sẻ'] as const
export const PLACED_END_OF_TERM = ['Trả lại', 'Chuyển giao cho bệnh viện', 'Gia hạn'] as const
/** Chủ sở hữu tài sản (AC Asset.ownership). */
export const OWNERSHIP_THIRD_PARTY = 'Đặt, mượn, thuê của bên thứ ba'
// ── P1-E8 — IMM-10 Thu hồi thiết bị (docs/imm-10 §P1-E8) ─────────────────────
/** P1-E8 #23 — mức độ thu hồi (khớp Select `IMM Recall Notice.recall_level` / BE `RecallLevel`). */
export const RECALL_LEVELS: readonly string[] = [
  'Cấp 1 - Nguy cơ nghiêm trọng',
  'Cấp 2 - Nguy cơ trung bình',
  'Cấp 3 - Nguy cơ thấp',
  'Khác',
] as const

export const RECALL_STATE_LABEL: Record<string, string> = {
  Draft: 'Nháp',
  'Under Review': 'Chờ duyệt phạm vi',
  Active: 'Đang hiệu lực',
  Reporting: 'Đang lập báo cáo',
  Closed: 'Đã đóng',
  'Not Applicable': 'Không áp dụng',
}
export const RECALL_STATE_CLASS: Record<string, string> = {
  Draft: 'bg-gray-100 text-gray-700',
  'Under Review': 'bg-amber-100 text-amber-700',
  Active: 'bg-red-100 text-red-700',
  Reporting: 'bg-blue-100 text-blue-700',
  Closed: 'bg-green-100 text-green-700',
  'Not Applicable': 'bg-gray-100 text-gray-600',
}
export function recallStateLabel(v?: string | null): string {
  if (!v) return '—'
  return RECALL_STATE_LABEL[v] ?? v
}
export function recallStateClass(v?: string | null): string {
  return (v && RECALL_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
export const RECALL_SOURCE_LABEL: Record<string, string> = {
  Manufacturer: 'Nhà sản xuất',
  FDA: 'FDA (Hoa Kỳ)',
  MOH: 'Bộ Y tế',
  Other: 'Khác',
  'Chủ sở hữu số lưu hành': 'Chủ sở hữu số lưu hành',
  'Cơ quan quản lý nước ngoài': 'Cơ quan quản lý nước ngoài',
}
export function recallSourceLabel(v?: string | null): string {
  if (!v) return '—'
  return RECALL_SOURCE_LABEL[v] ?? v
}
export const RECALL_SEVERITY_LABEL: Record<string, string> = {
  'Class I': 'Loại I — nguy cơ nghiêm trọng',
  'Class II': 'Loại II — nguy cơ trung bình',
  'Class III': 'Loại III — nguy cơ thấp',
}
export const RECALL_NOTICE_TYPE_OPTIONS = [
  'Thu hồi', 'Cảnh báo an toàn (FSN)', 'Khắc phục tại chỗ', 'Tạm ngừng sử dụng',
] as const
export const RECALL_REQUIRED_ACTION_OPTIONS = [
  'Ngừng sử dụng và trả lại', 'Cách ly chờ khắc phục', 'Khắc phục tại chỗ',
  'Tiếp tục sử dụng có lưu ý', 'Kiểm tra và báo cáo',
] as const
/** Hai hành động tự khoá thiết bị khi kích hoạt (BR-10-12) — mirror BE `BLOCKING_ACTIONS`. */
export const RECALL_BLOCKING_ACTIONS = ['Ngừng sử dụng và trả lại', 'Cách ly chờ khắc phục'] as const
export const RECALL_ACTION_STATUS_OPTIONS = [
  'Chờ xử lý', 'Đã cách ly', 'Đang khắc phục',
  'Đã khắc phục', 'Đã trả lại', 'Không bị ảnh hưởng (đã kiểm tra)',
] as const
/** Thứ tự trạng thái dòng — chỉ tiến, không lùi (mirror BE `_STATUS_RANK`). */
export const RECALL_ACTION_STATUS_RANK: Record<string, number> = {
  'Chờ xử lý': 0, 'Đã cách ly': 1, 'Đang khắc phục': 2,
  'Đã khắc phục': 3, 'Đã trả lại': 3, 'Không bị ảnh hưởng (đã kiểm tra)': 3,
}
/** Trạng thái đóng mở khoá thiết bị — bắt buộc bằng chứng (BR-10-13). */
export const RECALL_CLEARING_STATUSES = ['Đã khắc phục', 'Không bị ảnh hưởng (đã kiểm tra)'] as const
export const RECALL_ACTION_STATUS_CLASS: Record<string, string> = {
  'Chờ xử lý': 'bg-amber-100 text-amber-700',
  'Đã cách ly': 'bg-red-100 text-red-700',
  'Đang khắc phục': 'bg-blue-100 text-blue-700',
  'Đã khắc phục': 'bg-green-100 text-green-700',
  'Đã trả lại': 'bg-gray-100 text-gray-700',
  'Không bị ảnh hưởng (đã kiểm tra)': 'bg-green-50 text-green-700',
}
export function recallActionStatusClass(v?: string | null): string {
  return (v && RECALL_ACTION_STATUS_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
export const RECALL_DEADLINE_STATUS_CLASS: Record<string, string> = {
  'Trong hạn': 'text-gray-600',
  'Đúng hạn': 'text-green-700',
  'Trễ hạn': 'text-amber-700',
  'Quá hạn': 'text-red-700 font-semibold',
}

// ─── IMM-05 · Kiểm kê thiết bị + hồ sơ tài sản bị mất (P1-E3, docs/imm-05/06 §P1-E3.5) ─────
// Key = `workflow_state` của «IMM-05 Stocktake Workflow» / «IMM-05 Asset Loss Case Workflow»
// (services/imm05_stocktake.py STKState/ALCState). Giá trị Select (loại phiên, kết quả quét,
// chênh lệch, hướng xử lý, tình trạng) BE đã là tiếng Việt — hiển thị nguyên văn.
export const STOCKTAKE_STATE_LABEL: Readonly<Record<string, string>> = {
  Draft: 'Nháp',
  Approved: 'Đã duyệt kế hoạch',
  'In Progress': 'Đang kiểm kê',
  Reconciling: 'Đang đối chiếu',
  Closed: 'Đã đóng',
  Cancelled: 'Đã huỷ',
}
const STOCKTAKE_STATE_CLASS: Readonly<Record<string, string>> = {
  Draft: 'bg-gray-100 text-gray-700',
  Approved: 'bg-sky-100 text-sky-800',
  'In Progress': 'bg-emerald-100 text-emerald-800',
  Reconciling: 'bg-amber-100 text-amber-800',
  Closed: 'bg-slate-200 text-slate-700',
  Cancelled: 'bg-red-100 text-red-700',
}
export function stocktakeStateLabel(v?: string | null): string {
  return v ? (STOCKTAKE_STATE_LABEL[v] ?? v) : '—'
}
export function stocktakeStateClass(v?: string | null): string {
  return (v && STOCKTAKE_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
export const LOSS_CASE_STATE_LABEL: Readonly<Record<string, string>> = {
  Draft: 'Nháp',
  Investigating: 'Đang điều tra',
  'Submitted to Authority': 'Đã trình cấp có thẩm quyền',
  Decided: 'Đã có quyết định',
  'Written Off': 'Đã ghi giảm',
  Found: 'Đã tìm thấy',
}
const LOSS_CASE_STATE_CLASS: Readonly<Record<string, string>> = {
  Draft: 'bg-gray-100 text-gray-700',
  Investigating: 'bg-amber-100 text-amber-800',
  'Submitted to Authority': 'bg-sky-100 text-sky-800',
  Decided: 'bg-teal-100 text-teal-800',
  'Written Off': 'bg-slate-200 text-slate-700',
  Found: 'bg-emerald-100 text-emerald-800',
}
export function lossCaseStateLabel(v?: string | null): string {
  return v ? (LOSS_CASE_STATE_LABEL[v] ?? v) : '—'
}
export function lossCaseStateClass(v?: string | null): string {
  return (v && LOSS_CASE_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
/** Options Select — value = chuỗi DocType (đã là tiếng Việt). */
export const STOCKTAKE_TYPES = ['Định kỳ năm', 'Đột xuất', 'Bàn giao', 'Theo yêu cầu kiểm toán'] as const
export const STOCKTAKE_COMMITTEE_ROLES = [
  'Chủ tịch hội đồng', 'Thành viên hội đồng', 'Thư ký', 'Tổ kiểm kê', 'Kế toán tài sản',
] as const
export const STOCKTAKE_SCAN_STATUSES = ['Chưa kiểm', 'Có', 'Không tìm thấy', 'Thừa'] as const
export const STOCKTAKE_DISCREPANCY_TYPES = ['Thiếu', 'Thừa', 'Sai vị trí', 'Sai tình trạng'] as const
export const STOCKTAKE_CONDITIONS = [
  'Tốt', 'Hoạt động nhưng cần sửa', 'Hỏng', 'Không sử dụng', 'Chờ thanh lý',
] as const
export const LOSS_AUTHORITY_LEVELS = ['Đơn vị tự quyết', 'Cơ quan cấp trên', 'Bộ, UBND tỉnh'] as const
/** Màu nhãn chênh lệch (luôn kèm chữ — không phân biệt chỉ bằng màu). */
export function discrepancyClass(v?: string | null): string {
  if (!v || v === 'Không') return 'bg-gray-100 text-gray-600'
  if (v === 'Thiếu') return 'bg-red-100 text-red-700'
  if (v === 'Thừa') return 'bg-sky-100 text-sky-800'
  return 'bg-amber-100 text-amber-800'
}

// ─── IMM-04 · Tiếp nhận thiết bị tài trợ, viện trợ, tặng cho (P1-E7) ──────────
// Key = `workflow_state` của «IMM-04 Donation Offer Workflow» (services/donation.py
// `DonState`); nhãn = `_STATE_LABELS` BE (docs/imm-04/06 §P1-E7.5). Select khác
// (loại bên tặng, hình thức, tình trạng, kết luận, cách định giá): value BE đã là tiếng Việt.
export const DONATION_STATE_LABEL: Readonly<Record<string, string>> = {
  Received: 'Đã ghi nhận',
  'Technical Assessment': 'Đánh giá kỹ thuật',
  'Committee Review': 'Hội đồng xem xét',
  'Pending Decision': 'Chờ quyết định tiếp nhận',
  Accepted: 'Đã chấp nhận',
  'Received in Hospital': 'Đã bàn giao',
  Closed: 'Hoàn tất',
  Declined: 'Từ chối',
  Withdrawn: 'Bên tặng rút',
  Cancelled: 'Đã huỷ',
}
const DONATION_STATE_CLASS: Readonly<Record<string, string>> = {
  Received: 'bg-gray-100 text-gray-700',
  'Technical Assessment': 'bg-sky-100 text-sky-800',
  'Committee Review': 'bg-amber-100 text-amber-800',
  'Pending Decision': 'bg-orange-100 text-orange-800',
  Accepted: 'bg-emerald-100 text-emerald-800',
  'Received in Hospital': 'bg-teal-100 text-teal-800',
  Closed: 'bg-slate-200 text-slate-700',
  Declined: 'bg-red-100 text-red-700',
  Withdrawn: 'bg-slate-200 text-slate-700',
  Cancelled: 'bg-red-100 text-red-700',
}
export function donationStateLabel(v?: string | null): string {
  return v ? (DONATION_STATE_LABEL[v] ?? v) : '—'
}
export function donationStateClass(v?: string | null): string {
  return (v && DONATION_STATE_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
/** Options select — value = chuỗi BE (DocType `IMM Donation Offer` / `Item` Select). */
export const DONOR_TYPES = [
  'Tổ chức trong nước', 'Tổ chức nước ngoài', 'Cá nhân', 'Doanh nghiệp',
  'Nhà thầu (tặng kèm hợp đồng)',
] as const
export const DONOR_TYPE_FOREIGN = 'Tổ chức nước ngoài'
export const DONOR_TYPE_CONTRACTOR = 'Nhà thầu (tặng kèm hợp đồng)'
export const DONATION_FORMS = [
  'Tặng cho', 'Viện trợ không hoàn lại', 'Tài trợ theo chương trình, dự án',
] as const
export const DONATION_FORM_PROGRAM = 'Tài trợ theo chương trình, dự án'
export const DONATION_ITEM_CONDITIONS = ['Mới', 'Đã qua sử dụng'] as const
export const DONATION_CONDITION_USED = 'Đã qua sử dụng'
export const DONATION_ANSWERS = ['Đạt', 'Không đạt', 'Không áp dụng'] as const
export const DONATION_ANSWER_NA = 'Không áp dụng'
export const DONATION_ANSWER_FAIL = 'Không đạt'
export const DONATION_CONCLUSIONS = ['Chấp nhận', 'Chấp nhận có điều kiện', 'Từ chối'] as const
export const DONATION_CONCLUSION_ACCEPT = 'Chấp nhận'
export const DONATION_CONCLUSION_CONDITIONAL = 'Chấp nhận có điều kiện'
export const DONATION_CONCLUSION_DECLINE = 'Từ chối'
export const DONATION_VALUATION_METHODS = [
  'Giá trị ghi trên hồ sơ tặng', 'Giá thị trường tương đương', 'Thẩm định giá', 'Hội đồng đánh giá',
] as const
/** Cách định giá bắt buộc kèm tệp thẩm định / biên bản (services/donation.py `VALUATION_NEEDS_FILE`). */
export const DONATION_VALUATION_NEEDS_FILE: readonly string[] = ['Thẩm định giá', 'Hội đồng đánh giá']
export const DONATION_COST_TYPES = ['Vận chuyển', 'Lắp đặt', 'Đào tạo', 'Khác'] as const
/** 8 nhóm tiêu chí theo thứ tự hiển thị (services/donation.py `CRITERION_GROUPS`). */
export const DONATION_CRITERION_GROUPS = [
  'Nhu cầu và phù hợp với kế hoạch',
  'Chất lượng, an toàn và tình trạng thiết bị',
  'Pháp lý lưu hành',
  'Hạ tầng và điều kiện lắp đặt',
  'Vật tư tiêu hao và phụ tùng',
  'Tài liệu, đào tạo',
  'Bảo trì, hỗ trợ kỹ thuật',
  'Chi phí vận hành và xử lý cuối đời',
] as const
/** Nguồn phiếu nghiệm thu (`Asset Commissioning.source_type`, ADR-IMM04-E7-02). */
export const COMMISSIONING_SOURCE_PURCHASE = 'Mua sắm'
export const COMMISSIONING_SOURCE_DONATION = 'Tài trợ, viện trợ, tặng cho'
export const COMMISSIONING_SOURCES = [COMMISSIONING_SOURCE_PURCHASE, COMMISSIONING_SOURCE_DONATION] as const
export function commissioningSourceLabel(v?: string | null): string {
  return v === COMMISSIONING_SOURCE_DONATION ? 'Tài trợ' : 'Mua sắm'
}

// ─── P1-E5 · Tài chính tài sản (docs/imm-00/06 §P1-E5) ───────────────────────
// Loại chi phí / bên chịu chi phí: value BE đã là tiếng Việt (IMM Asset Cost Entry.cost_type,
// services/cost_ledger.py CostType). Trạng thái bút toán: key = IMM Accounting Posting.status.
export const COST_TYPES = [
  'Mua sắm', 'Lắp đặt, vận chuyển', 'Đào tạo', 'Bảo trì dự phòng', 'Sửa chữa',
  'Phụ tùng, vật tư', 'Hiệu chuẩn', 'Kiểm định', 'Hợp đồng dịch vụ',
  'Năng lượng, vận hành', 'Xử lý cuối đời', 'Thu từ thanh lý',
] as const
export const COST_BEARERS = ['Bệnh viện', 'Nhà cung cấp', 'Theo hợp đồng dịch vụ'] as const
export const POSTING_STATUS_LABEL: Readonly<Record<string, string>> = {
  Pending: 'Chờ tạo bút toán',
  Drafted: 'Đã tạo bút toán nháp',
  Submitted: 'Đã ghi sổ',
  Cancelled: 'Đã huỷ',
  Skipped: 'Bỏ qua',
  Failed: 'Lỗi',
}
const POSTING_STATUS_CLASS: Readonly<Record<string, string>> = {
  Pending: 'bg-amber-100 text-amber-800',
  Drafted: 'bg-sky-100 text-sky-800',
  Submitted: 'bg-emerald-100 text-emerald-800',
  Cancelled: 'bg-slate-200 text-slate-700',
  Skipped: 'bg-gray-100 text-gray-700',
  Failed: 'bg-red-100 text-red-700',
}
export function postingStatusLabel(v?: string | null): string {
  return v ? (POSTING_STATUS_LABEL[v] ?? v) : '—'
}
export function postingStatusClass(v?: string | null): string {
  return (v && POSTING_STATUS_CLASS[v]) || 'bg-gray-100 text-gray-600'
}
/** Nhãn loại chứng từ nguồn của dòng chi phí (mở chứng từ gốc). */
export const COST_SOURCE_LABEL: Readonly<Record<string, string>> = {
  'PM Work Order': 'Phiếu bảo trì định kỳ',
  'Asset Repair': 'Phiếu sửa chữa',
  'IMM Asset Calibration': 'Phiếu hiệu chuẩn',
  'IMM Asset Inspection': 'Phiếu kiểm định',
  'Asset Commissioning': 'Biên bản nghiệm thu',
  'IMM Asset Cost Entry': 'Nhập tay',
}
export function costSourceLabel(v?: string | null): string {
  return v ? (COST_SOURCE_LABEL[v] ?? v) : '—'
}

// ─── Người được khai hạn mức duyệt chi (đợt 5) — mã vai trò giữ nguyên, chỉ dịch nhãn ───
const APPROVER_ROLE_LABEL: Record<string, string> = {
  'Repair Manager': 'Trưởng xưởng kỹ thuật',
  'Needs Manager': 'Trưởng phòng VT-TTBYT',
  'Asset Accountant': 'Kế toán tài sản',
  'AssetCore Super Admin': 'Quản trị viên',
}
export function approverRoleLabel(role: string): string {
  return APPROVER_ROLE_LABEL[role] ?? role
}
