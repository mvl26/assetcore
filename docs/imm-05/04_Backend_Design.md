# IMM-05 — Backend Design

| Thuộc tính | Giá trị |
|---|---|
| Module | IMM-05 — Asset Document Repository |
| Template | 04_Backend_Design v4.1+ |
| Ngày tạo | 2026-05-08 |
| Trạng thái | Draft |

---

## §1 — Kiến trúc tổng thể

```
HTTP Request / Workflow Action / Frappe Scheduler
        │
        ▼
API Layer  ─ assetcore/api/imm05.py  (@frappe.whitelist, 16 endpoints)
        │
        ▼
Controller ─ doctype/asset_document/asset_document.py
             (AssetDocument: 11 VR + 4 business methods)
             doctype/document_request/document_request.py
        │
        ▼
Frappe ORM → MariaDB
             tabAsset Document
             tabDocument Request
             tabRequired Document Type
        │
        ▼
Side effects:
  - Frappe Version DocType (audit trail, track_changes=1)
  - Compliance tính on-the-fly từ tabAsset Document.workflow_state
  - Expiry Alert Log (tạo bởi scheduler)
  - Email Service (cảnh báo expiry, overdue requests)
```

**Language conventions:**

| Layer | Ngôn ngữ |
|---|---|
| Biến, function, class | English (snake_case) |
| Error message cho user | Tiếng Việt |
| Comment code | Tiếng Việt |
| Log message | English |

> **Trạng thái thực tế:** `services/imm05.py` **ĐÃ TỒN TẠI** (587 LOC). Service layer chứa 17 public functions (list, get, create, update, approve, reject, archive, get_asset_documents, dashboard, expiring, compliance_by_dept, history, create_request, get_requests, mark_exempt, check_expiry).
> Business methods vẫn còn trong controller (`asset_document.py`): `archive_old_versions` (on_update), `update_asset_completeness` (placeholder no-op v3), `_compute_document_status`. Compliance tính on-the-fly qua SQL trong `get_dashboard_stats()`. Refactor hoàn toàn sang service layer vẫn là backlog Sprint 10.

---

## §2 — DocType Design

### §2.1 Asset Document

**Config:**

| Property | Value |
|---|---|
| name | Asset Document |
| module | AssetCore |
| autoname | `format:DOC-{asset_ref}-{YYYY}-{#####}` |
| naming_rule | Expression |
| is_submittable | 0 |
| track_changes | 1 |
| track_views | 1 |
| title_field | `doc_type_detail` |
| sort_field | `modified` DESC |
| search_fields | `asset_ref, doc_type_detail, doc_number` |

**Fields summary (30 fields):**

| fieldname | fieldtype | reqd | in_list_view | Ghi chú |
|---|---|:---:|:---:|---|
| `workflow_state` | Link → Workflow State | — | ✓ | read_only, search_index |
| `asset_ref` | Link → AC Asset | ✓ | ✓ | search_index |
| `model_ref` | Link → IMM Device Model | — | — | auto-fetch, search_index |
| `is_model_level` | Check | — | — | Áp dụng toàn model |
| `clinical_dept` | Link → AC Department | — | — | fetch_from asset_ref.location, read_only |
| `source_commissioning` | Link → Asset Commissioning | — | — | read_only |
| `source_module` | Data | — | — | read_only |
| `doc_category` | Select | ✓ | ✓ | Legal/Technical/Certification/Training/QA |
| `doc_type_detail` | Data | ✓ | ✓ | title_field |
| `doc_number` | Data | ✓ | — | search_index |
| `version` | Data | ✓ | — | default "1.0" |
| `issued_date` | Date | ✓ | — | |
| `expiry_date` | Date | — | ✓ | search_index; reqd khi Legal/Certification (VR-07) |
| `issuing_authority` | Data | — | — | reqd khi Legal (VR-04) |
| `days_until_expiry` | Int | — | — | computed, read_only |
| `is_expired` | Check | — | — | computed, read_only |
| `file_attachment` | Attach | ✓ | — | VR-08 ext check |
| `file_name_display` | Data | — | — | read_only |
| `approved_by` | Link → User | — | — | read_only |
| `approval_date` | Date | — | — | read_only |
| `rejection_reason` | Small Text | — | — | reqd khi Rejected (VR-06) |
| `superseded_by` | Link → Asset Document | — | — | self-ref, read_only |
| `archived_by_version` | Data | — | — | read_only |
| `archive_date` | Date | — | — | read_only |
| `change_summary` | Small Text | — | — | reqd nếu version != "1.0" (VR-09) |
| `visibility` | Select | — | ✓ | Public/Internal_Only, default Public |
| `is_exempt` | Check | — | — | Miễn đăng ký NĐ98 |
| `exempt_reason` | Small Text | — | — | reqd nếu is_exempt=1 (VR-10) |
| `exempt_proof` | Attach | — | — | reqd nếu is_exempt=1 (VR-10) |
| `notes` | Text Editor | — | — | |

**Permissions:**

| Role | read | write | create | cancel | amend | delete |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| HTM Technician | ✓ | ✓ | ✓ | — | — | — |
| Biomed Engineer | ✓ | ✓ | ✓ | — | — | — |
| Tổ HC-QLCL | ✓ | ✓ | ✓ | — | — | — |
| Workshop Head | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| VP Block2 | ✓ | ✓ | — | ✓ | — | — |
| CMMS Admin | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Clinical Head | ✓ | — | — | — | — | — |

### §2.2 Document Request

**Config:** autoname `DOCREQ-{YYYY}-{MM}-{#####}`, track_changes=1, title_field=`doc_type_required`, sort_field=`due_date` ASC.

**Fields:** asset_ref (reqd), doc_type_required (reqd), doc_category (reqd), status (default Open), priority (default Medium), assigned_to (reqd), due_date (reqd), source_type (read_only), escalation_sent (read_only), request_note, fulfilled_by (read_only).

### §2.3 Required Document Type

**Config:** autoname=`field:type_name`. **Fields:** type_name, doc_category, has_expiry, is_mandatory, applies_to_asset_category, applies_when_radiation.

### §2.4 AC Asset Depreciation Schedule (child table)

Bảng con của `AC Asset` (field `depreciation_schedule`, fieldtype Table). 1 dòng = 1 kỳ khấu hao.

| Field | Type | Options | Mô tả |
|---|---|---|---|
| `period_number` | Int | — | Số thứ tự kỳ (1-based) |
| `scheduled_date` | Date | — | Ngày cuối kỳ (cron quét `<= today`) |
| `depreciation_amount` | Currency | VND | Khấu hao kỳ này |
| `accumulated_amount` | Currency | VND | Lũy kế tới cuối kỳ này (đã sàn) |
| `remaining_value` | Currency | VND | Book value cuối kỳ = `max(gross − accumulated, residual)` |
| `status` | Select | Pending / Executed / Cancelled | Trạng thái thực thi kỳ |
| `executed_on` | Date | — | Ngày cron đánh dấu Executed |
| `journal_entry` | Data | — | (Roadmap) link bút toán kế toán |

**Trường khấu hao trên `AC Asset` (parent):** `gross_purchase_amount` (nguyên giá), `residual_value` (giá trị thu hồi), `accumulated_depreciation` (lũy kế header), `current_book_value` (giá trị còn lại header), `depreciation_method` (Straight Line / Double Declining / Units of Production / None), `total_depreciation_months`, `depreciation_frequency` (Monthly / Quarterly / Yearly), `depreciation_start_date`.

**Định nghĩa nền tảng (dùng nhất quán toàn module):**

- `depreciable_base = gross_purchase_amount − residual_value` (phần được phép khấu hao).
- `residual_value` = giá trị thu hồi (salvage). NĐ98 / chuẩn kế toán VN: tài sản **không được khấu hao xuống dưới giá trị thu hồi**.

### §2.4.1 Kiểu dữ liệu số & ngưỡng tràn (money = decimal, KHÔNG dùng Int)

**Quy tắc bất biến:** mọi trường **tiền tệ** (đồng VND) PHẢI là `Currency`; **KHÔNG bao giờ** dùng `Int` cho tiền. Frappe ánh xạ fieldtype → cột MariaDB như sau:

| Fieldtype | Cột MariaDB | Trần (signed) | Dùng cho |
|---|---|---|---|
| `Int` | `int(11)` | **2,147,483,647 (~2.1 tỷ)** | ĐẾM: tháng / ngày / năm / số lượng / điểm / `lft`,`rgt` (luôn < 2.1 tỷ) |
| `Currency` (mặc định) | `decimal(21,9)` | **~999,999,999,999 (~1 nghìn tỷ)** | Trần mặc định Frappe |
| `Currency` + `length: 28` | `decimal(28,9)` | **~10¹⁹ VND ("long long"-scale)** | **TIỀN** (AssetCore): nguyên giá, khấu hao, book value, đơn giá, ngân sách, giá trị hợp đồng… |
| `Long Int` | `bigint(20)` | ~9.2 × 10¹⁸ | Số nguyên RẤT lớn (không phải tiền — không có phần thập phân đồng) |

- **Vì sao KHÔNG dùng `Int`/`Long Int` cho tiền:** `Int` tràn ngay khi giá trị > **~2.1 tỷ VND** (lỗi *Out of range value*). Một thiết bị y tế cao cấp (MRI/CT/Linac, 30–80 tỷ) sẽ **vỡ** nếu lưu bằng `Int`. `Currency` là decimal nên không tràn ở 2 tỷ; `Long Int` là số nguyên (không có phần thập phân) ⇒ không hợp để giữ tiền đồng có lẻ.
- **Mở rộng trần (đã áp dụng):** `Currency`/`Float`/`Percent` là **CONFIGURABLE decimal** (`frappe/database/schema.py::CONFIGURABLE_DECIMAL_TYPES`) — thuộc tính `length` của field đặt **width** cột (`decimal(width, precision)`). AssetCore đặt **`length: 28`** trên **mọi** trường tiền (38 field / 27 DocType) ⇒ cột `decimal(28,9)`: 19 chữ số phần nguyên ⇒ trần ~**10¹⁹ VND** (vượt mức `Long Int`/bigint mà user yêu cầu), GIỮ 9 chữ số thập phân (không đổi hành vi round/hiển thị). Phần nguyên cũ chỉ ~1 nghìn tỷ nên kể cả **tổng hợp toàn danh mục** (tổng giá trị bệnh viện / envelope ngân sách nhiều năm) cũng không còn nguy cơ tràn.
  - ⚠️ **Kích hoạt:** đổi `length` chỉ ghi vào DocType JSON; cột DB chỉ thực sự `ALTER decimal(21,9)→(28,9)` sau **`bench --site <site> migrate`** (widening — an toàn, không mất dữ liệu). Trước migrate, JSON đi trước DB là trạng thái bình thường của Frappe.
- **Tính toán khấu hao:** `services/depreciation.py` dùng `flt()` (float) xuyên suốt — không có phép toán `int()`/`cint()` nào trên số tiền ⇒ không cắt cụt / không tràn ở tầng tính.
- **Guard chống hồi quy:** `assetcore/tests/depreciation/test_depreciation_large_value.py` — `TestMoneyFieldsAreDecimalNotInt` (FAIL nếu trường tiền bị đổi sang `Int`/`Long Int`) + `TestMoneyColumnsWidenedToLongLong` (FAIL nếu thiếu `length: 28`, và xác minh `get_definition` Frappe → `decimal(28,9)`) + test pipeline 5 tỷ (preview → generate → executor) khẳng định lũy kế đạt ~4.5 tỷ không bị cắt.

### §2.5 Khấu hao — Planner vs Executor (NĐ98 / chuẩn kế toán)

Service `assetcore/services/depreciation.py` tách 2 trách nhiệm:

| Vai trò | Hàm | Ghi DB | Nhiệm vụ |
|---|---|---|---|
| **Planner** | `generate_schedule(asset)` / `preview_schedule(...)` | child rows (Pending) / không ghi | Sinh các dòng lịch; `remaining_value` đã sàn tại `residual_value` (dòng 174). |
| **Executor** | `run_due_depreciation(as_of, asset)` (cron daily + nút Cập nhật) | parent header `accumulated_depreciation` + `current_book_value`, đánh dấu rows Executed | Quét dòng Pending tới hạn, cộng dồn lên header. |

**Bug thiết kế gốc (Vòng 2 — Self-Correction):** Executor sàn book value tại `0.0` và **không** chặn trần lũy kế, trong khi Planner sàn tại `residual_value`. Hai con số lệch nhau → header asset khấu hao xuyên qua giá trị thu hồi xuống 0, sai NĐ98 + sai chuẩn kế toán. (Trước fix: `depreciation.py:251-252`.)

**5 INVARIANT bắt buộc** (4 cho Executor header + 1 cho read-path "Hết khấu hao"):

| ID | Invariant | Công thức |
|---|---|---|
| **INV-DEP-1** | Book value KHÔNG BAO GIỜ < residual | `current_book_value >= residual_value` (mọi thời điểm) |
| **INV-DEP-2** | Lũy kế KHÔNG BAO GIỜ vượt depreciable_base | `accumulated_depreciation <= gross − residual` |
| **INV-DEP-3** | Khớp Planner ↔ Executor | Sau kỳ cuối: `current_book_value (header) == remaining_value (dòng schedule cuối)`, chênh ≤ 0.01 |
| **INV-DEP-4** | Idempotent / no-over | Chạy lần 2 (không còn Pending tới hạn) → `accumulated` + `book_value` không đổi, `executed_rows = 0` |
| **INV-DEP-5** | Card count == drill rows | `len(list_assets_depreciation(depreciation_filter='fully_depreciated', page_size=lớn).items)` (de-dup theo `name`) `== get_depreciation_stats().fully_depreciated`. Đo trên data-live; cả 2 dùng chung SoT `is_fully_depreciated`. |

**Công thức chuẩn của Executor (thay cho `max(gross − new_acc, 0.0)`):**

```text
depreciable_base = max(gross − residual, 0)
new_acc          = min(prev_acc + inc, depreciable_base)   # INV-DEP-2: chặn trần
new_book         = max(gross − new_acc, residual)          # INV-DEP-1: sàn tại residual
```

> `min(..., depreciable_base)` xử lý trường hợp cron trễ → gộp nhiều kỳ + rounding kỳ cuối khiến `prev_acc + inc` > depreciable_base. `max(..., residual)` đảm bảo book value không xuống dưới giá trị thu hồi (≠ 0 khi residual > 0).

**Hệ quả accounting:** với tài sản đang ở kỳ cuối Pending, sau Executed `current_book_value == residual_value` (chênh ≤ 0.01 rounding), **không** = 0 khi residual > 0. Khớp với `remaining_value` dòng cuối của Planner (đã sàn tại residual).

### §2.5.1 SoT predicate "Hết khấu hao" + `depreciation_filter` (BR-05-15 / INV-DEP-5)

**Vấn đề (Self-Correction Vòng 30):** read-path "Hết khấu hao" có **2 chỗ** nhưng lệch nhau:
- `get_depreciation_stats` (`api/imm00.py:2242`) **inline** `book <= residual + 1` → đếm cho card KPI.
- `list_assets_depreciation` (`:2168`) **không có** predicate → ô KPI không drill được; FE chỉ hiển thị text câm (`DepreciationView.vue:189`) và status-filter thiếu lựa chọn (`:271`).

**Fix — predicate DUY NHẤT, module-level:**

```python
# assetcore/services/depreciation.py  (cạnh _clamp_book_value — gom logic floor/predicate về 1 chỗ)

def is_fully_depreciated(row: dict) -> bool:
    """SoT predicate "Hết khấu hao" — dùng CHUNG bởi stats (count) + list (drill).

    BR-05-15: fully_depreciated ⇔ configured ∧ current_book_value <= residual_value + 1.
    `+ 1` (1 VND) hấp thụ rounding kỳ cuối — KHÔNG inline lại biểu thức này ở nơi khác.
    Khi residual=0 ⇒ chỉ true khi book <= 1 (≈0), không kéo asset đang khấu hao dở vào tập.
    """
    gross    = flt(row.get("gross_purchase_amount") or 0)
    residual = flt(row.get("residual_value") or 0)
    book     = flt(row.get("current_book_value") if row.get("current_book_value") is not None else gross)
    method   = (row.get("depreciation_method") or "").strip()
    months   = int(row.get("total_depreciation_months") or 0)
    configured = bool(method and method != "None" and gross > 0 and months > 0)
    return configured and book <= residual + 1
```

> **Vị trí:** `services/depreciation.py` (cạnh `_clamp_book_value`) — KHÔNG để trong `api/imm00.py` để service-layer khác (report/IMM-17) tái dùng mà không import từ API. Public (no leading underscore) vì là contract liên-module.
> **Cấm:** KHÔNG inline lại `book <= residual + 1` ở `get_depreciation_stats` hay bất kỳ đâu khác — cả 2 read-path PHẢI gọi `is_fully_depreciated`.

**`get_depreciation_stats`** (`:2242`): thay biểu thức inline bằng `if is_fully_depreciated(a): totals["fully_depreciated"] += 1`. Giá trị `totals['fully_depreciated']` **KHÔNG đổi** (backward-compat: cùng tập, cùng số). Các key khác (`total_gross/accumulated/book/by_method/by_category/configured_count`) **KHÔNG đổi**.

**`list_assets_depreciation`** nhận tham số mới `depreciation_filter: str = ""`:

| Bước | Quy tắc |
|---|---|
| 1. DB filter | `method_filter / status_filter / category_filter` áp ở tầng `frappe.get_all` như cũ — KHÔNG clobber. |
| 2. Enrich | `_depr_enrich_row` set `configured`, `current_book_value` (cần cho predicate). |
| 3. Post-enrich filter | Nếu `depreciation_filter == 'fully_depreciated'` → giữ lại `[a for a in assets if is_fully_depreciated(a)]`. Áp **SAU** enrich (predicate cần `current_book_value/residual/configured`), AND với các filter DB sẵn có. |
| 4. Pagination total | Khi `depreciation_filter` set, `total` PHẢI == số phần tử thỏa SoT (đếm trên tập đã lọc), **KHÔNG** `frappe.db.count` thô bỏ qua predicate → items không lệch total. |

> **Lưu ý paging:** predicate phụ thuộc giá trị post-enrich (không có cột DB), nên để `total` chính xác và items không lệch khi `depreciation_filter` set, **lọc toàn tập rồi mới slice trang** (fetch all theo các DB-filter sẵn có → enrich → filter SoT → `total = len(filtered)` → slice `[offset:offset+pg_size]`). Khi `depreciation_filter` **rỗng**, giữ nguyên đường paging cũ (`frappe.db.count` + `limit_start/limit_page_length`) để không hồi quy hiệu năng.

**Không hồi quy:** INV-DEP-1 (book ≥ residual) + executor floor giữ nguyên; predicate chỉ **đọc**, không ghi DB.

---

### §2.6 SoT predicate "Đã hết hạn" + marker `expiry_status` (BR-05-16 / INV-EXP-1)

**Vấn đề (Self-Correction Vòng 19) — count-vs-drill divergence + dead-state:**
- **Count** `get_dashboard_stats` (`services/imm05.py:342`): `expired_not_renewed = DocumentRepo.count({"expiry_date": ["<", nowdate()]})` — đếm MỌI doc quá hạn **kể cả Archived/Rejected** (over-count compliance; doc đã thu hồi/lưu trữ KHÔNG phải gap còn sống — NĐ98 Điều 41).
- **Drill** FE `buildKpiFilter('expired')` + `buildExpiryFilter('expired')` (`documentFilters.ts:62,85`): emit `{workflow_state:'Expired'}`. NHƯNG `Expired` là **dead-state** — workflow `imm_05_document_workflow.json` không có transition nào `next_state=Expired` (scheduler chỉ set `is_expired=1`, không đổi `workflow_state`). → drill trả **0 dòng** ⇒ tile báo N nhưng list rỗng ⇒ **che giấu hồ sơ quá hạn còn hiệu lực**.

**Fix — predicate DUY NHẤT, module-level (mirror BR-05-15):**

```python
# assetcore/services/imm05.py  (module-level, cạnh class DocState)

def expired_filter(today: str | None = None) -> list[list]:
    """SoT predicate "Đã hết hạn" — dùng CHUNG bởi count (stats) + drill (list).

    BR-05-16: hồ sơ COMPLIANCE-GAP CÒN SỐNG ⇔
        expiry_date IS NOT NULL  ∧  expiry_date < today
        ∧  workflow_state NOT IN ('Archived','Rejected').
    - Loại Archived/Rejected: đã thu hồi/lưu trữ ⇒ KHÔNG phải gap còn sống (NĐ98 Điều 41).
    - Active/Draft/Pending Review quá hạn ĐẾM: thiết bị vận hành với giấy phép hết hạn PHẢI hiện.
    - KHÔNG dùng workflow_state='Expired' (dead-state, không transition nào dẫn vào).
    Trả **list-of-conditions** — dạng DUY NHẤT cho kết quả đồng nhất trên cả
    frappe.db.count (count) và frappe.get_all (drill); xem cảnh báo NULL-guard.
    """
    return [
        ["expiry_date", "is", "set"],                          # NULL-guard BẮT BUỘC
        ["expiry_date", "<", today or nowdate()],
        ["workflow_state", "not in", [DocState.ARCHIVED, DocState.REJECTED]],
    ]
```

> **⚠ NULL-guard `["expiry_date","is","set"]` là BẮT BUỘC (LL-BE-EXP-1, Self-Correction sau khi implement):** `frappe.db.count` (query_builder) và `frappe.get_all` (DatabaseQuery) xử lý `["<", date]` với hàng `expiry_date=NULL` **KHÁC NHAU** — `db.count` loại NULL, còn `get_all` bọc `ifnull()` nên hàng NULL **lại khớp** `< today`. Nếu thiếu NULL-guard, count (db.count) ≠ drill (get_all) ngay khi tồn tại 1 doc NULL-expiry còn-sống → **tái lập đúng count-vs-drill divergence** mà BR-05-16 đang vá. Vì lý do này predicate phải dùng **list-of-conditions** (không phải dict) + NULL-guard tường minh, KHÔNG phải tuỳ chọn. (Đã chứng minh bằng probe: dict `{"expiry_date":["<",t]}` cho `db.count=0` nhưng `get_all=1 NULL-row`; list-form `[["expiry_date","is","set"],...]` cho `count=1==get_all=1`.)
> **Vị trí:** module-level trong `services/imm05.py`. Public (no leading underscore) để test + (tương lai) report tái dùng.
> **Gộp với filter khác:** khi `list_documents` nhận marker `expiry_status='expired'`, các filter dict còn lại (doc_category, asset_ref, visibility) được chuyển sang list-of-conditions qua `_dict_to_conditions()` rồi AND với `expired_filter()`.
> **Cấm:** KHÔNG inline lại biểu thức này; KHÔNG còn literal `{"expiry_date": ["<", ...]}` trần (thiếu loại Archived/Rejected + thiếu NULL-guard) ở `get_dashboard_stats`; KHÔNG còn `{workflow_state:'Expired'}` ở bất kỳ filter builder FE nào (grep-guard).

**`get_dashboard_stats`** (`:342`): thay `DocumentRepo.count({"expiry_date": ["<", nowdate()]})` bằng `DocumentRepo.count(expired_filter())`. Giá trị `expired_not_renewed` GIẢM đúng phần Archived/Rejected quá hạn (tightening đúng compliance — không phải hồi quy).

**`list_documents`** nhận marker `expiry_status` trong `filters` (pop trước khi build Frappe filter):

| Bước | Quy tắc |
|---|---|
| 1. Pop marker | `status = filters.pop("expiry_status", "")` — marker semantic, KHÔNG phải field DB. |
| 2. Dịch | Nếu `status == "expired"` → `filters.update(expired_filter())` (merge AND với filter còn lại như `doc_category`, `asset_ref`). |
| 3. Visibility | `_apply_visibility_filter` áp như cũ (sau bước 2). |
| 4. Query | `DocumentRepo.list(filters, ...)` như cũ. |

> **INV-EXP-1 (đo được):** `get_dashboard_stats().kpis.expired_not_renewed` == `list_documents({"expiry_status":"expired"}, page_size=<đủ lớn>)` → `len(items)` (hoặc `pagination.total`), chênh = 0 cho mọi tập dữ liệu test. Cả hai gọi `expired_filter()`.
> **Counterexample test:** asset có 1 doc `workflow_state='Active'`, `expiry_date=today-5`, `is_expired=1` (cron set) → count đếm doc này (≥1) VÀ drill `{expiry_status:'expired'}` chứa đúng doc này. (Trước fix: drill `{workflow_state:'Expired'}` = 0 dòng.)

**Không hồi quy:** predicate chỉ **đọc**; không ghi DB; không đụng workflow transition (chỉ GỠ phantom đã-khai-báo-nhầm khỏi doc + filter, code scheduler vốn đã không thực thi nó).

---

## §3 — Workflow

### §3.1 Workflow states

| State | doc_status | Badge type | Terminal? |
|---|---|---|:---:|
| Draft | 0 | Success | — |
| Pending Review | 0 | Warning | — |
| Active | 1 | Success | — |
| Rejected | 0 | Danger | — |
| Archived | 2 | Default | ✓ (VR-05) |
| Expired | 1 | Default | ✓ (declared-dead — ADR-IMM-05-02) |

> **"Đã hết hạn" vẫn là thuộc tính DẪN XUẤT, KHÔNG phải state đang-dùng (BR-05-16).** Cờ `is_expired` (do `set_computed_fields`) + predicate `expired_filter()` (§2.6) là SoT của "hết hạn"; scheduler KHÔNG bao giờ set `workflow_state='Expired'` → **KHÔNG transition nào dẫn vào `Expired`** (dead-state, 0 inbound / 0 outbound).
>
> **Self-Correction (ADR-IMM-05-02, supersede ý định gỡ state ở Vòng 19):** cả `fixtures/workflow.json` lẫn `assetcore/workflow/imm_05_document_workflow.json` **hiện vẫn khai báo 6 state (gồm `Expired`)** — cleanup "gỡ state-def Expired" ở Vòng 19 được ghi trong doc nhưng **chưa từng áp** vào fixture. Quyết định (bounded để phục vụ server-driven CTA): **GIỮ `Expired` như terminal declared-dead**, KHÔNG gỡ trong change này (gỡ state-def là churn rủi ro, tiếp tuyến với việc CTA). Bản đồ `_DOC_VALID_TRANSITIONS` phủ `Expired → []` (§3.4). Ngữ nghĩa derived-expiry (bản vá thật của bug count-vs-drill) KHÔNG phụ thuộc việc state-def còn/mất → giữ nguyên. Xem ADR đầy đủ ở 02 §IV.3.

### §3.2 Transition matrix

| Action | From | To | Allowed roles |
|---|---|---|---|
| Gửi duyệt | Draft | Pending Review | Biomed Engineer, CMMS Admin |
| Phê duyệt | Pending Review | Active | Tổ HC-QLCL, CMMS Admin |
| Từ chối | Pending Review | Rejected | Tổ HC-QLCL, CMMS Admin |
| Gửi lại | Rejected | Pending Review | Biomed Engineer, CMMS Admin |
| Lưu trữ | Active | Archived | Compliance Manager, AssetCore Super Admin, System Manager |
| Hủy bỏ | Draft | Archived | Compliance Manager, AssetCore Super Admin, System Manager |
| Auto: Archived | Active | Archived | archive_old_versions (on new Active) |

> **Đã gỡ transition phantom `Auto: Expired (Active→Expired)`** (Vòng 19): khai báo cũ KHÔNG có trong workflow JSON và scheduler KHÔNG thực thi (chỉ set `is_expired=1`). Hết hạn không đổi state — xem §2.6 + §7.2.

> **⚠️ Self-Correction — drift fixture ↔ spec cho `Hủy bỏ (Draft→Archived)`:** §3.2 (bảng này) VÀ 02 §IV.3 state machine VÀ service `archive_document` (imm05.py: cho phép `Draft/Active → Archived`) VÀ FE (nút "Hủy bỏ" ở Draft) đều coi `Draft→Archived` là hợp lệ, **nhưng cả `fixtures/workflow.json` lẫn `assetcore/workflow/imm_05_document_workflow.json` HIỆN THIẾU cạnh này** (chỉ có `Draft→Pending Review`). Để server-driven CTA (§3.4) + invariant test xanh, **BE PHẢI thêm cạnh `Draft → Archived` (action "Hủy bỏ")** vào CẢ HAI file workflow, role = `Compliance Manager, AssetCore Super Admin, System Manager` (khớp gate operative `doc.approve` của nút — xem §3.4). Deploy: re-sync workflow fixture (bench migrate / reload). Runtime "Hủy bỏ" vốn đã chạy qua service `archive_document` (bypass `apply_workflow`) → thêm cạnh là để đồng bộ SSoT + invariant, KHÔNG đổi hành vi service.

### §3.3 Controller hook pattern

```python
# doctype/asset_document/asset_document.py

class AssetDocument(Document):
    def validate(self):
        self.auto_fetch_model_and_dept()
        self.vr_01_expiry_after_issued()
        self.vr_02_unique_doc_number()
        self.vr_04_legal_requires_authority()
        self.vr_05_no_state_regression()
        self.vr_07_legal_requires_expiry()
        self.vr_08_file_format_check()
        self.vr_09_change_summary_required()
        self.vr_10_exempt_fields_required()
        self.vr_11_exempt_doc_type_check()

    def before_save(self):
        self.vr_03_file_required_for_review()
        self.vr_06_rejection_reason_required()
        self.set_computed_fields()

    def on_update(self):
        if self.workflow_state == "Active":
            self.archive_old_versions()
            self.update_asset_completeness()
        # BR-05-16: KHÔNG còn nhánh "Expired" (dead-state đã gỡ). Hết hạn không
        # đổi workflow_state — completeness chỉ cần recompute khi state = Active.

    def on_trash(self):
        frappe.throw("Không được phép xóa tài liệu. Thay thế bằng lưu trữ.")
```

---

### §3.4 Server-driven CTA — `_DOC_VALID_TRANSITIONS` + enrich `get_document` (GATE-8 / LL-FE-51)

**Vấn đề (root cause):** `DocumentDetailView.vue` hardcode render nút CTA theo `doc.workflow_state === 'X'` (dead-gate client-side) → 2 lỗi: (a) **false-permissive** — user KHÔNG có `doc.approve` vẫn thấy nút "Phê duyệt"/"Từ chối" ở phiếu Pending Review, bấm mới nhận 403; (b) **drift** — thêm/đổi transition ở fixture mà quên sửa FE thì UI lệch state machine. Sửa ROOT CAUSE = server phát tập transition hợp lệ + cờ quyền; FE chỉ render theo server (KHÔNG so `workflow_state===`).

**SoT map (services/imm05.py — mirror `_CAL_VALID_TRANSITIONS` imm11:58):**

```python
# Keyed BẰNG DocState.* constants (KHÔNG literal). Codomain GROUNDED edge-by-edge
# fixtures/workflow.json 'IMM-05 Document Workflow' (6 state). Terminal Archived/Expired → [].
_DOC_VALID_TRANSITIONS: dict[str, list[str]] = {
    DocState.DRAFT:          [DocState.PENDING_REVIEW, DocState.ARCHIVED],  # Gửi duyệt · Hủy bỏ
    DocState.PENDING_REVIEW: [DocState.ACTIVE, DocState.REJECTED],         # Phê duyệt · Từ chối
    DocState.REJECTED:       [DocState.PENDING_REVIEW],                    # Gửi lại
    DocState.ACTIVE:         [DocState.ARCHIVED],                          # Lưu trữ
    DocState.ARCHIVED:       [],                                           # terminal
    DocState.EXPIRED:        [],                                           # declared-dead terminal (ADR-IMM-05-02)
}
```

**Enrich `get_document(name)`** — THÊM 2 khóa vào `data` (KHÔNG đổi/bỏ khóa cũ), NGAY TRƯỚC `return data`:

```python
data["allowed_transitions"] = _DOC_VALID_TRANSITIONS.get(doc.workflow_state, [])
data["can_approve"] = int(rbac.can("doc.approve"))
```

- `allowed_transitions: list[str]` — tập next-state hợp lệ từ `workflow_state` hiện tại. `.get(..., [])` = default-an-toàn cho state lạ.
- `can_approve: int` (0/1) — `int(rbac.can("doc.approve"))`; capability `doc.approve` → (Asset Document, "submit") trong `rbac.CAPABILITY_MAP`. KHÔNG truyền `doc` (chỉ hỏi cap ở mức doctype). Đây CHỈ là cờ ẩn/hiện nút; **BE vẫn enforce `_require_approve_role()` ở `approve/reject/archive_document`** (defense-in-depth — ẩn nút FE KHÔNG phải security control).

**INV-CTA-1 (invariant chống drift — test bắt buộc, 07 §III.4):** đọc `fixtures/workflow.json` entry `'IMM-05 Document Workflow'`, dựng `codomain[state] = {t.next_state}`. Assert: (1) `set(_DOC_VALID_TRANSITIONS.keys()) == set(states[])` (6 key); (2) với MỖI state `set(_DOC_VALID_TRANSITIONS[state]) == codomain[state]`; (3) codomain ⊆ `DocState` enum. Thêm/sửa transition mà quên map → RED.

> **Phụ thuộc BE:** invariant (2) chỉ xanh SAU khi thêm cạnh `Draft → Archived` vào `fixtures/workflow.json` (§3.2). `get_document` cần import `rbac` (đã có ở service).

---

## §4 — Service Layer (Controller Business Methods)

### §4.1 Hàm công khai (business methods)

| Method | Trigger | Logic tóm tắt |
|---|---|---|
| `auto_fetch_model_and_dept()` | `validate` | Đọc `Asset.item_code` → `model_ref`; `Asset.location` → `clinical_dept` |
| `set_computed_fields()` | `before_save` | `days_until_expiry = expiry_date - today`; `is_expired = (days < 0)`; `file_name_display` |
| `archive_old_versions()` | `on_update` + `approve_document` API | Query Active docs cùng (asset_ref + doc_type_detail) ≠ self → set Archived + superseded_by, archived_by_version, archive_date |
| `update_asset_completeness()` | `on_update` | **⚠️ NO-OP (v3)** — placeholder, returns immediately. Compliance tính on-the-fly qua SQL trong `get_dashboard_stats()`. |

### §4.2 Validation Rules (11 VR)

```python
# Ví dụ VR-01 và VR-07

EXEMPT_DOC_TYPES = {"Chứng nhận đăng ký lưu hành", "Giấy phép nhập khẩu"}
ALLOWED_FILE_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".docx"}

def vr_01_expiry_after_issued(self):
    if self.expiry_date and self.issued_date:
        if self.expiry_date <= self.issued_date:
            frappe.throw(
                "VR-01: Ngày hết hạn phải sau ngày cấp."
            )

def vr_07_legal_requires_expiry(self):
    if self.doc_category in ("Legal", "Certification") and not self.expiry_date:
        frappe.throw(
            "VR-07: Tài liệu Legal/Certification bắt buộc có Ngày hết hạn."
        )
```

> **Ghi chú:** IMM-05 chưa dùng `ServiceError(ErrorCode.X, msg)` pattern — logic nằm trong controller dùng `frappe.throw()`. Khi refactor sang service layer, áp dụng pattern chuẩn AssetCore.
>
> **⚠️ Bug VR-03:** `vr_03_file_required_for_review()` trong controller kiểm tra `workflow_state == "Pending_Review"` (underscore) thay vì `"Pending Review"` (space) — VR-03 không được kích hoạt khi nào cả. Cần sửa: `"Pending_Review"` → `"Pending Review"` trước khi deploy.

### §4.3 `_compute_document_status` — enum SSoT 5 giá trị

**Ground truth** (`assetcore/assetcore/doctype/asset_document/asset_document.py`, module-level function — KHÔNG phải method):

```python
def _compute_document_status(pct: float, has_expiring: bool, has_expired: bool, is_exempt: bool) -> str:
    """Tính custom_document_status enum cho Asset."""
    if is_exempt:
        return "Compliant (Exempt)"
    if has_expired:
        return "Non-Compliant"
    if has_expiring:
        return "Expiring_Soon"
    if pct >= 100:
        return "Compliant"
    return "Incomplete"
```

> **Self-Correction CR-75:** snippet cũ ở mục này ghi sai chữ ký (`self`, thứ tự `is_exempt, has_expired, days_min`, so sánh `0 <= days_min <= 30` bên trong hàm). Chữ ký thật là 4 tham số **thuần** `(pct, has_expiring, has_expired, is_exempt)` và ngưỡng 30 ngày do **call-site** quyết định. Đã đồng bộ theo code.

**Trạng thái trước CR-75:** hàm này có **0 lời gọi runtime** (dead SSoT) — enum 5 giá trị chỉ tồn tại trong docs/trace (BR-05-08, [09 §Traceability](./09_Release.md)) trong khi `get_asset_documents` tự phát bộ từ vựng thứ hai `Complete|Incomplete`. CR-75 **kích hoạt lại** hàm: `services/imm05.py::get_asset_documents` **lazy-import** và gọi nó (Pattern B cross-module — import trong thân hàm, tránh circular ở app-load):

```python
from assetcore.assetcore.doctype.asset_document.asset_document import _compute_document_status
```

**Boundaries:** **Always** — chỉ MỘT nơi sinh 5 giá trị này (hàm trên). **Never** — copy 5 literal sang `services/imm05.py`, đổi thứ tự nhánh, hay thêm giá trị thứ 6. Cần chặn dương-tính-giả ⇒ **thu hẹp đối số tại call-site** (§4.4 B6), KHÔNG sửa hàm.

> **v3 change:** Compliance không còn cache trên AC Asset fields `custom_document_status` / `custom_doc_completeness_pct`. Tính on-the-fly bằng SQL EXISTS trên `tabAsset Document.workflow_state` trong `api/imm05.get_compliance_by_dept`.

### §4.4 `get_asset_documents` — hợp đồng service (CR-75)

Đặc tả nghiệp vụ đầy đủ + ví dụ payload: [05 §2.7 / §2.7.a](./05_API_Specification.md). Mục này chốt phần **thực thi**.

**Chữ ký & bố cục (giữ nguyên vị trí `services/imm05.py`, khối "Asset-centric views"):**

```python
@rowscoped
def get_asset_documents(asset: str) -> dict: ...
```

**Helper mới — cặp song sinh Python của `expired_filter()`:**

```python
def is_expired_row(row: dict, today: str | None = None) -> bool:
    """SSoT 'Đã hết hạn' cho row ĐÃ nạp — PHẢI trùng khít `expired_filter()` (INV-EXP-2)."""
```

- Đặt **ngay dưới** `expired_filter()` để hai predicate nằm cạnh nhau (đọc là thấy lệch).
- Ba mệnh đề, đúng thứ tự và đúng ngữ nghĩa của `expired_filter()`: `expiry_date` có giá trị (NULL-guard) ∧ `getdate(expiry_date) < getdate(today or nowdate())` ∧ `workflow_state not in _EXPIRED_EXCLUDED_STATES`.
- **Never:** viết `date_diff(...) < 0` ở nơi khác; đọc cột đã lưu `is_expired`; để FE/mobile so ngày.

**Truy vấn (thứ tự bắt buộc — xem 05 §2.7.a B8):**

| # | Repo call | `scope` | Vì sao |
|---|---|---|---|
| 1 | `AssetRepo.exists(asset)` | — | 404 `MSG.IMM05_ASSET_NOT_FOUND` (giữ nguyên) |
| 2 | **V** `DocumentRepo.list(_apply_visibility_filter({...}), ...)` | mặc định `"user"` | giữ role-gate + row-scope ⇒ 403 in-envelope phát ra TRƯỚC bước 3 |
| 3 | **C** `DocumentRepo.list({"asset_ref": asset}, scope=LIST_SCOPE_INTERNAL, ...)` | `"internal"` | aggregate org-truth (ADR-IMM05-03) — khai `internal` để **ý-định-hiện-ra-mặt-chữ**, KHÔNG mượn `"system"` |
| 4 | `RequiredDocumentTypeRepo.list({"is_mandatory": 1}, fields=["type_name", "applies_to_asset_category"])` | mặc định `"user"` | master data; `AssetCore System User` đã có DocPerm read ⇒ không phát sinh 403 mới |

`fields` của C tối thiểu: `["doc_type_detail", "workflow_state", "expiry_date", "is_exempt"]` (KHÔNG select `is_expired` — chống nhầm cột stale). `page_size` ≥ 500 như hiện tại.

**Hiệu năng:** +1 query (C) + 1 `get_value` (asset_category) so với bản cũ; không N+1 (mọi phân loại chạy trên tập đã nạp). Ngân sách [02 §V.1](./02_Analysis_Design.md) P95 < 1.5s giữ nguyên.

**Migration:** **KHÔNG** đổi DocType, **KHÔNG** field mới, **KHÔNG** fixture ⇒ **KHÔNG `bench migrate`**. Toàn bộ CR-75 là read-path.

**Boundaries (Always / Never) — CR-75:**

- **Always:** dẫn xuất tại thời điểm đọc; MỘT predicate hết-hạn; mọi khoá luôn xuất hiện (kể cả mảng rỗng); mảng sort A→Z; lỗi nghiệp vụ = envelope trên HTTP-200.
- **Never:** trả cột đã lưu `is_expired`; tính completeness trên tập đã lọc visibility; đổi `expired_filter()` / `list_documents` / `get_dashboard_stats` (BR-05-16 đã chốt, ngoài phạm vi); thêm `applies_when_radiation` vào mẫu số (CR-75b); ~~thêm `file_url` (CR-61(b), họ G6)~~ → **SUPERSEDED bởi AC-CR-81, xem §4.4-bis**; `bench migrate`.
- **Ask first:** đổi ngưỡng 30 ngày; đổi nghĩa `hidden_count`; bỏ khoá cũ nào.

---

### §4.4-bis `get_asset_documents` — 5 khoá TỆP batch-resolve (AC-CR-81)

Hợp đồng nghiệp vụ đầy đủ: [05 §2.7.c](./05_API_Specification.md). Mục này chốt **thực thi** (BE Bước-4).

> ✅ **ĐÃ HIỆN THỰC (2026-07-27, BE Bước-4)** đúng code-shape dưới đây: `_DT_FILE` @`services/imm05.py:450` · `_EMPTY_FILE_META` @`:453-455` · `_resolve_file_meta` @`:458-502` · `_DOSSIER_ROW_FIELDS` += `file_attachment` @`:443` · call-site batch @`:675-678` · `pop`+`update` @`:683-685`. `_DOSSIER_COMPUTE_FIELDS` @`:448` **0 ký tự đổi** (AC4). Test: `test_imm05.py::TestAssetDossierFileMeta` 12 TC ⇒ module **91 OK**; mutation ×4 ĐỎ-đúng-chỗ (xem [07 §III.2.b](./07_Testing_QA.md)). ⚠️ **BLOCKED-RELOAD** — HTTP live cần USER reload gunicorn `--preload`.

**Helper mới — batch-resolve, đặt NGAY TRÊN `get_asset_documents` trong khối "Asset-centric views":**

```python
_DT_FILE = "File"

#: Khoá tệp phát ra MỖI dòng hồ sơ (AC-CR-81). Giá trị RỖNG là "" / 0 — KHÔNG None.
_EMPTY_FILE_META: dict = {
    "file_url": "", "file_name": "", "file_size": 0, "is_private": 0, "has_file": 0,
}


def _resolve_file_meta(urls: set[str]) -> dict[str, dict]:
    """{file_url → metadata} cho tập URL ĐÃ DEDUP — ĐÚNG 1 query `File` (INV-FILE-4).

    `urls` PHẢI là URL của các dòng ĐƯỢC XEM (tập V đã lọc visibility) — KHÔNG bao giờ
    của tập C (INV-FILE-6). Query chạy system-scope (`ignore_permissions=True`) vì `File`
    có mô hình quyền riêng: persona KTV không có DocPerm `File` ⇒ query permission-aware
    trả rỗng và MỌI dòng sẽ `has_file=0` cho đúng nhóm dùng chính (dead-gate — cùng
    class-of-bug ADR-IMM09-SPARE-02). Chỉ đọc 4 field METADATA, KHÔNG đọc nội dung tệp.
    """
    if not urls:
        return {}                      # KHÔNG phát `IN ()` — 0 query khi tập rỗng
    rows = frappe.get_all(
        _DT_FILE,
        filters={"file_url": ["in", sorted(urls)]},
        fields=["file_url", "file_name", "file_size", "is_private"],
        order_by="creation asc",       # 2 File cùng URL ⇒ bản đầu tiên THẮNG (tất định)
        limit_page_length=0,
        ignore_permissions=True,
    )
    meta: dict[str, dict] = {}
    for r in rows:
        meta.setdefault(r["file_url"], {
            "file_url": r["file_url"],
            "file_name": r.get("file_name") or r["file_url"].rsplit("/", 1)[-1],
            "file_size": int(r.get("file_size") or 0),
            "is_private": int(r.get("is_private") or 0),
            "has_file": 1,
        })
    return meta
```

**Thay đổi trong `get_asset_documents` (chỉ nhánh hiển thị V):**

1. `_DOSSIER_ROW_FIELDS` += `"file_attachment"` — **13 field select**. `_DOSSIER_COMPUTE_FIELDS` **KHÔNG đụng** (AC4).
2. Trước vòng group: `file_meta = _resolve_file_meta({(d.get("file_attachment") or "").strip() for d in visible} - {""})`.
3. Trong vòng group, ngay sau `row = dict(d)`:

```python
raw_url = (row.pop("file_attachment", "") or "").strip()   # THÔ KHÔNG BAO GIỜ ra response
row.update(file_meta.get(raw_url) or _EMPTY_FILE_META)      # mồ côi ⇒ 5 khoá rỗng (INV-FILE-2/3)
```

> `row.update(_EMPTY_FILE_META)` dùng **bản sao** giá trị (dict literal phẳng, chỉ scalar) — nếu đổi sang cấu trúc lồng thì PHẢI `dict(_EMPTY_FILE_META)` để không chia sẻ tham chiếu giữa các dòng.

**Vì sao `pop` chứ không "đừng select":** cần chính giá trị thô để tra `file_meta`, nhưng nó **không được** ra response (INV-FILE-8 + closed-schema OAS `additionalProperties:false` ⇒ khoá thứ 19 làm vỡ codegen client).

**Kiểu dữ liệu:** ép `int(...)` tường minh cho `file_size` / `is_private` / `has_file`. Frappe trả `Check` là `int`, nhưng `bool` lọt vào (vd `bool(...)`) sẽ **không** bị JSON bắt lỗi và làm `type(x) is int` sai — INV-FILE-7 (quirk CR-01).

**Hiệu năng:** +**1** query/lượt gọi (hoặc 0 khi không dòng nào đính tệp) — **không** phụ thuộc số dòng. Ngân sách P95 < 1.5s ([02 §V.1](./02_Analysis_Design.md)) giữ nguyên.

**Migration:** 0 DocType, 0 field mới, 0 fixture ⇒ **KHÔNG `bench migrate`**. Read-path thuần (nhưng **BLOCKED-RELOAD**: sửa `.py` ⇒ cần user reload gunicorn `--preload` mới thấy trên HTTP live).

**Boundaries — §4.4-bis:**

- **Always:** 1 helper SSoT `_resolve_file_meta`; tập vào = URL của tập **V**; `pop` `file_attachment`; ép `int`.
- **Ask first:** khoá thứ 6; endpoint stream tệp; áp cùng khuôn cho `list_documents`/`get_document`.
- **Never:** gọi `_resolve_file_meta` **trong** vòng lặp dòng (N+1); truyền tập **C** vào; đọc `file_name_display`; chạm `_dossier_compliance`; để `file_attachment` lọt vào response.

---

## §5 — API Layer

### §5.1 Constants & helpers

```python
# assetcore/api/imm05.py

_DOCTYPE = "Asset Document"
_INTERNAL_ONLY_ROLES = {
    "HTM Technician", "Tổ HC-QLCL", "Biomed Engineer",
    "Workshop Head", "CMMS Admin", "System Manager"
}
_APPROVE_ROLES = {"Biomed Engineer", "Tổ HC-QLCL", "CMMS Admin"}
_EXEMPT_ROLES  = {"Tổ HC-QLCL", "CMMS Admin", "Workshop Head"}

def _ok(data: dict) -> dict:
    return {"success": True, "data": data}

def _err(msg: str, code: str = "ERROR") -> dict:
    return {"success": False, "error": msg, "code": code}

def _can_see_internal() -> bool:
    """Trả True nếu session user thuộc _INTERNAL_ONLY_ROLES."""
    roles = frappe.get_roles(frappe.session.user)
    return bool(_INTERNAL_ONLY_ROLES & set(roles))

def _apply_visibility_filter(filters: dict) -> None:
    """Inject visibility filter cho user không thuộc nội bộ."""
    if not _can_see_internal():
        filters["visibility"] = ["in", ["Public", "", None]]
```

### §5.2 Pattern endpoint chuẩn

```python
@frappe.whitelist()
def approve_document(name: str) -> dict:
    """Phê duyệt Asset Document — chuyển Pending Review → Active.

    Args:
        name: Asset Document name.
    Returns:
        AssetCore envelope {"success": true/false, "data"/"error": ...}
    """
    try:
        doc = frappe.get_doc(_DOCTYPE, name)
        if not doc:
            return _err("Không tìm thấy tài liệu.", "NOT_FOUND")

        if doc.workflow_state != "Pending Review":
            return _err(
                f"Trạng thái hiện tại '{doc.workflow_state}' không thể phê duyệt.",
                "INVALID_STATE"
            )

        roles = frappe.get_roles(frappe.session.user)
        if not (_APPROVE_ROLES & set(roles)):
            return _err("Bạn không có quyền phê duyệt tài liệu.", "FORBIDDEN")

        # Archive older Active versions
        older = frappe.get_all(
            _DOCTYPE,
            filters={
                "asset_ref": doc.asset_ref,
                "doc_type_detail": doc.doc_type_detail,
                "workflow_state": "Active",
                "name": ["!=", name],
            },
            pluck="name",
        )
        for old_name in older:
            old_doc = frappe.get_doc(_DOCTYPE, old_name)
            old_doc.workflow_state = "Archived"
            old_doc.superseded_by = name
            old_doc.archived_by_version = doc.version
            old_doc.archive_date = frappe.utils.today()
            old_doc.save(ignore_permissions=True)

        doc.workflow_state = "Active"
        doc.approved_by = frappe.session.user
        doc.approval_date = frappe.utils.today()
        doc.save(ignore_permissions=True)

        return _ok({
            "name": doc.name,
            "new_state": "Active",
            "approved_by": doc.approved_by,
        })

    except frappe.DoesNotExistError:
        return _err("Không tìm thấy tài liệu.", "NOT_FOUND")
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "imm05.approve_document")
        return _err("Lỗi hệ thống khi phê duyệt.", "INTERNAL_ERROR")
```

---

## §6 — Audit Trail

| Trigger | Mechanism | Lưu ở đâu |
|---|---|---|
| Mọi field update | `track_changes=1` trên DocType | Frappe Version DocType |
| View document | `track_views=1` trên DocType | Frappe View Log |
| Workflow transition | Frappe Workflow Engine | Version DocType + workflow_state |
| Approve/Reject | API set `approved_by`, `approval_date`, `rejection_reason` | Asset Document fields |
| Archive (auto) | `archive_old_versions()` | `superseded_by`, `archived_by_version`, `archive_date` |
| Expiry alert sent | Scheduler | Expiry Alert Log DocType |
| Exempt | `mark_exempt()` API | Asset Document với `is_exempt=1`, `source_module="IMM-05-Exempt"` |

Truy xuất audit: `imm05.get_document_history(name)` — wrap Frappe Version DocType.

---

## §7 — Scheduler

**File ground truth:** `assetcore/services/imm05.py` (KHÔNG có `assetcore/tasks.py` trong app này).

### §7.1 Đăng ký hooks.py (thực tế 2026-05-14)

```python
scheduler_events = {
    "daily": [
        # ... entries khác ...
        "assetcore.services.imm05.check_document_expiry",   # IMM-05 — đã đăng ký
        # update_asset_completeness + check_overdue_document_requests:
        # CHƯA implement trong services/imm05.py — backlog Sprint 7+.
    ]
}
```

> **Drift flag:** Hai job `update_asset_completeness` và `check_overdue_document_requests` được mô tả phía dưới như spec dự kiến — chưa có hàm thực trong code. Khi implement xong cần đăng ký thủ công trong `hooks.py`.

### §7.2 `assetcore.services.imm05.check_document_expiry` — Daily

> **BR-05-16 — scheduler KHÔNG đổi workflow_state.** Khi `expiry_date < today` job set cờ **derived** `is_expired=1` (đường code thực tế `services/imm05.py:82` đã làm vậy), KHÔNG `workflow_state="Expired"`. Doc quá hạn giữ nguyên state còn-sống (Active/...) và được KPI/drill "Đã hết hạn" bắt qua predicate `expired_filter()` (§2.6). Pseudocode dưới minh họa nhánh milestone; nhánh `milestone==0` chỉ set `is_expired=1`.

```python
def check_document_expiry() -> None:
    """Gửi alert expiry và set cờ is_expired (derived) cho tài liệu đến hạn.

    Milestones: 90 ngày (Info), 60 ngày (Warning), 30 ngày (Critical), 0 ngày (Danger).
    Idempotent: bỏ qua nếu Expiry Alert Log đã tồn tại hôm nay cho cùng doc.
    """
    today = frappe.utils.today()
    milestones = [90, 60, 30, 0]

    for milestone in milestones:
        target_date = frappe.utils.add_days(today, milestone)
        docs = frappe.get_all(
            "Asset Document",
            filters={"workflow_state": "Active", "expiry_date": target_date},
            pluck="name",
        )
        for name in docs:
            already_sent = frappe.db.exists(
                "Expiry Alert Log",
                {"asset_document": name, "alert_date": today}
            )
            if already_sent:
                continue

            frappe.get_doc({
                "doctype": "Expiry Alert Log",
                "asset_document": name,
                "milestone_days": milestone,
                "expiry_date": target_date,
                "alert_date": today,
            }).insert(ignore_permissions=True)

            if milestone == 0:
                # BR-05-16: chỉ set cờ derived — KHÔNG đổi workflow_state.
                frappe.db.set_value("Asset Document", name, "is_expired", 1)
```

### §7.3 `update_asset_completeness` — Daily 01:00 *(Not yet implemented)*

Batch chạy `update_asset_completeness()` trên mọi Asset có doc thay đổi gần đây. Tính `nearest_expiry` qua SQL aggregate. **Hiện chưa có hàm trong `services/imm05.py`** — logic `_compute_document_status` chạy realtime trên `on_update` controller, chưa batch.

### §7.4 `check_overdue_document_requests` — Daily *(Not yet implemented)*

```python
def check_overdue_document_requests() -> None:
    """Đánh dấu Document Request quá hạn và gửi email escalation."""
    today = frappe.utils.today()
    overdue = frappe.get_all(
        "Document Request",
        filters={"status": "Open", "due_date": ["<", today]},
        pluck="name",
    )
    for name in overdue:
        req = frappe.get_doc("Document Request", name)
        req.status = "Overdue"
        req.escalation_sent = 1
        req.save(ignore_permissions=True)
        # Email Workshop Head + VP Block2
```

---

## §8 — Integration & Cross-module

### §8.1 Module dependencies

| Phụ thuộc | Chiều | Mục đích |
|---|---|---|
| IMM-04 → IMM-05 | Inbound | `imm04_asset_released` event → auto create Asset Document cho commissioning |
| IMM-05 → IMM-04 | Outbound | GW-2 compliance gate: IMM-04 query Active CN ĐK lưu hành hoặc is_exempt |
| IMM-05 → IMM-13 | Outbound | Asset retired → archive all Active docs |

### §8.2 doc_events (ground truth 2026-05-14)

```python
# assetcore/hooks.py
doc_events = {
    "Asset Document": {
        # IMM-16 Compliance realtime evaluation (KHÔNG phải IMM-05 — listener cross-module)
        "on_update": "assetcore.services.imm16.eval_imm05_realtime",
    },
}
```

> IMM-05 controller (`asset_document.py`) tự handle archive cũ + completeness compute trong `validate`/`on_update` — không qua `doc_events` riêng.

### §8.3 Fixtures

| File | Nội dung |
|---|---|
| `fixtures/imm00_custom_fields.json` | 4 custom fields trên Asset (completeness_pct, document_status, summary, nearest_expiry) — cần verify sau v3 |
| `workflow/imm_05_document_workflow.json` | Workflow LIVE (6 states, 10 transitions) |
| Required Document Type records | Seed: CN ĐK lưu hành, CO, CQ, User Manual, Warranty, Giấy phép nhập khẩu, Giấy phép bức xạ |

---

## §9 — Migration & Patch

| Phiên bản | Migration |
|---|---|
| 1.x → 2.0.0 | Thêm fields: `change_summary`, `is_exempt`, `exempt_reason`, `exempt_proof`, `archived_by_version`, `archive_date`, `is_model_level` — chạy `bench migrate` |
| v2 → v3 | Remove `custom_document_status`, `custom_doc_completeness_pct` khỏi AC Asset. Compliance on-the-fly. |

**Backfill scripts:**

```python
# Set is_exempt=0 cho docs cũ
frappe.db.sql("UPDATE `tabAsset Document` SET is_exempt=0 WHERE is_exempt IS NULL")

# Set version="1.0" default
frappe.db.sql(
    "UPDATE `tabAsset Document` SET version='1.0' WHERE version IS NULL OR version=''"
)

# Recompute computed fields
for name in frappe.get_all("Asset Document",
                            filters={"expiry_date": ["is", "set"]}, pluck="name"):
    d = frappe.get_doc("Asset Document", name)
    d.set_computed_fields()
    d.db_update()
```

---

## §10 — Non-functional

| Quan tâm | Chiến lược |
|---|---|
| Concurrency | `archive_old_versions()` idempotent; Frappe optimistic locking tự xử lý |
| Caching | Compliance on-the-fly — không cache để tránh drift |
| Logging | `frappe.log_error(frappe.get_traceback(), "imm05.<function>")` |
| Idempotency | Scheduler check `Expiry Alert Log` trước khi tạo mới |
| Retention | NĐ98 Điều 41: 10 năm. `on_trash` block xóa — chỉ archive |
| File upload | Via Frappe File API `/api/method/upload_file`. IMM-05 nhận path vào `file_attachment` |

---

## DoD Checklist

- [x] Kiến trúc 3-tier documented với tech-debt note
- [x] DocType schema đầy đủ 3 DocTypes (fields, permissions, indexes)
- [x] Workflow 6 states + 10 transitions + controller hook pattern
- [x] 11 VR documented với code snippet
- [x] 4 business methods documented
- [x] API layer constants + pattern endpoint chuẩn
- [x] Audit trail triggers table
- [x] 3 Scheduler jobs với logic + hooks.py registration
- [x] Cross-module integration + doc_events + fixtures
- [x] Migration + backfill scripts
- [x] Non-functional concerns table


---

## §P1-E1 — Backend: phân loại A/B/C/D (NT-05) · bổ sung 14/12/2026

> Nghiệp vụ, BR và gap: [`02_Analysis_Design.md` §P1-E1](./02_Analysis_Design.md). Phần EM ở [`../imm-08/04_Backend_Design.md` §P1-E1](../imm-08/04_Backend_Design.md). Trạng thái: **LIVE 15/12/2026** (nhánh `claude/p1-e1-classification-em-ca5339`) — hiện trạng ở §P1-E1.6.

### §P1-E1.1 Thay đổi DocType (JSON trong app, không dùng Custom Field qua UI — COO §0)

| DocType | Fieldname | Kiểu | Thuộc tính | BR |
|---|---|---|---|---|
| `IMM Device Model` | `byt_device_class` | Select `\nA\nB\nC\nD` | reqd, in_list_view, in_standard_filter, đặt trong `section_class` | BR-05-26 |
| `IMM Device Model` | `classification_basis` | Small Text | reqd (mọi loại) | BR-05-32 |
| `IMM Device Model` | `classification_doc` | Attach | `mandatory_depends_on: eval:in_list(["C","D"], doc.byt_device_class)` | BR-05-32 |
| `IMM Device Model` | `registration_no` | Data | nguồn dự phòng số lưu hành (OQ-E1-03) | BR-05-34 |
| `IMM Device Model` | `registration_expiry` | Date | nguồn dự phòng hạn số lưu hành | BR-05-34 |
| `IMM Device Model` | `is_ivd` | Check | default 0 | — |
| `IMM Device Model` | `intl_class` | Select `\nClass I\nClass IIa\nClass IIb\nClass III\nKhác` | mô tả "Chỉ tham khảo" | BR-05-29 |
| `IMM Device Model` | `stores_patient_data` | Check | default 0 (dùng ở E4) | — |
| `IMM Device Model` | `medical_device_class` | (giữ) | **bỏ reqd, hidden=1**, xoá ở phiên bản sau | BR-05-30 |
| `AC Asset` | `byt_device_class` | Select `\nA\nB\nC\nD` | read_only=1, `fetch_from: device_model.byt_device_class`, in_standard_filter | BR-05-27 |
| `AC Asset` | `medical_device_class` | (giữ) | hidden=1, bỏ fetch | BR-05-30 |
| `Asset Commissioning` | `risk_class` | Select `\nA\nB\nC\nD` | read_only=1, fetch từ model của phiếu (bỏ `Radiation`) | BR-05-28 |

Ghi chú `fetch_from` của `Asset Commissioning`: phiếu hiện liên kết model qua `master_item` (thấy ở `is_radiation_device` fetch `master_item.is_radiation_device`). BE xác nhận đúng trường liên kết trước khi viết `fetch_from`.

### §P1-E1.2 Controller / service

| Chỗ sửa | Thay đổi | BR / ADR |
|---|---|---|
| `imm_device_model.py::_auto_map_risk_classification` | Suy `risk_classification` từ `byt_device_class` theo bảng A→Low, B→Medium, C→High, D→Critical; `is_radiation_device` không nâng mức (bỏ dòng `("Class III", True): "Critical"`). Hằng số đặt ở **một** chỗ (`services/shared/constants.py`), `services/imm04.py:_RISK_CLASS_MAP` dùng lại | ADR-IMM05-08 |
| `imm_device_model.py::validate` | Đổi `byt_device_class` → `log_audit_event` (giá trị cũ, mới) | BR-05-33 |
| `services/imm04.py::_resolve_risk_class`, `create_ac_asset` | Bỏ nhánh `Radiation`; không ghi `medical_device_class`; `byt_device_class` để fetch | BR-05-27, BR-05-28 |
| `services/imm04.py::check_auto_clinical_hold`, `gate_g04_applies` | Điều kiện bức xạ chỉ đọc `is_radiation_device`; điều kiện C/D đọc `risk_class` (đã là A–D) | BR-05-28 |
| `services/imm09.py::RiskClass`, `_SLA_MATRIX`; `services/notifications.py:1135` | Khoá theo `risk_classification` (Low…Critical) thay cho Class I–III. Bảng giờ SLA giữ nguyên giá trị: III ↔ High/Critical, II ↔ Medium, I ↔ Low | ADR-IMM05-08 |
| Ghi `AC Asset` qua API | Bỏ `byt_device_class` khỏi danh sách trường được ghi (chặn ghi tay) | BR-05-27 |
| `services/imm06.py:733`, `:786`, `:804` | **Sửa cùng đợt E1** (OQ-E1-08): thay so sánh `== "Class III"` bằng `risk_classification in ("High", "Critical")`; `total_assets_class3` đếm theo cùng điều kiện | G-E1-08 |

### §P1-E1.3 Patch migrate (`patches/v3_3/NNN_e1_byt_device_class.py`)

1. Chạy sau khi DocType JSON đã sync. Không ghi giá trị vào `byt_device_class` (BR-05-30, ADR-IMM05-09).
2. Đặt `Asset Commissioning.risk_class = ''` với bản ghi đang là `Radiation` (thông tin bức xạ đã nằm ở `is_radiation_device`).
3. In số model còn thiếu `byt_device_class` vào log patch để kỹ sư nhập lại.
4. Idempotent: chạy lại không đổi dữ liệu.

### §P1-E1.4 Audit trail và sự kiện

- Sửa loại trên model: `IMM Audit Trail` (BR-05-33). Không cần `Asset Lifecycle Event` vì không đổi trạng thái tài sản.

### §P1-E1.5 Boundaries

- **Always**: một bảng ánh xạ A–D → mức rủi ro duy nhất; thông báo lỗi nêu "NĐ 98/2021 Đ4–Đ7" (COO §10.4).
- **Ask first**: đổi giá trị `IMM SLA Policy.risk_class`; xoá hẳn `medical_device_class`.
- **Never**: quy đổi tự động Class I–III sang A–D; đọc `intl_class` trong quy tắc nghiệp vụ.

### §P1-E1.6 Hiện trạng LIVE (15/12/2026)

| Hạng mục | Chỗ trong mã | Ghi chú |
|---|---|---|
| Bảng A→Low, B→Medium, C→High, D→Critical | `services/shared/constants.py::BytDeviceClass` | SSoT duy nhất; `imm04`, `imm09`, `device_model` dùng lại. Bức xạ **không** nâng mức. |
| Validate model + audit đổi loại | `services/device_class.py::validate_device_model`, `on_device_model_update` (controller `imm_device_model.py` chỉ uỷ quyền) | Thiếu loại / căn cứ / tệp C–D ⇒ `nthrow_in_hook(MSG.IMM05_E1_*)` nêu "NĐ 98/2021/NĐ-CP Đ4–Đ7". Đổi loại ⇒ `log_audit_event` + `sync_assets_of_model` cập nhật `byt_device_class`/`risk_classification` của tài sản. |
| Báo cáo danh mục A–D | `services/device_class.py::get_device_class_register` → `api/imm05.py::get_device_class_register` | Shape ở `05 §P1-E1.2`. |
| `AC Asset.byt_device_class` | JSON: read_only + `fetch_from: device_model.byt_device_class` | `medical_device_class` ẩn, bỏ fetch. |
| `Asset Commissioning.risk_class` | JSON: Select `\nA\nB\nC\nD`, read_only, `fetch_from: master_item.byt_device_class` | `check_auto_clinical_hold` = C/D **hoặc** `is_radiation_device` (bức xạ giữ Clinical Hold với mọi loại); `gate_g04_applies` = chỉ `is_radiation_device`. |
| SLA sửa chữa | `services/imm09.py::_SLA_MATRIX` khoá theo `risk_classification` | Nhãn cũ `Class I/II/III` của `Asset Repair.risk_class` vẫn đọc được (chuẩn hoá về Low/Medium/High) để phiếu cũ không đổi SLA. |
| OQ-E1-08 | `services/imm06.py::is_high_risk_for_operators`, `required_operator_min` | Thay so sánh `"Class III"` (không bao giờ khớp) bằng `risk_classification in (High, Critical)`. TC-IMM05-E1-15: `tests/imm06/test_imm06_e1_operator_min.py`. |
| Patch | `patches/v3_3/001_e1_byt_device_class.py` (đăng ký `patches.txt` `[post_model_sync]`) | Xoá `Radiation` + `Class I–III` khỏi `Asset Commissioning.risk_class`; in số model thiếu loại; idempotent; **không** tự gán A–D. |
| Import Excel | `services/import_validators.py`, `utils/import_helpers.py`, mẫu `02_imm00_ncc_model_hopdong_sla.xlsx` | Cột `byt_device_class` (nhãn A–D) + `classification_basis` (bắt buộc) + `classification_doc`; bỏ cột `medical_device_class`. |

Test: `tests/imm05/test_e1_device_class.py` (14), `tests/imm04/test_imm04_e1_risk_class.py` (6), `tests/imm09/test_imm09_e1_sla.py` (3), guard `tests/guards/test_device_class_rules.py`.


---

## §P1-E3 — Backend: kiểm kê thiết bị, hồ sơ thiếu mất, BC-15 · bổ sung 15/12/2026

> Nghiệp vụ, BR-05-E3-01…25, BR-05-BC15-01…08, ADR-IMM05-10…13, gap, OQ-E3: [`02_Analysis_Design.md` Phần P1-E3](./02_Analysis_Design.md). Sơ đồ: [`03_Diagrams.md` Phần P1-E3](./03_Diagrams.md). Trạng thái: **spec chốt, code đang viết** (nhánh `feat/p1-e3-stocktake`). Tên DocType/trường/trạng thái/action/MSG dưới đây là hợp đồng — không đổi khi chưa sửa phần này.

### §P1-E3.1 DocType

**a) `IMM Asset Stocktake`** — submittable, workflow, `naming_series` `STK-.YYYY.-.####`, `track_changes = 1`.

| Fieldname | Kiểu | Thuộc tính | BR |
|---|---|---|---|
| `title` | Data | reqd | — |
| `stocktake_type` | Select `Định kỳ năm` / `Đột xuất` / `Bàn giao` / `Theo yêu cầu kiểm toán` | reqd, default `Định kỳ năm` | BR-05-E3-24a |
| `reference_date` | Date | reqd (ngày chốt sổ) | BR-05-E3-02 |
| `start_date`, `end_date` | Date | `end_date ≥ start_date` | BR-05-E3-02 |
| `decision_no`, `decision_file` | Data / Attach | quyết định thành lập hội đồng | — |
| `scope_departments` | Table MultiSelect `IMM Stocktake Department` | trống = toàn viện | BR-05-E3-04 |
| `scope_categories` | Table MultiSelect `IMM Stocktake Category` | trống = mọi nhóm | BR-05-E3-04 |
| `committee` | Table `IMM Stocktake Member Row` | — | — |
| `book_count`, `checked_count`, `found_count`, `missing_count`, `surplus_count`, `mislocated_count`, `wrong_condition_count`, `unchecked_count` | Int | read_only; chỉ ghi lúc *Đóng phiên* (ADR-IMM05-10) | BR-05-E3-14 |
| `location_rate` | Percent | read_only = `found_count / book_count × 100` | BR-05-E3-25 |
| `accounting_regime` | Data | read_only, chụp từ hồ sơ lúc *Bắt đầu kiểm kê* | BR-05-E3-04 |
| `report_template` | Link `IMM Report Template` | read_only, mẫu `STOCKTAKE_MINUTES` hiệu lực | BR-05-E3-04 |
| `minutes_file` | Attach | `allow_on_submit = 1`; bắt buộc khi đóng | BR-05-E3-14 |
| `opened_at`, `closed_at` | Datetime | read_only | BR-05-E3-04, 14 |
| `notes` | Small Text | — | — |
| `workflow_state` | Link `Workflow State` | read_only | — |
| `status` | Select (rollup = `workflow_state`) | read_only, in_list_view | — |
| `amended_from` | Link | — | — |

Định nghĩa đếm (dùng chung cho `get_stocktake` và lúc đóng): `book_count` = số dòng có `asset`; `checked_count` = dòng `scan_status ≠ Chưa kiểm`; `found_count` = `scan_status = Có`; `missing_count` = `Không tìm thấy`; `surplus_count` = `Thừa`; `mislocated_count` = `discrepancy_type = Sai vị trí`; `wrong_condition_count` = `discrepancy_type = Sai tình trạng` **hoặc** `condition_mismatch = 1`; `unchecked_count` = `Chưa kiểm`.

**b) Bảng con của phiên**

| DocType | Trường |
|---|---|
| `IMM Stocktake Department` | `department` (Link `AC Department`, reqd) |
| `IMM Stocktake Category` | `asset_category` (Link `AC Asset Category`, reqd) |
| `IMM Stocktake Member Row` | `user` (Link User, reqd), `full_name` (Data, read_only, fetch `user.full_name`), `committee_role` (Select `Chủ tịch hội đồng` / `Thành viên hội đồng` / `Thư ký` / `Tổ kiểm kê` / `Kế toán tài sản`), `department` (Link `AC Department`) |

**c) `IMM Asset Stocktake Line`** — DocType riêng, không submit, `autoname: hash`. Index: `stocktake`, (`stocktake`, `scan_status`), (`stocktake`, `book_department`), `asset`. `line_key` unique.

| Fieldname | Kiểu | Thuộc tính | BR |
|---|---|---|---|
| `stocktake` | Link `IMM Asset Stocktake` | reqd, index | — |
| `line_key` | Data | unique, hidden: `<stocktake>::<asset>`; dòng thừa `<stocktake>::S::<hash>` | ADR-IMM05-10 |
| `asset` | Link `AC Asset` | trống với dòng thừa | — |
| `asset_name`, `asset_code` | Data | read_only, chụp | — |
| `asset_category` | Link `AC Asset Category` | read_only | — |
| `is_third_party` | Check | read_only, từ `imm03_placed.is_third_party` | BR-05-E3-04 |
| `book_department` | Link `AC Department` | read_only | BR-05-E3-04, 08 |
| `book_location` | Link `AC Location` | read_only | BR-05-E3-04 |
| `book_lifecycle_status` | Data | read_only | BR-05-E3-09 |
| `book_value`, `book_accumulated_wear`, `book_residual_value` | Currency | read_only, chụp từ `gross_purchase_amount`, `accumulated_depreciation`, `current_book_value` | BR-05-E3-04 |
| `scan_status` | Select `Chưa kiểm` / `Có` / `Không tìm thấy` / `Thừa` | default `Chưa kiểm` | BR-05-E3-06, 12 |
| `actual_department` | Link `AC Department` | — | BR-05-E3-08 |
| `actual_location` | Link `AC Location` | — | — |
| `actual_condition` | Select `Tốt` / `Hoạt động nhưng cần sửa` / `Hỏng` / `Không sử dụng` / `Chờ thanh lý` | — | BR-05-E3-09 |
| `scan_method` | Select `QR` / `Nhập tay` / `Hội đồng xác nhận` | — | BR-05-E3-06, 18 |
| `scanned_by` | Link User | read_only | — |
| `scanned_at` | Datetime | read_only | — |
| `scan_count` | Int | read_only | BR-05-E3-06 |
| `photo` | Attach Image | bắt buộc với dòng `Thừa` | BR-05-E3-10 |
| `surplus_description` | Small Text | bắt buộc với dòng `Thừa` | BR-05-E3-10 |
| `surplus_serial` | Data | — | BR-05-E3-19 |
| `discrepancy_type` | Select `Không` / `Thiếu` / `Thừa` / `Sai vị trí` / `Sai tình trạng` | read_only, tính ở service | BR-05-E3-08, 09 |
| `condition_mismatch` | Check | read_only | BR-05-E3-09 |
| `resolution` | Select `Cập nhật vị trí` / `Cập nhật tình trạng` / `Ghi tăng tài sản` / `Tài sản của bên khác` / `Lập hồ sơ thiếu mất` / `Tìm thấy sau` | chỉ ghi qua `resolve_stocktake_line` | BR-05-E3-14…19 |
| `resolution_ref_doctype` | Link DocType | read_only | — |
| `resolution_ref` | Dynamic Link (`resolution_ref_doctype`) | read_only | — |
| `resolution_note` | Small Text | bắt buộc với «Cập nhật tình trạng», «Tìm thấy sau» (không quét lại), «Tài sản của bên khác» | BR-05-E3-16, 18, 19 |
| `resolved_by`, `resolved_at` | Link User / Datetime | read_only | — |
| `accounting_approved` | Check | read_only (chỉ đặt qua S-10) | BR-05-E3-20 |
| `accounting_approved_by`, `accounting_approved_at` | Link User / Datetime | read_only | BR-05-E3-20 |

Tính `discrepancy_type` (hàm thuần `compute_discrepancy(line) -> tuple[str, int]`): `Thừa` nếu dòng thừa; `Thiếu` nếu `Không tìm thấy`; `Không` nếu `Chưa kiểm`; nếu `Có`: khoa lệch ⇒ `Sai vị trí` (+ `condition_mismatch` nếu tình trạng lệch), chỉ tình trạng lệch ⇒ `Sai tình trạng`, còn lại `Không`. Bảng ánh xạ tình trạng ở BR-05-E3-09 đặt **một chỗ** (`services/shared/constants.py`, hằng `STOCKTAKE_CONDITION_LIFECYCLE`).

**d) `IMM Asset Loss Case`** — submittable, workflow, `ALC-.YYYY.-.####`, `track_changes = 1`.

| Fieldname | Kiểu | Thuộc tính | BR |
|---|---|---|---|
| `asset` | Link `AC Asset` | reqd | — |
| `asset_name` | Data | read_only, fetch | — |
| `department` | Link `AC Department` | read_only, khoa sổ | — |
| `source_stocktake` | Link `IMM Asset Stocktake` | read_only | BR-05-E3-17 |
| `source_line` | Link `IMM Asset Stocktake Line` | read_only | BR-05-E3-23 |
| `discovered_date` | Date | reqd | BR-05-E3-17 |
| `investigation_deadline` | Date | read_only = `discovered_date` + `STOCKTAKE_LOSS_INVESTIGATION_DAYS` | BR-05-E3-17, 24c |
| `book_value`, `book_accumulated_wear`, `book_residual_value` | Currency | read_only, chụp lúc tạo | — |
| `cause` | Text | bắt buộc khi *Trình cấp có thẩm quyền* | BR-05-E3-22 |
| `responsible_persons` | Table `IMM Loss Responsible Person` | — | — |
| `compensation_amount` | Currency | — | — |
| `proposal_form_file` | Attach | bắt buộc khi trình | BR-05-E3-22 |
| `authority_level` | Select `Đơn vị tự quyết` / `Cơ quan cấp trên` / `Bộ, UBND tỉnh` | bắt buộc khi trình | BR-05-E3-22 |
| `decision_no`, `decision_date`, `decision_file` | Data / Date / Attach | bắt buộc khi *Ghi nhận quyết định* | BR-05-E3-22 |
| `writeoff_deadline` | Date | read_only = `decision_date` + `STOCKTAKE_LOSS_WRITEOFF_DAYS` | BR-05-E3-22 |
| `book_writeoff_date` | Date | `allow_on_submit = 1`; bắt buộc khi *Ghi giảm sổ*, `≥ decision_date` | BR-05-E3-22 |
| `found_note` | Small Text | bắt buộc khi *Đã tìm thấy* | BR-05-E3-23 |
| `last_reminder_mark` | Int | hidden, mốc nhắc đã gửi (0/20/27/30) | BR-05-E3-24c |
| `workflow_state`, `status`, `amended_from` | — | như phiên | — |

`IMM Loss Responsible Person`: `person_name` (Data, reqd), `user` (Link User), `position` (Data), `liability_amount` (Currency).

**e) `IMM Report Template`** — cấu hình pháp lý (hợp đồng legal_config BR-00-64), không workflow. `autoname: hash`; bản ghi fixture đặt tên tường minh `RPT-{report_code}-{chế độ}-{năm}` (vd `RPT-STOCKTAKE_MINUTES-HCSN-2026`) để 3 mẫu biên bản theo chế độ kế toán không trùng tên. Validate qua `services/shared/legal_config.validate_legal_config(doc, key_fields=("report_code", "applies_to_regime"))`: không chồng hiệu lực cùng khoá.

| Fieldname | Kiểu | Ghi chú |
|---|---|---|
| `report_code` | Select `STOCKTAKE_MINUTES` / `STOCKTAKE_DISCREPANCY` / `BC15_PUBLIC_ASSET` | reqd |
| `report_name` | Data | reqd |
| `form_no` | Data | số hiệu mẫu (dữ liệu, OQ-E3-07) |
| `version` | Data | reqd |
| `applies_to_regime` | Select `Tất cả` + 3 giá trị `accounting_regime` của hồ sơ | reqd |
| `legal_reference`, `effective_from`, `effective_to` | Data / Date / Date | `effective_from` reqd |
| `template_path` | Data | đường dẫn Jinja trong app, vd `templates/reports/stocktake_minutes_hcsn.html` |
| `print_format` | Data | tuỳ chọn, chưa Link (ADR-IMM05-12) |
| `columns` | Table `IMM Report Template Column` | `column_key`, `column_label`, `source_field`, `fmt` (`Text` / `Số` / `Tiền` / `Ngày`) |
| `notes` | Small Text | — |

Chọn mẫu hiệu lực: `report_template.resolve(report_code, regime, on_date)` — ưu tiên dòng khớp đúng `applies_to_regime`, sau đó `Tất cả`; không có ⇒ `IMM05-RPT-TEMPLATE-MISSING` (biên bản) hoặc `IMM05-RPT-TEMPLATE-MISSING` (BC-15).

### §P1-E3.2 Workflow + DocPerm (fixture RIÊNG `fixtures/imm_asset_stocktake_workflow.json`)

Fixture chứa cả 2 workflow, các `Workflow State` mới (`Reconciling`, `Submitted to Authority`, `Decided`, `Written Off`, `Found`) và `Workflow Action Master` mới. Dùng lại state đã có: `Draft`, `Approved`, `In Progress`, `Closed`, `Cancelled`, `Investigating`. Mọi cạnh có thêm `AssetCore Super Admin` + `System Manager`.

**"IMM-05 Stocktake Workflow"**

| From (docstatus) | Action | To (docstatus) | Role | Điều kiện service |
|---|---|---|---|---|
| Draft (0) | Duyệt kế hoạch | Approved (0) | `Stocktake Manager` | BR-05-E3-01, 02 |
| Approved (0) | Trả lại | Draft (0) | `Stocktake Manager` | — |
| Approved (0) | Bắt đầu kiểm kê | In Progress (0) | `Stocktake Manager` | BR-05-E3-03, 04 |
| In Progress (0) | Kết thúc quét | Reconciling (0) | `Stocktake Manager` | BR-05-E3-11 |
| Reconciling (0) | Mở lại quét | In Progress (0) | `Stocktake Manager` | — |
| Reconciling (0) | Đóng phiên | Closed (1) | `Stocktake Manager` | BR-05-E3-13, 14 |
| Draft (0) / Approved (0) | Huỷ phiên | Cancelled (0) | `Stocktake Manager` | kết thúc |

**"IMM-05 Asset Loss Case Workflow"**

| From | Action | To | Role | Điều kiện |
|---|---|---|---|---|
| Draft (0) | Bắt đầu điều tra | Investigating (0) | `Stocktake Manager` | — |
| Investigating (0) | Trình cấp có thẩm quyền | Submitted to Authority (0) | `Stocktake Manager` | BR-05-E3-22 |
| Submitted to Authority (0) | Trả lại | Investigating (0) | `Stocktake Manager` | — |
| Submitted to Authority (0) | Ghi nhận quyết định | Decided (1) | `Stocktake Manager` | BR-05-E3-22 |
| Decided (1) | Ghi giảm sổ | Written Off (1) | `Asset Accountant`, `Stocktake Manager` | BR-05-E3-22 |
| Draft (0) / Investigating (0) | Đã tìm thấy | Found (0) | `Stocktake Manager` | BR-05-E3-23 |

Action master mới (tên đúng như cột Action): Duyệt kế hoạch, Bắt đầu kiểm kê, Kết thúc quét, Mở lại quét, Đóng phiên, Huỷ phiên, Bắt đầu điều tra, Trình cấp có thẩm quyền, Ghi nhận quyết định, Ghi giảm sổ, Đã tìm thấy («Trả lại» đã có — dùng chung).

**DocPerm (D2 — khớp mọi cạnh)**

| DocType | `Stocktake Manager` | `Stocktake User` | `Asset Accountant` | `AssetCore Auditor`, `AssetCore System User` | Super Admin, System Manager |
|---|---|---|---|---|---|
| `IMM Asset Stocktake` | read, write, create, submit, cancel, amend | read, write, create | read | read | đủ + delete |
| `IMM Asset Stocktake Line` | read, write, create | read, write, create | read, write (chỉ dùng cho S-10) | read | read, write, create, delete |
| `IMM Asset Loss Case` | read, write, create, submit, cancel, amend | read | read, write, submit | read | đủ + delete |
| `IMM Report Template` | read | read | read, write, create | read | read, write, create, delete (+ `Data Manager` read, write, create) |

Capability: chuyển miền `Stocktake` từ `PLANNED_DOMAIN_PRIMARY` sang `_DOMAIN_PRIMARY` ⇒ `stocktake.{read,write,create,delete,submit,cancel}` → (`IMM Asset Stocktake`, ptype); thêm `"Stocktake"` vào `PROMOTED_P1_DOMAINS`; tăng `CAP_SET_VERSION` (FE tự làm mới cap đã lưu). Endpoint Loss Case và duyệt kế toán kiểm `frappe.has_permission` trên đúng DocType (Asset Accountant không có `stocktake.write`).

### §P1-E3.3 Service và repository (tên file đề xuất theo `assetcore-structure`)

| File | Hàm chính | BR |
|---|---|---|
| `services/stocktake.py` | `create_stocktake(payload)`, `update_stocktake(name, payload)`, `transition(name, action)` (gọi `apply_workflow`, kiểm điều kiện trước); `start_stocktake(doc)` (sinh dòng); `scan(stocktake, code, department, location, condition, method)`; `record_surplus(stocktake, payload)`; `mark_unchecked_missing(stocktake)`; `resolve_line(line, resolution, note, payload)`; `approve_line_adjustment(line)`; `compute_discrepancy(line)`; `get_counts(stocktake)`; `progress_by_department(stocktake)`; `assert_can_close(doc)`; `render_minutes(stocktake, department)`; `export_discrepancies(stocktake)`; `location_rate_trend()`; `warn_transfer_in_open_session(doc, method)` (hook); `daily_stocktake_jobs()` | BR-05-E3-01…21, 24a/b, 25 |
| `services/asset_loss.py` | `create_from_line(line)`, `update_loss_case(name, payload)`, `transition(name, action)`, `is_loss_writeoff(asset, root_record) -> bool`, `daily_loss_case_jobs()` | BR-05-E3-17, 22, 23, 24c |
| `services/report_template.py` | `resolve(report_code, regime, on_date)`, `list_templates(report_code)`, `validate_report_template(doc)` — dùng chung E4/E5 | BR-05-E3-04, BR-05-BC15-03 |
| `services/public_asset_report.py` | `build_report(period_from, period_to, department, category)`, `export_xlsx(...)` | BR-05-BC15-01…08 |
| `repositories/stocktake_repo.py` | `bulk_insert_lines(rows)`, `lock_line(line_key)` (`FOR UPDATE`), `count_by_status(stocktake)` (`GROUP BY`), `lines_in_open_sessions(assets)`, `find_asset_by_code(code)` (token QR → `qr_token`; mã → `asset_code`; serial → `manufacturer_sn`) | ADR-IMM05-10 |

Controller (`imm_asset_stocktake.py`, `imm_asset_loss_case.py`, `imm_asset_stocktake_line.py`, `imm_report_template.py`) chỉ uỷ quyền sang service (CLAUDE.md §15). Gọi module khác bằng lazy-import trong thân hàm, truyền khoá chính.

Quét (`scan`): (1) kiểm trạng thái phiên (`In Progress`; `Reconciling` chỉ cho dòng `Không tìm thấy`); (2) chuẩn hoá mã: bỏ tiền tố `/a/` hoặc URL đầy đủ, `strip()`; tra `qr_token` qua `imm00.resolve_qr_token`, không có thì `asset_code`, rồi `manufacturer_sn`; (3) không tìm thấy tài sản ⇒ `result: "not_found"`; tài sản không có dòng trong phiên ⇒ `IMM05-STK-ASSET-OUT-OF-SCOPE`; (4) `lock_line` → cập nhật `scan_status = Có`, `actual_*`, `scan_method`, `scanned_by`, `scanned_at`, `scan_count += 1`, tính lại `discrepancy_type`; (5) `stocktake_found` nếu lần đầu sang `Có`. Không ghi phiếu cha.

### §P1-E3.4 Hook và scheduler (`hooks.py`, khối riêng cuối file — chỉ thêm)

| Loại | Đăng ký | BR |
|---|---|---|
| `doc_events["Asset Transfer"]["validate"]` | `assetcore.services.stocktake.warn_transfer_in_open_session` (append, không thay hook cũ) | BR-05-E3-05 |
| `scheduler_events["daily"]` | `assetcore.services.stocktake.daily_stocktake_jobs` | BR-05-E3-24a, 24b |
| `scheduler_events["daily"]` | `assetcore.services.asset_loss.daily_loss_case_jobs` | BR-05-E3-24c |
| `fixtures` | `{"dt": "IMM Report Template", "filters": [["name", "in", [4 tên fixture]]]}` | ADR-IMM05-12 |

Sửa ở module khác: `services/imm14.py:67` `assert_decommission_gate` thêm `from assetcore.services.asset_loss import is_loss_writeoff` (lazy) và `if is_loss_writeoff(asset, root_record): return` (ADR-IMM05-13). `services/shared/rbac.py` theo §P1-E3.2.

### §P1-E3.5 Fixture

| File | Nội dung |
|---|---|
| `fixtures/imm_asset_stocktake_workflow.json` (mới) | 2 workflow + 5 state + 11 action master (§P1-E3.2) |
| `fixtures/imm_report_template.json` (mới) | 4 dòng: `STOCKTAKE_MINUTES` / TT 24/2024 (HCSN) `form_no = C53-HD`, `template_path = templates/reports/stocktake_minutes_hcsn.html`; `STOCKTAKE_MINUTES` / TT 99/2025 (DN) `form_no = 05-TSCĐ`, `stocktake_minutes_dn.html`; `STOCKTAKE_MINUTES` / `Tất cả` `form_no = Mẫu nội bộ`, template hcsn; `BC15_PUBLIC_ASSET` / `Tất cả` "Báo cáo kê khai tài sản công", `legal_reference = TT 120/2025/TT-BTC; NĐ 186/2025 Đ104–105`, 14 cột. Số hiệu mẫu `[Cần xác nhận với kế toán đơn vị]` |
| `fixtures/imm_legal_parameter.json` (thêm cuối) | `STOCKTAKE_LOSS_INVESTIGATION_DAYS` = 30, `STOCKTAKE_LOSS_WRITEOFF_DAYS` = 30, `STOCKTAKE_LOSS_REMINDER_DAYS` = "20,27,30", `STOCKTAKE_ANNUAL_REMINDER_DATE` = 2026-11-01 (kiểu Ngày, chỉ dùng ngày/tháng) |
| `assetcore/templates/reports/` (mới) | `stocktake_minutes_hcsn.html`, `stocktake_minutes_dn.html`, `bc15_public_asset.html` (Jinja) |

Không cần patch dữ liệu: các DocType mới tạo bảng rỗng qua `bench migrate`; không đổi dữ liệu `AC Asset`.

### §P1-E3.6 Audit trail và sự kiện

- `Asset Lifecycle Event` (loại đã có trong `asset_lifecycle_event.json`): `stocktake_found`, `stocktake_missing` (from = to = `lifecycle_status` hiện tại, `root_doctype = IMM Asset Stocktake`). Ghi giảm mất: `decommissioned` do `transition_asset_status` tự ghi (`root_doctype = IMM Asset Loss Case`).
- `log_audit_event` (`event_type`): `stocktake_{approved,returned,started,scan_closed,reopened,closed,cancelled}`, `stocktake_lines_marked_missing`, `stocktake_line_resolved`, `stocktake_surplus_asset_created`, `stocktake_adjustment_approved`, `loss_case_{created,investigating,submitted,returned,decided,written_off,found}`, `loss_case_writeoff_overdue`. Sự kiện mức phiếu `asset = ""`; mức dòng có tài sản `asset = <mã>`.

### §P1-E3.7 Mã thông báo (`utils/messages.py`, khối `IMM05_STK_*`, `IMM05_ALC_*`, `IMM05_BC15_*`)

Mọi lỗi nghiệp vụ `nthrow(MSG.…)`; API bọc `handle(...)` ⇒ **HTTP 200** + error envelope (`success: false`, `http_status` trong thân). Cột http là giá trị `http_status` trong envelope.

| message_code | severity | http | Tiêu đề (nguồn: `utils/messages.py`) |
|---|---|---|---|
| `IMM05-STK-NOT-FOUND` | error | 404 | Không tìm thấy phiên kiểm kê |
| `IMM05-STK-DATES-INVALID` | warning | 422 | Ngày kiểm kê không hợp lệ |
| `IMM05-STK-ACTION-INVALID` | warning | 409 | Thao tác không hợp lệ |
| `IMM05-STK-NOT-OPEN` | warning | 409 | Phiên chưa mở quét |
| `IMM05-STK-CODE-REQUIRED` | warning | 422 | Chưa có mã thiết bị |
| `IMM05-STK-ASSET-OUT-OF-SCOPE` | warning | 422 | Thiết bị ngoài phạm vi phiên |
| `IMM05-STK-SCOPE-EMPTY` | warning | 422 | Phạm vi không có thiết bị |
| `IMM05-STK-SCOPE-OVERLAP` | warning | 409 | Thiết bị đang thuộc phiên kiểm kê khác |
| `IMM05-STK-UNCHECKED-LINES` | warning | 409 | Còn thiết bị chưa kiểm |
| `IMM05-STK-UNRESOLVED-LINES` | warning | 409 | Còn chênh lệch chưa xử lý |
| `IMM05-STK-MINUTES-REQUIRED` | warning | 422 | Thiếu biên bản kiểm kê |
| `IMM05-STK-SURPLUS-PHOTO-REQUIRED` | warning | 422 | Thiếu ảnh hoặc mô tả thiết bị thừa |
| `IMM05-STK-RESOLUTION-INVALID` | warning | 422 | Hướng xử lý không phù hợp |
| `IMM05-STK-RESOLUTION-NOTE-REQUIRED` | warning | 422 | Thiếu ghi chú xử lý |
| `IMM05-STK-SURPLUS-CATEGORY-REQUIRED` | warning | 422 | Thiếu nhóm tài sản |
| `IMM05-STK-LINE-NOT-FOUND` | error | 404 | Không tìm thấy dòng kiểm kê |
| `IMM05-STK-TRANSFER-WARNING` | info | 200 | Thiết bị đang được kiểm kê |
| `IMM05-STK-ADJUSTMENT-NOT-APPLICABLE` | warning | 409 | Không cần duyệt điều chỉnh |
| `IMM05-STK-ACCOUNTANT-ONLY` | warning | 403 | Chỉ kế toán tài sản được duyệt |
| `IMM05-ALC-NOT-FOUND` | error | 404 | Không tìm thấy hồ sơ |
| `IMM05-ALC-ACTION-INVALID` | warning | 409 | Thao tác không hợp lệ |
| `IMM05-ALC-DUPLICATE` | warning | 409 | Đã có hồ sơ mất cho thiết bị |
| `IMM05-ALC-SUBMIT-INCOMPLETE` | warning | 422 | Hồ sơ chưa đủ để trình |
| `IMM05-ALC-DECISION-REQUIRED` | warning | 422 | Thiếu quyết định xử lý |
| `IMM05-ALC-WRITEOFF-DATE-INVALID` | warning | 422 | Ngày ghi giảm không hợp lệ |
| `IMM05-ALC-FOUND-NOTE-REQUIRED` | warning | 422 | Thiếu ghi chú tìm thấy |
| `IMM05-BC15-NOT-PUBLIC` | warning | 409 | Không áp dụng báo cáo tài sản công |
| `IMM05-BC15-PERIOD-INVALID` | warning | 422 | Kỳ báo cáo không hợp lệ |
| `IMM05-RPT-TEMPLATE-MISSING` | warning | 422 | Chưa có biểu mẫu |

Quyền: thiếu capability (`rbac.require`) hoặc DocPerm ⇒ `frappe.PermissionError` (HTTP 403, không có `message_code` riêng); riêng duyệt kế toán dùng `IMM05-STK-ACCOUNTANT-ONLY`. Mã không thuộc tài sản nào KHÔNG phải lỗi: `scan_stocktake_asset` trả `result: "not_found"` + `can_record_surplus: 1` để FE mở form dòng thừa. Sau khi mở quét, `update_stocktake` bỏ qua các trường ngoài `notes`/`end_date`/`minutes_file` (không báo lỗi). Nhắc kiểm kê năm, tiến độ theo khoa và nhắc mốc hồ sơ mất là thông báo (notification) do job ngày gửi, không phải mã MSG; quá mốc cuối ghi audit `loss_case_overdue`. Ghi giảm sau `writeoff_deadline` không bị chặn; cảnh báo quá hạn ghi giảm là [ROADMAP].

Dùng lại: `IMM00-HOSPITAL-PROFILE-INCOMPLETE` (BR-05-E3-01). Sau khi thêm mã: `python scripts/gen_fe_messages.py`.

### §P1-E3.8 Boundaries

- **Always:** khoá dòng, không khoá phiếu khi quét; số đếm tính bằng `GROUP BY`; chuyển trạng thái qua `apply_workflow` (không set thô `workflow_state`); kiểm chủ sở hữu qua `imm03_placed.is_third_party`.
- **Ask first:** thêm trạng thái/action vào 2 workflow; đổi bảng ánh xạ tình trạng; thêm trường vào `AC Asset`.
- **Never:** ghi `lifecycle_status`, `department`, giá trị kế toán của `AC Asset` từ service kiểm kê (trừ ghi giảm qua `transition_asset_status` ở BR-05-E3-22); viết cứng số hiệu mẫu, số tài khoản.
