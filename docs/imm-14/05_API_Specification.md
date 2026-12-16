# 05 — API Specification (IMM-14 Giải nhiệm thiết bị)

| Mục | Giá trị |
|---|---|
| Module | IMM-14 — Giải nhiệm thiết bị |
| Phạm vi | Endpoint catalog + envelope + error code |
| Owner | BE Architect |
| Liên kết | [04 Backend](./04_Backend_Design.md) · [06 Frontend](./06_Frontend_Design.md) |

> From-scratch — endpoint shape (request body, response shape) chốt khi BE scaffold (Sprint W3-1). File này liệt kê **tên endpoint + verb + mô tả + auth + error code** để FE và QA có thể plan trước.

---

## §0. Envelope chuẩn AssetCore

Tất cả endpoint trả JSON theo envelope `CONVENTIONS.md §3`:

```json
// Success
{ "success": true, "data": <object|array> }

// Error
{ "success": false, "error": "<message i18n>", "code": "<ErrorCode>" }
```

Auth mặc định: Frappe session cookie + role-based (`@frappe.whitelist()`). Mọi endpoint đều yêu cầu login.

---

## §1. Endpoint catalog (10 endpoint)

| # | Method | Path | Auth role | Mô tả 1 dòng |
|---|---|---|---|---|
| 1 | POST | `/api/method/assetcore.api.imm14.create_closure` | HTM Engineer | Tạo closure draft từ Decommission Decision |
| 2 | GET | `/api/method/assetcore.api.imm14.get_closure` | All IMM-14 roles | Lấy closure detail |
| 3 | GET | `/api/method/assetcore.api.imm14.list_closure` | All IMM-14 roles | List closure (filter status, asset, period) |
| 4 | POST | `/api/method/assetcore.api.imm14.update_reconciliation` | Storekeeper, Accountant | Cập nhật dòng đối soát (kho hoặc kế toán) |
| 5 | POST | `/api/method/assetcore.api.imm14.sign_sanitization` | DPO | Ký xác nhận sanitization |
| 6 | POST | `/api/method/assetcore.api.imm14.attach_document` | QLCL Officer | Đính kèm biên bản / scan |
| 7 | POST | `/api/method/assetcore.api.imm14.submit_for_approval` | HTM Engineer | Chuyển Reconciling → Pending Approval |
| 8 | POST | `/api/method/assetcore.api.imm14.finalize` | Department Head | Approve → asset = decommissioned |
| 9 | POST | `/api/method/assetcore.api.imm14.request_rollback` | Department Head | Yêu cầu rollback closure (2-step) |
| 10 | POST | `/api/method/assetcore.api.imm14.confirm_rollback` | Accountant | Xác nhận rollback (đảo asset_status) |

Endpoint dashboard tổng hợp (read-only, refer IMM-07 / IMM-16 dashboard service) sẽ tái sử dụng — không tạo riêng trong IMM-14.

---

## §2. Endpoint chi tiết (skeleton)

Ghi chú: request/response body chính xác sẽ chốt sprint W3-1. Skeleton dưới đây cố định **tên field bắt buộc** + envelope, đủ cho FE bắt đầu thiết kế UI.

### 2.1. POST `create_closure`

- **Body**: `{ "decision_no": "<IMM-13 decision>" }`
- **Response success**: `{ success, data: { closure_no, asset_no, workflow_state: "Draft" } }`
- **Error**: `IMM14_DUPLICATE_CLOSURE`, `IMM13_DECISION_NOT_APPROVED`
- **Side effect**: tạo `IMM Asset Closure`, copy snapshot decision metadata.

### 2.2. POST `update_reconciliation`

- **Body**: `{ "closure_no", "lines": [ { "name?", "scope", "ref_doctype?", "ref_name?", "qty_or_amount?", "status", "note?" } ] }`
- **scope ∈** `{spare_stock, book_value, work_order, document}`
- **Response**: `{ success, data: { lines: [...] } }`
- **Error**: `IMM14_LINE_NOT_FOUND`, `IMM14_PERMISSION_DENIED` (role không khớp scope)

### 2.3. POST `sign_sanitization`

- **Body**: `{ "closure_no", "items": [ { "item", "checked", "note?" } ] }`
- Toàn bộ items phải `checked=true` mới ký được.
- **Error**: `IMM14_SANITIZATION_INCOMPLETE`, `IMM14_PERMISSION_DENIED` (chỉ DPO)

### 2.4. POST `submit_for_approval`

- **Body**: `{ "closure_no" }`
- Validate BR-14-01 (7 mục) + BR-14-08.
- **Response**: state Reconciling → Pending Approval.
- **Error**: `IMM14_INCOMPLETE`, `IMM14_PENDING_RECONCILE`, `IMM14_OPEN_WO`, `IMM14_SANITIZATION_REQUIRED`

### 2.5. POST `finalize`

- **Body**: `{ "closure_no" }`
- **Behavior**: validate full + transaction (cập nhật asset, archive IMM-05 docs, lifecycle event).
- **Response**: `{ success, data: { closure_no, workflow_state: "Closed", asset_status: "decommissioned" } }`
- **Error**: `IMM14_INCOMPLETE`, `IMM14_SOD_VIOLATION`, `IMM14_DOCS_ARCHIVE_FAIL`

### 2.6. POST `request_rollback`

- **Body**: `{ "closure_no", "reason" }`
- **Behavior**: state Closed → Rollback Requested. Notify Accountant.
- **Error**: `IMM14_ROLLBACK_EXPIRED`, `IMM14_PERMISSION_DENIED`

### 2.7. POST `confirm_rollback`

- **Body**: `{ "closure_no", "decision": "approve" | "reject" }`
- **Behavior**: nếu approve → đảo asset_status, unarchive IMM-05 docs, lifecycle event `closure_rolled_back`.
- **Error**: `IMM14_ROLLBACK_NOT_REQUESTED`, `IMM14_PERMISSION_DENIED`

### 2.8. GET `list_closure`

- **Query**: `{ status?, asset_no?, year?, disposal_method?, page?, page_size? }`
- **Response**: paginated list, dùng cho dashboard end-of-life và list page.

---

## §3. Error code catalog

Theo `services/shared/constants.py` chuẩn AssetCore. *Code dự kiến cho IMM-14 — chốt khi scaffold.*

| Code | Message i18n key | Ý nghĩa |
|---|---|---|
| `IMM14_INCOMPLETE` | imm14.error.incomplete | Closure thiếu 1+ mục bắt buộc (BR-14-01) |
| `IMM14_SOD_VIOLATION` | imm14.error.sod | Người tạo = người duyệt (BR-14-02) |
| `IMM14_DUPLICATE_CLOSURE` | imm14.error.duplicate | Asset đã có closure active (BR-14-03) |
| `IMM14_ROLLBACK_EXPIRED` | imm14.error.rollback_expired | Quá window (BR-14-04) |
| `IMM14_ROLLBACK_NOT_REQUESTED` | imm14.error.rollback_not_requested | Confirm khi chưa request |
| `IMM14_SANITIZATION_REQUIRED` | imm14.error.sanitization_required | Asset có PHI nhưng chưa ký (BR-14-05) |
| `IMM14_SANITIZATION_INCOMPLETE` | imm14.error.sanitization_incomplete | Item chưa check đủ |
| `IMM14_ASSET_LOCKED` | imm14.error.asset_locked | Asset đã decommissioned (BR-14-06) |
| `IMM14_DOCS_ARCHIVE_FAIL` | imm14.error.docs_archive_fail | Transaction archive IMM-05 fail |
| `IMM14_OPEN_WO` | imm14.error.open_wo | Còn WO mở chưa đóng |
| `IMM14_PENDING_RECONCILE` | imm14.error.pending_reconcile | Còn line đối soát pending |
| `IMM14_LINE_NOT_FOUND` | imm14.error.line_not_found | Reconciliation line không tồn tại |
| `IMM14_PERMISSION_DENIED` | imm14.error.permission | Role không đúng scope |
| `IMM13_DECISION_NOT_APPROVED` | imm13.error.not_approved | Decision IMM-13 chưa approved (cross-ref) |

Tất cả message i18n trong `frontend/src/locales/*.json` và backend dùng `frappe._(...)`.

---

## §4. Webhook / Hook out

| Event | Payload | Subscriber |
|---|---|---|
| `imm14_closure_created` | `{closure_no, asset_no, decision_no}` | IMM-15 (gợi ý đối soát kho) |
| `imm14_asset_closed` | `{closure_no, asset_no, asset_status, decommissioned_on}` | IMM-15 cron, IMM-16 audit, dashboard |
| `imm14_closure_rolled_back` | `{closure_no, asset_no, reason}` | IMM-15, IMM-16 |

---

## §5. Auth & Rate limit

- Tất cả endpoint dùng Frappe session-based auth (cookie + CSRF token theo `assetcore-security` skill).
- Endpoint `finalize`, `confirm_rollback` áp dụng RBAC chặt + log full audit (refer `IMM Audit Trail`).
- Rate limit: theo policy chung Frappe (default 1000 req/h per user). Endpoint `list_closure` cache 60s.

---

---

## §6. Wave 2 MVP — Cổng "Hồ sơ giải nhiệm" — CHỐT (2 endpoint)

> **Self-Correction (2026-06-04):** §1–§5 ở trên là catalog Đợt 3 (`IMM Asset Closure`, 10 endpoint, rollback…). MVP vòng 2 chỉ scaffold **2 endpoint** trên DocType **`Asset Decommission`** (xem `04 §IX`). Error code dùng **semantic `ErrorCode` bucket** (`utils/response.py`) — KHÔNG dùng string `IMM14_*` ở §3.

### §6.1. POST `create_decommission`

`/api/method/assetcore.api.imm14.create_decommission`

- **Auth role:** capability "decommission asset" (Commissioning Manager / Department Head — chốt theo RBAC capability, KHÔNG hardcode role-name; refer `services/shared/rbac.py`).
- **Body:**
```json
{
  "asset": "AST-2024-0007",
  "disposal_method": "Huỷ",
  "decommission_reason": "Thiết bị hết khấu hao, sửa chữa không kinh tế, đã có quyết định thanh lý.",
  "patient_data_sanitized": true,
  "responsible": "manager@hospital.vn",
  "sanitization_note": "Đã format ổ cứng theo NIST 800-88 + huỷ vật lý."
}
```
- **Response success:**
```json
{ "success": true, "data": { "name": "DECOM-2026-0001", "asset": "AST-2024-0007", "workflow_state": "Draft", "docstatus": 0 } }
```
- **Side effect:** tạo `Asset Decommission` docstatus=0. **KHÔNG** đổi `lifecycle_status` asset.
- **Lỗi (envelope error):**
  - `BAD_STATE` — asset đã `Decommissioned` (BR-14-W2-06, terminal).
  - `CONFLICT` — đã có `Asset Decommission` active cho asset (BR-14-W2-07).
  - `BUSINESS_RULE` — thiếu/sai field bắt buộc (BR-14-W2-02..05).
  - `NOT_FOUND` — asset không tồn tại.

### §6.2. POST `approve_decommission`

`/api/method/assetcore.api.imm14.approve_decommission`

- **Auth role:** capability "approve decommission" (Department Head). SoD: vòng 2 KHÔNG bắt buộc SoD (đó là Đợt 3, BR-14-02) — ghi `[ROADMAP]`.
- **Body:** `{ "name": "DECOM-2026-0001" }`
- **Behavior:** validate `validate_before_approve` → `doc.submit()` (docstatus 0→1) → hook `on_submit` gọi `transition_asset_status(asset, Decommissioned, root_doctype="Asset Decommission", root_record=name, reason=<chứa disposal_method + patient_data_sanitized>)`. Atomic trong 1 transaction Frappe; nếu `transition_asset_status` raise (NEG-09 / gate) → submit roll-back, docstatus giữ 0, `lifecycle_status` asset GIỮ NGUYÊN.
- **Response success:**
```json
{ "success": true, "data": { "name": "DECOM-2026-0001", "workflow_state": "Approved", "docstatus": 1, "asset": "AST-2024-0007", "lifecycle_status": "Decommissioned", "decommissioned_on": "2026-06-04 10:22:01" } }
```
- **Lỗi (envelope error):**
  - `BUSINESS_RULE` — thiếu field bắt buộc / sanitization gate (BR-14-W2-02..05).
  - `BAD_STATE` — asset đã Decommissioned (idempotent: record đã docstatus=1 → no-op success, KHÔNG double effect; record khác cho asset terminal → chặn).
  - `BAD_STATE` (map từ `InvalidAssetTransition`) — NEG-09: asset đang Under Maintenance/Repair/Calibrating → message VI rõ ràng, `lifecycle_status` giữ nguyên.
- **API layer** bắt `InvalidAssetTransition` → trả envelope `{success:false, code:"BAD_STATE", error:<message VI từ exception>}` (KHÔNG để leak "Lỗi hệ thống"/traceback).

### §6.3. Error → ErrorCode map (CHỐT, thay §3 cho MVP)

| Tình huống | ErrorCode bucket | HTTP | message VI mẫu |
|---|---|---|---|
| Thiếu/sai field bắt buộc | `BUSINESS_RULE` | 422 | "Phải chọn phương thức xử lý / nhập lý do ≥ 20 ký tự / chỉ định người chịu trách nhiệm." |
| risk High/Critical mà chưa xác nhận xoá dữ liệu | `BUSINESS_RULE` | 422 | "Thiết bị phân loại C/D bắt buộc xác nhận đã xử lý dữ liệu bệnh nhân (WHO §3.6) trước khi duyệt." |
| Asset đã giải nhiệm (terminal) | `BAD_STATE` | 409 | "Thiết bị đã được giải nhiệm — không thể tạo/duyệt hồ sơ giải nhiệm khác." |
| Đã có hồ sơ giải nhiệm đang xử lý | `CONFLICT` | 409 | "Thiết bị đã có hồ sơ giải nhiệm đang xử lý (DECOM-…)." |
| NEG-09 đang bảo trì/sửa/hiệu chuẩn | `BAD_STATE` | 409 | (message từ `InvalidAssetTransition` — "Không thể thanh lý … khi đang ở trạng thái …") |
| Set Decommissioned không qua closure | `BAD_STATE` | 409 | "Chỉ được giải nhiệm thiết bị qua Hồ sơ giải nhiệm đã duyệt." |
| Asset không tồn tại | `NOT_FOUND` | 404 | "Không tìm thấy thiết bị." |

> message nên raise qua `nthrow(MSG.XXX, **ctx)` để FE có `message_code` + `action_hint`; nếu chưa có MSG entry → tạo trong registry cùng commit BE (refer `assetcore-be/references/notification-contract.md`).

---

## §7. Wave 2 Vòng 2 — GET `list_decommissions` — CHỐT (register/tra cứu)

> **Delta (2026-07-02).** Thêm 1 endpoint đọc để tra cứu "Biên bản giải nhiệm" (WHO §3.8 register). Mirror shape `assetcore.api.imm16.list_compliance_findings`. Đọc qua **DocPerm** (KHÔNG `ignore_permissions`) — ADR-IMM14-LIST-01 (`02 §VII.5`).

### §7.1. Signature & auth

`/api/method/assetcore.api.imm14.list_decommissions`

- **Verb:** GET — `@frappe.whitelist()` (mặc định GET+POST; FE gọi qua `frappeGet`). KHÔNG `methods=["POST"]`.
- **Auth:** `rbac.require("decommission.read")` (cap → `("Asset Decommission","read")`, `services/shared/rbac.py:112`).
- **Signature:** `def list_decommissions(filters: str = "{}", page: int = 1, page_size: int = 20) -> dict`
- **Body của handle:** parse `filters` (JSON string) → dict (mirror `_parse_json` của imm16; lỗi parse → `_err(..., ErrorCode.VALIDATION)`), rồi `return handle(svc.list_decommissions, f, page=int(page), page_size=int(page_size))`.

### §7.2. Query params

| Param | Kiểu | Default | Ý nghĩa |
|---|---|---|---|
| `filters` | JSON string | `"{}"` | dict equality-filter: bất kỳ tổ hợp `workflow_state`, `disposal_method`, `asset`. Rỗng `{}` → toàn bộ theo scope quyền. |
| `page` | int | 1 | trang (1-based). |
| `page_size` | int | 20 | clamp `[1,100]` qua `paginate()` (`utils/pagination.py`). |

- `workflow_state` ∈ `{Draft, Approved, Cancelled}` (khớp Select DocType).
- `disposal_method` ∈ `{Huỷ, Điều chuyển/Donation, Bán/Trade-in, Lưu trữ}` (khớp **EXACT** Select DocType — có dấu `/`).
- `asset` = tên AC Asset (Link).
- **Never vòng này:** KHÔNG free-text/`or_filters` (chỉ equality). KHÔNG filter khác 3 field trên.

### §7.3. Response success (envelope)

```json
{
  "success": true,
  "data": {
    "data": [
      {
        "name": "DECOM-2026-0001",
        "asset": "AST-2024-0007",
        "asset_name_snapshot": "Máy thở Hamilton C6",
        "risk_classification_snapshot": "Critical",
        "workflow_state": "Approved",
        "disposal_method": "Huỷ",
        "decommissioned_on": "2026-06-04 10:22:01",
        "responsible": "manager@hospital.vn",
        "responsible_name": "Nguyễn Văn A"
      }
    ],
    "pagination": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1, "offset": 0 }
  }
}
```

- **9 khoá/row CHỐT:** `name`, `asset`, `asset_name_snapshot`, `risk_classification_snapshot`, `workflow_state`, `disposal_method`, `decommissioned_on`, `responsible`, `responsible_name`.
- `responsible_name` = `frappe.db.get_value("User", responsible, "full_name")` (enrich sau list, mirror `services/imm14.get_decommission`); NULL nếu `responsible` rỗng. **KHÔNG rò email ra cột hiển thị** (BR-14-W2-11 / user_source policy). `responsible` (email) chỉ là khoá kỹ thuật — FE KHÔNG render.
- `order_by` mặc định: `"decommissioned_on desc, creation desc"` (record Draft có `decommissioned_on` NULL → rơi về creation desc).

### §7.4. Service contract (`services/imm14.list_decommissions`)

```python
def list_decommissions(filters: dict, *, page: int = 1, page_size: int = 20) -> dict:
    """Register hồ sơ giải nhiệm (WHO §3.8). DocPerm-aware (ADR-IMM14-LIST-01)."""
    # 1. Chỉ nhận 3 khoá filter hợp lệ (whitelist key — bỏ khoá lạ, chống inject filter).
    # 2. rows = frappe.get_list("Asset Decommission", filters=f, fields=[...9 field...],
    #        order_by="decommissioned_on desc, creation desc",
    #        limit_start=pg.offset, limit_page_length=pg.page_size, ignore_permissions=False)
    # 3. total = ĐẾM trong cùng permission scope (get_list-based, KHÔNG frappe.db.count) → count==rows.
    # 4. enrich responsible_name = User.full_name (KHÔNG email).
    return {"data": rows, "pagination": pg}
```

- **DocPerm (BR-14-W2-09):** `ignore_permissions=False`. KHÔNG dùng `BaseRepository.list` (nó gọi `frappe.get_all` = bỏ DocPerm). Chi tiết: ADR-IMM14-LIST-01.
- **count==rows (BR-14-W2-10):** `total` đếm qua get_list cùng filter+permission (vd `len(frappe.get_list(..., pluck="name", limit_page_length=0, ignore_permissions=False))` hoặc `frappe.get_list(..., fields=["count(name) as total"], ...)` — miễn áp cùng DocPerm/PQC). KHÔNG `frappe.db.count` (bỏ PQC → over-count, bug-class /audit-trail).

### §7.5. RBAC — 2 loại 403 + tập rỗng

| Tình huống | Kết quả | Ghi chú |
|---|---|---|
| Guest / no session cookie | **dispatcher-403** (Frappe re-auth) | trước khi vào handler. |
| User đăng nhập nhưng thiếu `decommission.read` | **cap-403** in-handler: `rbac.require` raise `frappe.PermissionError` → HTTP 403 | KHÔNG rò dữ liệu. |
| User có `decommission.read` nhưng scope không thấy record nào | `{data:[], pagination:{total:0,...}}` | tập rỗng theo scope, KHÔNG lỗi. |

- Phân biệt rõ **dispatcher-403** (guest) vs **cap-403** (thiếu quyền) — DONE-gate spec-contract.
- Lỗi parse `filters` (JSON hỏng) → envelope error `ErrorCode.VALIDATION` (HTTP-200 + `{success:false}`, in-handler; KHÔNG raise→4xx).

### §7.6. Error → ErrorCode map

| Tình huống | ErrorCode | HTTP | message VI mẫu |
|---|---|---|---|
| `filters` không phải JSON hợp lệ | `VALIDATION` | 200 (in-handler) | "Tham số lọc không hợp lệ." |
| Thiếu `decommission.read` | (PermissionError) | 403 (cap-403) | Frappe permission message |

---

## §8. Vòng 17 — GET `get_decommission` — chi tiết biên bản + server-driven approve gate — CHỐT

> **Delta (2026-07-10).** Endpoint `get_decommission` đã tồn tại (`api/imm14.py:78`) — vòng 17 **enrich thêm 2 cờ** cho `DecommissionDetailView` gate CTA server-driven (GATE-8/LL-FE-51). KHÔNG endpoint mới, KHÔNG đổi verb/auth. Ref ADR-IMM14-APPROVE-04 (`02 §VIII.5`) + `04 §X`.

### §8.1. Signature & auth

`/api/method/assetcore.api.imm14.get_decommission`

- **Verb:** GET — `@frappe.whitelist()` (FE gọi qua `frappeGet`).
- **Auth:** `rbac.require("decommission.read")` (cap → `("Asset Decommission","read")`). Mọi vai `decommission.read` xem được (gồm Commissioning User submit=0 + Auditor read-only).
- **Signature:** `def get_decommission(name: str) -> dict`.
- **2 loại 403:** guest/no-token → dispatcher-403 (Frappe re-auth); user đăng nhập thiếu `decommission.read` → cap-403 in-handler (`rbac.require` raise `PermissionError`). KHÔNG rò dữ liệu.

### §8.2. Response success (envelope) — thêm `can_approve` + `approve_blocked_reason`

```json
{
  "success": true,
  "data": {
    "name": "DECOM-2026-0001",
    "asset": "AST-2024-0007",
    "asset_name": "Máy thở Hamilton C6",
    "risk_classification_snapshot": "Critical",
    "disposal_method": "Huỷ",
    "decommission_reason": "Thiết bị hết khấu hao, sửa chữa không kinh tế, đã có quyết định thanh lý.",
    "patient_data_sanitized": 1,
    "sanitization_note": "Đã format ổ cứng theo NIST 800-88 + huỷ vật lý.",
    "responsible": "manager@hospital.vn",
    "responsible_name": "Nguyễn Văn A",
    "workflow_state": "Draft",
    "docstatus": 0,
    "decommissioned_on": null,
    "lifecycle_status": "Active",
    "can_approve": 1,
    "approve_blocked_reason": ""
  }
}
```

- **`can_approve`** (int 0/1) = `rbac.can('decommission.approve')` **AND** `docstatus==0` **AND** asset chưa Decommissioned **AND** `validate_before_approve` không raise. Dẫn xuất từ SoT `_evaluate_approvability` (`04 §X.2`) — **cùng điều kiện** `approve_decommission` enforce (KHÔNG duplicate).
- **`approve_blocked_reason`** (str VI) = lý do khi `can_approve=0`; **rỗng `""` khi `can_approve=1`**. Invariant: `approve_blocked_reason != "" ⇔ can_approve == 0`.
- **`asset_name`** = `asset_name_snapshot` (fallback fetch `AC Asset.asset_name`) — FE render, KHÔNG rò `asset` Link-id thô.
- **`responsible_name`** = `User.full_name` — FE render, KHÔNG rò `responsible` email (BR-14-W2-15 / user_source policy).
- `patient_data_sanitized` trả int (0/1) — FE ép boolean khi render.

### §8.3. `approve_blocked_reason` — bảng lý do (precedence, first match)

| # | Điều kiện (`can_approve=0`) | MSG code | message VI mẫu |
|---|---|---|---|
| 1 | `docstatus == 2` (record đã huỷ) | `IMM14_APPROVE_BLOCKED_CANCELLED` | "Hồ sơ giải nhiệm đã bị huỷ." |
| 2 | `docstatus == 1` (đã duyệt) | `IMM14_APPROVE_BLOCKED_ALREADY_APPROVED` | "Hồ sơ giải nhiệm đã được duyệt." |
| 3 | thiếu `decommission.approve` | `IMM14_APPROVE_BLOCKED_NO_PERMISSION` | "Bạn không đủ quyền duyệt giải nhiệm." |
| 4 | asset đã Decommissioned (record khác) | `IMM14_ALREADY_DECOMMISSIONED` | "Thiết bị … đã được giải nhiệm — không thể … duyệt hồ sơ khác." |
| 5 | C/D chưa xác nhận xử lý PII | `IMM14_PATIENT_DATA_REQUIRED` | "Thiết bị phân loại C/D bắt buộc xác nhận đã xử lý dữ liệu bệnh nhân…" |
| 5 | reason < 20 ký tự / thiếu disposal_method / thiếu responsible | `IMM14_REASON_TOO_SHORT` / `IMM14_DISPOSAL_METHOD_*` / `IMM14_RESPONSIBLE_REQUIRED` | (message VI tương ứng, qua `validate_before_approve`) |

- Hàng #4/#5 = raise trong `validate_before_approve` → predicate bắt `ServiceError` lấy message VI.
- **Không** trả `message_code` riêng cho reason (reason là hint hiển thị, KHÔNG error envelope) — chỉ chuỗi VI trong `approve_blocked_reason`.

### §8.4. FE contract (`api/imm14.ts` — EXTEND `getDecommission` return type)

`DecommissionRecord` (return của `getDecommission`) THÊM field cho detail + gate:

```typescript
export interface DecommissionRecord {
  name: string
  asset: string
  asset_name: string                 // NEW — render, KHÔNG rò asset id thô
  risk_classification_snapshot: string  // NEW
  disposal_method: DisposalMethod
  decommission_reason: string
  patient_data_sanitized: boolean    // BE trả int 0/1 → helper ép boolean
  sanitization_note?: string
  responsible: string                // email — KHÔNG render
  responsible_name: string | null    // NEW — render "Người chịu trách nhiệm"
  workflow_state: DecommissionState
  docstatus: number
  decommissioned_on: string | null   // NEW
  lifecycle_status: string           // NEW — badge thiết bị (map VI)
  can_approve: number                // NEW — 0/1, gate CTA (=== 1)
  approve_blocked_reason: string     // NEW — hint khi can_approve=0 ("" khi =1)
}
```

- FE gate CTA **CHỈ** theo `can_approve === 1` (KHÔNG `docstatus===`/`workflow_state===` — GATE-8/LL-FE-51). `can_approve=0` → ẩn nút + hiện `approve_blocked_reason` (no dead-control, LL-FE-47).
- Sau `approveDecommission(name)` thành công → refetch `getDecommission` → `can_approve` về 0 (reason "…đã được duyệt."), badge `lifecycle_status`→"Đã giải nhiệm".

*Hết file 05. §6 (write-path) + §7 (read/list) là CHỐT cho vòng 2; §8 (detail + approve gate) là CHỐT cho vòng 17; §1–§5 giữ làm catalog Đợt 3.*


---

## P1-E4 — API thanh lý, tiêu hủy (G8-03, G8-06) · bổ sung 15/12/2026

> Envelope và mã lỗi như phần Conventions của file này (`utils/response.py:ErrorCode`, không thêm mã mới). Endpoint thêm vào `assetcore/api/imm14.py`. BR ở [`02_Analysis_Design.md` §P1-E4](./02_Analysis_Design.md). Trạng thái: **thiết kế, chưa code**; shape chi tiết do BE chốt rồi ghi lại đây.

### P1-E4.1 Endpoint sửa

| Endpoint | Thay đổi | BR |
|---|---|---|
| `create_decommission` | Nhận thêm `disposal_type`, `liquidation_form`, `liquidation_ground`, `dossier_no`, `transfer_ref`. `disposal_method` cũ vẫn nhận một bản phát hành (ánh xạ như patch) rồi bỏ. Trả `VALIDATION` khi hồ sơ bệnh viện chưa hoàn chỉnh | BR-14-09/10, ADR-IMM14-E4-04 |
| `get_decommission` | Trả đủ trường §P1-E4.1 của 04; thêm `allowed_actions: [{action, to_state, label, blocked_reason}]` (server-driven, thay cặp `can_approve`/`approve_blocked_reason` — giữ hai khoá cũ một bản phát hành, `can_approve = 1` khi có action dẫn tới `Decided`/`Approved`); thêm `deadlines: {decision_due_date, execution_due_date, writeoff_due_date, overdue: [..]}`; `asset_holds` hiện tại của tài sản | G-E4-16, BR-14-20 |
| `list_decommissions` | Lọc thêm `workflow_state`, `disposal_type`, `procedure_type`, `dossier_no`, `overdue` (0/1), `is_radiation_device`; cột thêm `disposal_type`, `workflow_state`, hạn gần nhất | BR-14-37 |
| `approve_decommission` | **Giữ** cho tương thích: gọi `transition_decommission` với action tới `Decided`/`Approved`; trả `BAD_STATE` nếu hồ sơ không ở trạng thái liền trước | — |

### P1-E4.2 Endpoint mới

| Endpoint | Verb | Quyền | Mô tả | BR / lỗi |
|---|---|---|---|---|
| `update_decommission` | POST | Disposal User (Draft, Technical Assessment), Disposal Manager, Asset Accountant / Radiation Safety Officer (trường của mình, sau submit) | Sửa trường được phép ở trạng thái hiện tại | `VALIDATION`, `BAD_STATE`, `FORBIDDEN` |
| `transition_decommission` | POST | Theo bảng T01–T19 (04 §P1-E4.2) | `{name, action, values?}` — `values` là các trường bắt buộc của bước (ví dụ `decision_no`, `decision_date`, `decision_file`, `decision_outcome`) ghi cùng lúc với chuyển trạng thái | BR-14-11…35 · `BUSINESS_RULE` (thông báo nêu văn bản, điều khoản), `BAD_STATE`, `FORBIDDEN` |
| `bulk_transition_decommissions` | POST | Disposal Manager | `{dossier_no, action, values?}` — mọi hồ sơ cùng `dossier_no` và cùng trạng thái; tất cả hoặc không; lỗi trả `details: [{name, code, message}]` | ADR-IMM14-E4-03 |
| `cancel_decommission` | POST | Disposal Manager | `{name, reason, revocation_file?}` | BR-14-30 · `BAD_STATE` (đã qua Executing), `VALIDATION` (thiếu lý do / văn bản thu hồi) |
| `preview_disposal_rules` | GET | Disposal User/Manager | `{asset, disposal_type, liquidation_form?, estimated_repair_cost?, revalued_amount?}` → `{repair_cost_ratio, ratio_ok, sale_method, authority_level, legal_reference, useful_life_reached}` để form hiện kết quả trước khi lưu | BR-14-12/13/15/17 |
| `list_disposal_candidates` | GET | Disposal Manager | Danh sách gợi ý (BR-14-38): tài sản, lý do gợi ý, số năm sử dụng, số ngày Out of Service | BR-14-38 |
| `get_dossier_print` | GET | Disposal Manager, Auditor | `{dossier_no, template}` → URL PDF mẫu 01/TSC-XLTS; `{name, template}` cho 02/TSC-BBGN và báo cáo W-Decommissioning §3 | §P1-E4.7 của 02 |
| `get_disposal_proceeds_register` | GET | Asset Accountant, Disposal Manager, Auditor | Sổ theo dõi tiền thu theo kỳ (`from_date`, `to_date`) | RP-E4-01 |
| `get_disposal_deadline_widget` | GET | Disposal Manager | Số hồ sơ mở theo trạng thái, số quá hạn từng mốc | RP-E4-02 |

Quy ước `action` (khớp tên action trong Workflow, FE không tự dịch): `send_assessment`, `submit_committee`, `approve_internal`, `return_assessment`, `reject_committee`, `submit_proposal`, `record_decision`, `escalate_superior`, `record_superior_decision`, `reject_decision`, `start_execution`, `request_radiation_clearance`, `confirm_executed`, `confirm_radiation_clearance`, `write_off`, `complete`, `withdraw`.

### P1-E4.3 Thông báo (Notification contract)

| Mã đề xuất | Khi nào | Người nhận |
|---|---|---|
| `MSG.IMM14_DECISION_OVERDUE` | Quá `decision_due_date`, chưa Decided | Disposal Manager |
| `MSG.IMM14_EXECUTION_OVERDUE` | Quá `execution_due_date`, chưa Executed | Disposal Manager |
| `MSG.IMM14_WRITEOFF_OVERDUE` | Quá `writeoff_due_date`, chưa Written Off | Asset Accountant |
| `MSG.IMM14_RADIATION_CLEARANCE_REQUESTED` | Hồ sơ vào Radiation Clearance | Radiation Safety Officer |
| `MSG.IMM14_WRITEOFF_REQUESTED` | Hồ sơ vào Executed | Asset Accountant |
| `MSG.IMM14_MONTHLY_CANDIDATES` | Ngày 1 hằng tháng, có ≥ 1 gợi ý | Disposal Manager |

### P1-E4.4 Trạng thái cài đặt (15/12/2026)

- 9 endpoint mới đã cài trong `api/imm14.py`: GET `preview_disposal_rules`, `list_disposal_candidates`, `get_dossier_print`, `get_disposal_proceeds_register`, `get_disposal_deadline_widget`; POST `update_decommission`, `transition_decommission`, `bulk_transition_decommissions`, `cancel_decommission`. OAS baseline 548 → 557.
- `approve_decommission(name, values="")` giữ một bản phát hành: chạy action dẫn tới Decided/Approved; ngoài bước đó trả `IMM14_INVALID_ACTION` (409).
- `get_decommission` trả thêm `allowed_actions[] {action, label, to_state, required_fields, blocked_reason}`, `field_meta {fieldname: {label, fieldtype, options}}` (FE dựng hộp thoại từ đây), `deadlines`, `asset_holds`, `can_cancel`, `can_edit`.
- Capability: endpoint cũ giữ `decommission.read/create/approve` (One-Version); endpoint mới dùng `disposal.write/submit` (+ `decommission.read` cho đọc). Cả hai họ cùng ánh xạ DocPerm `Asset Decommission`.
- `get_dossier_print` trả `{template, html, count, template_info}`; mẫu đọc từ `IMM Report Template` có phiên bản; GET `download_dossier_pdf` trả tệp PDF (P1 #18, 16/12/2026).
- 16/12/2026 — GET `search_contract_refs {doctype, query?, limit?}` (BR-14-32: chỉ `AC Purchase` / `IMM Procurement Decision`, khác ⇒ `IMM14-CONTRACT-REF-DOCTYPE-INVALID`). `can_edit` của `get_decommission` cùng kiểm tra `allow_edit` theo trạng thái với `update_decommission`.
- 16/12/2026 — BR-14-16 phụ tùng thu hồi: `get_decommission` trả `parts_receipt {pending, can_create}` (`can_create` cần trạng thái Executed/Written Off/Completed, còn dòng «Nhập kho dùng tiếp» chưa có phiếu và capability `inventory.create`). GET `list_parts_receipt_warehouses {name}` (kho đang hoạt động của khoa; khoa chưa có kho ⇒ mọi kho đang hoạt động), POST `create_parts_receipt {name, warehouse}` ⇒ `{stock_movement}` phiếu nhập nháp; lỗi `IMM14-PARTS-RECEIPT-NOT-READY`, `IMM14-RECEIPT-WAREHOUSE-INVALID`. OAS baseline 630 → 633.
