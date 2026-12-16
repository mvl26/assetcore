# 06 — Thiết kế Frontend (Frontend Design / UI-UX Guide)

| Mục | Giá trị |
|---|---|
| Module | IMM-11 — Hiệu chuẩn (Calibration) |
| Phạm vi | Per-module |
| Owner | FE Lead + Designer |
| Module accent | `cyan-600` |
| Cập nhật | 2026-05-18 |
| Trạng thái | ✅ Live — Vue components đã build |

---

## 1. Sitemap / Route map

Routes and component names are based on **actual Vue files** in `frontend/src/views/calibration/`.

> Path prefix thực tế là `/calibration/...` (xem `frontend/src/router/index.ts`). Module key `imm11` được map qua regex `/^\/calibration/` → `imm11` để chuyển sidebar.

| Route (actual) | Tên trang | Archetype | Role | Vue Component (actual filename) |
|---|---|---|---|---|
| `/calibration/dashboard` | Bảng điều khiển | Dashboard | All | `views/calibration/CalibrationDashboard.vue` |
| `/calibration` | Danh sách phiếu | List | All | `views/calibration/CalibrationListView.vue` |
| `/calibration/new` | Tạo phiếu mới | Form | Workshop Lead, Technician | `views/calibration/CalibrationCreateView.vue` |
| `/calibration/schedules` | Lịch hiệu chuẩn | List | Workshop Lead | `views/calibration/CalibrationScheduleListView.vue` |
| `/calibration/:id` | Chi tiết phiếu | Detail | All | `views/calibration/CalibrationDetailView.vue` |

> CAPA list/detail (CAPAListView/CAPADetailView) thuộc folder `views/incident/` và phục vụ IMM-12; IMM-11 hiển thị CAPA dạng panel/inline trong `CalibrationDetailView` (không có route CAPA riêng cho IMM-11).

---

## 2. Sidebar nav module

```ts
// frontend/src/constants/modules.ts — entry imm11
{
  id: 'imm11', code: 'IMM-11',
  label: 'Hiệu năng & Hiệu chuẩn',
  description: 'Inspection, calibration, certificate, fail/out-of-tolerance',
  icon: 'gauge',
  to: '/calibration/dashboard',
  roles: TECH_ROLES,
}
```

---

## 3. Thiết kế giao diện

### 3.a. UI Mockup (pre-build) ⚠️ Mockup only

#### Mockup 1: CalibrationDashboard

```
┌──────────────────────────────────────────────────────────────────┐
│  IMM-11 — Bảng điều khiển Hiệu chuẩn          Tháng 04/2026 [▼] │
├──────────────┬──────────────┬──────────────┬─────────────────────┤
│ Compliance   │ OOT Rate     │ CAPA Open    │ Avg Days Sent→Cert  │
│ Rate         │              │              │                     │
│  87.5%       │   4.2%       │     3        │    12 ngày          │
│  ████████▒   │   ▒          │  [!]         │  ←────────────→    │
├──────────────┴──────────────┴──────────────┴─────────────────────┤
│  Thiết bị đến hạn trong 30 ngày                  [Xem tất cả →] │
│  🔴 Overdue (2)                                                   │
│  • Máy thở Drager V500 [ACC-001] — Quá hạn 15 ngày [Tạo CAL]   │
│  🟡 Due Soon (5)                                                  │
│  • Máy đo SpO2 Masimo  [ACC-005] — Còn 7 ngày    [Tạo CAL]     │
├──────────────────────────────────────────────────────────────────┤
│  CAPA Đang Mở                                  [Xem tất cả →]   │
│  • CAPA-2026-00015 — ACC-008 — Lookback Pending  [QA Review]    │
└──────────────────────────────────────────────────────────────────┘
```

#### Mockup 2: CalibrationList

```
┌──────────────────────────────────────────────────────────────────┐
│  PHIẾU HIỆU CHUẨN                            [+ Tạo phiếu mới]  │
│  Trạng thái [Tất cả ▼] · Loại [Tất cả ▼] · Thiết bị [...] 🔍   │
│  ──────────────────────────────────────────────────────────────  │
│  Mã phiếu      Thiết bị             Loại      Trạng thái  Hạn   │
│  ──────────────────────────────────────────────────────────────  │
│  CAL-2026-001  Sysmex XN-1000       External  📅 Đã lên lịch    │
│  CAL-2026-002  Máy thở Drager       External  🚚 Tại Lab  20/04 │
│  CAL-2026-003  ECG Nihon Kohden     In-House  ⚙️ Đang đo  —     │
│  CAL-2026-004  Monitor BP Mindray   External  ✅ Đạt      24/04 │
│  ──────────────────────────────────────────────────────────────  │
│  Hiển thị 1–20 / 145                          [Trước 1 2 Sau]   │
└──────────────────────────────────────────────────────────────────┘
```

#### Mockup 3: CalibrationForm (create/edit)

```
┌──────────────────────────────────────────────────────────────────┐
│ [← Quay lại]  Phiếu Hiệu chuẩn  CAL-2026-00001  [📅 Đã lên lịch]│
│                                                [Lưu]  [Submit]  │
├──────────────────────────────────────────────────────────────────┤
│ SECTION 1: Thông tin chung                                       │
│  Thiết bị *          [Sysmex XN-1000 🔍]  Model: IMM-MDL-001    │
│  Loại hiệu chuẩn *   ( ) External  (•) In-House                 │
│  KTV thực hiện *     [Nguyễn Văn A 🔍]                           │
│  Ngày đến hạn        [2026-05-01] (read-only)                    │
├──────────────────────────────────────────────────────────────────┤
│ SECTION 2: Lab (chỉ hiện khi External)                           │
│  Tổ chức kiểm định * [Trung tâm Đo lường 3 🔍]                   │
│  Số công nhận ISO *  [VLAS-T-028]                                │
│  Ngày gửi            [2026-04-20] 📅                             │
│  Ngày cấp chứng chỉ *[2026-04-24] 📅                             │
│  Upload Certificate * [📄 Drag & Drop PDF]                       │
├──────────────────────────────────────────────────────────────────┤
│ SECTION 3: Kết quả đo lường                                      │
│  Tham số   ĐV    Danh định  Tol(+) Tol(-) Đo được    Kết quả   │
│  WBC Count 10³/µ 7.5        ±3%    ±3%    [7.6]      ✅ Đạt    │
│  HGB       g/dL  14.0       ±3%    ±3%    [14.8]     ❌ Không đạt│
│  [+ Thêm tham số]                 Kết quả tổng: ❌ KHÔNG ĐẠT     │
└──────────────────────────────────────────────────────────────────┘
```

#### Mockup 4: Submit Confirmation (Fail path)

```
┌──────────────────────────────────────────────────────────────────┐
│  ⚠️  CẢNH BÁO — Kết quả KHÔNG ĐẠT                               │
│                                                                  │
│  1/3 tham số NGOÀI DUNG SAI: HGB (đo 14.8, danh định 14.0 ±3%) │
│                                                                  │
│  Khi Submit:                                                     │
│  • Thiết bị → "Ngưng sử dụng"                                   │
│  • CAPA Record được tạo tự động                                  │
│  • Lookback assessment cho 3 thiết bị cùng model                │
│  • Thông báo gửi QA Officer và Trưởng phòng                     │
│                                                                  │
│  ☐ Tôi xác nhận hành động này                                   │
│                        [Hủy bỏ]  [Xác nhận Submit →]           │
└──────────────────────────────────────────────────────────────────┘
```

---

### 3.c. Trang chi tiết theo archetype

#### 3.1. Dashboard (`/calibration/`)

| Filter / KPI | Type | Default |
|---|---|---|
| Kỳ báo cáo | DateRange | Tháng hiện tại |
| Compliance Rate | KPI card | % với progress bar |
| OOT Rate | KPI card | % (danger nếu > 5%) |
| CAPA Open | KPI card | Count với warning icon |
| Thiết bị quá hạn | List | Sort by days_overdue DESC |

**API gọi:** `get_calibration_dashboard` + `get_due_calibrations` — cache TTL 5 phút.

**State:**
- Loading: Skeleton 4 KPI card + skeleton list
- Empty: "Chưa có dữ liệu hiệu chuẩn — bắt đầu bằng cách tạo phiếu đầu tiên"

#### 3.2. List (`/calibration/list`)

| Filter | Type | Default |
|---|---|---|
| Trạng thái | MultiSelect | Tất cả |
| Loại | Select | Tất cả |
| Thiết bị | LinkSearch | — |
| Khoảng thời gian | DateRange | 30 ngày |

**Columns:** Mã phiếu · Thiết bị (tên + mã) · Loại · Trạng thái badge · KTV · Hạn · Kết quả

#### 3.3. Detail (`/calibration/:id`) — Workflow stepper + action buttons (SINGLE SOURCE cho FE)

State machine BE thật (khớp `imm_11_calibration_workflow.json`). 8 state:
`Scheduled / In Progress / Sent to Lab / Certificate Received / Passed / Failed / Conditionally Passed / Cancelled`. KHÔNG có state "Submitted" (mockup HTML cũ sai — bỏ).

Hai luồng: **In-House** (`Scheduled → In Progress → Passed/Failed/Conditionally Passed`) và **External/Lab** (`Scheduled → Sent to Lab → Certificate Received → Passed/Failed/Conditionally Passed` qua phê duyệt).

| Status hiện tại | Nút hiển thị (label VN) | Action API | Transition | Role allowed |
|---|---|---|---|---|
| Scheduled | "Bắt đầu hiệu chuẩn" | `submit_calibration`/update | Scheduled → In Progress | Calibration User |
| Scheduled | "Gửi phòng hiệu chuẩn" | `send_to_lab` | Scheduled → Sent to Lab | Calibration User |
| Scheduled | "Hủy lịch" | `cancel_calibration` | Scheduled → Cancelled | System Manager |
| In Progress | "Đạt" | `submit_calibration(result=Passed)` | In Progress → Passed | Calibration User |
| In Progress | "Không đạt → sinh CAPA" | `submit_calibration(result=Failed)` | In Progress → Failed | Calibration User |
| In Progress | "Đạt có điều kiện" | `submit_calibration(result=Conditionally Passed)` | In Progress → Conditionally Passed | Calibration User |
| In Progress | "Hủy hiệu chuẩn" | `cancel_calibration` | In Progress → Cancelled | System Manager |
| Sent to Lab | "Nhận chứng chỉ" | `receive_certificate` | Sent to Lab → Certificate Received | Calibration User |
| Certificate Received | "Phê duyệt đạt / không đạt / có điều kiện" | (workflow approve) | Certificate Received → Passed/Failed/Conditionally Passed | System Manager |
| Failed | "CAPA hoàn tất → chuyển có điều kiện" | (workflow) | Failed → Conditionally Passed | Compliance Manager / System Manager |

> BR-11-02: `Failed` → tự sinh CM Work Order (IMM-09) + lookback. Nút "Không đạt" phải cảnh báo trước khi commit.

#### 3.3-bis. Persist bảng đo qua `save()` — child-diff `measurements` (BR-11-16 · data-loss fix)

> **Bối cảnh:** `CalibrationDetailView.save()` (`frontend/src/views/calibration/CalibrationDetailView.vue:249-252`) đã gọi `updateCalibration(props.id, form.value)` với `form.value.measurements` (mảng dòng đo KTV nhập). Trước fix BE, mảng này bị `_UPDATE_ALLOWED` strip → mất dữ liệu. Sau BR-11-16 (§04 §4.1.10), BE nhận `measurements` theo replace-set + server-compute `pass_fail`.

**Contract FE (khi BE BR-11-16 đã live):**
- **Gửi**: `save()` gửi `measurements` = mảng dòng lưới với 6 field input `{parameter_name, unit, nominal_value, tolerance_positive, tolerance_negative, measured_value}`. KHÔNG cần gửi `pass_fail`/`out_of_tolerance` (server tính; nếu có gửi → server strip). KHÔNG cần `client_request_id` (replace-set idempotent).
- **Re-fetch BẮT BUỘC sau Lưu**: `updateCalibration` trả `{name, status}` (KHÔNG có measurements/pass_fail). FE PHẢI invalidate + re-fetch `getCalibration(id)` sau `save()` để render `pass_fail`/`out_of_tolerance` **server-computed** (SSoT). KHÔNG hiển thị verdict từ `computeResult(m)` client như kết-quả-đã-lưu.
- **`computeResult(m)` (`:298`) = PREVIEW client-side ONLY** — chỉ tô màu/gợi ý lúc gõ; KHÔNG phải nguồn sự thật. Sau reload, cột "Kết quả" đọc `m.pass_fail` từ server (đã có nhánh `v-if="m.pass_fail"` @`:475`); server thắng preview.
- **Gate lưới nhập**: `canEnterResults` (`:91`) gate theo `!isSubmitted` + cap `calibration.write`. Khớp guard BE: measurements editable ⟺ `docstatus==0` ∧ `status ∈ ACTIVE_STATUSES`. Phiếu đã submit / draft Cancelled → lưới read-only; nếu FE lỡ gửi → BE trả `IMM11_ALREADY_SUBMITTED` / `IMM11_MEASUREMENTS_NOT_EDITABLE` (toast qua notification contract).

**Acceptance FE (guard test `CalibrationDetailView` — vitest):** nhập 2 dòng → `save()` → (mock `updateCalibration` resolve + re-fetch `getCalibration` trả 2 dòng server pass_fail) → render đúng **2 dòng** với `pass_fail` từ server (KHÔNG mất dòng, KHÔNG dùng `computeResult` làm verdict cuối). Dùng **real store**, KHÔNG mock trả tay bỏ qua re-fetch.

#### 3.3-ter. Nút «Dời lịch hiệu chuẩn» — server-driven, 0 nút chết (BR-11-19 · AC-CR-86)

> **Bối cảnh:** trước CR, ngày hẹn (`scheduled_date`) không sửa được ở đâu cả — `updateCalibration` **nuốt im lặng** khoá đó. Người dùng phải hủy phiếu rồi tạo lại ⇒ hồ sơ NĐ98 đầy phiếu `Cancelled` rác. Nay có op riêng `reschedule_calibration` (05 §2 #13).

**Nguồn sự thật gating — 1 và chỉ 1:**

```ts
// frontend/src/constants/calibration.ts  (MỚI — hằng dùng chung, KHÔNG rải trong template)
/** Trạng thái CHO PHÉP dời lịch — mirror services/imm11.py::RESCHEDULE_CAL_STATES.
 *  CHỈ dùng làm FALLBACK khi server chưa phát cờ `can_reschedule` (server cũ).  */
export const RESCHEDULE_CAL_STATES = ['Scheduled', 'In Progress'] as const
```

```ts
// CalibrationDetailView.vue — 1 computed DUY NHẤT, đặt cạnh canSendToLab/canCancel (:83-:96)
const canReschedule = computed(() => {
  const flag = form.value.can_reschedule            // cờ SERVER (ADR-IMM11-13) — ưu tiên
  if (typeof flag === 'boolean') return flag
  return canExecuteCal.value && !isSubmitted.value  // fallback server-cũ
    && RESCHEDULE_CAL_STATES.includes(form.value.status as never)
})
```

| Điều | Quy tắc |
|---|---|
| Vị trí nút | Cụm hành động phiếu, cạnh «Hủy phiếu». `data-testid="cta-reschedule-cal"` |
| Nhãn | **«Dời lịch hiệu chuẩn»** (VI đầy đủ — LL-FE-53) |
| Điều kiện render | `v-if="canReschedule"` — **KHÔNG** `status === 'Scheduled'` rải rác trong template |
| Modal | 2 ô: **Ngày hẹn mới** (`type="date"`, `min = today`) + **Lý do dời lịch** (textarea, hint "tối thiểu 5 ký tự"). Nút xác nhận `disabled` khi 1 trong 2 ô rỗng — nhưng **KHÔNG** thay thế validate server |
| Sau thành công | Toast `IMM11_RESCHEDULE_SUCCESS` + **re-fetch `getCalibration(id)`** (ngày mới + `amendment_reason` mới + `can_reschedule` mới đến từ server, KHÔNG patch cục bộ) |
| Lỗi in-envelope | Hiện **nguyên văn** thông điệp VI của server (`notify.fromError(store.lastApiError)`), KHÔNG phơi `code`/`message_code`/HTTP number cho người dùng |
| Lỗi field-level | `fields.reason` / `fields.new_date` → neo câu VI **ngay dưới đúng ô** trong modal (khuôn AC-CR-83), không chỉ bung dải đỏ trên đầu |
| 403 in-envelope | Hiện message, **KHÔNG logout**, KHÔNG điều hướng (đây là cap-403 in-handler, không phải phiên hết hạn) |

**Ô ngày hẹn ở form Lưu phiếu:** `scheduled_date` là **read-only** trên form chính. Nếu người dùng vẫn gửi (client cũ), server trả `IMM11_SCHEDULED_DATE_READONLY` + `fields.scheduled_date` ⇒ FE neo câu "Dùng chức năng «Dời lịch hiệu chuẩn»…" ngay dưới ô ngày. **Không** tự ý strip khoá ở client để "cho êm" — sẽ tái tạo đúng lỗi nuốt-im-lặng ở phía FE.

**Acceptance FE (vitest render test — `calibrationDetailRescheduleCta.test.ts`):**

| ID | Test |
|---|---|
| TC-FE-11-RS-01 | phiếu `Scheduled` + cap `calibration.write` (server trả `can_reschedule: true`) ⇒ DOM **CÓ** `[data-testid="cta-reschedule-cal"]` |
| TC-FE-11-RS-02 | phiếu `Passed` (`can_reschedule: false`) ⇒ DOM **VẮNG** nút |
| TC-FE-11-RS-03 | phiếu `Cancelled` (`can_reschedule: false`) ⇒ DOM **VẮNG** nút |
| TC-FE-11-RS-04 | server **KHÔNG** trả khoá `can_reschedule` (server cũ) + `status='Scheduled'` + có cap ⇒ nút **CÓ** (fallback hằng); `status='Sent to Lab'` ⇒ **VẮNG** |
| TC-FE-11-RS-05 | mock lỗi 422 `fields={'reason': 'Nhập lý do dời lịch (tối thiểu 5 ký tự).'}` ⇒ câu đó render **trong modal, dưới ô lý do**; DOM **KHÔNG** chứa `IMM11-RESCHEDULE-REASON-REQUIRED` / `422` / `VALIDATION` |
| TC-FE-11-RS-06 | grep-guard: `CalibrationDetailView.vue` **KHÔNG** chứa chuỗi `status === 'Scheduled'` (chống hardcode rải rác quay lại) |

---

## 4. Component custom của module

| Component | Mục đích | Props |
|---|---|---|
| `MeasurementTable` | Nhập kết quả đo với tolerance indicator realtime | `measurements, readonly, showTolerance` |
| `CertificateUploader` | PDF upload + preview inline | `modelValue, acceptTypes, maxSizeMB` |
| `LookbackPanel` | Hiển thị assets cùng model khi Fail + action Cleared/Action Required | `capaName, lookbackAssets` |
| `CalibrationStatusBadge` | Badge màu trạng thái CAL | `status: CalibrationStatus` |
| `ComplianceKPICard` | Card KPI compliance rate, OOT rate | `title, value, target, unit` |
| `CalibrationTimeline` | Timeline lịch sử cal của 1 asset | `assetName` |
| `components/asset/AssetInspectionPanel` *(#8, P1-E2)* | Khối «Kiểm định pháp lý» trên `AssetDetailView` (tab thông tin): trạng thái (`assetInspectionStatusClass`), cảnh báo đỏ/vàng **do server tính** (`warning` của I-07 `get_asset_inspection_status`) + lý do khoá, hạn theo lộ trình, hạn tiếp theo, link phiếu đang mở / lịch sử `/inspection?asset=`. Tự ẩn khi thiết bị không thuộc danh mục phải kiểm định; lỗi ⇒ thông báo + «Thử lại». Nút «In sổ theo dõi kiểm định» (#19, cần `inspection.read`) mở `ReportPrintModal` | `asset` |

> **#8 (P1-E2) — `DeviceModelFormView`**: thêm ô chọn «Loại thiết bị phải kiểm định» (`inspection_regulation` → `IMM Inspection Regulation`, nạp từ I-08 `list_regulations` khi có `inspection.read`; thiếu quyền ⇒ chỉ đọc). Không điền chu kỳ kiểm định cho 6 loại thiết bị — chờ Bộ Y tế ban hành.

> **Round 18 — CR-WF-11-CAL — 0 đổi FE (BE-only lockstep).** Fix desync `workflow_state ⇄ status` (`04_Backend_Design.md §3.2` + ADR-IMM11-06) là BE-only. `CalibrationDetailView` gate nút workflow theo `allowed_transitions` (status-keyed `_CAL_VALID_TRANSITIONS` server-driven CTA, §3.1) + `calibrationButtonGating` — **KHÔNG đọc `workflow_state`** (verified `grep workflow_state frontend/src/…calibration = none`). `workflow_state` chỉ phục vụ desk workflow-engine (admin/QTV). ⇒ contract FE + component KHÔNG đổi.

---

## 5. Pinia store

**File:** `frontend/src/stores/imm11.ts` ✅ LIVE

**Actual state (useImm11Store):**
- `calibrations: AssetCalibration[]`
- `pagination: { total, page, page_size, total_pages }`
- `loading: boolean`
- `error: string | null`
- `schedules: CalibrationSchedule[]`
- `schedulesLoading: boolean`
- `kpis: CalibrationKpis | null`
- `kpisLoading: boolean`
- `dueItems: DueCalibrationItem[]`

**Actual actions:** `fetchList(params)`, `fetchSchedules(filters)`, `fetchKpis(year?, month?)`, `fetchDue()`

**Persist policy:** No persistence (no `persist` option set).

---

## 6. API client

**File:** `frontend/src/api/imm11.ts` ✅ LIVE

Base URL: `/api/method/assetcore.api.imm11`

**Exported functions (actual):**
- `listCalibrationSchedules(filters, page, pageSize)` → `{data: CalibrationSchedule[], pagination}`
- `getCalibrationSchedule(name)`
- `createCalibrationSchedule(payload)`
- `updateCalibrationSchedule(name, data)`
- `deleteCalibrationSchedule(name)`
- `listCalibrations(filters, page, pageSize)` → `{data: AssetCalibration[], pagination}`
- `getCalibration(name)` → `AssetCalibration`
- `createCalibration(payload)`
- `updateCalibration(name, data)`
- `submitCalibration(name)` → `{name, status, overall_result, next_calibration_date}`
- `getCalibrationKpis(year?, month?)` → `CalibrationKpis`
- `getAssetCalibrationHistory(asset, limit)` → `{asset, history}`
- `sendToLab(name, payload)` → `{name, status, sent_date}`
- `receiveCertificate(name, payload)` → `{name, status, certificate_number}`
- `cancelCalibration(name, reason)` → `{name, status}`
- `getDueCalibrations(days, limit)` → `{items: DueCalibrationItem[], threshold_days}`

## 6b. API call pattern

```ts
import { submitCalibration } from '@/api/imm11'

async function onSubmit() {
  const result = await submitCalibration(calName.value)
  if (result.overall_result === 'Failed') {
    // CAPA chi tiết thuộc IMM-12; chuyển sang route đó
    router.push(`/capa/${result.capa_created}`)
  } else {
    router.push(`/calibration/${result.name}`)
  }
}
```

---

## 7. Quy tắc ngôn ngữ FE

### 7.a. Nguyên tắc cứng
- 100% tiếng Việt mọi label, button, message, toast, placeholder, tooltip
- Mã phiếu (CAL-YYYY-NNNNN) hiển thị nhỏ phía dưới, font-mono, `text-xs text-slate-500`
- Trạng thái tiếng Anh (Passed, Failed) map qua i18n → hiển thị tiếng Việt

### 7.b. Pattern hiển thị thực thể
```
Sysmex XN-1000 Huyết học tự động              ← H3, font-semibold
AC-ASSET-2026-00101 · S/N: SYSMEX-XN-001      ← text-xs text-slate-500 font-mono
```

### 7.c. Bảng từ ngữ chuẩn hóa

| Khái niệm | Tiếng Việt | Tránh từ |
|---|---|---|
| IMM Asset Calibration | Phiếu hiệu chuẩn | Calibration record, Lệnh, Phiếu kiểm |
| Passed | Đạt | Pass, OK |
| Failed | Không đạt | Fail, Hỏng |
| Conditionally Passed | Đạt có điều kiện | — |
| Sent to Lab | Đang tại lab | Gửi đi |
| Certificate Received | Đã nhận chứng chỉ | Cert arrived |
| Out of Tolerance | Ngoài dung sai | OOT, Lỗi |
| Lookback Assessment | Đánh giá hồi cứu | Lookback |

### 7c-bis. Badge `AC Asset.calibration_status` — contract BE→FE (5 literal)

`AssetDetailView` + `AssetListView` render badge sức-khoẻ-hiệu-chuẩn của THIẾT BỊ qua SSoT `calibrationStatusLabel()` / `calibrationStatusClass()` (`frontend/src/constants/labels.ts`). BE ghi đúng **5 giá trị literal** (English, `CalibrationStatus` constants) — FE map ĐỦ 5 → nhãn VI, KHÔNG để rò EN:

| BE literal (`calibration_status`) | Nhãn VI (badge) | Class | Khi nào |
|---|---|---|---|
| `On Schedule` | **Đúng lịch** | xanh lá | còn active schedule, `next_due > today+30` |
| `Due Soon` | **Sắp đến hạn** | vàng | `today ≤ next_due ≤ today+30` |
| `Overdue` | **Quá hạn** | đỏ | `next_due < today` |
| `Calibration Failed` | **Không đạt hiệu chuẩn** | đỏ đậm + semibold | terminal sau `handle_calibration_fail` (Out of Service) |
| `Not Required` | **Không yêu cầu** | xám | KHÔNG cần hiệu chuẩn HOẶC stale-clear (BR-11-10, hết active schedule) |
| `''` (rỗng) | `—` (em-dash) | — | chưa có dữ liệu hiệu chuẩn |

> **Self-Correction (vòng 33) — drift cần fix:** map cũ `CALIBRATION_STATUS_LABEL` dùng key `Calibrated`/`Failed` KHÔNG khớp literal BE thực ghi (`On Schedule`, `Calibration Failed`) → 2 giá trị này rò EN trên badge. FE phải bổ sung/sửa key cho khớp ĐÚNG literal BE: thêm `'On Schedule': 'Đúng lịch'`, `'Calibration Failed': 'Không đạt hiệu chuẩn'` (render verbatim, KHÔNG nhầm với `Failed: 'Không đạt'` của workflow-state phiếu). Giữ `Overdue`/`Due Soon`/`Not Required` như cũ. Stale-clear KHÔNG được hiển thị `Quá hạn`/`Overdue` trên thiết bị không-còn-active-schedule (đã reset `Not Required` từ BE).
>
> Lưu ý không trộn 2 không-gian: `CALIBRATION_STATUS_LABELS` (workflow-state phiếu: Scheduled/Sent to Lab/Passed/Failed…) ưu tiên trước `CALIBRATION_STATUS_LABEL` (sức-khoẻ thiết bị) trong `calibrationStatusLabel()`. `Calibration Failed` (thiết bị) chỉ tồn tại ở map sau → an toàn, không đụng `Failed` (phiếu).

GATE-1 (vue-tsc 0) + test `labels.test.ts` mở rộng: assert `calibrationStatusLabel('On Schedule') === 'Đúng lịch'`, `calibrationStatusLabel('Calibration Failed') === 'Không đạt hiệu chuẩn'`, `calibrationStatusLabel('Not Required') === 'Không yêu cầu'`.

### 7c-ter. FE zero-change cho BR-11-08b (FAIL → due-now) — contract

> **FE ZERO shape-change.** Fix BR-11-08b chỉ là **write-path DB** (`handle_calibration_fail` hạ `Schedule.next_due_date`) — KHÔNG đổi field response của `submit_calibration` (envelope §05 §10 giữ nguyên: `name/status/overall_result/asset_lifecycle_status/capa_created/lookback_assets/...`). KHÔNG endpoint mới, KHÔNG field mới.
>
> Hệ quả hiển thị (tự nhiên, không sửa FE logic): asset vừa FAIL nay xuất hiện trong KPI/drill **"Quá hạn"** (`?overdue=1`) hoặc **"Sắp đến hạn"/due-now** (`?due_soon=1`) của dashboard hiệu chuẩn vì BE count/list (render verbatim) đã thay đổi — FE KHÔNG inline-compute, chỉ render con số/list BE trả về (§05 §6.1). Badge thiết bị giữ `Calibration Failed` (§7c-bis) song song với việc asset nằm trong drill overdue/due-soon — KHÔNG mâu thuẫn (badge = cache sức-khoẻ thiết bị; KPI = SoT schedule date; 2 không-gian khác nhau, đều hợp lệ).
>
> FE deliverable: **không có** (no code). QA verify qua dashboard drill (Bước 5). Nếu có test FE regression cho dashboard calibration list → asset FAIL phải hiện trong tab Quá-hạn/Đến-hạn sau khi BE land (transport-agnostic, render BE list).

### 7c-quater. FE zero-change cho BR-11-13 (PASS → cache rollup đa-lịch) — contract

> **FE ZERO shape-change.** Fix BR-11-13 chỉ đổi **write-path DB** (`handle_calibration_pass` ghi `AC Asset.calibration_status` theo rollup worst-of-all thay vì hardcode `On Schedule`) — KHÔNG đổi field response của `submit_calibration` (envelope §05 §10 giữ nguyên; field `next_calibration_date` trong response Pass vẫn = lịch vừa Pass, xem §05). KHÔNG endpoint mới, KHÔNG field mới, KHÔNG đổi `labels.ts`.
>
> **Hệ quả hiển thị (đúng, KHÔNG phải bug):** với asset **multi-schedule** còn lịch khác quá hạn, sau khi submit Pass 1 lịch, badge `calibration_status` ở **AssetDetailView + CalibrationListView render `Overdue` → "Quá hạn" (đỏ)** chứ KHÔNG "Đúng lịch" — vì BE ghi cache = rollup worst-of-all (lịch kia vẫn Overdue). FE phải render **verbatim** giá trị BE trả về qua SSoT `calibrationStatusLabel()` (§7c-bis) — **TUYỆT ĐỐI KHÔNG hardcode/optimistic-set `'Đúng lịch'`/`On Schedule` sau khi submit Pass thành công** (giả định "Pass = On Schedule" là SAI cho asset multi-schedule). Sau submit, FE **refetch** asset từ BE (invalidate query) rồi render lại badge — KHÔNG inline-compute từ kết quả Pass.
>
> Asset **1-lịch** (happy-path): Pass → BE ghi `On Schedule` → badge "Đúng lịch" như cũ (không đổi). Phân biệt nằm ở BE rollup, FE chỉ render.
>
> FE deliverable: **không có code mới** nếu FE đã render verbatim qua SSoT. CHỈ cần kiểm: (a) sau submit Pass có invalidate/refetch asset badge (không giữ giá trị optimistic cũ); (b) KHÔNG có chỗ nào hardcode `On Schedule`/`'Đúng lịch'` post-Pass. QA verify: asset 2-lịch (1 overdue) → Pass lịch còn lại → badge AssetDetailView + CalibrationListView = **"Quá hạn" đỏ** (KHÔNG "Đúng lịch"); asset vẫn trong drill `?overdue=1`. AC-11-21.

### 7d. Cascade fields

Field `device_model` auto-populate từ `asset`. Field `lab_supplier` reset khi `calibration_type` đổi.

```ts
watch(() => form.asset, async (newAsset) => {
  if (newAsset) {
    const assetData = await fetchAssetInfo(newAsset)
    form.device_model = assetData.device_model
    form.next_calibration_date = assetData.next_calibration_date
  }
})
watch(() => form.calibration_type, () => {
  form.lab_supplier = null
  form.certificate_file = null
})
```

---

## 8. Empty / Error / Loading copy

| Tình huống | Copy |
|---|---|
| Danh sách rỗng | "Chưa có phiếu hiệu chuẩn — hãy tạo phiếu đầu tiên" |
| Filter không có kết quả | "Không có phiếu nào khớp với bộ lọc" |
| Không có quyền | "Bạn không có quyền xem dữ liệu này" |
| Loading | Skeleton 5 hàng table |
| Server error | Toast đỏ "Có lỗi xảy ra — vui lòng thử lại" + nút Thử lại |
| Submit thành công (Pass) | Toast xanh "Phiếu hiệu chuẩn đã Submit — kết quả: Đạt" |
| Submit thành công (Fail) | Toast cam "Thiết bị Không Đạt — CAPA đã được tạo tự động" |

---

## 9. Accessibility checklist module

- [ ] `MeasurementTable` row Fail có `role="alert"` + aria-label mô tả tham số lỗi
- [ ] Submit button disabled khi form chưa hợp lệ + `aria-disabled="true"`
- [ ] `CalibrationStatusBadge` có `aria-label="Trạng thái: Đạt"` (không chỉ dùng màu)
- [ ] Modal "Xác nhận Submit Fail" có focus trap + Escape đóng modal
- [ ] PDF iframe có `title="Calibration Certificate"` cho screen reader

---

## DoD — File 06 hoàn chỉnh

- [x] Sitemap — actual Vue files: CalibrationDashboard.vue · CalibrationListView.vue · CalibrationCreateView.vue · CalibrationDetailView.vue · CalibrationScheduleListView.vue · CAPAListView.vue · CAPADetailView.vue
- [x] UI Mockup ≥ 4 mockup chính (Dashboard, List, Form, Confirm Dialog)
- [x] Sidebar nav config
- [x] Archetype dashboard + list + form có specs
- [x] Component custom liệt kê (6 components)
- [x] ✅ Pinia store — `stores/imm11.ts` (useImm11Store) implemented
- [x] ✅ API client — `api/imm11.ts` với 16 exported functions
- [x] Quy tắc ngôn ngữ FE + bảng từ ngữ chuẩn hóa
- [x] Cascade fields khai báo
- [x] Empty / Error / Loading copy
- [x] Accessibility checklist
- [ ] UI Screenshot post-build
- [ ] Reviewed bởi FE Lead + Designer + BA
