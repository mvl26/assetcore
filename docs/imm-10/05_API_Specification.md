# IMM-10 — API Specification

| Mục | Giá trị |
|---|---|
| Module | IMM-10 — Hậu kiểm và tuân thủ |
| Đợt | 3 |
| Trạng thái | Skeleton (BE chưa scaffold — request/response shape là placeholder) |
| Cập nhật | 2026-05-10 |

> Endpoint dưới đây là **catalog dự kiến**. Path, request body, response shape, ErrorCode cụ thể sẽ được lock khi scaffold Sprint Wave 3. Tham chiếu CONVENTIONS §3 cho envelope chuẩn.

---

## §0 — Envelope chuẩn

Tất cả endpoint IMM-10 dùng envelope AssetCore (CONVENTIONS §3):

**Success:**
```json
{
  "success": true,
  "data": { ... }
}
```

**Error:**
```json
{
  "success": false,
  "error": "Human-readable message (vi)",
  "code": "IMM10_<ERROR_CODE>"
}
```

ErrorCode catalog: refer `assetcore/services/shared/constants.py`. Code IMM-10 specific sẽ append vào `ErrorCode` enum khi scaffold (KHÔNG được tự đặt code prefix khác).

---

## §1 — Authentication / Permission

- Tất cả endpoint yêu cầu Frappe session auth (`@frappe.whitelist()`).
- Permission gate qua role + `permission_query_conditions` (refer `04_Backend_Design.md` §IV.3).
- Vendor endpoint scope nghiêm: chỉ xem case có `vendor` = vendor của chính user.

---

## §2 — Endpoint Catalog

| # | Method | Path | Mô tả | Roles |
|---|---|---|---|---|
| 1 | POST | `/api/method/assetcore.api.imm10.open_case` | Mở Compliance Case mới | IMM QA Officer |
| 2 | POST | `/api/method/assetcore.api.imm10.find_scope` | Auto-find affected assets | IMM QA Officer |
| 3 | POST | `/api/method/assetcore.api.imm10.lock_scope` | Khoá scope (immutable) | IMM QA Officer |
| 4 | POST | `/api/method/assetcore.api.imm10.send_disclosure` | Gửi công văn regulator + log | IMM Document Officer |
| 5 | POST | `/api/method/assetcore.api.imm10.bulk_create_recall_wo` | Bulk-create recall WO | IMM QA Officer |
| 6 | POST | `/api/method/assetcore.api.imm10.update_action_status` | Cập nhật status từng affected asset | IMM Workshop Lead |
| 7 | POST | `/api/method/assetcore.api.imm10.close_case` | Đóng case (cần BGĐ approve) | IMM Operations Manager |
| 8 | POST | `/api/method/assetcore.api.imm10.run_effectiveness_check` | Đánh dấu check 30/60/90 ngày | IMM QA Officer |
| 9 | GET | `/api/method/assetcore.api.imm10.get_case` | Lấy chi tiết case | All authorized |
| 10 | GET | `/api/method/assetcore.api.imm10.list_cases` | List với filter (state, severity, type) | All authorized |
| 11 | GET | `/api/method/assetcore.api.imm10.list_capa_tracker` | CAPA tracker xuyên module | IMM QA Officer + BGĐ |
| 12 | GET | `/api/method/assetcore.api.imm10.dashboard_summary` | Compliance dashboard | IMM QA Officer + BGĐ |
| 13 | POST | `/api/method/assetcore.api.imm10.subscribe_signal` | Đăng ký signal từ IMM-12/11/09 (internal call) | (System) |

*(Path trên là **dự kiến** theo convention `assetcore.api.imm<NN>.<verb>`. Có thể đổi khi scaffold — refer code thật khi ready.)*

---

## §3 — Endpoint detail (skeleton)

### 3.1 — `open_case`

- **Method:** POST
- **Mô tả:** Tạo Compliance Case mới.
- **Request body:** *(Sprint Wave 3 — sau khi BE scaffold)*
  ```
  {
    case_type: "Recall" | "FSCA" | "PMS Signal",
    severity: "Low" | "Medium" | "High" | "Critical",
    source_ref: { vendor_notice_no? , regulator_doc_no? , internal_signal_ref? },
    scope_criteria: { model? , lot_range? , serial_range? , mfg_date_range? },
    description: string
  }
  ```
- **Response (success):** `{ success:true, data:{ case_no, workflow_state, disclosure_due_at? } }`
- **Possible errors:** `IMM10_INVALID_SOURCE`, `IMM10_INVALID_SCOPE_CRITERIA` *(code chính thức khi scaffold)*.

### 3.2 — `find_scope`

- **Method:** POST
- **Request:** `{ case: case_no }`
- **Response:** `{ success:true, data:{ n_assets, sample:[...], reconcile_notes:[...] } }`
- **Errors:** `IMM10_CASE_NOT_FOUND`, `IMM10_SCOPE_LOCKED`.

### 3.3 — `send_disclosure`

- **Method:** POST
- **Request:** `{ case, regulator: "BoYTe"|"SoYTe", doc_no, doc_pdf_attachment }`
- **Response:** `{ success:true, data:{ disclosure_log_id, sent_at } }`
- **Errors:** `IMM10_ALREADY_DISCLOSED`, `IMM10_NOT_REGULATORY_GRADE`.
- **Side effect:** stop disclosure timer; transition workflow → `Action Pending`.

### 3.4 — `bulk_create_recall_wo`

- **Method:** POST
- **Request:** `{ case, wo_type: "PM"|"Repair", default_priority: "P1"|"P2", action_required: "Replace"|"Repair"|"Quarantine"|"Update Software" }`
- **Response:** `{ success:true, data:{ created:[wo_id...], skipped:[asset_ref...], n_created } }`
- **Idempotent:** re-call không tạo WO trùng (check `case_ref` field trên WO).
- **Errors:** `IMM10_SCOPE_NOT_LOCKED`, `IMM10_NO_ELIGIBLE_ASSETS`.

### 3.5 — `close_case`

- **Method:** POST
- **Request:** `{ case, approver_note }`
- **Response:** `{ success:true, data:{ case_no, closed_at, completion_pct } }`
- **Errors:** `IMM10_INCOMPLETE_ACTIONS`, `IMM10_CAPA_NOT_OPEN` (BR-10-06), `IMM10_NEED_APPROVER`.

*(Detail body/response các endpoint còn lại — Sprint Wave 3.)*

---

## §4 — ErrorCode (placeholder)

ErrorCode chính thức sẽ append vào `assetcore/services/shared/constants.py` (enum `ErrorCode`). Tên code TUÂN THỦ pattern `IMM10_*` snake_case upper. Danh sách tham khảo:

- `IMM10_CASE_NOT_FOUND`
- `IMM10_INVALID_SOURCE`
- `IMM10_INVALID_SCOPE_CRITERIA`
- `IMM10_SCOPE_LOCKED`
- `IMM10_SCOPE_NOT_LOCKED`
- `IMM10_NO_ELIGIBLE_ASSETS`
- `IMM10_ALREADY_DISCLOSED`
- `IMM10_NOT_REGULATORY_GRADE`
- `IMM10_DISCLOSURE_BREACH`
- `IMM10_INCOMPLETE_ACTIONS`
- `IMM10_CAPA_NOT_OPEN`
- `IMM10_NEED_APPROVER`
- `IMM10_PERMISSION_DENIED`

> ⚠️ KHÔNG hard-code chuỗi error trong service. PHẢI dùng `ErrorCode.IMM10_*`. Refer `services/shared/constants.py` để xem pattern.

---

## §5 — Pagination & Filter

`list_cases`, `list_capa_tracker` dùng pagination chuẩn AssetCore (refer `assetcore/utils/pagination.py`):

```
?limit=50&offset=0&filters={"severity":"Critical","workflow_state":"Action Pending"}
```

Response shape:
```json
{
  "success": true,
  "data": {
    "items": [ ... ],
    "total": 123,
    "limit": 50,
    "offset": 0
  }
}
```

---

## §6 — Webhook / Internal call

`subscribe_signal` là internal-only (không expose ra ngoài cluster). Trigger qua doc_events hooks IMM-09/11/12, không qua HTTP.

---

## §7 — Cross-module API surface

IMM-10 expose 1 helper cho IMM-16 consume:

- `assetcore.services.imm10.get_disclosure_breach_cases() -> list[case]` — IMM-16 Rule Engine query để tạo Compliance Finding.

Ngược lại, IMM-10 consume từ IMM-16:

- `assetcore.services.imm16.register_compliance_rule(rule_code, ...)` — IMM-10 đăng ký 4 rule trong `04_Backend_Design.md` §V.

(Cụ thể signature — refer `docs/imm-16/05_API_Specification.md`.)

---

*Cập nhật: 2026-05-10. Skeleton — endpoint shape sẽ lock khi scaffold Sprint Wave 3. Envelope tuân thủ CONVENTIONS §3.*


---

## P1-E8 — API thu hồi (G7-05) · bổ sung 14/12/2026

> Envelope và mã lỗi như phần Conventions của file này (`utils/response.py:ErrorCode`, không thêm mã mới). Endpoint thêm vào `assetcore/api/imm10.py` (đã có `check_asset_recall`). Trạng thái: **đã code 15/12/2026** (13 endpoint, OAS 548→561); shape thật ở §P1-E8.4.

### P1-E8.1 Endpoint mới

| Endpoint | Verb | Quyền | Mô tả | BR / lỗi |
|---|---|---|---|---|
| `list_recall_notices` | GET | Recall Manager/User, Auditor | Lọc `workflow_state`, `notice_type`, `source`, model | — |
| `get_recall_notice` | GET | như trên | Chi tiết + số đếm + `allowed_actions` do server tính | — |
| `create_recall_notice` / `update_recall_notice` | POST | Recall User (Draft) | Tạo/sửa; nhận `affected_models[]`, `serial_list` | `VALIDATION` |
| `import_recall_serials` | POST | Recall User | Nạp CSV serial từ file đính kèm vào `serial_list` | `VALIDATION` (tệp > 1 MB: 422 `IMM10_RECALL_CSV_TOO_LARGE`, không thêm mã lỗi mới) |
| `run_recall_match` | POST | Recall User | Chạy `match_assets`; trả `{matched, created, skipped}` | BR-10-09/10/11 · `BAD_STATE` (sau Active vẫn cho chạy để bổ sung, không xoá dòng) |
| `transition_recall_notice` | POST | theo bảng workflow 04 §P1-E8.2 | `action` ∈ {submit, return, activate, not_applicable, start_reporting, close} | BR-10-12/16/21/25 · `BAD_STATE`, `BUSINESS_RULE` (liệt kê thiết bị còn mở; thiếu `report_file`) |
| `list_recall_actions` | GET | Recall Manager/User; Trưởng khoa (khoa mình); Vendor (nhà cung cấp mình); Auditor | Lọc `recall_notice`, `department`, `action_status` | — |
| `add_recall_action` | POST | Recall User | Thêm tay một thiết bị (`match_basis = Thêm tay`) | BR-10-11 · `DUPLICATE` |
| `update_recall_action` | POST | Recall User; Trưởng khoa; Vendor Engineer | Đổi `action_status`, ghi `action_taken`, `evidence`, `linked_repair`, `incident_report` | BR-10-13/14/22/23 · `VALIDATION` (thiếu evidence), `FORBIDDEN` |
| `get_recall_result_report` | GET | Recall Manager, Auditor | Báo cáo kết quả thực hiện thu hồi, gồm mục "Serial không tìm thấy trong sổ" | COO §9.7, BR-10-26 |
| `block_recall_action` | POST | Recall Manager | Khoá tay một dòng (`reason` bắt buộc) khi hành động không tự khoá | BR-10-24 · `BAD_STATE` |
| `get_open_recalls_widget` | GET | Recall Manager | Dữ liệu widget "Thông báo thu hồi đang mở" | COO §9.7 |
| `get_recall_print` *(#19)* | GET | như `get_recall_result_report` (lọc phạm vi trưởng khoa/Vendor) | Bản in qua mẫu chung `IMM Report Template`: `RECALL_AFFECTED_BY_DEPT` (theo khoa, `department` tuỳ chọn) / `RECALL_RESULT` | `IMM10-RECALL-PRINT-INVALID` (mã mẫu lạ), `FORBIDDEN` |

### P1-E8.2 Endpoint sửa

| Endpoint | Thay đổi | BR |
|---|---|---|
| `check_asset_recall` (`api/imm10.py:47`) | **Giữ shape** (contract mobile). Nguồn dữ liệu đổi theo 04 §P1-E8.5 | BR-10-28 |
| `get_asset` (IMM-00) — UDI | Trả thêm `udi_di`, `udi_pi`, trường QR nội bộ; `udi_code` chỉ UDI nhà sản xuất | BR-10-27 |
| `get_asset` (IMM-00) | Trả thêm `open_recall`, `recall_block_use`, `lot_no`, `manufacturing_date`, `software_version` | BR-10-12 |
| Nghiệm thu IMM-04 (endpoint lưu phiếu) | Trả `VALIDATION` khi thiếu serial/lô/ngày SX/phần mềm với loại C, D; trả `warnings` khi khớp thu hồi Active | BR-10-15, BR-10-17 |

### P1-E8.3 Thông báo (Notification contract)

| Mã đề xuất | Khi nào | Người nhận |
|---|---|---|
| `MSG.IMM10_RECALL_ACTIVATED` | Thông báo chuyển Active | Trưởng khoa có thiết bị bị ảnh hưởng (kèm danh sách, việc phải làm) |
| `MSG.IMM10_RECALL_ACTION_OVERDUE` | Dòng mở quá `action_deadline` | Recall User, trưởng khoa của dòng |
| `MSG.IMM10_RECALL_REPORT_DUE` | 3 ngày trước `report_due_date` | Recall Manager |
| `MSG.IMM10_RECALL_MATCH_ON_INTAKE` | Tạo tài sản / nghiệm thu khớp thu hồi Active | Người thao tác + Recall User |

### P1-E8.4 Shape đã chốt (code 15/12/2026)

Mọi endpoint authed, cap-gate `rbac.require("recall.read|write|create")` đầu hàm; quyền theo bản ghi do DocPerm + `permission_query_conditions` (`IMM Recall Asset Action`: Trưởng khoa → khoa mình, Vendor → tài sản được giao). Lỗi nghiệp vụ trả qua `nthrow(MSG.IMM10_RECALL_*)` (32 mã trong `utils/messages.py`).

| Endpoint | Tham số | `data` trả về |
|---|---|---|
| `list_recall_notices` | `filters` (JSON: `workflow_state`, `notice_type`, `source`, `required_action`, `device_model`, `search`), `page`, `page_size` ≤ 100 | `{items[], pagination{page,page_size,total}}`; item có `open_count` = `matched_count − closed_count` |
| `get_recall_notice` | `name` | mọi trường sửa được + `affected_models[{device_model,udi_di,model_name}]`, `unmatched_serials[]`, `serial_count`, `actions[]` (≤ 1000 dòng, đã lọc quyền), `counts{status:n}`, `allowed_actions[{action,label,next_state}]`, cờ `can_edit`, `can_match`, `can_add_action`, `can_block`, `auto_block`, `report_required` |
| `create_recall_notice` / `update_recall_notice` | `data` (JSON; `affected_models[]` thay toàn bộ bảng) | như `get_recall_notice` |
| `import_recall_serials` | `name`, `file_url` | `{imported, added, total}` |
| `run_recall_match` | `name` | `{matched, created, skipped, removed, unmatched_serials[], matched_count}` — `removed` = dòng «Chờ xử lý» không còn khớp, chỉ gỡ khi Draft/Under Review |
| `transition_recall_notice` | `name`, `action`, `data` (JSON: `not_applicable_evidence`, `not_applicable_file`, `report_file`) | như `get_recall_notice` |
| `list_recall_actions` | `filters` (JSON: `recall_notice`, `department`, `action_status`, `asset`, `match_basis`, `open_only`, `live_only`), `page`, `page_size` ≤ 200 | `{items[], pagination}`; item thêm `notice_title`, `required_action`, `notice_state`, `department_name`, `is_open`, `needs_manual_check` |
| `add_recall_action` | `recall_notice`, `asset` | 1 dòng (shape item ở trên) |
| `update_recall_action` | `name`, `data` (JSON: `action_status`, `action_taken`, `evidence`, `linked_repair`, `patient_impact_reported`, `incident_report`, `create_repair`) | 1 dòng; `action_status` chỉ tiến; `Đã trả lại` tạo nháp `Asset Transfer` (loại Return) vào `linked_transfer` |
| `block_recall_action` | `name`, `reason` | 1 dòng (`is_blocked = 1`) |
| `get_recall_result_report` | `name` | `{notice, title, workflow_state, …, summary{affected,isolated,fixing,fixed,returned,not_affected,pending,on_time,late,avg_processing_days}, by_status, by_department[], rows[], serial_count, unmatched_serials[]}` |
| `get_open_recalls_widget` | — | `{items[] (Under Review/Active/Reporting, + overdue_count), totals{notices,under_review,open_actions,overdue_actions,blocked_assets}}` |
| `get_recall_print` | `name`, `report_code`, `department?` | `{html, template{name,report_code,report_name,form_no,version,legal_reference}, columns[{key,label,source,fmt}], rows[], filename}` |

`check_asset_recall` giữ nguyên 8 trường; nguồn = dòng mở của chính tài sản trong thông báo Active/Reporting + thông báo Active theo model chưa chạy đối chiếu. `status` (Draft/Active/Closed) do Workflow ghi qua `update_field` của từng state.
