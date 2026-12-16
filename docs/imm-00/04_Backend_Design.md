# 04 — Backend Design — IMM-00 Foundation (Master / Cross-cutting)

| Mục         | Giá trị                                                                                               |
| ------------ | ------------------------------------------------------------------------------------------------------- |
| Module       | IMM-00 — Foundation / Master Cross-cutting                                                             |
| Phạm vi     | Foundation — cross-cutting                                                                             |
| Owner        | Tech Lead / BE Lead                                                                                     |
| Liên kết   | [03 Diagrams](./03_Diagrams.md) · [05 API Specification](./05_API_Specification.md)                          |
| Phiên bản  | 0.0.3                                                                                                   |
| Cập nhật   | 2026-05-29                                                                                              |
| Trạng thái | **Live ✅** — synced vs codebase 2026-05-27; RBAC 30 roles (patch v3_2.001), SLA P1-P4 (patch v3_1.010), AC Location schema gộp contact fields (patch v3_1.007). Notification Framework E1–E6 (vòng 1–8): E6 SLA breach/warning IMM-09 — xem §III.1b-6 |

---

# Phần I — DocType Catalog

## I.1. DocTypes chính của IMM-00 Foundation (tất cả đã Live)

DocType folder path: `assetcore/assetcore/doctype/` (78 folders tổng — bảng sau liệt kê các DocType nằm trong phạm vi IMM-00 foundation và cross-cutting).

| #  | DocType (snake_case folder)        | Tên hiển thị                | Submittable | Tree | Ghi chú                      |
| -- | ---------------------------------- | ------------------------------ | ----------- | ---- | ----------------------------- |
| 1  | `ac_asset`                       | AC Asset                       | ✅          | —   | Core asset registry           |
| 2  | `ac_asset_category`              | AC Asset Category              | —          | —   | Danh mục thiết bị          |
| 3  | `ac_asset_depreciation_schedule` | AC Asset Depreciation Schedule | —          | —   | Child table khấu hao         |
| 4  | `ac_asset_downtime_log`          | AC Asset Downtime Log          | —          | —   | Log dừng máy                |
| 5  | `ac_authorized_technician`       | AC Authorized Technician       | —          | —   | Child table của AC Supplier  |
| 6  | `ac_department`                  | AC Department                  | —          | ✅   | Khoa/phòng ban (tree)        |
| 7  | `ac_location`                    | AC Location                    | —          | ✅   | Vị trí (tree)               |
| 8  | `ac_spare_part`                  | AC Spare Part                  | —          | —   | Danh mục phụ tùng          |
| 9  | `ac_spare_part_stock`            | AC Spare Part Stock            | —          | —   | Tồn kho phụ tùng           |
| 10 | `ac_stock_movement`              | AC Stock Movement              | ✅          | —   | Phiếu nhập/xuất kho        |
| 11 | `ac_stock_movement_item`         | AC Stock Movement Item         | —          | —   | Child table stock movement    |
| 12 | `ac_supplier`                    | AC Supplier                    | ✅          | —   | Nhà cung cấp / vendor       |
| 13 | `ac_warehouse`                   | AC Warehouse                   | —          | —   | Kho vật tư                  |
| 14 | `asset_lifecycle_event`          | Asset Lifecycle Event          | —          | —   | Append-only lifecycle log     |
| 15 | `asset_transfer`                 | Asset Transfer                 | —          | —   | Phiếu luân chuyển          |
| 16 | `document_request`               | Document Request               | —          | —   | Yêu cầu hồ sơ tài liệu  |
| 17 | `firmware_change_request`        | Firmware Change Request        | —          | —   | Yêu cầu thay đổi firmware |
| 18 | `imm_audit_trail`                | IMM Audit Trail                | —          | —   | SHA-256 chain audit log       |
| 19 | `imm_capa_record`                | IMM CAPA Record                | ✅          | —   | CAPA nghiệp vụ              |
| 20 | `imm_device_model`               | IMM Device Model               | —          | —   | Model thiết bị y tế        |
| 21 | `imm_device_spare_part`          | IMM Device Spare Part          | —          | —   | Child table spare parts BOM   |
| 22 | `imm_sla_policy`                 | IMM SLA Policy                 | —          | —   | Chính sách SLA              |
| 23 | `incident_report`                | Incident Report                | ✅          | —   | Báo cáo sự cố             |
| 24 | `pm_checklist_template`          | PM Checklist Template          | —          | —   | Template checklist PM         |
| 25 | `pm_schedule`                    | PM Schedule                    | —          | —   | Lịch PM định kỳ           |
| 26 | `service_contract`               | Service Contract               | —          | —   | Hợp đồng dịch vụ         |
| 27 | `service_contract_asset`         | Service Contract Asset         | —          | —   | Child: assets trong HĐ       |

> Các DocType khác (imm_needs_request, imm_procurement_plan, asset_commissioning, v.v.) thuộc phạm vi các module IMM-01→IMM-17.
> Xem danh sách đầy đủ tại `assetcore/assetcore/doctype/` (78 folders).

---

# Phần II — DocType Schemas

## II.1. AC Asset

**File:** `assetcore/assetcore/doctype/ac_asset/ac_asset.json`
**Controller:** `assetcore/assetcore/doctype/ac_asset/ac_asset.py`
**Module:** AssetCore
**is_submittable:** 1 · **track_changes:** 1 · **allow_import:** 1

### II.1.1 Fields — Thông tin cơ bản

| Field              | DB Type         | Required | Description                                                   | BR/Note                                    |
| ------------------ | --------------- | -------- | ------------------------------------------------------------- | ------------------------------------------ |
| `name`           | varchar(140) PK | YES      | Autoname `AC-ASSET-.YYYY.-.#####` (vd: AC-ASSET-2026-00001) | Unique, immutable                          |
| `asset_name`     | varchar(140)    | YES      | Tên thiết bị                                               | in_list_view, reqd                         |
| `asset_code`     | varchar(140)    | NO       | Mã tài sản nội bộ                                        | UNIQUE nếu có; IDX; dùng QR/barcode     |
| `asset_category` | varchar(140)    | YES      | Link → AC Asset Category                                     | IDX                                        |
| `status`         | varchar(50)     | YES      | Trạng thái Frappe native                                    | Select: Submitted/Active/Out of Service/… |

### II.1.2 Fields — Vị trí và phụ trách

| Field                      | DB Type      | Required | Description           | BR/Note               |
| -------------------------- | ------------ | -------- | --------------------- | --------------------- |
| `location`               | varchar(140) | NO       | Link → AC Location   | IDX                   |
| `department`             | varchar(140) | NO       | Link → AC Department | IDX                   |
| `custodian`              | varchar(140) | NO       | Link → User          | Người giữ          |
| `responsible_technician` | varchar(140) | NO       | Link → User          | IDX; Permission Query |

### II.1.3 Fields — HTM (Health Technology Management)

| Field                    | DB Type      | Required | Description                                       | BR/Note                                                                                               |
| ------------------------ | ------------ | -------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `device_model`         | varchar(140) | NO       | Link → IMM Device Model                          | IDX; fetch source                                                                                     |
| `medical_device_class` | varchar(20)  | NO       | Class I/II/III                                    | fetch_from device_model                                                                               |
| `risk_classification`  | varchar(20)  | NO       | Low/Medium/High/Critical                          | read_only; fetch_from                                                                                 |
| `manufacturer_sn`      | varchar(140) | NO       | Số serial NSX                                    | IDX; UNIQUE nếu có                                                                                  |
| `udi_code`             | varchar(140) | NO       | Mã UDI (GS1/HIBC)                                | IDX                                                                                                   |
| `gmdn_code`            | varchar(20)  | NO       | Mã GMDN (5–6 số)                               | fetch_from device_model — dùng làm trục lọc/quản lý thiết bị                                       |

> **Note (2026-05-19):** Field trạng thái sử dụng GMDN (cũ) đã được loại bỏ (patch `v3_1/008_drop_...`). Lọc và quản lý thiết bị theo `gmdn_code` (kế thừa từ Asset Category → Device Model → Asset). Tham chiếu: [docs/res/analysis/gmdn-asset-category-analysis.md](../res/analysis/gmdn-asset-category-analysis.md) §6.

### II.1.4 Fields — Đăng ký BYT

| Field              | DB Type      | Required | Description                   | BR/Note                   |
| ------------------ | ------------ | -------- | ----------------------------- | ------------------------- |
| `byt_reg_no`     | varchar(140) | NO       | Số đăng ký lưu hành BYT | IDX                       |
| `byt_reg_expiry` | date         | NO       | Hạn đăng ký               | IDX; scheduler cảnh báo |

### II.1.5 Fields — Lifecycle

| Field                  | DB Type      | Required | Description                                                                | BR/Note                     |
| ---------------------- | ------------ | -------- | -------------------------------------------------------------------------- | --------------------------- |
| `lifecycle_status`   | varchar(50)  | YES      | Commissioned/Active/Under Repair/Calibrating/Out of Service/Decommissioned | IDX; chỉ đổi qua service |
| `commissioning_date` | date         | NO       | Ngày nghiệm thu từ IMM-04                                               | —                          |
| `commissioning_ref`  | varchar(140) | NO       | Tham chiếu biên bản                                                     | Dynamic Link                |
| `status`             | varchar(50)  | YES      | Enum registry cũ (Submitted/Active/Under Repair/Calibrating/Out of Service/Decommissioned) | **Rollup CHỈ ĐỌC** từ `lifecycle_status` (T17, BR-00-60) |
| `out_of_service_reason` | text      | NO       | Tổng hợp các khoá ngừng hoạt động đang hiệu lực, 1 dòng/khoá            | **Rollup CHỈ ĐỌC** từ `AC Asset Service Hold` (BR-00-59) |

### II.1.5a `status` là rollup của `lifecycle_status` (T17 — ADR-CORE-01, BR-00-60)

- Trục ghi DUY NHẤT là `lifecycle_status` (workflow "AC Asset Lifecycle" bind vào field này).
  `status` giữ nguyên tên + enum (không vỡ FE/OAS/mobile) nhưng là **dẫn xuất**:
  `status = ROLLUP_MAP["AC Asset"][lifecycle_status]` (`services/shared/state.py` — Draft/Commissioned → `Submitted`,
  Under Maintenance → `Active`, còn lại 1-1).
- Hai đường ghi, cả hai đều tính lại: controller `ACAsset._sync_status_rollup()` trong `validate`
  (mọi `doc.save`, kể cả `apply_workflow`) và `transition_asset_status` ghi `{"lifecycle_status", "status"}` trong
  **cùng một** `db.set_value`. Fallback mint IMM-04 (`create_ac_asset`) cũng ghi cặp này.
- Dữ liệu cũ: patch `v3_2.012_ac_asset_status_rollup` (SQL UPDATE theo từng giá trị lifecycle, idempotent, không đụng `modified`).
- Test: `tests/imm00/test_imm00_status_rollup.py` (phủ 100% giá trị lifecycle, gán tay bị ghi đè, service giữ đồng bộ, patch chạy đôi).
- Guard `test_state_axis_invariant`: `status` đã `read_only: 1`; ngân sách ghi tay `imm00.py`=6, `imm04.py`=2 **không đổi**.

### II.1.5b Khoá ngừng hoạt động nhiều nguồn — `AC Asset Service Hold` (BR-00-59)

**Vấn đề:** nguồn giữ thiết bị ở `Out of Service` trước đây suy ra từ `root_doctype` của lifecycle event gần nhất
(`imm11._oos_hold_source`). Hai nguồn cùng khoá ⇒ nguồn sau đè nguồn trước; nguồn nào gỡ trước thì thiết bị trở lại
hoạt động dù nguồn kia chưa gỡ (vd sự cố đóng → Active dù hiệu chuẩn vẫn hỏng).

**DocType `AC Asset Service Hold`** (`ASH-.YYYY.-.######`, `in_create`, mọi field read-only, không ai được xoá):
`asset` · `source_doctype` (Link DocType) · `source_name` (Dynamic Link) · `reason_code` (Select, #30) · `reason` · `is_active` ·
`placed_at/placed_by` · `released_at/released_by/release_note`. Gỡ khoá = `is_active=0` (giữ lịch sử).

**Service** `services/asset_hold.py` (không có endpoint whitelist):

| Hàm | Vai trò |
|---|---|
| `place_hold(asset, source_doctype, source_name, reason=, reason_code=, actor=)` | Đặt khoá, idempotent theo nguồn; audit `State Change` (ref = bản ghi khoá). `reason_code` bỏ trống ⇒ suy từ nguồn |
| `resolve_reason_code` / `reason_code_label` | Lý do có cấu trúc: giá trị hợp lệ truyền vào, không thì `HoldReason.BY_SOURCE[source_doctype]`, nguồn lạ ⇒ `Other` |
| `list_holds(asset, include_released=True)` | Khoá cho màn chi tiết: đang hiệu lực trước, rồi lịch sử; kèm `source_label`, `reason_label`. `api.imm00.get_asset` trả trong `service_holds` |
| `release_holds(asset, source_doctype, source_name=None, ...)` | Gỡ khoá của 1 nguồn (hoặc mọi khoá cùng loại nguồn); audit |
| `release_all_holds(asset, ...)` | Thanh lý ⇒ gỡ hết |
| `reconcile_holds` / `stale_holds` | Nguồn VẬN HÀNH đã đóng (Incident không còn mở; Repair/PM `Completed`/`Cancelled`) ⇒ khoá hết hiệu lực. `Cannot Repair`, hiệu chuẩn, khoá thủ công, nguồn pháp lý (E2/E8) **không** tự gỡ |
| `blocking_holds(asset, except_source=)` | Khoá còn giữ thiết bị nếu nguồn gọi gỡ khoá của mình (chỉ đọc) |
| `sync_out_of_service_reason(asset)` | Tính lại `AC Asset.out_of_service_reason` |

**Cổng trong `transition_asset_status`** (đường ghi trạng thái duy nhất):

| Yêu cầu | Hành vi |
|---|---|
| → `Out of Service` | Đặt khoá cho nguồn gọi (`root_doctype/root_record`; thiếu ⇒ khoá thủ công trên chính tài sản). **Đang OoS vẫn ghi khoá** (trước đây return sớm ⇒ mất nguồn thứ hai) |
| → `Active`, hết khoá chặn | Gỡ khoá của nguồn gọi + đối soát ⇒ `Active` |
| → `Active`, còn khoá, gọi thủ công (không `root_doctype`, vd `api.imm00.transition_status`) | `InvalidAssetTransition` liệt kê khoá còn lại; **không gỡ gì** (kiểm tra trước, ghi sau) |
| → `Active`, còn khoá, gọi từ nghiệp vụ (WO/sự cố/hiệu chuẩn) | Không raise (không vỡ `on_submit` phiếu nguồn). Đang OoS ⇒ giữ OoS + audit "Giữ Out of Service"; đang trạng thái khác (vd Under Repair) ⇒ chuyển về `Out of Service`. Hàm trả về trạng thái thực tế |
| → `Decommissioned` | Gỡ mọi khoá |

Desk workflow: `ACAsset._validate_no_open_service_hold` chặn nút về Active khi còn khoá nguồn khác; `on_update`
đặt/gỡ khoá thủ công tương ứng. Dữ liệu cũ: patch `v3_2.013_backfill_asset_service_hold` dựng 1 khoá cho thiết bị
đang OoS chưa có khoá (nguồn = event gần nhất vào OoS). Test: `tests/imm00/test_imm00_service_hold.py`.

**Lý do có cấu trúc (§10.1, #30 — 2026-12-16).** `reason_code` ∈ `HoldReason.ALL`
(`services/shared/constants.py`): `Breakdown` (Sự cố) · `Repair` (Sửa chữa) · `Preventive Maintenance` (PM) ·
`Calibration` (Hiệu chuẩn hỏng) · `Inspection` (Kiểm định chưa đạt/quá hạn) · `Recall` (Thu hồi) ·
`Pending Disposal` (Chờ thanh lý) · `Manual` (Khoá tay) · `Other`. Mỗi nguồn trong `SOURCE_LABELS` có một mã mặc
định (test ép hai bảng cùng tập khoá). `reason` (Small Text) giữ diễn giải tự do. Khoá cũ: patch
`v3_3.005_hold_reason_code` điền theo nguồn, chỉ ghi dòng rỗng. FE: `components/asset/AssetServiceHolds.vue`
trên tab Thông tin của `AssetDetailView` (khoá đang hiệu lực + lịch sử đã gỡ).

> ⚠️ Hành vi mới liên-module: IMM-09 hoàn tất sửa chữa / IMM-12 đóng sự cố / IMM-08 hoàn tất PM **không còn** tự đưa
> thiết bị về Active nếu nguồn khác (vd hiệu chuẩn hỏng) còn khoá — thiết bị ở lại `Out of Service`.

### II.1.6 Fields — PM và Calibration

| Field                         | DB Type    | Required | Description                   | BR/Note                                                                                                                   |
| ----------------------------- | ---------- | -------- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `is_pm_required`            | tinyint(1) | NO       | Cần PM định kỳ            | Check;`fetch_from device_model` (Frappe native form); **FE tự fill qua `getDeviceModel()` — xem BR-00-FE-02** |
| `pm_interval_days`          | int(11)    | COND     | Chu kỳ PM (ngày)            | reqd nếu is_pm_required=1                                                                                                |
| `last_pm_date`              | date       | NO       | Ngày PM gần nhất           | read_only; cập nhật bởi IMM-08                                                                                         |
| `next_pm_date`              | date       | NO       | Ngày PM tiếp theo           | IDX; auto = last + interval                                                                                               |
| `is_calibration_required`   | tinyint(1) | NO       | Cần hiệu chuẩn             | Check;`fetch_from device_model` (Frappe native form); **FE tự fill qua `getDeviceModel()` — xem BR-00-FE-02** |
| `calibration_interval_days` | int(11)    | COND     | Chu kỳ hiệu chuẩn (ngày)  | reqd nếu is_calibration_required=1                                                                                       |
| `last_calibration_date`     | date       | NO       | Ngày hiệu chuẩn gần nhất | read_only; cập nhật bởi IMM-11                                                                                         |
| `next_calibration_date`     | date       | NO       | Ngày hiệu chuẩn tiếp theo | IDX; auto = last + interval                                                                                               |

> **Ghi chú FE:** DocType JSON có `fetch_from: device_model.is_pm_required` v.v. nhưng đây là cơ chế của Frappe Desk — không áp dụng trong Vue FE custom. Vue FE thực hiện auto-fill phía client qua `watch(() => form.device_model)` → `getDeviceModel()` → điền form (BR-00-FE-02 trong `06_Frontend_Design.md`).

### II.1.7 State machine — lifecycle_status

State machine được định nghĩa tại `_VALID_ASSET_TRANSITIONS` (SSoT) trong `services/imm00.py`. Trạng thái đầu (khi insert mới, chưa qua lifecycle) = `Draft`; không validate transition nếu `prev_status` rỗng. Map này là **SSoT lớp state-machine** (programmatic reachability); Desk-workflow `ac_asset_lifecycle_workflow.json` là tập con **đã surface thành CTA** — chênh lệch giữa 2 nguồn được đối soát bất-biến ở **§II.1.7-RECON** (CR-WF-00-LIFECYCLE, Vòng 32).

| Từ               | Sang — MAP (programmatic SSoT)                                               | Desk workflow surface (sau reconcile) | Trigger                  | Service                       |
| ----------------- | ---------------------------------------------------------------------------- | ------------------------------------- | ------------------------ | ----------------------------- |
| Draft             | Commissioned, ~~Decommissioned~~ᴱ                                            | Commissioned                          | IMM-04 Complete / IMM-14 | `transition_asset_status()` |
| Commissioned      | Active, **Out of Service**ˢ, ~~Decommissioned~~ᴱ                             | Active, Out of Service                | Confirm operational / QA | `transition_asset_status()` |
| Active            | Under Maintenance, Under Repair, Calibrating, Out of Service, Decommissioned | (tất cả — đã khớp)                   | WO created / manual      | `transition_asset_status()` |
| Under Maintenance | Active, Under Repair, **Out of Service**ˢ, ~~Decommissioned~~ᴱ               | Active, Under Repair, Out of Service  | PM completed / manual    | `transition_asset_status()` |
| Under Repair      | Active, Out of Service, ~~Decommissioned~~ᴱ                                  | Active, Out of Service                | Repair WO completed      | `transition_asset_status()` |
| Calibrating       | Active, Out of Service, ~~Decommissioned~~ᴱ                                  | Active, Out of Service                | Calibration WO completed | `transition_asset_status()` |
| Out of Service    | Active, Under Repair, Decommissioned                                         | (tất cả — đã khớp)                   | Phê duyệt khôi phục  | `transition_asset_status()` |
| Decommissioned    | (terminal)                                                                   | (terminal)                            | —                       | —                            |

> **Chú giải:** **ˢ** = cạnh **SURFACE** vào Desk workflow ở Vòng 32 (trước đó map cho phép nhưng workflow chặn). **~~gạch~~ᴱ** = cạnh **EXCEPTION_EDGES** — giữ trong map (state-machine hợp lệ) nhưng CỐ Ý không surface thành CTA Desk (mọi cạnh →Decommissioned; xem §II.1.7-RECON để biết vì sao). Tất cả 5 cạnh ᴱ đều là →`Decommissioned`: thanh lý KHÔNG bao giờ là nút Desk tự do — luôn bị chặn bởi NEG-09 (3 cạnh) hoặc bắt buộc đi qua closure IMM-14 (2 cạnh).

Hàm `_lifecycle_event_for(to_status, from_status="")` map (from,to) → event type. **`from_status` BẮT BUỘC** để phân biệt 2 ngữ nghĩa của `to='Active'` (xem RC-09 / BR-00-27):

| to_status         | from_status                                              | event_type              |
| ----------------- | -------------------------------------------------------- | ----------------------- |
| Active            | `Out of Service`                                         | `restored`            |
| Active            | Under Repair / Calibrating / Under Maintenance / Commissioned (mọi from khác `Out of Service`) | `activated`           |
| Commissioned      | (any)                                                    | `commissioned`        |
| Under Maintenance | (any)                                                    | `pm_started`          |
| Under Repair      | (any)                                                    | `repair_opened`       |
| Calibrating       | (any)                                                    | `calibration_started` |
| Out of Service    | (any)                                                    | `out_of_service`      |
| Decommissioned    | (any)                                                    | `decommissioned`      |
| (default)         | (any)                                                    | `restored`            |

> **RC-09 (Vòng 14 — BR-00-27): `restored` vs `activated` SoT theo from-status.** Trước Vòng 14 `_lifecycle_event_for` CHỈ nhận `to_status` ⇒ mọi đường về `Active` đều nhãn `activated` (mislabel cho khôi phục sau **tạm ngừng** OoS — đáng lẽ `restored`), và `_reschedule_pending_depreciation_on_restore` **lại tự** emit thêm 1 ALE `restored` → **double-emit** khi có kỳ Pending để dời (có-Pending→2 event `activated`+`restored`; không-Pending→1 event `activated` — KHÔNG nhất quán). Fix: `_lifecycle_event_for` nhận thêm `from_status`; khôi phục `Out of Service→Active` ⇒ DUY NHẤT 1 ALE `restored` emit bởi `transition_asset_status`; helper reschedule **KHÔNG còn** emit ALE (chỉ giữ `log_audit_event` State Change). Đường về Active **không** từ OoS (repair/calib/PM/commission) GIỮ nhãn `activated`. Áp dụng đồng nhất cả 2 call-site: service `transition_asset_status` + controller `ac_asset.on_update` (workflow-action path).

#### II.1.7-RECON — Đối soát SSoT `_VALID_ASSET_TRANSITIONS` ⇄ workflow (CR-WF-00-LIFECYCLE, Vòng 32) — **NEW**

> **Đề mục Vòng 32 (Trục A · SSoT-divergence).** AC Asset lifecycle là **trục trung tâm** (CLAUDE.md §10) nhưng workflow `ac_asset_lifecycle_workflow.json` là **workflow DUY NHẤT chưa từng reconcile** qua 31 vòng (mọi IMM-01..16 đã có reconcile-test hoặc live `get_transitions`). Đối soát 2-chiều map ⇄ workflow + fixtures + INVARIANT guard.

**Bối cảnh (drift 2 lớp).** Có 2 lớp guard đều ném `InvalidAssetTransition` + 1 lớp gate ném `ServiceError` chồng lên `transition_asset_status` (services/imm00.py):
1. **Lớp state-machine** — `_VALID_ASSET_TRANSITIONS` (imm00.py:52). Cho qua cạnh ∈ map.
2. **Lớp NEG-09** — `_BLOCK_DECOM_FROM` (imm00.py:1531). Chặn `→Decommissioned` từ `{Under Maintenance, Under Repair, Calibrating}` (tránh treo Work Order mồ côi). Ném `InvalidAssetTransition`.
3. **Lớp IMM-14 gate** — `assert_decommission_gate` (imm14.py:67). Mọi `→Decommissioned` PHẢI có 1 `Asset Decommission` docstatus=1. Ném `ServiceError` (**caught bởi `handle` → envelope sạch**, KHÁC 2 lớp trên).

**RED-before: 7 cạnh drift** `map ⊋ workflow` (map cho phép programmatic nhưng Desk-workflow chặn). Verify bằng python set-diff `map_pairs − wf_pairs`:

| # | Cạnh drift | Phân loại DỨT KHOÁT | Cơ sở kiểm-được |
|---|-----------|---------------------|------------------|
| 1 | Draft → Decommissioned | **EXCEPTION `programmatic-only`** | Reachable qua IMM-14 (`_decommission_approvable` imm14.py:287-299 KHÔNG chặn source Draft; NEG-09 KHÔNG chặn Draft; gate cho qua record đang submit). NHƯNG surface Desk = **BYPASS closure NĐ98** (Desk workflow set `lifecycle_status` trực tiếp, KHÔNG qua `transition_asset_status` → skip gate). ⇒ giữ trong map, KHÔNG surface. |
| 2 | Commissioned → **Out of Service** | **SURFACE** ✅ | Reachable + hợp lệ (QA acceptance-test fail trên thiết bị đã lắp nhưng chưa Active; incident-during-commission qua `imm12._try_transition_asset`). KHÔNG gate, KHÔNG NEG-09, OoS khôi phục được. Desk cần parity + admin-recoverability. |
| 3 | Commissioned → Decommissioned | **EXCEPTION `programmatic-only`** | Như #1 — reachable qua IMM-14, nhưng surface Desk = bypass closure. Giữ map, KHÔNG surface. |
| 4 | Under Maintenance → **Out of Service** | **SURFACE** ✅ | Reachable + hợp lệ (phát hiện thiết bị hỏng-không-cứu trong lúc PM; incident-during-maintenance). Đối xứng với `Under Repair→OoS` ("Không thể sửa chữa") + `Calibrating→OoS` ("Hiệu chuẩn không đạt") ĐÃ surface — luồng bảo trì xứng đáng lối thoát "không dùng được" tương tự. |
| 5 | Under Maintenance → Decommissioned | **EXCEPTION `NEG-09-superseded`** | NEG-09 chặn runtime (imm00.py:1536). Ngay cả đường IMM-14 cũng roll-back. Workflow ĐÚNG khi omit (phải đóng phiếu / về Active trước). |
| 6 | Under Repair → Decommissioned | **EXCEPTION `NEG-09-superseded`** | Như #5. |
| 7 | Calibrating → Decommissioned | **EXCEPTION `NEG-09-superseded`** | Như #5. |

**Kết quả reconcile: 2 SURFACE (cả 2 →Out of Service) + 5 EXCEPTION (cả 5 →Decommissioned).**

**BR-00-02a (SURFACE) — thêm 2 cạnh vào workflow (BE Bước-4):** thêm transition vào `assetcore/assetcore/workflow/ac_asset_lifecycle_workflow.json` (source) **VÀ** `assetcore/fixtures/workflow.json` (lockstep — fresh-install `_sync_workflows` parity). Mỗi cạnh = 2 transition object (1 role/object, theo pattern hiện có), roles = `AssetCore Super Admin` + `System Manager`, `allow_self_approval: 1`:
- `Commissioned → Out of Service` · action `"Đưa ra khỏi sử dụng"` (reuse nhãn action từ `Active→OoS` — cùng ngữ nghĩa, khác source state ⇒ hợp lệ).
- `Under Maintenance → Out of Service` · action `"Đưa ra khỏi sử dụng"`.
- ⇒ **+4 transition object** trong MỖI file (source + fixtures). KHÔNG thêm state (Out of Service đã tồn tại). KHÔNG đụng 16 cạnh cũ.
- *(Ghi chú role scope: `Active→OoS` hiện có thêm `PM Manager`; Vòng 32 CỐ Ý giới hạn 2 cạnh mới ở `{Super Admin, System Manager}` (khung admin-recoverability, theo acceptance). Thêm `PM Manager` cho role-parity = đề mục riêng, ngoài scope.)*

**BR-00-02b (EXCEPTION_EDGES) — SSoT khai trong test:** 5 cạnh giữ trong map (KHÔNG gỡ — gỡ khỏi map sẽ khiến `transition_asset_status` ném thông điệp state-machine chung, MẤT thông điệp NEG-09/gate cụ thể hữu ích hơn). Khai TƯỜNG MINH trong `test_imm00.py`:
```python
EXCEPTION_EDGES = frozenset({
    ("Draft", "Decommissioned"),            # programmatic-only: IMM-14 closure, Desk surface = bypass NĐ98 gate
    ("Commissioned", "Decommissioned"),     # programmatic-only: IMM-14 closure
    ("Under Maintenance", "Decommissioned"),# NEG-09-superseded (imm00.py:1536)
    ("Under Repair", "Decommissioned"),     # NEG-09-superseded
    ("Calibrating", "Decommissioned"),      # NEG-09-superseded
})
# Bất-biến ngữ nghĩa: mọi cạnh EXCEPTION đều → 'Decommissioned' (thanh lý KHÔNG là CTA Desk tự do).
```

**BR-00-02c (helper ⇄ guard) — vá mâu thuẫn `is_valid_asset_transition`:** helper (imm00.py:71) hiện trả `True` cho 3 cạnh NEG-09 (`Decom ∈ map[UM/UR/Cal]`) NHƯNG `transition_asset_status` ném `InvalidAssetTransition`. **Quyết định: helper phản ánh ĐÚNG NEG-09 → trả `False`** (xem ADR-IMM00-LIFECYCLE-SM). BE Bước-4:
- Promote `_BLOCK_DECOM_FROM` (imm00.py:1531) lên hằng **module-level** SSoT (vd `_NEG09_BLOCK_DECOM_FROM`, giữ nhãn VI `{UM:"Bảo trì", UR:"Sửa chữa", Cal:"Hiệu chuẩn"}`); cả `transition_asset_status` và helper đọc CHUNG 1 hằng (chống 2 bản logic).
- `is_valid_asset_transition`: sau map-check, thêm `if to_status == DECOMMISSIONED and from_status in _NEG09_BLOCK_DECOM_FROM: return False`.
- Cập nhật docstring: helper phản chiếu lớp **state-machine + NEG-09** (cả 2 ném `InvalidAssetTransition` — đúng failure-mode helper sinh ra để pre-empt); **KHÔNG** phản chiếu IMM-14 gate (ném `ServiceError` — envelope sạch sẵn, helper KHÔNG cần).
- Hệ quả helper cho 2 cạnh programmatic-only: `is_valid_asset_transition("Draft","Decommissioned") == True`, `("Commissioned","Decommissioned") == True` (KHÔNG bị NEG-09; chặn thật ở IMM-14 gate lớp DB, đúng thiết kế).
- **0 regression caller:** caller production DUY NHẤT = `imm09.py:1309` `is_valid_asset_transition(current_status, UNDER_REPAIR)` (to=UNDER_REPAIR ⇒ nhánh NEG-09 không kích hoạt); `test_imm09.py:431` chỉ assert cạnh →Under Repair. Cả hai KHÔNG đụng.

**BR-00-02d (INVARIANT guard) — test spec cho BE Bước-4:** xem [`07_Testing_QA.md §XII (INVARIANT lifecycle reconcile)`](./07_Testing_QA.md).

### ADR-IMM00-LIFECYCLE-SM: Reconcile map ⇄ workflow — SURFACE 2 cạnh OoS, EXCEPTION 5 cạnh Decommission, helper phản ánh NEG-09
- **Status**: Accepted
- **Date**: 2026-07-14
- **Context**: `_VALID_ASSET_TRANSITIONS` (state-machine SSoT) ⊋ Desk-workflow 7 cạnh. 3 cạnh bị NEG-09 chặn runtime nhưng helper `is_valid_asset_transition` trả True (mâu thuẫn). Decommission có 2 lớp guard riêng (NEG-09 ném `InvalidAssetTransition`; IMM-14 gate ném `ServiceError`).
- **Decision**: (1) SURFACE 2 cạnh `→Out of Service` (Commissioned, Under Maintenance) vào cả 2 workflow JSON, roles `{Super Admin, System Manager}` — vận hành hợp lệ + khôi phục được + parity với UR/Cal→OoS. (2) EXCEPTION 5 cạnh `→Decommissioned`: 3 `NEG-09-superseded` (chặn runtime) + 2 `programmatic-only` (IMM-14-gated; Desk surface = bypass closure NĐ98). Giữ cả 5 trong map để `transition_asset_status` phát thông điệp NEG-09/gate cụ thể. (3) Helper trả `False` cho 3 cạnh NEG-09 (không cho 2 cạnh IMM-14-gated).
- **Alternatives**: (a) SURFACE cả 7 (kể cả 5 decom) — LOẠI: thanh lý-không-closure = lỗ hổng compliance NĐ98 + treo WO (NEG-09); Desk workflow bypass gate. (b) Gỡ 5 cạnh khỏi map — LOẠI: mất thông điệp NEG-09/gate cụ thể, và cạnh IMM-14 lại là đường programmatic THẬT cần map cho qua. (c) Helper giữ True + chỉ khai EXCEPTION (không sửa .py) — LOẠI: helper docstring cam kết "phản chiếu guard `transition_asset_status`"; NEG-09 ném đúng `InvalidAssetTransition` mà helper sinh ra để pre-empt (nếu caller tương lai pre-check decom → helper nói True rồi transition ném uncaught → HTTP 500 = đúng bug helper phải chặn).
- **Consequences**: workflow +4 transition object/file (source+fixtures lockstep); imm00.py +1 hằng module-level + 1 nhánh helper (0 migrate — reload_workflow/backfill live); INVARIANT test chống drift tái diễn; helper docstring truthful. Đánh đổi: helper KHÔNG là mirror ĐẦY ĐỦ của decommission-runtime (không phản IMM-14 gate DB-layer) — chấp nhận vì gate đó ném `ServiceError` sạch, khác failure-mode.

#### II.1.7-AUTHZ — Gate phân quyền tầng ENDPOINT cho `transition_status` (CR-WF-00-TRANSITION-AUTHZ, Vòng 39) — **NEW**

> **Đề mục Trục A — missing-authorization write.** Endpoint `assetcore.api.imm00.transition_status` (`api/imm00.py:1128`) đổi `AC Asset.lifecycle_status` NHƯNG (trước Vòng 39) **KHÔNG có gate server-side nào** — thân hàm chỉ `frappe.db.exists` → gọi thẳng service `transition_asset_status`. ⇒ **MỌI user đăng nhập** (kể cả base role `AssetCore System User`, điều dưỡng, vendor ngoài scope) POST trực tiếp là đổi được trạng thái vòng đời của bất kỳ thiết bị nào (bypass FE — FE `AssetDetailView.vue:480` ĐÃ gate `can('asset.write')` nhưng đó chỉ là ẩn nút, không chặn HTTP). Đây là lỗ hổng ghi thiếu-phân-quyền trên trục trung tâm (lifecycle §10).

**Fix — MIRROR 3 lớp bảo mật của `get_asset` (đối xứng sibling read):**

```python
# api/imm00.py — transition_status (SAU fix, thứ tự lớp = get_asset)
@frappe.whitelist(methods=["POST"])
def transition_status(name: str, to_status: str, reason: str = ""):
    rbac.require("asset.write")                      # 0. cap-403 status-line, TRƯỚC exists → no-oracle
    if not frappe.db.exists(_DT_ASSET, name):
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)    # 1. 404 leak-safe
    try:
        assert_vendor_can_access(_DT_ASSET, name)    # 2. IDOR vendor → ServiceError
    except ServiceError as e:
        return _err(e.message, e.code)               #    in-handler HTTP-200 FORBIDDEN envelope
    try:
        transition_asset_status(name, to_status, actor=frappe.session.user, reason=reason)
        frappe.db.commit()
        return _ok({"name": name, "lifecycle_status": to_status})
    except InvalidAssetTransition as e:              # error-contract nghiệp vụ GIỮ NGUYÊN
        return _err(str(e), ErrorCode.BAD_STATE)
    except frappe.exceptions.ValidationError as e:
        return _err(str(e), ErrorCode.VALIDATION)
```

| Ràng buộc | Vì sao |
|---|---|
| `rbac.require("asset.write")` là **CÂU LỆNH ĐẦU** thân hàm, TRƯỚC `frappe.db.exists` | Cap-gate theo CAPABILITY (`asset.write`→(AC Asset,"write") qua DocPerm), KHÔNG hardcode role-name (chống RBAC dead-gate). Chạy TRƯỚC `exists` ⇒ **no existence-oracle**: thiếu cap → 403 **KHÔNG 404** (AC3). PermissionError KHÔNG bắt trong handler → dispatcher map **HTTP-403 status-line** (parity `get_asset` §III.1c-1). `lifecycle_status` DB **bất biến** (raise TRƯỚC mọi `db.set_value` — AC1). |
| Vendor guard try/except là **khối RIÊNG**, đóng TRƯỚC call transition | `assert_vendor_can_access("AC Asset", name)` → `ServiceError(FORBIDDEN)` → `_err(e.message, e.code)` (in-handler HTTP-200 envelope, AC2). Tách khối ⇒ KHÔNG nuốt `ServiceError` của IMM-14 gate (decommission-no-closure) phát trong transition → error-contract nghiệp vụ dưới **GIỮ NGUYÊN** (zero blast-radius). |
| **SERVICE `transition_asset_status` GIỮ perm-free** — gate CHỈ ở tầng endpoint | WO-complete IMM-08 (`services/imm08.py:61`), IMM-09 (`services/imm09.py:670/741/1350/1642`), IMM-11 (`imm11.py:250/758`), IMM-12 (`imm12.py:1731`), IMM-14 (`imm14.py:221`) + import bulk (`api/import_data.py:410`) gọi **thẳng service**, KHÔNG qua endpoint. Kỹ thuật viên hoàn tất WO KHÔNG có `asset.write` — nếu gate ở service, các luồng này 403 (AC5 vỡ). ⇒ gate PHẢI ở endpoint. |
| Không đổi shape/cap/schema/enum | `CAP_SET_VERSION` GIỮ NGUYÊN (`asset.write` ĐÃ tồn tại — loop-gen `_DOMAIN_PRIMARY["Asset"]×_PTYPES`, rbac.py:82/97; KHÔNG thêm cap). KHÔNG migration/patch. `api/imm00.py` edit ⇒ cần **gunicorn reload** để live (HARD-STOP user) — `bench run-tests` fresh-import KHÔNG cần reload. |

**Verify cap tồn tại (acceptance, chống dead-gate):**
```python
from assetcore.services.shared.rbac import CAPABILITY_MAP
assert CAPABILITY_MAP["asset.write"] == ("AC Asset", "write")   # loop-gen, đã có
```

### ADR-IMM00-TRANSITION-AUTHZ: Gate `asset.write` tầng endpoint cho `transition_status` (cap-403 raise-based, service perm-free)
- **Status**: Accepted
- **Date**: 2026-07-14
- **Context**: `transition_status` (đổi lifecycle_status — write trên trục trung tâm) KHÔNG có authz server-side ⇒ mọi user login đổi được trạng thái mọi asset (missing-authorization write). Đề mục yêu cầu MIRROR 3-lớp bảo mật `get_asset`. Ràng buộc kép: (a) WO-complete IMM-08/09/11/12 gọi service `transition_asset_status` trực tiếp bằng user KTV **không có** `asset.write`; (b) doc trước (05 §transition_status) từng dự đoán cap-403 nên là in-handler HTTP-200 envelope.
- **Decision**: (1) Gate ở **tầng ENDPOINT** bằng `rbac.require("asset.write")` + `assert_vendor_can_access` (3 lớp = get_asset); **SERVICE giữ perm-free**. (2) cap-403 = **raise-based** (`rbac.require`→PermissionError→HTTP-403 status-line), vendor-403 = in-handler HTTP-200 `FORBIDDEN` envelope — ĐÚNG shape get_asset.
- **Alternatives**: (a) Gate ở SERVICE — LOẠI: WO-complete (KTV không write) sẽ 403, vỡ AC5 + phình blast-radius 6 module. (b) cap-403 dạng in-handler HTTP-200 envelope (bọc try/except quanh `rbac.require` rồi `_err`) — LOẠI: DIVERGE khỏi sibling `get_asset` mà đề mục yêu cầu MIRROR, phá bộ test parity `asset.*` (test_imm00:6139+ assert PermissionError), và trái cơ-chế `rbac.require` (khác `setEmailEnabled` dùng ServiceError admin-check ⇒ 200-envelope hợp lý — xem ADR-IMM00-OAS-NOTIFPREF-B). (c) Giữ nguyên (không gate) — LOẠI: lỗ hổng ghi thiếu-phân-quyền.
- **Consequences**: `api/imm00.py::transition_status` +1 dòng `rbac.require` + 1 khối try/except vendor (mirror get_asset). 0 schema/cap/enum/migration delta; `CAP_SET_VERSION` GIỮ. Cần gunicorn reload để live (HARD-STOP user). Supersede dự đoán "cap-403 = 200-envelope" trong 05 §transition_status. Đánh đổi: 2 shape 403 khác nhau trên cùng endpoint (status-line cho cap, envelope cho vendor) — chấp nhận vì ĐỒNG NHẤT với get_asset và toàn họ `asset.*`.

#### II.1.7-SURFACE — Server-driven `allowed_transitions` cho `get_asset` (read-path) + xóa bảng transition HARDCODE ở FE `AssetDetailView.vue` (CR-WF-00-LIFECYCLE-SURFACE, Vòng 41) — **NEW**

> **Đề mục Vòng 41 (Trục A · hidden-CTA + FE-hardcoded-SSoT).** Sau khi Vòng 39 siết authz endpoint `transition_status` (§II.1.7-AUTHZ), FE `AssetDetailView.vue` VẪN dựng danh sách trạng-thái-đích cho nút "Chuyển trạng thái:" từ **1 bảng hardcode client-side** (`const TRANSITIONS: Record<string, LifecycleStatus[]>`, `AssetDetailView.vue:154-163`) — **BẢN SAO THỨ 2** của state-machine, tách rời SSoT BE `_VALID_ASSET_TRANSITIONS` (services/imm00.py:52). Bất kỳ thay đổi state-machine ở BE (vd Vòng 32 SURFACE 2 cạnh `→Out of Service`) KHÔNG tự phản ánh ở FE ⇒ drift câm giữa "cạnh hợp lệ server" và "nút FE render". Đề mục: **surface `allowed_transitions` server-derive vào `get_asset`** (capability-filtered) + **xóa hẳn bảng hardcode FE** → FE chỉ render danh sách server cấp.

**Self-Correction — công thức acceptance gốc THIẾU, sẽ leak `Decommissioned` cho `Active`/`Out of Service`:**

Acceptance đề mục ghi `allowed_transitions = _VALID_ASSET_TRANSITIONS[status] − _LIFECYCLE_EXCEPTION_EDGES − terminal`. **Công thức này KHÔNG đủ để đạt BẤT-VARIANT "không status nào chứa 'Decommissioned'".** Grounding THẬT (đọc code, KHÔNG theo trí nhớ):

- `_VALID_ASSET_TRANSITIONS` có **7 cạnh `→Decommissioned`** (từ Draft, Commissioned, **Active**, Under Maintenance, Under Repair, Calibrating, **Out of Service**).
- `_LIFECYCLE_EXCEPTION_EDGES` (imm00.py:91) CHỈ có **5** cạnh `→Decommissioned` — TRỪ `Active→Decommissioned` và `Out of Service→Decommissioned`. Hai cạnh này KHÔNG phải exception vì chúng **ĐÃ surface** thành CTA Desk `"Thanh lý"` trong `ac_asset_lifecycle_workflow.json` (allowed `{AssetCore Super Admin, System Manager}`) — reconcile §II.1.7-RECON đối soát khớp (`map_pairs − wf_pairs == 5 exception`, KHÔNG gồm 2 cạnh Thanh lý).
- ⇒ `_VALID_ASSET_TRANSITIONS[Active] − exception_codomain[Active]` = `{Under Maintenance, Under Repair, Calibrating, Out of Service, Decommissioned}` — **VẪN CHỨA Decommissioned**. Tương tự `Out of Service` → `{Active, Under Repair, Decommissioned}`. Vi phạm BẤT-VARIANT.

**Ground truth = bảng FE đang thay thế.** `TRANSITIONS` hardcode (AssetDetailView.vue:154-163) — chính là SSoT-đích ta phải khớp bằng-nhau — LOẠI `Decommissioned` khỏi **MỌI** status kể cả Active/OOS (comment FE:150-153 nêu rõ: *"'Decommissioned' CỐ TÌNH loại khỏi mọi transition trực tiếp — giải nhiệm PHẢI đi qua 'Hồ sơ giải nhiệm'"*). Đối chiếu từng status: `TRANSITIONS[s] == _VALID_ASSET_TRANSITIONS[s] − {tất cả cạnh →Decommissioned} − terminal` cho cả 8 status.

⇒ **Correction (chốt):** helper CTA của SPA phải loại **hẳn target `Decommissioned`** (không chỉ loại 5 exception edge). Vì mọi exception edge đều `→Decommissioned`, phép loại-hẳn-Decommissioned **bao trùm** cả `− _LIFECYCLE_EXCEPTION_EDGES` LẪN 2 cạnh Thanh lý. Thanh lý ở SPA đi qua nút riêng "Hồ sơ giải nhiệm" (IMM-14 closure) — GIỮ NGUYÊN, gate `canDecommission`.

**Thiết kế helper (BE Bước-4) — 2 hàm dẫn xuất từ 1 SSoT (services/imm00.py, cạnh `_VALID_ASSET_TRANSITIONS`):**

```python
def _surfaceable_asset_transitions(status: str) -> list[str]:
    """PURE (no cap, no DB) — tập cạnh Desk-surfaceable của `status`.
    = _VALID_ASSET_TRANSITIONS[status] − exception_codomain[status], sorted ổn định.
    BẰNG NHAU với workflow codomain (§II.1.7-RECON) ⇒ GỒM 2 cạnh Thanh lý
    `Active/Out of Service → Decommissioned` (đã surface Desk). Là DRIVER duy nhất
    của reconcile-test `test_asset_lifecycle_map_matches_workflow` (test_imm00.py)
    — thay biểu thức inline `set(nexts) - exc_codom` (chống 2 bản logic dẫn xuất)."""
    exc_codom = {e[1] for e in _LIFECYCLE_EXCEPTION_EDGES if e[0] == status}
    return sorted(_VALID_ASSET_TRANSITIONS.get(status, set()) - exc_codom)


def asset_allowed_transitions(status: str) -> list[str]:
    """Server-derive cho get_asset (SPA CTA chuyển-trạng-thái): tập
    `_surfaceable_asset_transitions(status)` NHƯNG loại HẲN target
    `Decommissioned` (SPA route thanh lý qua nút 'Hồ sơ giải nhiệm' IMM-14 closure,
    KHÔNG phải CTA Desk tự do — BẤT-VARIANT), rồi LỌC theo capability caller.
    Mirror precedent `firmware_allowed_transitions` (imm09.py:236): caller
    THIẾU `asset.write` (read-only DocPerm) → []. Consumer FE CHỈ render nút theo
    list này, KHÔNG suy từ `status` thô (chống dead-gate + FE-hardcoded-SSoT)."""
    if not rbac.can("asset.write"):
        return []
    return [t for t in _surfaceable_asset_transitions(status)
            if t != _STATUS_DECOMMISSIONED]
```

- **`get_asset` emit** (`api/imm00.py:471`, MIRROR firmware precedent `imm00.py:2806-2807`): sau 2 cờ overdue, TRƯỚC `return _ok(_strip_qr_token(doc))`, thêm 1 dòng:
  ```python
  doc["allowed_transitions"] = _svc00.asset_allowed_transitions(doc.get("lifecycle_status"))
  ```
  (`_svc00` = import `assetcore.services.imm00`; `get_asset` đã ở `api/imm00.py` cùng module — gọi trực tiếp hàm service, KHÔNG lazy-import vì cùng app không circular; theo pattern firmware dùng `_svc09.firmware_allowed_transitions`).
- **Vị trí capability filter:** ở SERVICE helper (như firmware) — get_asset đã gate `asset.read` (đầu hàm); read-only user (read=1, write=0) → allowed_transitions == `[]`. KHÔNG re-gate ở endpoint.
- **Không schema/cap/enum/migration delta:** `asset.write` sẵn (rbac.py:82/97 loop-gen); `CAP_SET_VERSION` GIỮ; 0 field DocType mới (`allowed_transitions` là field DẪN-XUẤT response, KHÔNG lưu DB). ⚠️ `api/imm00.py` + `services/imm00.py` edit ⇒ gunicorn reload để live (HARD-STOP user); `bench run-tests` fresh-import KHÔNG cần reload.

**Bảng verify BẰNG-NHAU (acceptance `asset_allowed_transitions(s)` với caller CÓ `asset.write`) — 8 status:**

| status | `asset_allowed_transitions` (sorted) | chứa Decommissioned? |
|---|---|---|
| Draft | `["Commissioned"]` | không |
| Commissioned | `["Active", "Out of Service"]` | không |
| Active | `["Calibrating", "Out of Service", "Under Maintenance", "Under Repair"]` | không (Thanh lý loại) |
| Under Maintenance | `["Active", "Out of Service", "Under Repair"]` | không |
| Under Repair | `["Active", "Out of Service"]` | không |
| Calibrating | `["Active", "Out of Service"]` | không |
| Out of Service | `["Active", "Under Repair"]` | không (Thanh lý loại) |
| Decommissioned | `[]` | không (terminal) |

> Khớp đúng bảng FE `TRANSITIONS` đang bị xóa (đối chiếu từng status). Caller THIẾU `asset.write` → `[]` cho MỌI status.

### ADR-IMM00-LIFECYCLE-SURFACE: `allowed_transitions` server-driven cho get_asset (capability-filtered, loại-hẳn-Decommissioned) + xóa bảng transition hardcode FE
- **Status**: Accepted
- **Date**: 2026-07-14
- **Context**: FE `AssetDetailView.vue` dựng nút chuyển-trạng-thái từ bảng hardcode `TRANSITIONS` (client-side, bản-sao-thứ-2 của state-machine) → drift câm với SSoT BE `_VALID_ASSET_TRANSITIONS`. Cần server-derive danh sách CTA + capability-filter + BẤT-VARIANT không-Decommissioned (thanh lý qua IMM-14 closure). Vướng: công thức acceptance `− exception − terminal` THIẾU (leak Decommissioned cho Active/OOS vì 2 cạnh Thanh lý đã surface Desk, không nằm trong exception).
- **Decision**: (1) Thêm helper **PURE** `_surfaceable_asset_transitions(status)` = `map − exception_codomain` (= Desk workflow codomain, GỒM Thanh lý) — dùng làm DRIVER duy nhất cho reconcile-test 13280 (thay biểu thức inline). (2) Thêm helper **SPA** `asset_allowed_transitions(status)` = surfaceable **loại HẲN `Decommissioned`** + LỌC `rbac.can("asset.write")` ([] khi không) — mirror `firmware_allowed_transitions`. (3) `get_asset` emit `doc["allowed_transitions"]` (+1 dòng). (4) FE **xóa hẳn** `TRANSITIONS` (154-163); block "Chuyển trạng thái:" render `v-for` từ `store.currentAsset.allowed_transitions`, gate `v-if="allowed_transitions?.length"` (server đã capability-filter — bỏ client `can('asset.write')` khỏi block này); server `[]` → không render block. Nút "Hồ sơ giải nhiệm" (IMM-14) GIỮ NGUYÊN (gate riêng `canDecommission`).
- **Alternatives**: (a) Giữ công thức `− exception − terminal` (không loại-hẳn-Decommissioned) — LOẠI: leak `Decommissioned` cho Active/OOS ⇒ SPA hiện nút chuyển-thẳng-thanh-lý = bypass IMM-14 closure NĐ98 + vi phạm BẤT-VARIANT. (b) Dùng 1 helper duy nhất cho cả reconcile-test lẫn get_asset — LOẠI: reconcile-test cần Decommissioned HIỆN DIỆN (đối soát 2 cạnh Thanh lý ⇄ workflow) còn SPA cần Decommissioned VẮNG ⇒ 1 hàm không phục vụ được 2 ngữ nghĩa; tách `_surfaceable_*` (Desk, gồm Decom) vs `asset_allowed_transitions` (SPA, trừ Decom) là ranh giới đúng. (c) FE giữ client `can('asset.write')` gate song song server-filter — LOẠI (khỏi block CTA): persisted-caps FE có thể stale (lesson IMM-14); server field fetch tươi theo get_asset ⇒ authoritative, client re-check thừa. (d) Lưu `allowed_transitions` thành field DB — LOẠI: là dẫn-xuất thuần từ status + capability caller (per-request), KHÔNG state bền; lưu DB = stale + schema-bloat.
- **Consequences**: `services/imm00.py` +2 helper thuần (0 field, 0 migrate); `api/imm00.py::get_asset` +1 dòng emit; reconcile-test 13280 dùng `_surfaceable_asset_transitions` (bớt inline-logic); FE xóa 10 dòng hardcode + đổi 1 block template; type `AcAsset` += `allowed_transitions?: LifecycleStatus[]`. 0 cap/enum/`CAP_SET_VERSION`/migration delta. Cần gunicorn reload (HARD-STOP user). Đánh đổi: 2 helper thay vì 1 (Desk-surfaceable ⊇ SPA-CTA) — chấp nhận vì phản ánh đúng 2 chính sách khác nhau (Desk cho phép admin Thanh lý; SPA bắt buộc qua closure). `_surfaceable_asset_transitions` GỒM Decommissioned cho Active/OOS là ĐÚNG NGỮ NGHĨA (Desk có surface Thanh lý), KHÔNG phải bug.

### II.1.8-FXSRC — Đối soát 2-chiều `fixtures/workflow.json` ⇄ 22 source `workflow/*.json` (CR-WF-00-FXSRC-RECONCILE, Vòng 43) — **NEW (test-only)**

> **Đề mục Vòng 43 (Trục A · fresh-install-seed-drift guard).** Workflow RBAC cross-IMM có **2 đường seed lệch nguồn**: fresh-install `_sync_workflows()` (`setup/install.py:507-527`) `import_doc` từ SOURCE dir `assetcore/assetcore/workflow/*.json`; còn `bench migrate`/fixture-import + `backfill_workflow_admin.run` + MỌI invariant (`test_workflows.py:78`, `test_workflow_admin_override.py:48`) đọc FIXTURE `fixtures/workflow.json`. Drift 1-phía tái sinh **CÂM** bug "QTV không duyệt được" ở site cài mới. Guard này khoá bất-biến 2-chiều — states + edges (kèm `allowed`/admin-override) — cho **cả 22 workflow**. **Test-only: 0 file runtime `.py` đổi.** Spec test: [`07 §XV`](./07_Testing_QA.md).

**Đặc điểm khác guard cũ:**
- `TC-00-WF-RECON-02` (§XII, Vòng 32) chỉ reconcile **1** workflow (AC Asset Lifecycle) trên edge `{(state,next_state)}`.
- `INV-C` (`test_workflows`) reconcile **transitions** 22 workflow `{(state,action,next_state)→set(roles)}` — nhưng **KHÔNG so `states`** (`doc_status`/`allow_edit` drift câm) và **KHÔNG có meta-test RED-first**.
- §II.1.8-FXSRC hợp nhất **states + edges + admin-override 2-phía + check-field header** + **RAISE-based reconcile tự chứng minh có răng** vào 1 module self-contained. **ADDITIVE** — KHÔNG thay/xoá INV-A/B/C.

### ADR-IMM00-WF-FXSRC-RECONCILE: Bất-biến 2-chiều source⇄fixture cho MỌI workflow — projection load-bearing, normalize check-field, reconcile RAISE-based
- **Status**: Accepted
- **Date**: 2026-07-15
- **Context**: 2 đường seed lệch nguồn (SOURCE dir vs FIXTURE). Source JSON viết-tay tối giản, fixture là bản Frappe-export (thêm field default + row-plumbing) ⇒ so full-dict = false-RED hàng loạt (ĐÃ phát hiện `override_status` src=None vs fx=0, benign). Guard cũ bỏ sót `states`-parity + không có RED-proof self-test (no-op = false-green, META rule). Cần 1 guard đóng lỗ mà **KHÔNG** đụng runtime (test-only).
- **Decision**: FILE MỚI `test_workflow_fixture_source_reconcile.py` (glob 22 source, scope-filter fixture về tên source — mirror `_fixture_assetcore_workflows`). So **projection load-bearing**: STATE `(state, str(doc_status), allow_edit or "")` STRICT; EDGE `(state, action, next_state, allowed or "")` STRICT (kèm `allowed`); HEADER `{is_active, send_email_alert, override_status}` **normalize None↔0**. Admin role-set **`import backfill_workflow_admin.ADMIN_ROLES`** (SoT, KHÔNG hardcode). Reconcile factored thành helper-lát trả `list[str]` + top-level `reconcile(source_map, fixture_map)` `assert not drift` → **RAISE `AssertionError`**; 2 meta-test gọi trên bản `deepcopy` **mutate in-memory** (KHÔNG persist) chứng minh guard cắn (INV-FXSRC-5).
- **Alternatives**: (a) Mở rộng INV-C thay vì module mới — LOẠI: INV-C key theo transition-group `→set(roles)`; thêm states-parity + meta-test làm nó cồng kềnh 2-ngữ-nghĩa; acceptance yêu cầu module riêng `Ran N≥5 OK` chạy độc lập cho reviewer. (b) So full-dict rồi diff — LOẠI: false-RED do export-artifact (plumbing + `type` source-only + `override_status` None vs 0). (c) Hardcode `{Super Admin, System Manager}` trong test — LOẠI: drift khỏi SoT `backfill_workflow_admin.ADMIN_ROLES` nếu role-set đổi (mirror `livedb.ADMIN_SET`). (d) Thêm `condition`/`allow_self_approval` vào edge-identity — HOÃN `[ROADMAP]`: Vòng 43 giữ parity edge-tuple với INV-C (4-field); condition-drift là guard riêng vòng sau.
- **Consequences**: +1 file test (`assetcore/tests/`); **0 file runtime `.py`**, 0 field, 0 workflow JSON đổi ⇒ 0 gunicorn reload, 0 `bench migrate`, 0 `CAP_SET_VERSION`. States-parity bắt thêm `doc_status`/`allow_edit` drift (họ hàng bug QTV) mà INV-C bỏ sót. Đánh đổi: edges/admin-override overlap INV-A/B/C (belt-and-suspenders) — chấp nhận vì module phải self-contained green độc lập; INV-A/B/C GIỮ NGUYÊN (regression). Nếu tương lai foreign workflow lọt vào shared fixture, scope-filter theo tên source đã chặn false-RED name-set.

---

### II.1.8 Fields — QR cấp tài sản (Asset-level QR) — ADR-001

> **Nguồn:** [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) — quyết định cuối. Đề mục QR cấp tài sản (factory QR vòng 1). Schema-delta này thuộc **A1 (V2)** — chưa scaffold trong code (`ac_asset.json` hiện 0 field QR — verified 2026-06-04).

| Field        | DB Type      | Required | Description                                                                 | BR/Note                                                                 |
| ------------ | ------------ | -------- | --------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `qr_token` | varchar(32)  | NO (auto)| Khóa tra cứu mờ (opaque) cho deep-link QR. `secrets.token_urlsafe(16)` (~22 ký tự URL-safe). | **read_only**; **UNIQUE** (IDX); sinh `before_insert`; **idempotent** (sinh 1 lần, KHÔNG đổi khi update); enumeration-safe. Xem D1. |

**Sinh giá trị (3-tier — A1, hardening Vòng 17 B):**
- Service `assetcore/services/imm00.py`: helper PURE `generate_qr_token() -> str` = `secrets.token_urlsafe(16)` (1 lần thử, KHÔNG check DB); helper **SSoT collision-safe** `generate_unique_qr_token(exclude=None) -> str` (§II.1.8-COLL — loop `generate_qr_token` tới khi token KHÔNG trùng `AC Asset.qr_token` nào VÀ `!= exclude`); helper `ensure_asset_qr_token(asset_name) -> str` (idempotent: trả token có sẵn HOẶC `generate_unique_qr_token()` + set + emit `qr_generated`).
- Controller `ac_asset.py::before_insert`: nếu `not self.qr_token` → `self.qr_token = generate_unique_qr_token()` (collision-safe **pre-write** qua SSoT, KHÔNG gọi `generate_qr_token()` trần — §II.1.8-COLL).
- KHÔNG sinh trong `validate`/`on_update` (tránh đổi token khi update → hỏng nhãn đã in).

**Deep-link (D2):** URL tuyệt đối build bằng helper SSoT `_build_qr_url(qr_token)` (§II.1.8-QRBASE) — host = base-URL **công khai cấu hình được** (site_config `assetcore_qr_base_url`), fallback `frappe.utils.get_url(f"/a/{qr_token}")` khi chưa cấu hình. Resolve qua endpoint `resolve_qr_token(token)` (RBAC `asset.read`, A2).

**Vì sao field MỚI (KHÔNG dùng `name`/`internal_tag_qr`):** `name` = `AC-ASSET-.YYYY.-.#####` tuần tự → đoán được (enumeration); `internal_tag_qr` = `BV-{DEPT}-{YYYY}-{SEQ}` đoán được + doc-bound (chỉ sống ở commissioning). Chi tiết bảng loại bỏ: ADR-001 D1.

**Backfill (D5):** patch `v3_2.008_backfill_asset_qr_token` sinh `qr_token` cho mọi asset cũ/import/legacy (`qr_token` rỗng) — idempotent, collision-safe (qua **CÙNG** SSoT `generate_unique_qr_token` — §II.1.8-COLL, KHÔNG còn loop+catch Duplicate riêng), emit `qr_generated`. Xem §Migration.

**Tương thích ngược (D6):** GIỮ `internal_tag_qr` ở IMM-04 commissioning — `qr_token` chạy song song, KHÔNG thay thế. Dedup về 1 service ở vòng B.

---

#### II.1.8-COLL — SSoT sinh token chống va chạm UNIQUE (`generate_unique_qr_token`) — ADR-001 D1.1 / BR-00-31 — **NEW (Vòng 17 B)**

> **Đề mục Vòng 17 B (hardening / enumeration-safe & collision-safety).** Self-Correction lỗi thiết kế gốc: A1/D1 đặc tả collision-safety **rải rác 3 kiểu KHÔNG nhất quán** ở các đường ghi `qr_token`, tạo **2+ bản logic song song** + 1 đường HỞ:
> - `_ensure_qr_token` (before_insert) + `ensure_asset_qr_token`: gọi `generate_qr_token()` **TRẦN** — **0 guard va chạm** → token random trùng asset khác → INSERT/set_value đụng UNIQUE → `IntegrityError` thô (HTTP 500) lọt UI, abort INSERT.
> - `regenerate_asset_qr_token`: vòng `while new == old` chỉ guard token **CŨ**, KHÔNG guard token **asset khác** → vẫn có thể đụng UNIQUE → 500.
> - patch `v3_2.008`: tự loop **write-then-catch Duplicate** (`_set_token_collision_safe`) — bản logic THỨ 2, độc lập, post-write.
>
> Đây là **lỗi thiết kế gốc** (BA chưa đặc tả 1 SSoT pre-write check cho collision-safety). Fix: gom về **1 helper DUY NHẤT** `generate_unique_qr_token(exclude)` (pre-write check qua `frappe.db.exists`), MỌI đường ghi runtime + patch DELEGATE. Nguồn quyết định: [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) §D1.1. Spec ràng buộc đầy đủ: [`02_Analysis_Design.md`](./02_Analysis_Design.md) **BR-00-31** + **FR-00-76..79**. **Schema-delta: KHÔNG** (thuần helper + delegate + test; KHÔNG cap/field/DocType/enum/patch mới — chỉ sửa patch 008 sẵn có để delegate). `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. FE KHÔNG đổi (BE-only).

**Helper SSoT `generate_unique_qr_token(exclude: str | None = None) -> str`** (`services/imm00.py` — MỚI, cạnh `generate_qr_token`):

```python
_MAX_QR_TOKEN_RETRY = 5  # bounded retry — CSPRNG 128-bit va ~0, vẫn guard UNIQUE

def generate_unique_qr_token(exclude: str | None = None) -> str:
    """SSoT collision-safe: sinh qr_token KHÔNG trùng AC Asset nào + != exclude.

    PURE token-gen (KHÔNG ghi DB — chỉ đọc qua frappe.db.exists để pre-check).
    Loop generate_qr_token() tối đa _MAX_QR_TOKEN_RETRY lần tới khi token:
      (a) frappe.db.exists("AC Asset", {"qr_token": token}) là falsy (chưa ai dùng), VÀ
      (b) token != exclude (chặn token cũ khi rotate — rotate trùng cũ = vô nghĩa).
    Cạn retry → frappe.throw (= frappe.ValidationError) message VI sạch — KHÔNG để
    IntegrityError thô (500) abort INSERT. Caller (before_insert/ensure/regenerate/
    patch) set token này rồi mới ghi DB → INSERT/set_value KHÔNG đụng UNIQUE.
    """
    for _attempt in range(_MAX_QR_TOKEN_RETRY):   # KHÔNG dùng `_` (shadow gettext _)
        token = generate_qr_token()
        if exclude is not None and token == exclude:
            continue
        if not frappe.db.exists(_DOCTYPE_ASSET, {"qr_token": token}):
            return token
    frappe.throw(
        _("Không sinh được mã QR duy nhất sau nhiều lần thử. Vui lòng thử lại."),
        title=_("Lỗi sinh mã QR"))
```

| Quy tắc Vòng 17 B | Lý do |
|---|---|
| **1 SSoT DUY NHẤT** `generate_unique_qr_token` — `grep 'generate_qr_token()' assetcore/` KHÔNG còn gọi trần ở đường GHI | root-cause dedup: 1 nguồn collision-safety, KHÔNG 2+ bản logic song song (before_insert hở + regenerate guard-một-nửa + patch write-then-catch). |
| Pre-write check qua `frappe.db.exists("AC Asset", {"qr_token": token})` (UNIQUE IDX → O(log n)) | bắt va chạm TRƯỚC khi ghi → INSERT/set_value KHÔNG bao giờ đụng UNIQUE → KHÔNG IntegrityError thô; không cần catch DB-exception phân tán. |
| Bounded retry `_MAX_QR_TOKEN_RETRY = 5`; cạn → `frappe.throw` (= `frappe.ValidationError`) message VI | CSPRNG 128-bit va ~0; 5 lần thừa sức. Cạn (bất khả nhưng guard) → lỗi domain rõ ràng (message VI sạch qua envelope), TUYỆT ĐỐI KHÔNG `IntegrityError` thô. Test contract `assertRaises(frappe.ValidationError)` (07 §QA). ⚠️ Loop dùng biến `_attempt`, KHÔNG `_` (tránh shadow gettext `_`). |
| Hàm **thuần token-gen — KHÔNG ghi DB** (chỉ `frappe.db.exists` read) | tách trách nhiệm: helper trả token unique; caller quyết định set vào doc (before_insert) hay `set_value` (ensure/regenerate/patch). Test gọi trực tiếp KHÔNG đụng DB-write. |
| `exclude` param chặn token cũ khi rotate | `regenerate_asset_qr_token(exclude=old)` → guard CẢ token cũ (rotate phải đổi) CẢ token asset khác (UNIQUE) trong **1** vòng → bỏ vòng `while new == old` cũ (guard-một-nửa). |
| 3 đường ghi runtime + patch 008 **DELEGATE** | `_ensure_qr_token` (before_insert), `ensure_asset_qr_token`, `regenerate_asset_qr_token`, `_set_token_collision_safe` (patch) — đều gọi helper, KHÔNG tự loop/catch. Patch vẫn idempotent + re-run = no-op. |

**Import delta `services/imm00.py`:** KHÔNG cần import thêm — `frappe`, `from frappe import _`, `_DOCTYPE_ASSET` đã có sẵn ở đầu file (helper dùng `frappe.throw` + `_()` cho message VI). KHÔNG raise `ServiceError` ở đây — test contract bám `frappe.ValidationError`.

**Import delta patch `v3_2/008`:** đổi `from assetcore.services.imm00 import generate_qr_token, emit_qr_generated` → `from assetcore.services.imm00 import generate_unique_qr_token, emit_qr_generated`; `_set_token_collision_safe(name)` gọi `generate_unique_qr_token()` (1 lần, đã unique) → `set_value` + `commit` (KHÔNG còn loop+catch Duplicate riêng). Helper cạn-retry raise → patch log_error + bỏ qua asset đó (GIỮ behavior idempotent best-effort).

> **BR-00-31 (Vòng 17 B): SSoT collision-safe qr_token.** Mọi đường sinh `qr_token` (before_insert + ensure + regenerate + backfill) PHẢI delegate `generate_unique_qr_token(exclude=None)` (pre-write check `frappe.db.exists` + bounded retry `_MAX_QR_TOKEN_RETRY=5` + cạn→`frappe.throw`/`frappe.ValidationError` message VI, KHÔNG IntegrityError thô). KHÔNG còn `generate_qr_token()` trần ở đường ghi (chỉ helper SSoT gọi bare). Helper thuần token-gen (KHÔNG ghi DB). Phân biệt: `ensure` idempotent if-empty (đã có token → no-op, KHÔNG gọi helper, KHÔNG emit lần 2); `regenerate` luôn overwrite (`exclude=old`). Xem §II.1.8-COLL + 02 FR-00-76..79.

---

#### II.1.8-QRBASE — Base-URL deep-link công khai cấu hình được (`_build_qr_url` / `_qr_base_url`) — ADR-001 D2.1 / BR-00-30 — **NEW (Vòng 14 B)**

> **Đề mục Vòng 14 B (hardening / deep-link host).** Self-Correction lỗi thiết kế gốc: D2 cũ coi `frappe.utils.get_url(f"/a/{token}")` là final → trên site nội bộ ra `http://miyano/a/<token>` (host LAN) → camera điện thoại KHÔNG mở được (P2 blocker tái diễn eval Vòng 4/9/10). Nguồn quyết định: [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) §D2.1. Spec ràng buộc đầy đủ: [`02_Analysis_Design.md`](./02_Analysis_Design.md) **BR-00-30**. **Schema-delta: KHÔNG** (thuần helper + đọc `frappe.conf` + regression test; site_config là config runtime). `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. FE KHÔNG đổi (BE-only).

**Helper SSoT `_build_qr_url(token: str) -> str`** (`services/imm00.py` — đổi thân, GIỮ signature):
1. `base = _qr_base_url()` (đọc + validate `frappe.conf.get("assetcore_qr_base_url")` nội bộ).
2. `base` hợp lệ → return `f"{base}/a/{token}"` (base đã strip `/` cuối → đúng 1 `/`).
3. `base` rỗng/None (vắng config HOẶC config sai đã reject) → return `frappe.utils.get_url(f"/a/{token}")` (fallback — hành vi cũ, dev/test KHÔNG vỡ).
4. Token nối THẲNG (KHÔNG `quote`/encode) — token urlsafe `[A-Za-z0-9_-]` không có ký tự cần escape; bảo toàn token y nguyên (BR-00-30 §5).

**Helper `_qr_base_url() -> str | None`** (đọc `frappe.conf` + validate ở 1 chỗ DUY NHẤT; config-time, KHÔNG đụng `frappe.db` → an toàn no-request/batch):
- `frappe.conf.get("assetcore_qr_base_url")` rỗng/None/non-str/whitespace-only → `None` (im lặng — vắng config là hợp lệ, KHÔNG cảnh báo).
- Strip whitespace + `rstrip("/")` (dấu `/` thừa cuối). Parse `urllib.parse.urlsplit(base)`. Reject (→ `None` qua `_qr_base_url_reject()` = `frappe.logger().warning` cảnh báo **1 lần** + return None, KHÔNG throw) khi BẤT KỲ:
  - `scheme ∉ {"http","https"}` (thiếu scheme hoặc scheme lạ);
  - `netloc` rỗng (không có host);
  - `path` khác rỗng (có path — gồm chứa `/a/...` lồng nhau);
  - `query` hoặc `fragment` khác rỗng;
  - chứa khoảng trắng giữa chuỗi (check `any(c.isspace())` trước parse).
- Hợp lệ → return `f"{scheme}://{netloc}"` (nối `/a/` ở `_build_qr_url`).

**Consumer (1 SSoT — KHÔNG nơi nào tự `get_url('/a/...')`):**
| Consumer | Vị trí | Dùng |
|---|---|---|
| `build_asset_label_data` | `services/imm00.py:393` | `_build_qr_url(token)` |
| `build_asset_label_data_batch` | `services/imm00.py:452` | `_build_qr_url(token)` |
| `regenerate_asset_qr_token` payload | `api/imm00.py:414` | `_build_qr_url(new)` |
| `imm04.generate_qr_label` (B-3 dedup) | `services/imm04.py:1012` | `_build_qr_url(token)` (lazy import — Pattern B) |
| `resolve_qr_token` | `services/imm00.py:226` | **KHÔNG** trả `qr_url` (read-only payload) — KHÔNG đụng |

**Grep-guard:** `grep -rn "get_url(.*\/a\/\|\"/a/\|'/a/'" services/` → chỉ còn 1 điểm sinh URL (trong `_build_qr_url`). Mọi `get_url('/a/...')` khác đã loại.

**Regression (token thật eval):** `_build_qr_url('AanTF-3HT9K3dFyWyaZLNw')`:
- base `https://htm.benhvien.vn/` → `https://htm.benhvien.vn/a/AanTF-3HT9K3dFyWyaZLNw` (token y nguyên, đúng 1 `/`).
- không config → `<get_url>/a/AanTF-3HT9K3dFyWyaZLNw` (fallback, token y nguyên).
- config sai (`ftp://x`, `htm.benhvien.vn` thiếu scheme, `https://x/a/b`, `https://x?q=1`, `"https://x /y"`) → fallback `get_url` + cảnh báo, KHÔNG throw.

---

#### II.1.8a — A2: Resolve deep-link `qr_token → asset` (`resolve_qr_token`) — ADR-001 D2/D4

> **Đề mục A2 (V3).** Endpoint resolve + route FE `/a/:token`. RBAC `asset.read` (xem §III.1c-1 — A2 thêm domain Asset). Chi tiết envelope ở [`05_API_Specification.md`](./05_API_Specification.md) §III.1 `resolve_qr_token`.

**Endpoint:** `assetcore.api.imm00.resolve_qr_token(token: str)` — `@frappe.whitelist()` (GET, auth-required, KHÔNG `allow_guest`).

**Contract (3-tier — API → service → repo):**

```python
# api/imm00.py
from frappe.rate_limiter import rate_limit          # top-of-file import (precedent auth.py:10)
AC_QR_RESOLVE_RATE_LIMIT = 30                        # 30 req/60s/IP/endpoint — Vòng 12 B (BR-00-29) — resolve/scan (đọc)
AC_QR_REGEN_RATE_LIMIT = 10                          # 10 req/60s/IP — Vòng 27 B (BR-00-38) — rotate (ghi); RIÊNG, THẤP hơn resolve
AC_LABEL_PDF_RATE_LIMIT = 20                         # 20 req/60s/IP — ADR-LABEL-PDF §D6 — render PDF nhãn (nặng CPU)
AC_LABEL_MARK_RATE_LIMIT = 10                        # 10 req/60s/IP — Vòng 14 (BR-00-45) — mark_label_printed: GHI write-audit-amplification (2×N ALE+audit/call); RIÊNG, ≤ regen
AC_LABEL_BATCH_RATE_LIMIT = 20                       # 20 req/60s/IP — Vòng 14 (BR-00-46) — get_asset_label_data_batch: ĐỌC N-asset/call; RIÊNG, CAO hơn mark (read-only), song song pdf

@frappe.whitelist()
@rate_limit(limit=AC_QR_RESOLVE_RATE_LIMIT, seconds=60, ip_based=True)  # chạy TRƯỚC thân hàm → 429 trước RBAC
def resolve_qr_token(token: str = ""):
    from assetcore.services.shared import rbac
    rbac.require("asset.read")                       # 403 PermissionError nếu không có cap
    name = frappe.db.get_value("AC Asset", {"qr_token": token}, "name")
    if not name:
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)    # token sai → 404, KHÔNG 500, KHÔNG leak
    try:
        assert_vendor_can_access("AC Asset", name)    # IDOR/vendor isolation — TÁI DÙNG
    except ServiceError as e:
        return _err(e.message, e.code)                # vendor ngoài scope → 403
    return _ok({
        "name": name,
        "asset_code":        frappe.db.get_value("AC Asset", name, "asset_code") or "",
        "lifecycle_status":  frappe.db.get_value("AC Asset", name, "lifecycle_status") or "",
        "device_model_name": ...,   # enrich qua device_model → IMM Device Model.model_name
        "location_name":     ...,   # enrich qua location → AC Location.location_name
    })
```

| Quy tắc A2 | Lý do |
|---|---|
| Gate `rbac.require("asset.read")` **đầu hàm**, TRƯỚC mọi DB read | RBAC-gate; cap resolve qua `frappe.has_permission("AC Asset","read")` (DocPerm), KHÔNG hardcode role |
| Token không tồn tại → **404** (`AC-E001`), KHÔNG 500 | enumeration/leak-safe — lookup 1 query, message generic |
| IDOR: tái dùng `assert_vendor_can_access("AC Asset", name)` (`services/shared/scope.py:160`) | vendor ngoài scope → 403, KHÔNG re-implement, KHÔNG trả data |
| Payload tối thiểu màn redirect: `name, asset_code, lifecycle_status, device_model_name, location_name` | A2 CHỈ resolve+redirect; màn info đầy đủ = A6/V7 |
| **KHÔNG ghi audit/lifecycle khi resolve** | read-only lookup; tránh spam audit chain mỗi lần quét (chốt ADR D4). `qr_generated` ghi ở A1 (sinh token), `label_printed` ghi ở A3 `mark_label_printed` (sự kiện in) |

**Verify cap tồn tại (acceptance, chống RBAC dead-gate):**
```python
from assetcore.services.shared.rbac import CAPABILITY_MAP
assert "asset.read" in CAPABILITY_MAP   # XANH chỉ SAU khi A2 thêm "Asset" vào _DOMAIN_PRIMARY
```

> **⚠️ Ghi chú vị trí SSoT (factory vòng 6):** snippet trên minh hoạ shape A2 ở API tier, NHƯNG **lookup `qr_token → name` thực tế nằm ở service** `services/imm00.py::resolve_qr_token(token)` (`api/imm00.py::resolve_qr_token` endpoint gọi `_svc_resolve_qr_token`). Chuẩn-hoá whitespace (§II.1.8a-NORM dưới) đặt ở **service SSoT** — KHÔNG ở API tier — để mọi caller (endpoint + `get_asset_scan_info` + mobile-BE + CLI) cùng hưởng.

##### II.1.8a-NORM — Chuẩn hoá whitespace `qr_token` ở SSoT service resolve (factory vòng 6 — BR-00-40 / FR-00-90/91) — **NEW (Self-Correction A2/A6)**

> **Đề mục factory vòng 6 (2026-06-11 — token whitespace normalization).** Tem QR in **máy nhiệt** (preset `tem-60x100`, BR-00-30) khi encode `/a/<token>` có thể đính space/`\n` thừa; user nhập tay cũng có thể kèm space; wedge-scanner gắn `Enter`. Token DB sạch `secrets.token_urlsafe(16)` (KHÔNG space) → `resolve_qr_token` cũ tra THẲNG → **false-404**. **Chuẩn hoá đặt DUY NHẤT ở service SSoT** — KHÔNG fork nhánh thứ 2. **KHÔNG schema/cap/field/DocType/enum/patch delta;** `CAP_SET_VERSION` GIỮ NGUYÊN; FE GIỮ trim làm defense-in-depth lớp 1. Chi tiết: 02 §IV.17 / BR-00-40; contract 05 §III.1; ADR-IMM00-QR-SCAN-ACTION §D8; test 07 §III.6.c-TOKENNORM.

**Vị trí strip — ĐẦU hàm `services/imm00.py::resolve_qr_token`, TRƯỚC guard rỗng + TRƯỚC query:**

```python
# services/imm00.py
def resolve_qr_token(token: str) -> dict | None:
    # Chuẩn hoá whitespace (BR-00-40): tem QR in máy nhiệt / nhập tay / wedge-scanner
    # có thể đính space/newline thừa; token DB sạch (token_urlsafe — KHÔNG space).
    # Strip ĐẦU HÀM → SSoT DUY NHẤT (mọi caller + get_asset_scan_info nhánh token hưởng).
    token = token.strip() if isinstance(token, str) else ""
    # Guard rỗng-sau-strip: '' / whitespace-only → None NGAY, KHÔNG đụng DB (query-count = 0).
    if not token:
        return None
    name = frappe.db.get_value(_DOCTYPE_ASSET, {"qr_token": token}, "name")
    if not name:
        return None
    # … (enrich payload 5-field GIỮ NGUYÊN — KHÔNG đổi)
```

| Quy tắc NORM | Acceptance đo được |
|---|---|
| Strip `token.strip()` đầu hàm, TRƯỚC guard + query | `resolve_qr_token(' <tok> ')` / `'<tok>\n'` / `'\t<tok>\t'` → trả ĐÚNG payload asset `<tok>` (5-field) — hết false-404 |
| Guard rỗng-sau-strip return None TRƯỚC query | token TOÀN whitespace (`'   '`/`'\t'`/`'\n'`) → strip `''` → return None **KHÔNG query DB** → **query-count = 0** (đối xứng `''`) |
| Whitespace KHÔNG khớp asset → None | `' khong-ton-tai '` → strip → không khớp → None → 404 leak-safe (KHÔNG phân biệt sai-định-dạng vs không-tồn-tại, KHÔNG 500/417, KHÔNG raw exc) |
| SSoT DUY NHẤT — KHÔNG fork | `get_asset_scan_info` nhánh `token` gọi `_svc_resolve_qr_token` → chuẩn-hoá kế thừa; grep: chỉ 1 `.strip()` cho token-resolve (KHÔNG strip thứ 2 ở API/scan-info) |
| `get_asset_scan_info` parity | `get_asset_scan_info(token=' <tok> ')` / `'<tok>\n'` → payload A6 (11-field) đúng; whitespace-only → 404 KHÔNG query asset thừa |
| Read-only / no-leak GIỮ | KHÔNG audit/lifecycle (A2/D4); RBAC `asset.read` + IDOR `assert_vendor_can_access` + rate-limit `AC_QR_RESOLVE_RATE_LIMIT=30` GIỮ NGUYÊN |

**Đo query-count = 0 (path whitespace-only) — pattern test (07 §III.6.c-TOKENNORM):**
```python
# Đếm SQL query trong scope path rỗng-sau-strip (vd qua frappe.db.sql counter / patch executemany)
# whitespace-only token → 0 query trên AC Asset (return None tại guard, TRƯỚC get_value)
```

**No-regression (BE-only):** `bench --site miyano run-tests test_imm00` GREEN — `TestResolveQrToken` (token hợp lệ/404/empty/IDOR/no-audit) + `TestAssetScanInfo` + label-pdf suite KHÔNG regress; thêm class `TestResolveQrTokenWhitespace` (RED-first). `bench migrate` KHÔNG cần (0 schema/patch). `CAP_SET_VERSION` GIỮ NGUYÊN. **Logic-level fresh-import — KHÔNG tuyên bố verify HTTP/Playwright live** (cần USER reload gunicorn nếu muốn xác minh HTTP — xem STATE 🔴#1).

##### II.1.8a-NAMENORM — Chuẩn hoá whitespace tham số `name` ở `get_asset_scan_info` (Vòng 31 — BR-00-50 / FR-00-101) — **NEW (Self-Correction A6 — parity nhánh token Vòng 6)**

> **Đề mục Vòng 31 (2026-06-12 — name whitespace normalization, parity nhánh token).** `get_asset_scan_info` resolve 2 nhánh độc lập: nhánh `token` (qua `_svc_resolve_qr_token` — đã strip ở SSoT, §II.1.8a-NORM Vòng 6) và nhánh `name` (`elif name and frappe.db.exists(_DT_ASSET, name)` — tra `name` THÔ, KHÔNG strip). Bất đối xứng: cùng 1 endpoint, 2 nhánh chuẩn-hoá khác nhau → `name` hợp lệ kèm whitespace (deep-link `/assets/:id/info`, copy-paste, mobile-BE) cho **false-404 giả**. BR-00-40 §(5) cố ý KHÔNG fork strip-TOKEN lên `name` (đúng — đường khác); Vòng 31 đóng việc nhánh `name` tự chuẩn-hoá INPUT của chính nó (CHỈ strip leading/trailing, KHÔNG over-normalize). **KHÔNG schema/cap/field/DocType/enum/patch delta;** `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`. Chi tiết: 02 §IV.26 / BR-00-50; contract 05 §`get_asset_scan_info` case-table; ADR-IMM00-QR-SCAN-ACTION §D12; test 07 §III.6.l-NAMENORM.

**Vị trí strip — trong `api/imm00.py::get_asset_scan_info`, ngay sau coerce `name`, TRƯỚC nhánh `db.exists`:**

```python
# api/imm00.py
def get_asset_scan_info(token: str = "", name: str = ""):
    rbac.require("asset.read")                          # gate TRƯỚC resolve (403)
    token = token if isinstance(token, str) else ""
    name = name if isinstance(name, str) else ""
    name = name.strip()                                 # ← Vòng 31 (BR-00-50): strip 2 đầu
                                                        #   parity nhánh token; whitespace-only → '' → elif short-circuit
    asset_name = None
    if token:
        resolved = _svc_resolve_qr_token(token)         # SSoT — ĐÃ strip token (BR-00-40); BẤT ĐỘNG
        if resolved:
            asset_name = resolved.get("name")
    elif name and frappe.db.exists(_DT_ASSET, name):    # name đã strip → '  A-042  ' khớp; '   ' → falsy → KHÔNG query
        asset_name = name
    if not asset_name:
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)       # 404 leak-safe, KHÔNG full-scan
    # … IDOR assert_vendor_can_access → build payload (BẤT ĐỘNG)
```

| Quy tắc NAMENORM | Acceptance đo được |
|---|---|
| Strip `name.strip()` SAU coerce-str, TRƯỚC `db.exists` (KHÔNG ở service, đường `name` riêng) | `get_asset_scan_info(name='  A-042  ')` / `'A-042\n'` / `'\tA-042\t'` → strip → `'A-042'` → `db.exists` khớp → payload A6 (11-field) HTTP-200 — hết false-404 |
| Whitespace-only → `''` → `elif name and …` short-circuit, KHÔNG query | `name='   '`/`'\n'`/`'\t'` → strip `''` → `name` falsy → `frappe.db.exists` KHÔNG gọi → `asset_name=None` → 404 leak-safe, KHÔNG full-scan (query-count trên `AC Asset` = 0 cho nhánh này) |
| Space GIỮA = name hỏng thật → 404 (KHÔNG over-normalize) | `name='A 042'` → strip 2 đầu VẪN `'A 042'` → `db.exists` không khớp → 404; KHÔNG lowercase/collapse-inner/transform (parity quy tắc token Vòng 6) |
| token-path BẤT ĐỘNG — KHÔNG fork/double-strip | `get_asset_scan_info(token=' <tok> ')` GIỮ parity Vòng 6 qua `_svc_resolve_qr_token`; grep: chỉ 1 `name.strip()` cho nhánh name (KHÔNG strip token thứ 2 ở scan-info) |
| Contract bất biến — CHỈ thêm normalize input | payload 11-field A6 GIỮ; RBAC `asset.read`→403 (gate TRƯỚC resolve) GIỮ; 404 no-leak GIỮ; IDOR `assert_vendor_can_access`→403 GIỮ; `assert 'qr_token' not in data` (BR-00-34) GIỮ; read-only no-audit (A2/D4) GIỮ; rate-limit `AC_QR_RESOLVE_RATE_LIMIT=30` (BR-00-29) GIỮ |

**No-regression (BE-only):** `bench --site miyano run-tests test_imm00` GREEN — `TestAssetScanInfo` + `TestResolveQrToken`/`TestResolveQrTokenWhitespace` + label-pdf suite KHÔNG regress; thêm class `TestAssetScanInfoNameWhitespace` (RED-first: `name='  <name>  '` 404 trước fix → 200 sau). `bench migrate` KHÔNG cần (0 schema/patch). `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`. **Logic-level fresh-import (sửa `api/imm00.py` live ở run-tests) — KHÔNG tuyên bố verify HTTP/Playwright live** (cần USER reload gunicorn --preload nếu muốn xác minh HTTP — backlog [BLOCKED reload]; xem STATE 🔴#1).

##### II.1.8a-RL — Rate-limit 2 endpoint QR deep-link resolve (Vòng 12 B — BR-00-29) — **NEW**

> **Đề mục Vòng 12 B (hardening/security).** Áp `@rate_limit` lên **CẢ HAI** entry-point camera điện thoại: `resolve_qr_token` (`/a/<token>`) VÀ `get_asset_scan_info` (`/scan/:token`). Chống brute-force token + DoS. Thuần thêm decorator + hằng + test — **KHÔNG** cap/field/DocType/patch mới; `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`; FE KHÔNG đổi. Ngưỡng + lý do chốt: [`05_API_Specification.md`](./05_API_Specification.md) §I.7a + [`02_Analysis_Design.md`](./02_Analysis_Design.md) BR-00-29.

**Decorator layout (BẮT BUỘC — precedent `auth.py:66-68`):**
```python
@frappe.whitelist()                                              # ngoài cùng (dispatch)
@rate_limit(limit=AC_QR_RESOLVE_RATE_LIMIT, seconds=60, ip_based=True)  # SÁT def
def resolve_qr_token(token: str = ""): ...

@frappe.whitelist()
@rate_limit(limit=AC_QR_RESOLVE_RATE_LIMIT, seconds=60, ip_based=True)
def get_asset_scan_info(token: str = "", name: str = ""): ...
```

| Quy tắc RL | Lý do |
|---|---|
| Hằng `AC_QR_RESOLVE_RATE_LIMIT = 30` (đầu `api/imm00.py`), `seconds=60`, `ip_based=True` | 1 chỗ chỉnh, KHÔNG literal rải rác; `ip_based` đồng nhất `register_user` (`auth.py:67`); KHÔNG `key=` (token đổi mỗi request → bucket vô dụng) |
| `@rate_limit` bọc NGOÀI thân hàm → 429 **TRƯỚC** `rbac.require` | frappe tăng counter rồi `frappe.throw(RateLimitExceededError)` trước khi gọi `fn` → no-leak (0 byte asset build); thứ tự RL→RBAC nhất quán |
| Mỗi endpoint **bucket RIÊNG** | cache key `rl:{frappe.form_dict.cmd}:{ip}` gồm `cmd` → 2 endpoint KHÔNG chung trần; 1 scan = 1 resolve + 1 scan_info đếm riêng |
| Đếm MỌI call (kể cả 404/403) | counter++ trước thân hàm → dò token-sai (404) vẫn bị tính → chống enumeration |
| Vượt → `frappe.RateLimitExceededError` (HTTP **429**), body generic | no-leak parity 404/403; KHÔNG payload/name/asset_code/lý-do |
| **CÓ** áp lên `mark_label_printed` + `get_asset_label_data_batch` (Vòng 14 / BR-00-45/46) — hằng RIÊNG `AC_LABEL_MARK_RATE_LIMIT=10` / `AC_LABEL_BATCH_RATE_LIMIT=20`, bucket RIÊNG | **Self-Correction:** mark = GHI write-audit-amplification (2×N record ALE+`label_printed`+audit/call → bơm audit-chain), batch = đọc N-asset/call (DoS đọc). Mark ngưỡng THẤP (≤ regen), batch CAO hơn (read-only, = pdf). KHÔNG chung counter. Chi tiết §II.1.8b-LABELRL + 02 BR-00-45/46 |
| **KHÔNG** áp lên `get_asset_label_data` (single, 1 record/call) | low-amplify preview-từng-tem → least-surprise; CHỈ endpoint nhãn còn unthrottled ([BACKLOG] hằng RIÊNG nếu đo cần) |
| **CÓ** áp lên `regenerate_asset_qr_token` (rotate) — hằng RIÊNG `AC_QR_REGEN_RATE_LIMIT=10`, bucket RIÊNG (Vòng 27 B / BR-00-38) | **Self-Correction:** rotate KHÁC in-nhãn — là GHI bảo mật (vô hiệu hoá nhãn đã in + audit), có thể bị spam-rotate (DoS nhãn + write-amplification). Ngưỡng THẤP hơn resolve (rotate hiếm hơn quét). KHÔNG chung counter resolve/scan. Chi tiết §II.1.8d + 02 BR-00-38 |
| Test/CLI bypass có chủ đích | `rate_limit` wrapper `if not frappe.request: return fn(...)` → unit test cũ (gọi hàm trực tiếp, không set `frappe.local.request`) KHÔNG trip limiter → A2/A6 suite cũ KHÔNG regress |

**Test 429 (HTTP context):** class test MỚI phải set `frappe.local.request` truthy (giống `_http_call` của `TestQrWhitelistHttpLayer`) + `frappe.local.request_ip` + `frappe.form_dict.cmd` (cache key cần `cmd`), dội >30 call → `assertRaises(frappe.RateLimitExceededError)`; ≤30 → vẫn 200/404/403. Xem [`07_Testing_QA.md`](./07_Testing_QA.md) §III.6.c. **Lưu ý dọn dẹp:** test phải xoá cache key `rl:*` ở teardown (hoặc dùng IP/cmd duy nhất mỗi test) → tránh rò trần sang test khác.

#### II.1.8-NORAWTOKEN — No-raw-token parity trên đường ĐỌC AC Asset (`get_asset` strip + guard) — ADR-001 §D4.1 / BR-00-34 — **NEW (Vòng 24 B)**

> **Đề mục Vòng 24 B (hardening / enumeration-safe — no-raw-token on asset-read).** Self-Correction lỗi thiết kế gốc: rule 9 (D4) chốt no-raw-token CHỈ cho `regenerate_asset_qr_token` (đường GHI), KHÔNG cho đường ĐỌC. `get_asset` build payload bằng `frappe.get_doc("AC Asset", name).as_dict()` → trả NGUYÊN dict gồm `qr_token` thô → token (khóa tra cứu MỜ enumeration-safe, D1) rời BE qua đường đọc → mở rộng bề mặt tấn công. Nguồn quyết định: [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) §D4.1. Spec ràng buộc đầy đủ: [`02_Analysis_Design.md`](./02_Analysis_Design.md) **BR-00-34**. **Schema-delta: KHÔNG** (thuần strip 1 key + guard test). `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. FE KHÔNG đổi (BE-only — 0 FE đọc field `data.qr_token` từ payload đọc-asset; verified `grep -rn qr_token frontend/src` = chỉ endpoint-name/comment/URL-flow, KHÔNG consumer payload).

**Strip trong `get_asset` (`api/imm00.py`):**
```python
@frappe.whitelist()
def get_asset(name: str):
    if not frappe.db.exists(_DT_ASSET, name):
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)
    try:
        assert_vendor_can_access(_DT_ASSET, name)        # IDOR 403 — GIỮ NGUYÊN
    except ServiceError as e:
        return _err(e.message, e.code)
    doc = frappe.get_doc(_DT_ASSET, name).as_dict()
    doc.pop("qr_token", None)                            # B-24: STRIP token thô (no-raw-token)
    # … enrich display names (category_name/location_name/device_model_name/…) GIỮ NGUYÊN …
    return _ok(doc)
```

| Quy tắc B-24 | Lý do |
|---|---|
| **STRIP `qr_token`** (`doc.pop("qr_token", None)`) SAU `as_dict()`, TRƯỚC enrich/`_ok` | token thô KHÔNG rời BE qua đường đọc; opaque-key/enumeration-safe (D1) chỉ giữ giá trị nếu token không lộ |
| **KHÔNG re-whitelist** — chỉ pop 1 key | `get_asset` GIỮ "trả đầy đủ HTM fields" (FE `AssetDetailView` cần đủ data); whitelist tường minh có rủi ro rớt field khác → FE thiếu data |
| RBAC/IDOR/404 **GIỮ NGUYÊN** | B-24 CHỈ strip token; `frappe.db.exists` 404 + `assert_vendor_can_access` 403 KHÔNG đổi (không nới/siết quyền) |
| `qr_token` KHÔNG cần ở client | hiển thị → field nghiệp vụ (đã có); deep-link/in nhãn → `qr_url` server-side qua `get_asset_label_data`/`regenerate_asset_qr_token`. `get_asset` KHÔNG là nguồn deep-link |

**Parity các đường đọc khác (KHÔNG đụng code — test khẳng định):**

| Endpoint | Trạng thái | Vì sao parity |
|---|---|---|
| `get_asset_timeline(name)` | ✅ tự nhiên | `frappe.get_list("Asset Lifecycle Event", fields=[…])` — list event field tường minh, KHÔNG đọc `AC Asset`, KHÔNG `qr_token` |
| `get_asset_kpi(name)` | ✅ tự nhiên | `frappe.get_doc` chỉ để đọc field KPI; payload build dict tường minh (`name`, `lifecycle_status`, `uptime_pct`, `mtbf_days`, …) — KHÔNG `as_dict()` → KHÔNG `qr_token` |
| `resolve_qr_token`, `get_asset_scan_info`, `get_asset_label_data[_batch]` | ✅ đã có | payload whitelist tường minh (A2/A6/A3 — "KHÔNG `as_dict()` rồi pop") |

**Guard chống tái phát (Grep/AST — BẮT BUỘC):** test khẳng định 0 endpoint trong `assetcore/api/imm00.py` (và mọi `api/*.py`) trả `frappe.get_doc(_DT_ASSET, …).as_dict()` mà KHÔNG strip `qr_token` trước `_ok`. Phát hiện qua AST (`ast.walk` tìm node `Call` `.as_dict()` trên `get_doc("AC Asset"/_DT_ASSET, …)` thiếu `pop("qr_token")` cùng hàm) HOẶC grep-pattern. Chống regress khi thêm endpoint asset-read MỚI. Chi tiết: [`07_Testing_QA.md`](./07_Testing_QA.md) §Guard no-raw-token.

#### II.1.13-TESTPREFIX — Reserved test-prefix exclusion ở `list_assets` + count SSoT escape-safe — BR-00-35 — **NEW (Vòng 25 B)**

> **Đề mục Vòng 25 B (hardening / data-hygiene — reserved test-prefix exclusion ở list + count SSoT).** Self-Correction lỗi thiết kế gốc: `list_assets` + 3 nguồn count KHÔNG có predicate loại asset rác test/security-audit (`_Test*`/`_Probe*` theo Frappe fixture convention prefix `_`; `name` series `SI-*` của security-injection probe SEC-02) → user thật thấy record rác ở `/assets` trang 1 + thẻ KPI "Tổng thiết bị" đếm DƯ (memory `test_session_20260529*`: 53 asset leak từng phải purge tay). **KHÔNG xoá data** — record giữ lại cho test/audit; chỉ ẨN khỏi UI vận hành + count. Spec ràng buộc đầy đủ: [`02_Analysis_Design.md`](./02_Analysis_Design.md) **BR-00-35** + **FR-00-80..83**. **Schema-delta: KHÔNG** (thuần helper + 4 wiring + test). `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. FE list/count **tự hưởng lợi, KHÔNG đổi component** (BE-only).

**SSoT predicate `reserved_test_prefix_sql` (`services/imm00.py`):**
```python
def reserved_test_prefix_sql(alias: str = "") -> tuple[str, list]:
    """SSoT (BR-00-35): raw WHERE-fragment loại asset rác test/security-audit.

    Trả ``(cond_sql, params)`` để AND vào MỌI query list/count AC Asset:
      - asset_name KHÔNG bắt đầu literal '_'  (LIKE r'\_%' ESCAPE '\' — '_' đầu
        chuỗi là LITERAL, KHÔNG phải wildcard 1-ký-tự; '_' ở GIỮA tên vô can).
      - name KHÔNG bắt đầu 'SI-'              (LIKE 'SI-%').
    Escape-safe TƯỜNG MINH (ESCAPE '\\') — KHÔNG dựa default-backslash MariaDB.
    Params bound (KHÔNG nội suy → no-injection). 1 SSoT — grep-guard 0 literal lặp.

    Args:
        alias: prefix bảng (vd 'a') khi query có JOIN/alias → '{alias}.'; rỗng
            khi query bảng trần (`tabAC Asset`). KHÔNG nội suy giá trị user.
    """
    a = f"{alias}." if alias else ""
    cond = f"{a}asset_name NOT LIKE %s ESCAPE '\\\\' AND {a}name NOT LIKE %s"
    return cond, [r"\_%", "SI-%"]
```

| Quy tắc B-25 | Lý do |
|---|---|
| **Raw fragment + `ESCAPE '\\'` tường minh** (KHÔNG filter-operator `["not like", …]`) | Frappe v15 operator `not like` (`operator_map.py:140`→pypika `not_like`) emit `NOT LIKE` **THIẾU `ESCAPE`** → escape `_` chỉ dựa default-backslash MariaDB (mong manh, vỡ nếu `NO_BACKSLASH_ESCAPES`). Raw + ESCAPE tường minh = escape-safe portable (acceptance) |
| **Params bound** `[r"\_%", "SI-%"]` (KHÔNG f-string giá trị vào SQL) | chống injection; chỉ `alias` (hằng nội bộ caller, KHÔNG user input) nội suy vào tên cột |
| **1 SSoT** — literal `'\_%'`/`'_%'`/`'SI-%'` chỉ trong thân helper | grep-guard: `grep -rn "SI-%\|\\\\_%" assetcore/api assetcore/services` ⟹ chỉ helper. KHÔNG lặp ở 4 call-site |
| **Predicate AND THÊM** — KHÔNG clobber filter/scope hiện có | `byt_expiry_filter`/search `or_filters` (field KHÁC `name`) GIỮ NGUYÊN; **`apply_vendor_scope` cũng dùng field `name`** ⟹ xem RC-LIST-VENDORCLOBBER bên dưới (compose AND qua filter-list form, KHÔNG dict-merge) |

**Wiring 4 điểm (INVARIANT `total == len(items)`):** vì `frappe.db.count(dt, filters)` **KHÔNG nhận raw-SQL + params** (chỉ filter dict/list — `database.py:1269`) và `frappe.get_list` **KHÔNG nhận raw AND-condition mang `ESCAPE`**, predicate được áp như sau để 4 nguồn ĐỒNG NHẤT tập kết quả:

| # | Call-site | Cách áp predicate | Ghi chú parity |
|---|---|---|---|
| 1 | `list_assets` **list query** (`api/imm00.py:200` `get_list`) | bổ sung 2 filter-operator `["asset_name","not like", r"\_%"]` + `["name","not like","SI-%"]` vào `filters` (AND với base) — `get_list` ANDs vào WHERE; trên MariaDB default-escape = backslash ⟹ tập kết quả TRÙNG raw-ESCAPE count | list & count cùng engine MariaDB → cùng tập rows ⟹ `total==len(items)` |
| 2 | `list_assets` **non-search count** (`api/imm00.py:188`) | thay `frappe.db.count(_DT_ASSET, filters)` bằng **raw count dùng `reserved_test_prefix_sql()`** (build `WHERE` từ filters-dict + AND `cond`, params bound) HOẶC `frappe.db.count` với CÙNG 2 filter-operator như #1 (escape-safe đảm bảo ở nguồn search #3 + INVARIANT-test) | đếm CÙNG predicate với list #1 |
| 3 | `list_assets` **search raw-SQL count** (`api/imm00.py:181-186`) | nối ` AND (<cond>)` từ `reserved_test_prefix_sql()` vào `WHERE` raw SQL hiện có; params = `[like×4] + ["\\_%","SI-%"]` | đây là nguồn ESCAPE-tường-minh chính thức |
| 4 | `get_overview.assets_total` (`dashboard.py:57`) | `_count(_DT_ASSET)` → thêm filter-operator `["asset_name","not like", r"\_%"]` + `["name","not like","SI-%"]` (helper `_count` nhận filters) HOẶC raw count CÙNG predicate | thẻ KPI "Tổng thiết bị" == list mặc định (parity dashboard↔list) |

> **Khuyến nghị impl (BE tự chốt, giữ INVARIANT):** để CHẮC CHẮN `total == len(items)` byte-for-byte VÀ escape-safe ở MỌI nguồn, ưu tiên dùng `reserved_test_prefix_sql()` (raw + ESCAPE tường minh) cho CẢ list lẫn count qua **1 WHERE-builder chung** (tránh lệch giữa filter-operator path và raw-ESCAPE path). Nếu dùng filter-operator cho `get_list`/`db.count` (đường ngắn), test INVARIANT (#2 dưới §07) PHẢI khẳng định 2 path trả CÙNG tập trên data có cả `_Test*`/`SI-*` lẫn `Model_X`/`TS-…`.

**0 false-positive (FR-00-83):** `'\_%'` neo ĐẦU chuỗi ⟹ `Model_X` (`_` ở GIỮA) KHÔNG khớp; `'SI-%'` chỉ khớp `name` mở đầu `SI-` ⟹ `AC-ASSET-2026-00001`, `TS-2025-USG-001` an toàn; asset tên thường (`Máy thở`) hiện đầy đủ.

---

**RC-LIST-VENDORCLOBBER — Self-Correction Vòng 26 B (HIGH security regression — AUTH-01 vendor isolation).** **▶️ ĐÂY là đề mục Vòng 26 B — phần ƯU TIÊN; phần wiring/escape-safe ở trên (Vòng 25) GIỮ NGUYÊN trừ điểm merge dưới đây.**

> **Reconcile tên helper (đọc trước):** code đã ship dùng bộ 3 helper trong `services/imm00.py`: `reserved_prefix_sql(alias="") -> (frag, params)` (raw ESCAPE-safe), `reserved_asset_names() -> list[str]` (NEGATE → tên `name` rác), `reserved_prefix_filter() -> dict` (= `{"name": ["not in", names]}`, rỗng → `{}`). **KHÔNG đổi tên** sang `reserved_test_prefix_sql` (bản nháp Vòng 25) — **0 rename** (acceptance). Mọi reference `reserved_test_prefix_sql` trong tài liệu này = đồng nghĩa với bộ 3 helper đã ship; phần fix Vòng 26 CHỈ đụng điểm MERGE trong `list_assets`, KHÔNG đụng thân helper (wiring dashboard.py + 2 depreciation đang GREEN).

**Triệu chứng ([QA] báo):** Vendor Engineer gọi `list_assets` nhận **MỌI asset non-reserved** thay vì chỉ asset được giao việc → vỡ AUTH-01.

**Root cause (phân tích code thật):**
1. `apply_vendor_scope(filters, _DT_ASSET)` (`api/imm00.py:167`) cho Vendor Engineer (không bypass) đặt `filters["name"] = ["in", assigned]` — vì `_VENDOR_SCOPE_FIELD_MAP["AC Asset"] = "name"` (`services/shared/scope.py:99,152`).
2. Ngay sau (`api/imm00.py:176`) `filters.update(reserved_prefix_filter())` đặt `filters["name"] = ["not in", reserved]`.
3. `dict.update` với CÙNG key `name` ⟹ **GHI ĐÈ** → predicate vendor-scope biến mất; chỉ còn reserved-exclusion ⟹ vendor thấy tất cả asset non-reserved. Comment "name chưa từng là filter-key" SAI.
4. INVARIANT `total == len(items)` vẫn giữ (count #2/#3 cũng clobber như list) ⟹ test Vòng 25 xanh giả; `test_imm00_reserved_prefix` chỉ cover field `department` (≠ `name`); suite chính chạy Administrator (bypass scope) → KHÔNG lộ.

**Fix (CHỈ điểm MERGE, KHÔNG đụng SSoT helper) — compose AND qua filter-list form:**
- `reserved_prefix_filter()` và `apply_vendor_scope` cùng nhắm field `name` ⟹ KHÔNG được sống chung trong 1 filter-dict (key trùng → 1 thắng).
- `frappe.get_list` / `frappe.db.count` / `count_with_or` (`services/shared/filters.py`) đều nhận **filters dạng list-of-conditions** `[[doctype, field, op, value], ...]`, trong đó **cùng một field có thể xuất hiện ở NHIỀU dòng** và được **AND** lại → biểu diễn được `name in assigned` **AND** `name not in reserved` đồng thời.
- **Khuyến nghị impl (BE tự chốt — fix chỉ ở `list_assets`):** sau `apply_vendor_scope`, KHÔNG `filters.update(reserved_prefix_filter())`. Thay vào: chuyển `filters` (dict) sang filter-list, rồi APPEND 1 dòng `[_DT_ASSET, "name", "not in", reserved]` (lấy `reserved = reserved_asset_names()`; rỗng → bỏ qua, no-op). Dòng `name in assigned` từ `apply_vendor_scope` (đã có khi vendor) đứng RIÊNG → cả hai cùng tồn tại, ANDed. Truyền filter-list này cho CẢ `count_with_or` (#2/#3) lẫn `get_list` (#1) → 1 nguồn predicate ⟹ INVARIANT giữ.
  - Lưu ý cài đặt: `apply_vendor_scope` đã hỗ trợ shape `list` (`scope.py:154-155`: nếu `filters` là list → append `[doctype, field, "in", assigned]`). Có thể chuyển `filters` sang list-form NGAY từ đầu (trước `apply_vendor_scope`) để cả scope lẫn reserved cùng append dòng vào list — sạch hơn. Bất kỳ cách nào, **kết quả phải là: hai dòng `name` cùng tồn tại trong filter-list, ANDed**.
- **Đã xác minh thực nghiệm trên site miyano** (`bench console`, AC Asset, 3 tên thật): dict.update → 889 row (clobber); filter-list 2 dòng `name` → đúng `assigned ∖ reserved`; `frappe.db.count(dt, filters=<list-form>)` == `len(get_list(...))`; `get_all` + `or_filters` (search) cùng đúng; empty-scope `["__none__"]` AND reserved → 0 row.

**Bất biến phải đạt (FR-00-84):**
| Điều kiện | Yêu cầu |
|---|---|
| Vendor Engineer có scope | `result ⊆ assigned` ∧ `result ∩ reserved = ∅` (= `name ∈ assigned ∖ reserved`) |
| Vendor Engineer scope RỖNG | `assigned=["__none__"]` AND reserved-exclusion → **0 row** (KHÔNG fallback toàn bộ) |
| INVARIANT count==list | `total == len(items)` cho MỌI persona: Administrator/bypass + **KTV nội bộ read-all** + Vendor Engineer (isolated). **Điều kiện đủ (ADR-IMM00-LIST-SCOPE §4b):** count phải permission-aware như `get_list` (`count_with_or` dùng `frappe.get_list(limit_page_length=0)`, KHÔNG `db.count`/`get_all`). Trước fix, KTV nội bộ vỡ INVARIANT (count 1430 không scope vs rows 0 scoped) — P1 factory run2. |
| Administrator / bypass-role | scope no-op (filters không có `name in …`) → chỉ reserved-exclusion áp; baseline GIỮ XANH |

**Phạm vi (đã verify):** CHỈ `list_assets` bị (endpoint DUY NHẤT chèn `name in assigned` rồi merge reserved). 2 endpoint depreciation **KHÔNG đổi hành vi**: `list_assets_depreciation` (`api/imm00.py:2570`) + `get_depreciation_stats` (`:2643`) KHÔNG gọi `apply_vendor_scope` và base filter KHÔNG có key `name` (chỉ `docstatus`/`depreciation_method`/`lifecycle_status`/`asset_category`) ⟹ `filters.update(reserved_prefix_filter())` vẫn an toàn ở đó (test khẳng định no-regress). Wiring `dashboard.py` GIỮ NGUYÊN (get_overview không vendor-scope).

#### II.1.13-PAGESIZE — Hard-cap `page_size` ở 11 list-endpoint imm00 (`clamp_page_size`) — BR-00-39 / FR-00-89 — **NEW (factory vòng 5, 2026-06-11 — Self-Correction)**

> **Đề mục vòng 5 (hardening / list-scope — page_size upper-cap).** Self-Correction lỗi thiết kế gốc: `05_API_Specification.md §I.5` TỪNG khẳng định "server cap tại 100" cho `page_size`, NHƯNG 11 list-endpoint imm00 KHÔNG enforce cap đó lên **query thực**. Spec ràng buộc đầy đủ: [`02_Analysis_Design.md`](./02_Analysis_Design.md) **BR-00-39** + **FR-00-89**; contract API: [`05_API_Specification.md §I.5b`](./05_API_Specification.md). **Schema-delta: KHÔNG** (thuần helper + 11 wiring + test). `CAP_SET_VERSION` GIỮ NGUYÊN.

**Triệu chứng (@source — factory vòng 5 xác nhận):** mọi list-endpoint imm00 nhận `page_size` parse `page, page_size = int(page), int(page_size)` (vd `api/imm00.py:213`) rồi truyền THẲNG `limit_page_length=page_size` vào `frappe.get_list` (vd `:281`) **KHÔNG cap**. `paginate()` (`utils/pagination.py:8`) CHỈ clamp **metadata** `[1,100]`, KHÔNG clamp limit query ⟹ (1) **invariant `len(items) <= pagination.page_size` VỠ** (metadata 100, query trả tới `page_size` raw); (2) **truy vấn vô giới hạn** (`page_size=100000` materialize toàn bảng → DoS/perf). Sibling đã clamp: `imm01:93,365` · `imm02:70` · `imm03:65,270,556` · `imm04:853` — imm00 là **module lệch**.

**SSoT (thêm vào `assetcore/utils/pagination.py` — cùng nhà `paginate`):**
```python
MAX_PAGE_SIZE = 100  # hard-cap upper bound cho page_size đi vào query (DoS/perf guard)

def clamp_page_size(page_size, default: int = 20) -> int:
    """Clamp page_size về [1, MAX_PAGE_SIZE]. Raise ValueError nếu non-int
    (KHÔNG nuốt lỗi thầm — giữ hành vi int() cũ)."""
    return max(1, min(int(page_size or default), MAX_PAGE_SIZE))
```
- `paginate()` GIỮ NGUYÊN (đã clamp metadata `[1,100]` ở line 8) — KHÔNG đổi; nay nó và `clamp_page_size` chia CÙNG hằng `MAX_PAGE_SIZE` (refactor literal `100` ở `paginate` line 8 sang `MAX_PAGE_SIZE` để 1 nguồn — optional nhưng khuyến nghị để khỏi drift).
- Endpoint clamp `page_size` THỰC (đi vào `limit_page_length`) **TRƯỚC** mọi query (count `count_with_or` + list `get_list`), dùng GIÁ TRỊ ĐÃ CLAMP cho CẢ `paginate()` lẫn `limit_page_length` → metadata == limit thực (hết divergence).

**Wiring 11 điểm (mỗi endpoint clamp ngay sau dòng `page, page_size = int(page), int(page_size)`):**

| # | Endpoint | Vị trí `int()`-parse @source | Vị trí `limit_page_length` @source |
|---|---|---|---|
| 1 | `list_assets` | `api/imm00.py:213` | `:281` |
| 2 | `get_asset_timeline` | `:799` | `:807` |
| 3 | `list_suppliers` | `:924` | `:956` |
| 4 | `list_device_models` | `:1145` | `:1180` |
| 5 | `list_audit_trail` | `:1360` | `:1392` |
| 6 | `list_capas` | `:1458` | `:1486` |
| 7 | `list_overdue_capas` | `:1567` | `:1576` |
| 8 | `list_lifecycle_events` | `:1591` | `:1603` |
| 9 | `list_incidents` | `:1630` | `:1646` |
| 10 | `list_transfers` | `:1719` | `:1735` |
| 11 | `list_service_contracts` | `:1788` | `:1802` |

> Mẫu sửa mỗi điểm: `page, page_size = int(page), clamp_page_size(page_size)` (thay `int(page_size)`). Import: thêm `clamp_page_size` (và `MAX_PAGE_SIZE` nếu dùng) vào dòng `from assetcore.utils.pagination import paginate` (`api/imm00.py:18`). KHÔNG literal `100` rải rác trong api (acceptance AC2 — MỘT SSoT).

**Bất biến cài đặt:**
- **Biên dưới:** `page_size <= 0`/âm → `>= 1` (KHÔNG 0/âm → KHÔNG trả 0-row sai). `page_size <= 100` hợp lệ → giữ NGUYÊN (KHÔNG regress trang nhỏ default 20/50).
- **Non-int:** `int()` raise `ValueError` như cũ (KHÔNG thêm `try/except` nuốt lỗi). Clamp chỉ áp sau khi `int()` OK.
- **`list_assets` — INVARIANT count==drill/count==rows GIỮ:** clamp CHỈ đụng `limit_page_length`. **KHÔNG** đụng `filters`/`or_filters`/`apply_vendor_scope`/`compose_reserved_into`/`permission_query_conditions` (ADR-IMM00-LIST-SCOPE §4b + BR-00-17/35 nguyên vẹn). `count_with_or` đếm với `limit_page_length=0` (không liên quan cap) → count không đổi; CHỈ `len(items)` mỗi trang bị cap về ≤100 — đúng định nghĩa pagination.
- **No-leak:** KHÔNG thêm field-select → `test_list_assets_no_qr_token` GIỮ XANH (AC6).

> **EXCLUSION — `list_assets_depreciation` KHÔNG nằm trong 11 điểm.** Path đếm/cắt-trang RIÊNG (`pg_size`, pagination `{page, page_size, total}` inline — `api/imm00.py:2788`/`:2814`); **drill test khấu hao cố ý `page_size=200`** để gom toàn tập theo trang (de-dup INV-DEP-5 — `test_imm00.py:1485,1516` dùng `page*200 >= total` làm điều kiện dừng). Clamp depreciation về 100 sẽ under-fetch → phá drill. Round này KHÔNG đụng depreciation; cap depreciation = **[ROADMAP]** riêng (phải đồng sửa drill-loop test sang `page_size <= 100`). Các endpoint dùng path service paginate riêng (`list_pm_schedules`/`list_pm_templates`/`list_firmware_crs`/`list_document_requests` qua `_paginate_service` `:2248`) cũng NGOÀI scope round này — đề mục chỉ liệt kê 11 endpoint dùng trực tiếp `paginate()` + `frappe.get_list`.

#### II.1.13-SEARCHESCAPE — Escape LIKE-metachar (`%`/`_`/`\`) trong tham số `search` của `list_assets` (`escape_like_term`) — BR-00-44 — **NEW (Vòng 13, 2026-06-11 — Self-Correction)**

> **Đề mục Vòng 13 (hardening / list-scope — escape LIKE-metachar trong free-text search).** Self-Correction lỗi thiết kế gốc: `list_assets` dựng LIKE-term BẰNG nội suy chuỗi trần `like = f"%{search}%"` (`api/imm00.py:292`) KHÔNG escape metachar → `_`/`%` user gõ thành **wildcard SQL** (over-match toàn bảng) + `%%%%…` thành multi-wildcard LIKE (backtracking DoS). Gate chốt đầy đủ: [`ADR-IMM00-SEARCH-ESCAPE.md`](./ADR-IMM00-SEARCH-ESCAPE.md) (probe escape table §2 = nguồn quyết định dựa-trên-dữ-liệu). **Schema-delta: KHÔNG** (thuần 1 helper SSoT + 2-dòng wiring + test). `CAP_SET_VERSION` GIỮ NGUYÊN.

**Triệu chứng (@source — verify thực nghiệm site `miyano` 2026-06-11):** `list_assets(search='_')` → pattern `%_%` → `_` là wildcard 1-ký-tự → **match gần như MỌI row** (probe: 10/10 asset). `list_assets(search='%')` → `%%%` → **match-all** (`total == toàn tập hợp lệ`). `search='%%%%%%%%%%'` (10×`%`) → multi-wildcard LIKE → backtracking pathological + match-all. KHÔNG phải SQLi (đã parametrized qua `frappe.get_list`), mà là vỡ ngữ-nghĩa-literal + bề mặt over-match/DoS.

**Nền kỹ thuật (BẮT BUỘC — Frappe ORM `like`):** `frappe.model.db_query.DatabaseQuery` (động cơ `frappe.get_list`/`get_all`, dùng ở CẢ `list_assets` items LẪN `count_with_or` — ADR-LIST-SCOPE §4b) cho `like`/`not like` chạy `value.replace("\\","\\\\").replace("%","%%")` (`db_query.py:938-940`): nhân đôi backslash, **KHÔNG** escape `%`/`_` (giữ wildcard), **KHÔNG** emit `ESCAPE` clause. ⟹ tầng app phải tự prefix 1 backslash cho `%`/`_`; **KHÔNG** đụng `\` (engine đã nhân đôi hộ — escape thêm → match dấu backslash, lệch literal).

**SSoT helper (thuần hàm — đề xuất `services/imm00.py` cạnh `reserved_prefix_sql`, HOẶC `services/shared/filters.py` cạnh `pop_search` để tái dùng backlog §6 ADR):**
```python
def escape_like_term(term: str) -> str:
    """Escape LIKE-metachar cho ORM or_filters: '%'→'\\%', '_'→'\\_' (KHÔNG đụng '\\').
    Frappe DatabaseQuery tự nhân đôi backslash + không emit ESCAPE (db_query.py:938-940);
    prefix 1 backslash cho '%'/'_' → literal. Total-function, KHÔNG raise; '' → ''."""
    return term.replace("%", "\\%").replace("_", "\\_")
```

**Wiring `list_assets` (DELTA tối thiểu — đổi 1 dòng dựng `like`, KHÔNG đụng gì khác):**
```python
or_filters = None
if search:
    like = f"%{escape_like_term(str(search))}%"      # ← DELTA: escape literal metachar
    or_filters = [[_DT_ASSET, c, "like", like] for c in
                  ("asset_name", "asset_code", "manufacturer_sn", "gmdn_code")]
# count_with_or + get_list dùng CÙNG or_filters đã-escape (INVARIANT count==rows GIỮ)
```

**Bảng probe thực nghiệm (site `miyano` — chọn chiến lược escape):**

| User gõ | escape `%`+`_` (KHÔNG `\`) qua ORM | escape `\`+`%`+`_` | Acceptance |
|---|---|---|---|
| `_` | **1** (literal `_` only) ✅ | 1 ✅ | literal `_` |
| `%` | **1** (literal `%` only) ✅ | 1 ✅ | literal `%` |
| `\` | **1** (literal `\`) ✅ | **0** ❌ | literal `\`, no-500 |
| `vent` | 1 ✅ | 1 ✅ | substring no-regress |
| `%%%%%%%%%%` | **0, hữu hạn** ✅ | 0 ✅ | DoS: không match-all |

⟹ Chọn **escape CHỈ `%` và `_`** (cột giữa) — thỏa MỌI acceptance kể cả `search='\'`. "Backslash-first" SAI cho đường ORM (Frappe đã nhân đôi backslash).

| # | Đảm bảo | Vì sao đúng |
|---|---|---|
| count==rows | `total == len(items)` cho CẢ search & non-search, MỌI persona | count (`count_with_or`) + list (`get_list`) dùng **CÙNG `or_filters` đã-escape** qua **CÙNG động cơ DatabaseQuery** → mọi biến đổi pattern (kể cả nhân-đôi-backslash) áp đồng nhất 2 path. ADR-LIST-SCOPE §4b nguyên vẹn. |
| SQLi-safe | `search="x' OR '1'='1"` → 0-row + `total==len(items)`, KHÔNG throw | `or_filters` parametrized qua `frappe.get_list` (bind-param). `escape_like_term` chỉ escape LIKE-metachar TRƯỚC bind → KHÔNG mở injection. `test_search_param_is_sqli_safe` GREEN. |
| no-regress | `vent`/`AC-ASSET`/`35304` match như cũ | term không-metachar → `escape_like_term` no-op → pattern y nguyên. `test_search_by_gmdn_code_substring` GREEN. |
| reserved/vendor | KHÔNG đụng `compose_reserved_into`/`apply_vendor_scope`/`permission_query_conditions` | escape CHỈ chạm giá trị `or_filters` (4 cột text), KHÔNG chạm `filters` (name-scope). §II.1.13-TESTPREFIX + RC-LIST-VENDORCLOBBER + ADR-LIST-SCOPE GIỮ NGUYÊN. |

**Edge NGOÀI acceptance (ghi rõ, KHÔNG chặn):** term DÀI có metachar **kẹp giữa** (vd `AC_001`) có thể under-match qua ORM (tương tác nhân-đôi-backslash + absent-ESCAPE). Acceptance Vòng 13 không có input loại này (substring hợp lệ đều không metachar). Literal-match hoàn hảo cho metachar-kẹp-giữa → chuyển search sang **raw-SQL `ESCAPE '\\'`** (precedent `reserved_prefix_sql`) cho CẢ count lẫn list = **[ROADMAP]** (đổi raw-SQL phải tự AND vendor-scope/reserved/permission → rủi ro cao, ngoài Vòng 13).

**Phạm vi (CHỈ `list_assets`):** các list endpoint khác cùng nội suy trần (`list_suppliers` `:994`, `list_device_models` `:1213-1227`, `list_audit_trail` q `:1436`, IMM-11 search) → **[BACKLOG]** dùng chung `escape_like_term` SSoT. Endpoint có path raw-SQL (`list_suppliers`/`list_device_models`) cần thêm `ESCAPE '\\'` tường minh + escape cả `\` (raw KHÔNG có Frappe-doubling → quy tắc escape KHÁC đường ORM). KHÔNG ôm Vòng 13.

#### II.1.13-TRANSFERENRICH — Denorm tên Khoa/Vị trí/Người giữ cho phiếu Điều chuyển (`list_transfers` / `get_transfer` / `get_transfer_full`) — BR-00-TRF-01 / FR-00-TRF-01 — **NEW (Vòng 16, 2026-07-10 — Self-Correction rò Link-id thô)**

> **Đề mục Vòng 16 (denorm from/to location+department+custodian, parity `list_assets`).** 3 endpoint đọc phiếu `Asset Transfer` THÊM đúng 6 khóa `*_name` (coalesce `''`, N+1-free). Contract đầy đủ + coalesce-table + Boundaries ở [`05_API_Specification.md`](./05_API_Specification.md) §III.12-NAMES. Mục này đặc tả **derive BE** + quyết định kiến trúc SSoT enrich.

**Nguồn ↔ field (6 denorm):** `from_location`/`to_location` → `AC Location.location_name`; `from_department`/`to_department` → `AC Department.department_name`; `from_custodian`/`to_custodian` → `User.full_name`. DocType field: `asset_transfer.json` — `from_department`/`from_custodian`/`to_custodian` `reqd=0` (⇒ nhánh Link-rỗng LÀ thực, coalesce `''` bắt buộc); `to_department` `reqd=1`.

**Coalesce SSoT — `_str_or_blank` (`services/imm00.py:505`, đã có):** display tra được → `_str_or_blank(value)` (None/whitespace-only/non-str → `''`; ngược lại `value.strip()`). **NEVER `None`, NEVER raw Link-id.** Đối xứng `location_name` của `list_assets` (`services/imm00.py:1104` — `_str_or_blank(loc_map.get(...))`). `api/imm00.py:22` đã `from assetcore.services.imm00 import (...)` ⇒ thêm `_str_or_blank` vào import list (KHÔNG re-implement — 1 SSoT).

**Enrich N+1-free — 2 lựa chọn, đều đạt O(1)/số-row:**
- **(A · khuyến nghị parity `list_assets`)** — mở rộng SSoT `_enrich` (`api/imm00.py:226`) thêm cờ opt-in `blank_missing: bool = False`; 6 call-site transfer gọi `blank_missing=True`. Giữ backward-compat cho 15 caller cũ (mặc định `False` → hành vi raw-Link-id fallback KHÔNG đổi). Xem ADR dưới.
- **(B · thủ công như asset_name hiện có)** — mỗi field 1 batch IN-query + map `_str_or_blank`, mutate item. Tương đương semantics, nhiều code lặp hơn.

**Snippet derive (list_transfers — sau `items = frappe.get_list(...)`, GIỮ khối `asset_name` đã có):**

```python
# asset_name: GIỮ NGUYÊN (đã enrich thủ công, coalesce '' — imm00.py:2071-2077)
# 6 denorm *_name — qua SSoT _enrich nhánh blank_missing (KHÔNG raw Link-id, KHÔNG None):
_enrich(items, "from_location",   _DT_LOCATION,   "location_name",   "from_location_name",   blank_missing=True)
_enrich(items, "to_location",     _DT_LOCATION,   "location_name",   "to_location_name",     blank_missing=True)
_enrich(items, "from_department", _DT_DEPARTMENT, "department_name", "from_department_name", blank_missing=True)
_enrich(items, "to_department",   _DT_DEPARTMENT, "department_name", "to_department_name",   blank_missing=True)
_enrich(items, "from_custodian",  "User",         "full_name",       "from_custodian_name",  blank_missing=True)
_enrich(items, "to_custodian",    "User",         "full_name",       "to_custodian_name",    blank_missing=True)
return _ok({"pagination": pag, "items": items})
```

**`_enrich` blank_missing — shape mở rộng (BẮT BUỘC 2 sửa: luôn set key + coalesce '' ):**

```python
def _enrich(items, field, doctype, display_field, out_field=None, blank_missing=False):
    out = out_field or f"{field}_name"
    ids = list({row.get(field) for row in items if row.get(field)})
    mapping = {}
    if ids:
        ... IN-query ...            # 1 batch (KHÔNG per-row)
        mapping = {r[0]: r[1] for r in rows}
    for row in items:              # vòng CHẠY kể cả ids rỗng → key LUÔN có
        val = mapping.get(row.get(field))
        row[out] = _str_or_blank(val) if blank_missing else (val or row.get(field) or "")
```

⚠️ Hành vi cũ `if not ids: return` (early-return) khiến khóa `out` **vắng hẳn** khi cả trang không có `field` → vi phạm "mỗi item đủ 6 khóa". Nhánh `blank_missing` PHẢI chạy vòng cho MỌI row (init key `''`).

**`get_transfer` + `get_transfer_full` (single-doc) — enrich CẢ HAI (Self-Correction):** web `AssetTransferDetailView.vue` consume `get_transfer_full` (`imm00.ts:707`), KHÔNG phải `get_transfer`. Cả hai đang `frappe.get_doc(...).as_dict()` 0-enrich. Bọc doc vào list 1-phần-tử rồi chạy CÙNG 6 `_enrich(blank_missing=True)` + `asset_name` → 1 code-path chung (helper `_enrich_transfer(items)` khuyến nghị, gọi bởi cả 3 endpoint). N+1 không phải mối lo với 1 doc; parity semantics là mục tiêu.

**INVARIANT KHÔNG hồi quy (BẮT BUỘC):**
- `pagination.total` (dựng từ `frappe.db.count` TRƯỚC enrich) + `len(items)` bất biến — enrich chỉ additive per-row.
- `set(item.keys())` sau enrich = keys cũ ∪ {6 `*_name`, `asset_name`}; tập cấm `{approved_by_name, received_by_name, rejected_by_name}` ∩ keys = ∅ (ngoài scope Vòng 16).
- 0 raw Link-id trong bất kỳ `*_name` nào (assert regex `^(AC-DEPT-|AC-LOC-|ER-|.+@)`  không khớp giá trị `*_name`).
- Query-count enrich độc lập số phiếu (đo qua `frappe.db.sql_list` count hoặc `count_queries` harness).

##### ADR-IMM00-TRANSFER-ENRICH — SSoT `_enrich` opt-in `blank_missing` + enrich dual detail endpoint

- **Status**: Accepted
- **Date**: 2026-07-10
- **Context**: Acceptance Vòng 16 đòi `*_name` coalesce `''` (NEVER raw Link-id) qua SSoT enrich N+1-free. Nhưng SSoT `_enrich` hiện có fallback `mapping.get() or row.get(field) or ""` → **trả raw Link-id** khi record đích bị xóa/display rỗng; và `if not ids: return` → **vắng key** khi cả trang trống field. Đồng thời acceptance nêu `get_transfer` nhưng consumer web thật là `get_transfer_full`.
- **Decision**: (1) Mở rộng SSoT `_enrich` thêm cờ opt-in `blank_missing=False`; nhánh `True` coalesce `''` qua `_str_or_blank` + luôn init key. (2) Enrich **cả** `get_transfer` **và** `get_transfer_full` (+`list_transfers`) bằng 1 helper chung.
- **Alternatives**: (a) *Đổi hành vi `_enrich` mặc định → blank* — loại: đổi semantics của 15 caller cũ (asset list category/location/supplier/model/technician…) có test assert fallback hiện tại ⇒ rủi ro hồi quy rộng, ngoài scope. (b) *Enrich thủ công per-field không đụng `_enrich`* — loại: lặp code, rời SSoT, dễ drift coalesce. (c) *Chỉ enrich `get_transfer`* — loại: màn web đọc `get_transfer_full` ⇒ vẫn rò Link-id (không đóng acceptance).
- **Consequences**: `_enrich` thêm 1 tham số keyword (backward-compat, default giữ hành vi cũ); 6 call-site transfer + 2 detail endpoint dùng nhánh blank. Không migration/schema. Caller cũ có thể opt-in `blank_missing=True` sau này để hết rò Link-id (BACKLOG, không ép Vòng 16). Cần import `_str_or_blank` vào `api/imm00.py`.

#### II.1.13-TRANSFERAUTHZ — Server-driven CTA authorization cho phiếu Điều chuyển (gate `confirm_receipt` + emit `can_approve`/`can_receive`) — BR-00-TRF-02 / FR-00-TRF-02 — **NEW (Vòng 48, 2026-07-15 — CR-WF-00-TRANSFER-AUTHZ · missing-auth-write + dead-button)**

> **Đề mục Vòng 48 (Trục A — bịt lỗ ghi thiếu-quyền + gỡ dead-button).** `confirm_receipt` (`services/imm00.py:2722`) **KHÔNG** gọi `rbac.require` — **TRÁI NGƯỢC** `approve_transfer_request` (`:2665`) và `reject_transfer_request` (`:2696`) vốn cùng gate `rbac.require(_TRANSFER_APPROVE_CAP)`. **Hệ quả (P1 security):** BẤT KỲ user đã-đăng-nhập (kể cả base `AssetCore System User` không có quyền commissioning) đều xác nhận tiếp nhận (`Approved → Received`) THÀNH CÔNG — ghi `received_by` + audit + lifecycle event mà không cần quyền. Đồng thời `AssetTransferDetailView.vue` render 3 nút CTA (Phê duyệt / Từ chối / Xác nhận tiếp nhận) CHỈ theo `status`, KHÔNG theo capability → **dead-button** (user thiếu quyền vẫn thấy nút; bấm approve/reject → 403, bấm "Xác nhận tiếp nhận" → THÀNH CÔNG sai). Mục này đặc tả **gate BE** + **server-driven CTA flags** (mirror `imm14.get_decommission` R39 / GATE-8). Contract API ở [`05_API_Specification.md`](./05_API_Specification.md) §III.12-AUTHZ; FE ở [`06_Frontend_Design.md`](./06_Frontend_Design.md) §II.3a-TRANSFERAUTHZ.

**Capability constants (`services/imm00.py`, cạnh `_TRANSFER_APPROVE_CAP` @`:2604`):**

| Constant | Giá trị | Resolve (CAPABILITY_MAP → DocPerm) | Gate |
|---|---|---|---|
| `_TRANSFER_APPROVE_CAP` (đã có) | `"commissioning.submit"` | (Asset Commissioning, `submit`) | `approve_transfer_request` / `reject_transfer_request` |
| **`_TRANSFER_RECEIVE_CAP`** (MỚI) | `"commissioning.write"` | (Asset Commissioning, `write`) | `confirm_receipt` (MỚI) |

**DocPerm resolution GROUNDED (`asset_commissioning.json:465-497`):**
- **Commissioning Manager** — `write=1, submit=1` → `can_receive`=✅ ∧ `can_approve`=✅ (duyệt + nhận).
- **Commissioning User** — `write=1, submit=0` → `can_receive`=✅ ∧ `can_approve`=❌ (nhận, KHÔNG duyệt — least-privilege, người NHẬN ≠ người DUYỆT).
- **base `AssetCore System User`** — KHÔNG có DocPerm row trên Asset Commissioning → `can_receive`=❌ ∧ `can_approve`=❌ (fail-closed — đóng lỗ P1).

> **⚠️ KHÔNG bump `CAP_SET_VERSION`:** `commissioning.write` ĐÃ tồn tại trong `CAPABILITY_MAP` (auto-gen bởi vòng prefix `commissioning.{read,write,create,delete,submit,cancel}` @`rbac.py:99-103`) ⇒ KHÔNG thêm cap mới → version KHÔNG đổi → FE persisted-caps KHÔNG cần invalidate → **0 migrate**. (Đối lập IMM-14 thêm `decommission.*` mới → bump version.)

**(1) Gate `confirm_receipt` (`services/imm00.py:2722`) — RED-first:** chèn `rbac.require(_TRANSFER_RECEIVE_CAP)` **SAU** `frappe.db.exists` check (`:2725`), **TRƯỚC** `doc = frappe.get_doc(...)` (`:2727`) — ĐÚNG thứ tự `approve_transfer_request` (exists → `rbac.require` → get_doc → status-check). `rbac.require` raise `frappe.PermissionError` → propagate ra ngoài `except frappe.exceptions.ValidationError` của handler `receive_transfer` → dispatcher render **HTTP-403** (in-handler cap-403, REACHABLE). Hành vi happy-path (status→Received, `received_by`, audit `Transfer`, lifecycle `transferred`) GIỮ NGUYÊN.

**(2) SoT helper `transfer_cta_flags` (`services/imm00.py`, cạnh transfer constants) — parity chống desync:**
```python
def transfer_cta_flags(status: str) -> dict:
    """Server-driven CTA flags phiếu luân chuyển (SoT parity — dùng CÙNG cap
    constant mà confirm_receipt / approve_transfer_request enforce → chống desync
    read↔gate; mirror imm14._decommission_approvable / get_decommission R39).

    - can_approve (int 0/1) = rbac.can(_TRANSFER_APPROVE_CAP) AND status == Pending Approval
    - can_receive (int 0/1) = rbac.can(_TRANSFER_RECEIVE_CAP) AND status == Approved
    Fail-closed: thiếu cap HOẶC sai state → 0 (int, KHÔNG bool — FE `=== 1`).
    """
    return {
        "can_approve": 1 if (rbac.can(_TRANSFER_APPROVE_CAP)
                             and status == _TRANSFER_STATUS_PENDING) else 0,
        "can_receive": 1 if (rbac.can(_TRANSFER_RECEIVE_CAP)
                             and status == _TRANSFER_STATUS_APPROVED) else 0,
    }
```
> Parity: `confirm_receipt` enforce `rbac.require(_TRANSFER_RECEIVE_CAP)`; `transfer_cta_flags` suy `can_receive` bằng `rbac.can(_TRANSFER_RECEIVE_CAP)` + state — **CÙNG constant** ⇒ nút hiện ⟺ gate cho qua (0 dead-button, 0 false-enable). Tương tự `can_approve` ↔ `_TRANSFER_APPROVE_CAP`.

**(3) `get_transfer_full` (`api/imm00.py:2598`) emit flags:** sau `_enrich_transfer([doc])`, TRƯỚC `return _ok(doc)`, thêm `doc.update(transfer_cta_flags(doc.get("status") or ""))`. **Import delta `api/imm00.py`:** thêm `transfer_cta_flags` vào block `from assetcore.services.imm00 import (...)` (`rbac`/`_ok` đã có sẵn). **Boundary — CHỈ `get_transfer_full`:** KHÔNG thêm flags vào `get_transfer` (consumer Mobile-BE — schema `TransferDetail` closed; thêm key = drift OAS `additionalProperties`) — xem §III.12-AUTHZ Boundary. `get_transfer_full` là web-only (KHÔNG có trong mobile OAS) ⇒ 0 mobile-OAS impact.

**Boundaries (Always / Never) — chống dev suy diễn ngoài ý định:**
- **Always** — gate `confirm_receipt` bằng `rbac.require(_TRANSFER_RECEIVE_CAP="commissioning.write")` (parity approve/reject); flags suy từ CÙNG cap constant qua `transfer_cta_flags` (SoT); flag = `int 0/1` (KHÔNG bool); fail-closed khi thiếu cap hoặc sai state; giữ nguyên happy-path (Received/received_by/audit/lifecycle).
- **Never** — dùng HTTP-200+Error-envelope cho lỗi-thiếu-quyền (auth failure = cap-403 qua `rbac.require`, KHÁC business-error not-found/wrong-status vốn 422); hardcode role-name (chống RBAC dead-gate — dùng capability); bump `CAP_SET_VERSION` (commissioning.write đã có); reuse `_TRANSFER_APPROVE_CAP` cho receive (over-restrict — xem ADR alternatives); thêm flags vào `get_transfer`/`list_transfers` (chỉ `get_transfer_full`); đụng `create_transfer_request`/`cancel_transfer_request` (ngoài scope — cancel-authz là backlog riêng).

##### ADR-IMM00-TRANSFER-AUTHZ — Receive gate cap = `commissioning.write` (≠ approve `commissioning.submit`) + server-driven CTA flags

- **Status**: Accepted
- **Date**: 2026-07-15
- **Context**: `confirm_receipt` thiếu `rbac.require` (P1 — ghi thiếu quyền); cần chọn capability gate cho "xác nhận tiếp nhận" + phát flags server-driven để FE gate nút (chống dead-button). Ràng buộc: fail-closed cho base user (acceptance); parity với gate approve/reject sẵn có; tránh CAP_SET_VERSION bump / migrate nếu được; least-privilege theo DocPerm (chống RBAC dead-gate).
- **Decision**: (1) Gate `confirm_receipt` bằng cap **`commissioning.write`** (constant `_TRANSFER_RECEIVE_CAP`), PHÂN BIỆT với approve/reject dùng `commissioning.submit`. (2) Emit `can_approve`/`can_receive` (int 0/1) từ `get_transfer_full` qua SoT helper `transfer_cta_flags`, dùng CÙNG cap constant mà gate enforce.
- **Alternatives**:
  - (a) *Reuse `commissioning.submit` cho receive* — LOẠI: over-restrict — chỉ approver (Manager, submit=1) mới nhận được, trong khi người NHẬN ở đích thường KHÁC người DUYỆT (Commissioning User write=1/submit=0 sẽ không nhận được). Sai ngữ nghĩa least-privilege (receive = write-level < approval submit-level).
  - (b) *Tạo cap mới `transfer.receive`* — LOẠI: cần map DocType/permtype mới + bump `CAP_SET_VERSION` + `after_migrate invalidate_capabilities` + FE re-hydrate → blast-radius rộng cho 1 gate; `commissioning.write` đã diễn đạt đúng (ghi trên domain Commissioning).
  - (c) *Gate bằng `asset.write`* — LOẠI: chỉ Super Admin có `asset.write=1` trên AC Asset → dead-gate cho persona vận hành (lặp lại self-correction P2 của ADR-QR-SCAN D6).
  - (d) *FE gate bằng `status===` hardcode (không server flag)* — LOẠI: vi phạm GATE-8/LL-FE-51 (FE KHÔNG hardcode state/role — server-driven); không phản ánh capability thật → dead-button hoặc false-enable.
- **Consequences**: `commissioning.write` đã có trong CAPABILITY_MAP → **0 CAP_SET_VERSION bump, 0 migrate, 0 FE persisted-caps invalidation**. Commissioning User nhận được nhưng không duyệt (least-privilege chuẩn). `receive_transfer` (API) nay có **403 REACHABLE** (in-handler cap-403) thay vì dispatcher-only → **Mobile OAS `receiveTransfer` mô tả "403 dispatcher-only / KHÔNG rbac.require" trở nên STALE** (doc-accuracy delta — shape 403 KHÔNG đổi nên `test_mobile_oas.py` GIỮ XANH; xem §III.12-AUTHZ ⚠️ Mobile drift). NEW `rbac.require` trong `.py` service ⇒ cần worker reload cho LIVE (HARD-STOP USER); test qua `bench run-tests` fresh-load nên xanh không cần reload.

#### II.1.13-CANCELAUTHZ — Gate `cancel_transfer_request` + sinh audit khi hủy + emit `can_cancel` — BR-00-TRF-03 / FR-00-TRF-03 — **NEW (Vòng 41, 2026-07-15 — CR-WF-00-CANCEL-AUTHZ · missing-authz + silent-audit-loss)**

> **Đề mục Vòng 41 (Trục A — bịt lỗ hủy thiếu-quyền + phục hồi audit).** `cancel_transfer_request` (`services/imm00.py:2788`) có **HAI** khiếm khuyết: **(a)** KHÔNG gọi `rbac.require` — TRÁI NGƯỢC `confirm_receipt`/`approve_transfer_request`/`reject_transfer_request` (đều gate) ⇒ **BẤT KỲ user đã-đăng-nhập** (kể cả base `AssetCore System User`) hủy phiếu `Pending Approval`/`Rejected` THÀNH CÔNG (P1 missing-authz); **(b)** KHÔNG gọi `log_audit_event` — TRÁI NGƯỢC `create_transfer_request`/`reject_transfer_request`/`confirm_receipt` (đều ghi audit `Transfer`) ⇒ hủy phiếu KHÔNG để lại dấu vết (P1 silent-audit-loss, vi phạm CLAUDE.md §5 "mọi nghiệp vụ phải có record" + NĐ98 traceability). Đây là phần backlog §II.1.13-TRANSFERAUTHZ (Vòng 48) đã tách ra ("đụng `cancel_transfer_request` = ngoài scope"). Contract API ở [`05_API_Specification.md`](./05_API_Specification.md) §III.12-CANCELAUTHZ; FE ở [`06_Frontend_Design.md`](./06_Frontend_Design.md) §II.3a-CANCELAUTHZ.

**Capability constant (`services/imm00.py`, cạnh `_TRANSFER_RECEIVE_CAP` @`:2611`):**

| Constant | Giá trị | Resolve (CAPABILITY_MAP → DocPerm) | Gate |
|---|---|---|---|
| **`_TRANSFER_CANCEL_CAP`** (MỚI) | `"commissioning.write"` | (Asset Commissioning, `write`) | `cancel_transfer_request` (MỚI) |

> **Cùng giá-trị `commissioning.write` như `_TRANSFER_RECEIVE_CAP` nhưng constant RIÊNG** (self-documenting intent + an-toàn nếu về sau divergence). DocPerm resolution GROUNDED (`asset_commissioning.json:465-497`): Commissioning Manager (write=1) ✅ · Commissioning User (write=1/submit=0) ✅ (rút phiếu không cần quyền duyệt — least-privilege) · base `AssetCore System User` (0 DocPerm) ❌ fail-closed. **KHÔNG bump `CAP_SET_VERSION`** (`commissioning.write` đã có trong `CAPABILITY_MAP` auto-gen `commissioning.{read,write,create,delete,submit,cancel}` @`rbac.py:99-103`) → **0 migrate**.

**(1) Gate `cancel_transfer_request` (`services/imm00.py:2788`) — RED-first, ordering mirror `confirm_receipt`:**
```python
def cancel_transfer_request(name: str) -> dict:
    """Hủy phiếu luân chuyển (chỉ khi đang Pending Approval hoặc Rejected)."""
    if not frappe.db.exists(_DT_TRANSFER, name):
        frappe.throw(_(_ERR_TRANSFER_NOT_FOUND).format(name))      # existence-check TRƯỚC

    # CR-WF-00-CANCEL-AUTHZ: gate NGAY sau existence-check, TRƯỚC status-check —
    # mirror EXACT confirm_receipt (:2757). Base user thiếu cap → PermissionError
    # (403) TRƯỚC status-check ⇒ KHÔNG rò trạng thái phiếu cho user thiếu quyền.
    rbac.require(_TRANSFER_CANCEL_CAP)

    row = frappe.db.get_value(_DT_TRANSFER, name, ["status", "asset"], as_dict=True)
    if row.status not in (_TRANSFER_STATUS_PENDING, _TRANSFER_STATUS_REJECTED):
        frappe.throw(_("Chỉ có thể hủy phiếu đang Pending Approval hoặc Rejected"))

    frappe.db.set_value(_DT_TRANSFER, name, "status", _TRANSFER_STATUS_CANCELLED)
    # CLAUDE.md §5 + NĐ98 — trước đây cancel KHÔNG ghi audit (silent-audit-loss).
    # ĐÚNG 1 dòng IMM Audit Trail, change_summary chứa 'Hủy'.
    log_audit_event(
        asset=row.asset, event_type="Transfer",
        actor=frappe.session.user,
        ref_doctype=_DT_TRANSFER, ref_name=name,
        change_summary=f"Hủy phiếu luân chuyển (trạng thái trước: {row.status})",
    )
    frappe.db.commit()
    return {"name": name, "status": _TRANSFER_STATUS_CANCELLED}
```
> **Delta so với hiện tại (`:2788-2799`):** (i) chèn `rbac.require(_TRANSFER_CANCEL_CAP)` sau `frappe.db.exists` trước status-check; (ii) đổi `get_value(...,"status")` → `get_value(...,["status","asset"], as_dict=True)` để có `asset` cho audit; (iii) chèn `log_audit_event(...)` sau `set_value` trước `commit`. `rbac.require` raise `frappe.PermissionError` → propagate ra ngoài `except frappe.exceptions.ValidationError` của handler `delete_transfer` (`api/imm00.py:2172-2177`) → **HTTP-403** (in-handler cap-403). `log_audit_event` KHÔNG best-effort (đồng bộ, trong transaction trước commit) ⇒ ĐÚNG 1 dòng/lần hủy.

**(2) `transfer_cta_flags` (`services/imm00.py:2620`) — THÊM khóa `can_cancel` (int 0/1):**
```python
    return {
        "can_approve": 1 if (status == _TRANSFER_STATUS_PENDING
                             and rbac.can(_TRANSFER_APPROVE_CAP)) else 0,
        "can_receive": 1 if (status == _TRANSFER_STATUS_APPROVED
                             and rbac.can(_TRANSFER_RECEIVE_CAP)) else 0,
        "can_cancel":  1 if (status in (_TRANSFER_STATUS_PENDING, _TRANSFER_STATUS_REJECTED)
                             and rbac.can(_TRANSFER_CANCEL_CAP)) else 0,
    }
```
> Parity: `cancel_transfer_request` enforce `rbac.require(_TRANSFER_CANCEL_CAP)` + status∈{Pending,Rejected}; `transfer_cta_flags` suy `can_cancel` bằng `rbac.can(_TRANSFER_CANCEL_CAP)` + CÙNG 2-status — CÙNG constant ⇒ nút "Hủy phiếu" hiện ⟺ hành động cho qua (0 dead-button). Base user → `can_cancel=0` ở MỌI status (fail-closed). `get_transfer_full` (`api/imm00.py:2611`) đã `doc.update(transfer_cta_flags(...))` → `can_cancel` **auto-echo, KHÔNG đổi code api**.

**Boundaries (Always / Never) — chống dev suy diễn ngoài ý định:**
- **Always** — gate `cancel_transfer_request` bằng `rbac.require(_TRANSFER_CANCEL_CAP="commissioning.write")` đặt SAU exists TRƯỚC status (mirror confirm_receipt ordering → base user hủy phiếu SAI status vẫn 403, KHÔNG rò trạng thái); sinh ĐÚNG 1 `log_audit_event(event_type="Transfer")` mỗi lần hủy (change_summary chứa 'Hủy'); `can_cancel` suy từ CÙNG cap constant (SoT); flag int 0/1 fail-closed; giữ status-check {Pending Approval, Rejected} + return `{name, status:'Cancelled'}`.
- **Never** — dùng HTTP-200+Error-envelope cho lỗi-thiếu-quyền (auth failure = cap-403 qua `rbac.require`, KHÁC business not-found/wrong-status vốn 422); hardcode role-name (dùng capability); reuse `_TRANSFER_APPROVE_CAP="commissioning.submit"` cho cancel (over-restrict — xem ADR alternatives); ghi 0 hoặc >1 audit; đặt `rbac.require` TRƯỚC existence-check (đảo ordering — non-existent phải NOT-FOUND, KHÔNG 403); nới status-check sang Approved/Received/Cancelled; đụng `create_transfer_request`.

##### ADR-IMM00-CANCEL-AUTHZ — Cancel gate cap = `commissioning.write` + audit-on-cancel + emit `can_cancel`

- **Status**: Accepted (**bổ sung** ADR-IMM00-TRANSFER-AUTHZ — đóng backlog cancel-authz mà ADR đó tách ra; **supersede** giả định FE Vòng 48 "nút Hủy phiếu giữ `isPending`, không gate cap")
- **Date**: 2026-07-15
- **Context**: `cancel_transfer_request` (a) thiếu `rbac.require` (P1 missing-authz — mọi user login hủy được) + (b) thiếu `log_audit_event` (P1 silent-audit-loss — vi phạm CLAUDE.md §5 + NĐ98). Cần chọn capability gate cho "hủy phiếu" + phục hồi audit + phát `can_cancel` cho FE gate nút. Ràng buộc: fail-closed base user (acceptance); ordering exists→require→status (mirror confirm_receipt, chống rò status cho user thiếu quyền); least-privilege; tránh CAP_SET_VERSION bump/migrate.
- **Decision**: (1) Gate `cancel_transfer_request` bằng cap **`commissioning.write`** (constant RIÊNG `_TRANSFER_CANCEL_CAP`, cùng giá-trị `_TRANSFER_RECEIVE_CAP`) — PHÂN BIỆT với approve/reject dùng `commissioning.submit`. (2) Sinh ĐÚNG 1 audit `Transfer` khi hủy (change_summary chứa 'Hủy'). (3) Emit `can_cancel` (int 0/1) từ `transfer_cta_flags` (auto-echo qua `get_transfer_full`), dùng CÙNG cap constant mà gate enforce.
- **Alternatives**:
  - (a) *Reuse `commissioning.submit` cho cancel* — LOẠI: over-restrict — chỉ approver (Manager) hủy được; người quản lý/rút phiếu (Commissioning User write=1/submit=0) sẽ không hủy được. Sai least-privilege (hủy phiếu-chưa-duyệt = write-level < approval submit-level, giống receive).
  - (b) *Giữ `isPending` không gate (như Vòng 48)* — LOẠI: chính là lỗ hổng P1 missing-authz đang bịt; mọi user login hủy được phiếu bất kỳ = mất kiểm soát vòng đời + không traceable.
  - (c) *Owner-check (chỉ người tạo phiếu tự rút, KHÔNG cap)* — LOẠI (ngoài scope, để backlog): acceptance yêu cầu cap `commissioning.write`; "requester self-withdraw" cần thêm owner-guard + có thể conflict với least-privilege — KHÔNG bịa, flag backlog nếu nghiệp vụ cần.
  - (d) *Tạo cap mới `transfer.cancel`* — LOẠI: cần map DocType/permtype mới + bump CAP_SET_VERSION + after_migrate invalidate + FE re-hydrate → blast-radius rộng cho 1 gate; `commissioning.write` đã diễn đạt đúng.
- **Consequences**: `commissioning.write` đã có → **0 CAP_SET_VERSION bump, 0 migrate, 0 FE persisted-caps invalidation**. Commissioning User rút được phiếu nhưng không duyệt (least-privilege). Cancel nay có **403 REACHABLE** (in-handler cap-403) + **1 audit `Transfer`/lần** (traceability đúng NĐ98). FE `AssetTransferDetailView.vue` nút "Hủy phiếu" chuyển từ `isPending` → `canCancel` (supersede giả định Vòng 48). NEW `rbac.require` trong `.py` service ⇒ worker reload cho LIVE (HARD-STOP USER); `bench run-tests` fresh-load xanh không cần reload. `delete_transfer` (api) KHÔNG có trong Mobile OAS ⇒ 0 mobile-OAS impact.

#### II.1.13-EDITAUTHZ — Gate `update_transfer` (endpoint-level) + emit `can_edit` — BR-00-TRF-04 / FR-00-TRF-04 — **NEW (Vòng 46, 2026-07-15 — CR-WF-00-EDIT-AUTHZ · missing-authorization write + custody-hole)**

> **Đề mục Vòng 46 (Trục A — bịt lỗ CHỈNH-SỬA phiếu thiếu-quyền, HOÀN TẤT bộ-bốn transfer-authz).** `update_transfer` (`api/imm00.py:2616`) CHỈ check `status=='Pending Approval'` (422) rồi delegate `_generic_update` — **THIẾU `rbac.require`** ⇒ **BẤT KỲ user đã-đăng-nhập** (kể cả chỉ `inventory.read`, KHÔNG `commissioning.write`) đổi được `to_department`/`to_location`/`to_custodian`/`transfer_date`/`expected_return_date`/`reason`/`notes` của phiếu Pending → **200 success** (P1 missing-authorization-write / custody-hole). TRÁI NGƯỢC `approve`/`reject` (gate `commissioning.submit`) và `confirm_receipt`/`cancel` (gate `commissioning.write`). Đây là mảnh CÒN LẠI của khối write-action mà §II.1.13-TRANSFERAUTHZ (Vòng 48) + §II.1.13-CANCELAUTHZ (Vòng 41) đã bịt cho receive/cancel. Contract API ở [`05_API_Specification.md`](./05_API_Specification.md) §III.12-EDITAUTHZ; FE ở [`06_Frontend_Design.md`](./06_Frontend_Design.md) §II.3a-EDITAUTHZ.

**Capability constant (`services/imm00.py`, cạnh `_TRANSFER_RECEIVE_CAP` @`:2611` / `_TRANSFER_CANCEL_CAP` @`:2619`):**

| Constant | Giá trị | Resolve (CAPABILITY_MAP → DocPerm) | Gate |
|---|---|---|---|
| **`_TRANSFER_EDIT_CAP`** (MỚI) | `"commissioning.write"` | (Asset Commissioning, `write`) | `update_transfer` (endpoint) + flag `can_edit` |

> **Cùng giá-trị `commissioning.write` như `_TRANSFER_RECEIVE_CAP` / `_TRANSFER_CANCEL_CAP` nhưng constant RIÊNG** (self-documenting intent + an-toàn nếu về sau divergence). Least-privilege GROUNDED (`asset_commissioning.json:465-497`): Commissioning Manager (write=1) ✅ · Commissioning User (write=1/submit=0) ✅ (sửa phiếu-chưa-duyệt không cần quyền duyệt) · base `AssetCore System User` / user chỉ `inventory.read` (0 DocPerm write Asset Commissioning) ❌ fail-closed. **KHÔNG bump `CAP_SET_VERSION`** (`commissioning.write` đã có trong `CAPABILITY_MAP` auto-gen `commissioning.{read,write,create,delete,submit,cancel}` @`rbac.py:99-103`) → **0 migrate**. **Định nghĩa `_TRANSFER_EDIT_CAP` ở `services/imm00.py` (SoT — `transfer_cta_flags` đọc để suy `can_edit`) + import vào `api/imm00.py` (block `from ...services.imm00 import (…)` @`:53-60`) cho gate handler** ⇒ parity read↔gate 1 nguồn, chống desync.

**(1) Gate `update_transfer` (`api/imm00.py:2616`) — RED-first, ordering mirror `transition_status` (`:1163` — endpoint-level, rbac ĐẦU thân, no existence-oracle):**
```python
@frappe.whitelist(methods=["POST"])
def update_transfer(name: str):
    """POST — Cập nhật thông tin phiếu Điều chuyển (chỉ Pending Approval; cần commissioning.write)."""
    # CR-WF-00-EDIT-AUTHZ: gate endpoint-level ĐẦU thân handler (mirror EXACT
    # transition_status :1163 — rbac.require TRƯỚC frappe.db.exists ⇒ no existence-
    # oracle: user thiếu cap → 403 KHÔNG 404). KHÔNG try/except ⇒ PermissionError
    # propagate → HTTP-403 (in-handler cap-403 REACHABLE).
    rbac.require(_TRANSFER_EDIT_CAP)
    if not frappe.db.exists(_DT_TRANSFER, name):
        return _err(_("Phiếu luân chuyển không tồn tại"), ErrorCode.NOT_FOUND)   # 404 leak-safe
    if frappe.db.get_value(_DT_TRANSFER, name, "status") != _TRANSFER_STATUS_PENDING:
        return _err(_("Chỉ có thể chỉnh sửa phiếu đang Pending Approval"), 422)   # status-gate GIỮ NGUYÊN
    return _generic_update(_DT_TRANSFER, name)                                    # 200 + field THẬT cập nhật
```
> **Delta so với hiện tại (`:2616-2621`):** (i) chèn `rbac.require(_TRANSFER_EDIT_CAP)` làm **CÂU LỆNH ĐẦU** thân handler; (ii) thêm existence-check tường minh → `ErrorCode.NOT_FOUND` (hiện code đọc `get_value(...,"status")` cho phiếu∄ trả `None != "Pending Approval"` → 422 sai-nghĩa; nay 404 đúng — parity `transition_status:1165`); (iii) status-check + `_generic_update` GIỮ NGUYÊN. `rbac.require` raise `frappe.PermissionError` → KHÔNG bị `_generic_update`'s `except-ValidationError` nuốt (PermissionError ∉ ValidationError MRO) → propagate dispatcher → **HTTP-403**. **Vì sao rbac-first (KHÔNG exists-first như cancel):** `update_transfer` là ENDPOINT handler delegate `_generic_update` (KHÔNG service riêng để gate trong) ⇒ theo precedent endpoint-authz `transition_status` (ADR-IMM00-TRANSITION-AUTHZ) — rbac đầu-cửa, no existence-oracle (mạnh hơn: user thiếu quyền KHÔNG biết phiếu nào tồn tại). Acceptance thỏa CẢ 2 ordering (base+Pending→403; write+non-Pending→422; write+Pending→200); chọn rbac-first cho endpoint-precedent + no-oracle — xem ADR Alternatives.

**(2) `transfer_cta_flags` (`services/imm00.py:2628`) — THÊM khóa `can_edit` (int 0/1):**
```python
    return {
        "can_approve": 1 if (status == _TRANSFER_STATUS_PENDING
                             and rbac.can(_TRANSFER_APPROVE_CAP)) else 0,
        "can_receive": 1 if (status == _TRANSFER_STATUS_APPROVED
                             and rbac.can(_TRANSFER_RECEIVE_CAP)) else 0,
        "can_cancel":  1 if (status in (_TRANSFER_STATUS_PENDING, _TRANSFER_STATUS_REJECTED)
                             and rbac.can(_TRANSFER_CANCEL_CAP)) else 0,
        "can_edit":    1 if (status == _TRANSFER_STATUS_PENDING
                             and rbac.can(_TRANSFER_EDIT_CAP)) else 0,
    }
```
> Parity: `update_transfer` enforce `rbac.require(_TRANSFER_EDIT_CAP)` + status==Pending Approval; `transfer_cta_flags` suy `can_edit` bằng `rbac.can(_TRANSFER_EDIT_CAP)` + CÙNG status — CÙNG constant ⇒ **INVARIANT button-affordance ⇔ action**: `can_edit=1` (⟺ có cap ∧ Pending) ⇒ `update_transfer` KHÔNG raise PermissionError (rbac.require pass) VÀ status-gate pass ⇒ 200 (0 dead-affordance; mirror can_cancel/can_receive parity). Base user → `can_edit=0` ở MỌI status (fail-closed). `get_transfer_full` (`api/imm00.py:2611`) đã `doc.update(transfer_cta_flags(...))` → `can_edit` **auto-echo, KHÔNG đổi code api**.

**Boundaries (Always / Never) — chống dev suy diễn ngoài ý định:**
- **Always** — gate `update_transfer` bằng `rbac.require(_TRANSFER_EDIT_CAP="commissioning.write")` làm câu-lệnh-ĐẦU handler (mirror `transition_status` — rbac TRƯỚC exists, no existence-oracle); giữ status-gate 422 cho phiếu non-Pending (business-error, HTTP-200+Error-envelope); `can_edit` suy từ CÙNG cap constant (SoT); flag int 0/1 fail-closed; `_TRANSFER_EDIT_CAP` định nghĩa ở `services/imm00.py` import sang `api/imm00.py` (1 nguồn).
- **Never** — HTTP-200+Error-envelope cho lỗi-thiếu-quyền (auth failure = cap-403 qua `rbac.require`, KHÁC business non-Pending vốn 422); hardcode role-name (dùng capability); reuse `_TRANSFER_APPROVE_CAP="commissioning.submit"` cho edit (over-restrict — xem ADR Alternatives); để rbac che status-gate thành 403 cho user CÓ cap (user có cap + phiếu sai-status PHẢI 422 message rõ, KHÔNG 403); nới status-check sang Approved/Received/Cancelled; đụng `create_transfer_request`.

##### ADR-IMM00-EDIT-AUTHZ — Edit gate cap = `commissioning.write` (endpoint-level, rbac-first) + emit `can_edit`

- **Status**: Accepted (**bổ sung/HOÀN TẤT** ADR-IMM00-TRANSFER-AUTHZ + ADR-IMM00-CANCEL-AUTHZ — bộ-bốn transfer-authz; **supersede** giả định FE Vòng 48/41 "nút Lưu / `isEditable` giữ `isPending`, không gate cap")
- **Date**: 2026-07-15
- **Context**: `update_transfer` thiếu `rbac.require` (P1 missing-authorization-write — mọi user login, kể cả chỉ `inventory.read`, đổi được đích/khoa/người-nhận/ngày/lý do phiếu Pending → 200 = custody-hole). Cần chọn (a) capability gate cho "chỉnh sửa phiếu"; (b) ordering (rbac vs exists trước); (c) flag `can_edit` cho FE. Ràng buộc: acceptance (base `inventory.read`+Pending → 403; `commissioning.write`+non-Pending → 422 GIỮ; `commissioning.write`+Pending → 200 field thật); fail-closed base user; tránh CAP_SET_VERSION bump/migrate; parity read↔gate chống desync.
- **Decision**: (1) Gate `update_transfer` bằng cap **`commissioning.write`** (constant RIÊNG `_TRANSFER_EDIT_CAP`, cùng giá-trị `_TRANSFER_RECEIVE_CAP`/`_TRANSFER_CANCEL_CAP`) — PHÂN BIỆT approve/reject `commissioning.submit`. (2) Ordering **rbac-first** (mirror endpoint precedent `transition_status`/ADR-IMM00-TRANSITION-AUTHZ): `rbac.require` là câu-lệnh-ĐẦU → exists(404) → status(422) → `_generic_update`(200). (3) Emit `can_edit` (int 0/1) từ `transfer_cta_flags` (auto-echo qua `get_transfer_full`), dùng CÙNG cap constant. (4) `_TRANSFER_EDIT_CAP` ở `services/imm00.py` (SoT), import sang `api/imm00.py`.
- **Alternatives**:
  - (a) *Reuse `commissioning.submit` cho edit* — LOẠI: over-restrict — chỉ approver (Manager) sửa được; người soạn/điều-chỉnh phiếu (Commissioning User write=1/submit=0) không sửa được. Sai least-privilege (sửa phiếu-chưa-duyệt = write-level < approval submit-level, giống receive/cancel).
  - (b) *Ordering exists-first (mirror `cancel_transfer_request`)* — LOẠI (chọn rbac-first): equally acceptance-conformant (acceptance không test non-existent) NHƯNG `update_transfer` là ENDPOINT handler delegate generic-helper (KHÔNG service riêng như confirm_receipt/cancel để gate trong) ⇒ theo precedent endpoint-authz `transition_status` — rbac đầu-cửa cho **no existence-oracle** (user thiếu quyền KHÔNG dò được phiếu nào tồn tại). Ghi nhận: non-existent + base user → 403 (KHÔNG 404) — chủ ý.
  - (c) *Owner-check (chỉ người tạo phiếu tự sửa, KHÔNG cap)* — LOẠI (ngoài scope): acceptance yêu cầu cap `commissioning.write`; "requester self-edit" cần owner-guard + conflict least-privilege — mirror lý-do LOẠI ở ADR-IMM00-CANCEL-AUTHZ (không có pattern owner-check trong khối transfer). Flag backlog nếu nghiệp vụ cần.
  - (d) *Tạo cap mới `transfer.edit`* — LOẠI: cần map DocType/permtype mới + bump CAP_SET_VERSION + after_migrate invalidate + FE re-hydrate → blast-radius rộng cho 1 gate; `commissioning.write` đã diễn đạt đúng.
- **Consequences**: `commissioning.write` đã có → **0 CAP_SET_VERSION bump, 0 migrate, 0 FE persisted-caps invalidation**. Commissioning User sửa được phiếu-chưa-duyệt nhưng không duyệt (least-privilege). Edit nay có **403 REACHABLE** (in-handler cap-403); custody-hole đóng. `update_transfer` non-existent nay trả **404** (trước 422 sai-nghĩa) + base user non-existent → 403 (no existence-oracle). FE `AssetTransferDetailView.vue` `isEditable` chuyển từ `isPending` → `!!can_edit` (supersede giả định Vòng 48/41). NEW `rbac.require` trong `api/imm00.py` ⇒ worker reload cho LIVE (HARD-STOP USER); `bench run-tests` fresh-load xanh không cần reload. `update_transfer` + `get_transfer_full` KHÔNG có trong Mobile OAS ⇒ 0 mobile-OAS impact.

#### II.1.8b — A3: Dữ liệu in nhãn + sự kiện in (`get_asset_label_data` / batch / `mark_label_printed`) — ADR-001 D3

> **Đề mục A3 (V4) + B (siết RBAC, V8+).** BE: endpoint trả payload nhãn (1 + batch) READ-ONLY về print-event + endpoint ghi sự kiện in (`label_printed`) + audit. Envelope chi tiết ở [`05_API_Specification.md`](./05_API_Specification.md) §III.1 (`get_asset_label_data`, `get_asset_label_data_batch`, `mark_label_printed`). Vị trí code: **`api/imm00.py` + `services/imm00.py`** (cùng nhà với `resolve_qr_token`/`ensure_asset_qr_token` — đây là logic registry cấp `AC Asset`; IMM-04 chỉ cross-link, KHÔNG đụng `internal_tag_qr` ở vòng A — ADR D6).
> **Vòng B (2026-06-04):** 3 endpoint trên SIẾT gate `require("asset.read")` → `require("asset.write")` (least-privilege — in nhãn là hành-động-ghi). *(superseded bởi D6 dưới.)*
> **✅ D6 (EXECUTED Vòng 3, 2026-06-08 — ADR-IMM00-QR-SCAN-ACTION):** TÁCH cap riêng — 3 endpoint in nhãn `require("asset.write")` → **`require("asset.print")`** (→(AC Asset,"print"); DocPerm print=1 sẵn cho persona vận hành KTV/QL vật tư → in được NGAY); `regenerate_asset_qr_token` `require("asset.write")` → **`require("asset.qr.rotate")`** (→(AC Asset,"write"); rotate = GHI). Thêm 2 cap → **`CAP_SET_VERSION` v95.3388ee5629c1 → v97.c30c69b8974d** (FE `auth.ts` ĐÃ bump). Read-only `resolve_qr_token`/`get_asset_scan_info`/`get_asset` GIỮ `asset.read`. IDOR `assert_vendor_can_access` GIỮ NGUYÊN. Lý do: `asset.write` chỉ Super Admin có → trước D6 KTV/QL vật tư KHÔNG in/rotate được (self-correction P2).
> **Consumer cross-module (vòng 13 / B-3 — ADR-001 §D6.1):** IMM-04 `services.imm04.generate_qr_label` **tái dùng** `ensure_asset_qr_token(final_asset)` + `_build_qr_url(token)` (lazy import — Pattern B) để dựng `qr_url=/a/<token>` cho nhãn commissioning (dedup về 1 deep-link). 2 helper này KHÔNG đổi signature/behavior — IMM-00 là SSoT sinh token + URL. Vì `ensure_asset_qr_token` idempotent → consumer KHÔNG gây double-emit `qr_generated`. Spec IMM-04: [`../imm-04/04_Backend_Design.md`](../imm-04/04_Backend_Design.md) §8.1.1.

**Import delta `api/imm00.py`** (thêm vào block `from assetcore.services.imm00 import (...)` line 20-36): `ensure_asset_qr_token, build_asset_label_data, build_asset_label_data_batch, emit_label_printed`. **Vòng 22 (BR-00-33):** thêm `_MAX_LABEL_BATCH` vào CÙNG block import (hằng SSoT ở service — KHÔNG redefine literal ở api). **V10 (D17):** thêm `_coerce_asset_names` vào CÙNG block import (SSoT coerce — 3 endpoint nhãn dùng chung). `assert_vendor_can_access` + `rbac` + `_ok`/`_err` đã import sẵn (line 14-19). `frappe.utils.get_url` dùng trực tiếp (đã import `frappe`). Message `_ERR_LABEL_BATCH_TOO_LARGE` đặt cạnh `_ERR_ASSET_NOT_FOUND` trong `api/imm00.py` (nội suy `{_MAX_LABEL_BATCH}` để khỏi drift).

**Service constants/helpers cần thêm trong `services/imm00.py`** (hiện chưa có):
- `LABEL_PRINTED_EVENT = "label_printed"` (cạnh `QR_GENERATED_EVENT` line 100).
- **`_MAX_LABEL_BATCH = 200`** (Vòng 22 / BR-00-33): hằng SSoT DUY NHẤT giới hạn số asset/lần cho `get_asset_label_data_batch` + `mark_label_printed`. Đặt cạnh các hằng QR khác (vd dưới `_MAX_QR_TOKEN_RETRY`). KHÔNG literal `200` lặp ở `api/imm00.py` — api `import` hằng này. (Service-side thuần là HẰNG; cap-CHECK đặt ở API tier vì là gate HTTP-status, đồng nhất pattern gate ở api/imm00.py.)
- **`_coerce_asset_names(assets) -> list[str]`** (V10 / ADR-IMM00-LABEL-PDF D17 — **V15 thêm dedup D19**): **SSoT coerce an toàn + khử trùng-lặp** tham số `assets` cho CẢ 3 endpoint nhãn (`print_asset_labels_pdf`, `get_asset_label_data_batch`, `mark_label_printed`) — thay dòng trần `frappe.parse_json(assets) if isinstance(assets,str) else (assets or [])` vốn raise `JSONDecodeError`/`TypeError` (HTTP-500 + traceback leak) trên bare-code/non-JSON/scalar và char-walk JSON-scalar-string. **Total-function, KHÔNG raise, idempotent + dedup giữ-thứ-tự (in-call).** ⚠️ **Vị-trí THỰC-TẾ = `api/imm00.py:126`** (NOT `services/imm00.py` như bản nháp cũ — drift-guard `test_coerce_8_single_ssot_helper_no_bare_parse_json` đọc source `api/imm00.py` xác nhận; D19.1 KHÔNG di-chuyển helper). Impl (V15 — khớp source thật):
  ```python
  def _coerce_asset_names(assets) -> list[str]:
      """Coerce input `assets` (HTTP/python) về list[str] an toàn — KHÔNG raise.

      Bare-code/non-JSON/scalar/number/object → []; list/JSON-array-string giữ
      nguyên (lọc phần tử non-str non-rỗng) RỒI khử trùng-lặp giữ-thứ-tự (in-call).
      Chặn JSONDecodeError-500 + char-walk (D17) + khuếch đại audit/PDF do trùng (D19).
      Empty-[] để gate empty TỪNG endpoint xử lý.
      """
      if isinstance(assets, str):
          try:
              assets = frappe.parse_json(assets)        # json.loads — có thể raise
          except (ValueError, TypeError):
              return []                                  # bare-code/'' /'   '/'not-json'
      if not isinstance(assets, list):                   # loại str-đơn/int/dict-scalar/None
          return []                                      # KHÔNG char-walk, KHÔNG len()-sai-kiểu
      names = [a for a in assets if isinstance(a, str) and a]   # D17: lọc kiểu (str non-rỗng)
      return list(dict.fromkeys(names))                  # D19: khử trùng-lặp giữ thứ tự xuất hiện ĐẦU (in-call)
  ```
  Đặt ở `api/imm00.py` (cạnh `_MAX_LABEL_BATCH` import + 3 handler nhãn). KHÔNG biết HTTP-status (KHÔNG raise 422) — gate empty của TỪNG endpoint xử coerce-`[]` (PDF→422 `_ERR_LABEL_EMPTY`; batch→`_ok([])`; mark→`_ok` no-side-effect). **Dedup `list(dict.fromkeys(...))`** (D19): `dict.fromkeys` giữ thứ-tự-chèn (Py3.7+) → giữ lần xuất hiện ĐẦU, bỏ trùng SAU; stdlib thuần O(n), KHÔNG `set()` (mất thứ-tự). Dedup CHỈ trong-call (no state xuyên-call) → GIỮ bất biến cross-call `test_mark_label_printed_idempotent_count` (2 call riêng = 2 event).

  - **§II.1.8c-LABELDEDUP (D19) — hệ quả khử trùng-lặp lan tới 3 endpoint qua SSoT (đo được):**
    - `mark_label_printed([a1,a1,a1])` (1 call) → coerce `[a1]` → vòng exists/IDOR/ghi 1 lần → **1 ALE `label_printed` + 1 IMM Audit Trail**, `event_count=1` (KHÔNG 3). All-or-nothing GIỮ.
    - `print_asset_labels_pdf([a1,a1])` → coerce `[a1]` → `render_asset_labels_pdf([a1])` → **PDF 1 trang** (1 block, 0 page-break), `pypdf.PdfReader.pages==1`, MediaBox khổ preset.
    - `get_asset_label_data_batch([a1,a1])` → coerce `[a1]` → `_ok([1 phần tử])` (count==rows).
    - **Cap `_MAX_LABEL_BATCH=200` đo TRÊN list ĐÃ dedup** (coerce chạy TRƯỚC `len>cap`): `[a]*300`→dedup `[a]`→KHÔNG 413; `>200 UNIQUE`→413 GIỮ.
- `build_asset_label_data(asset_name: str) -> dict` (service): lấy 1 row + enrich `device_model_name`/`location_name`; gọi `ensure_asset_qr_token(asset_name)` (idempotent) rồi `qr_url = _build_qr_url(token)` (SSoT §II.1.8-QRBASE — host công khai cấu hình được, fallback `get_url`). **KHÔNG emit `label_printed`** (read-only về sự kiện in).
- `build_asset_label_data_batch(names: list[str]) -> list[dict]` (service): **1 truy vấn gộp** `frappe.get_all("AC Asset", filters={"name":["in",names]}, fields=["name","asset_code","lifecycle_status","device_model","location","qr_token"])` → map theo `name`; resolve `device_model`→`model_name` + `location`→`location_name` qua **2 IN-query gộp** → dict; build `qr_url` từ `qr_token` đã lấy (token-less → `ensure_asset_qr_token` chỉ cho asset thiếu); trả theo **đúng thứ tự `names`**; name không có row → `{"name": n, "error": "AC-E001"}`. **KHÔNG N+1** (cấm loop `get_value` mỗi asset).
- `emit_label_printed(asset_name, actor=None)` (service): 1 `create_lifecycle_event(event_type=LABEL_PRINTED_EVENT, root_doctype="AC Asset", root_record=asset_name, from_status="", to_status="")` + 1 `log_audit_event(event_type="System", ref_doctype="AC Asset", ref_name=asset_name, change_summary="In nhãn QR cấp tài sản.")`. Khác `emit_qr_generated` (best-effort): `mark_label_printed` ghi sự kiện in NĐ98 → **KHÔNG nuốt lỗi** (lỗi ghi event → raise → 422/500, all-or-nothing).

**Contract API (3-tier — gate ở API tier, logic ở service):**

```python
# api/imm00.py — D6 (EXECUTED Vòng 3): gate đổi asset.write → asset.print (in nhãn)
@frappe.whitelist()                                       # GET — dữ liệu in nhãn (nhóm PRINT)
def get_asset_label_data(asset: str = ""):               # P1: str="" (KHÔNG str|None → tránh 417)
    rbac.require("asset.print")                           # D6: 403 nếu user KHÔNG có asset.print
    if not asset or not frappe.db.exists(_DT_ASSET, asset):
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)         # leak-safe, KHÔNG 500
    assert_vendor_can_access(_DT_ASSET, asset)            # IDOR → 403 (GIỮ NGUYÊN — không nới)
    return _ok(build_asset_label_data(asset))             # qr_url tuyệt đối, KHÔNG rỗng

@frappe.whitelist()                                       # GET batch
@rate_limit(limit=AC_LABEL_BATCH_RATE_LIMIT, seconds=60, ip_based=True)  # Vòng 14 (BR-00-46) — 429 TRƯỚC rbac; bucket RIÊNG (cmd); read-only ngưỡng CAO hơn mark
def get_asset_label_data_batch(assets=None):
    # 0. @rate_limit (BR-00-46): vượt AC_LABEL_BATCH_RATE_LIMIT/60s/IP → RateLimitExceededError (429) NGOÀI/TRƯỚC thân → 0 byte payload build
    rbac.require("asset.print")                           # D6: gate PRINT (DocPerm print=1)
    names = _coerce_asset_names(assets)                   # V10 (D17): SSoT coerce — KHÔNG raise/char-walk
    if len(names) > _MAX_LABEL_BATCH:                     # Vòng 22 (BR-00-33): payload-DoS cap
        return _err(_(_ERR_LABEL_BATCH_TOO_LARGE), 413)  # SAU rbac, TRƯỚC exists/IDOR; no-leak
    for n in names:                                       # IDOR: 403 toàn call nếu ≥1 ngoài scope
        if frappe.db.exists(_DT_ASSET, n):
            assert_vendor_can_access(_DT_ASSET, n)        # KHÔNG leak asset nào thuộc/không scope
    return _ok(build_asset_label_data_batch(names))       # đúng thứ tự; missing → {name,error}

@frappe.whitelist(methods=["POST"])                       # POST — ghi sự kiện in
@rate_limit(limit=AC_LABEL_MARK_RATE_LIMIT, seconds=60, ip_based=True)   # Vòng 14 (BR-00-45) — 429 TRƯỚC rbac; bucket RIÊNG (cmd); write-amplify ngưỡng THẤP (≤ regen)
def mark_label_printed(assets=None):
    # 0. @rate_limit (BR-00-45): vượt AC_LABEL_MARK_RATE_LIMIT/60s/IP → 429 NGOÀI/TRƯỚC thân → 0 ALE label_printed + 0 IMM Audit Trail (no side-effect)
    rbac.require("asset.print")                           # D6: in = quyền PRINT (label_printed là hệ quả)
    names = _coerce_asset_names(assets)                   # V10 (D17): SSoT coerce — coerce-[] → vòng exists rỗng → no-side-effect
    if len(names) > _MAX_LABEL_BATCH:                     # Vòng 22 (BR-00-33): cap TRƯỚC vòng write
        return _err(_(_ERR_LABEL_BATCH_TOO_LARGE), 413)  # chặn khuếch đại 2-record/asset/transaction
    for n in names:                                       # all-or-nothing: validate TRƯỚC khi ghi
        if not frappe.db.exists(_DT_ASSET, n):
            return _err(_(_ERR_ASSET_NOT_FOUND), 404)     # ≥1 không tồn tại → 404, KHÔNG ghi event
        assert_vendor_can_access(_DT_ASSET, n)            # IDOR → 403 toàn call
    for n in names:
        ensure_asset_qr_token(n)                          # đảm bảo có token để in được
        emit_label_printed(n)                             # 1 ALE label_printed + 1 audit / asset
    frappe.db.commit()
    return _ok({"printed": names, "event_count": len(names)})
```

> **Hằng SSoT (Vòng 22 / BR-00-33):** `services/imm00.py::_MAX_LABEL_BATCH = 200` — CẢ HAI endpoint trên `import` + tham chiếu HẰNG này (KHÔNG literal `200` lặp ở `api/imm00.py`). Message VI cố định `_ERR_LABEL_BATCH_TOO_LARGE = "Chỉ in tối đa 200 nhãn mỗi lần. Vui lòng chọn ít hơn."` (đặt cạnh `_ERR_ASSET_NOT_FOUND` trong `api/imm00.py`; nội suy `200` từ `_MAX_LABEL_BATCH` để KHÔNG drift — `f"Chỉ in tối đa {_MAX_LABEL_BATCH} nhãn mỗi lần. Vui lòng chọn ít hơn."`). `_err(_(...), 413)` → bucket HTTP 413 RIÊNG (KHÔNG nhầm 404/403/429), KHÔNG render raw `.message`, KHÔNG leak asset name. Biên: `len==_MAX_LABEL_BATCH` PASS, `+1` → 413, `0`/`None` → empty (KHÔNG 413, KHÔNG side-effect).

| Quy tắc (vòng B) | Lý do |
|---|---|
| Cả 3 endpoint gate `rbac.require("asset.print")` **đầu hàm** (D6 EXECUTED — đổi từ `asset.write`) | in nhãn = quyền PRINT (`label_printed`+audit là hệ quả của in). Cap `asset.print`→(AC Asset,"print") qua DocPerm (KHÔNG hardcode role); **DocPerm print=1 sẵn cho mọi role vận hành** → KTV/QL vật tư in được NGAY. **2 cap mới** `asset.print`+`asset.qr.rotate` → `CAP_SET_VERSION` v95.3388ee5629c1→**v97.c30c69b8974d**, FE `auth.ts` ĐÃ bump. Read-only `resolve_qr_token`/`get_asset_scan_info`/`get_asset` GIỮ `asset.read`. |
| `qr_url = _build_qr_url(token)` | URL tuyệt đối, host = base-URL **công khai cấu hình được** (site_config `assetcore_qr_base_url`), fallback `get_url` — KHÔNG hardcode (BR-00-30; §II.1.8-QRBASE). Tem quét được bằng camera điện thoại thật, KHÔNG lộ host nội bộ. |
| Token-less asset → `ensure_asset_qr_token` TRƯỚC khi build `qr_url` | KHÔNG trả `qr_url` rỗng (BR-00-28); emit `qr_generated` 1 lần (idempotent — KHÔNG phải print event) |
| GET `get_asset_label_data[_batch]` **KHÔNG emit `label_printed`/audit** | preview nhãn ≠ in nhãn — read-only về print event, tránh spam chain (D3/D4, giống resolve A2) |
| Batch: 1 truy vấn gộp + IN-clause cho enrich | **KHÔNG N+1**; thứ tự output = thứ tự input; missing → `{name,error:"AC-E001"}` (KHÔNG drop → giữ index FE) |
| `mark_label_printed`: 1 ALE `label_printed` + 1 audit / asset / lần in | mỗi lần in 1 event (đúng nghiệp vụ); gọi N lần = N×len event (KHÔNG dedup theo asset) |
| `mark_label_printed` all-or-nothing | validate PRINT gate + tồn tại + IDOR TẤT CẢ asset TRƯỚC khi ghi event nào → tránh audit chain lệch. Thứ tự: `require("asset.print")` → **cap-check (413)** → tồn-tại → IDOR → ghi |
| **Batch-size cap `_MAX_LABEL_BATCH=200` → 413** (Vòng 22 / BR-00-33) | per-request payload-DoS: `len(names) > _MAX_LABEL_BATCH` → `_err(_ERR_LABEL_BATCH_TOO_LARGE, 413)`. Hằng SSoT DUY NHẤT ở `services/imm00.py`; CẢ 2 endpoint (read batch + mark write) tham chiếu — KHÔNG literal lặp. Cap chạy **SAU `rbac.require("asset.print")`, TRƯỚC** vòng `exists`/IDOR → chỉ user đã-auth-print chạm ngưỡng (no-leak). 413 = bucket RIÊNG (KHÔNG nhầm 404/403/429), KHÔNG leak asset name. KHÁC rate-limit BR-00-29 (req/phút). `len==200` PASS, `+1` → 413, `0`/`None` → empty (KHÔNG side-effect). |
| Asset không tồn tại → **404 `AC-E001`** | leak-safe, KHÔNG 500, KHÔNG đoán id nội bộ |
| IDOR → `assert_vendor_can_access("AC Asset", name)` (TÁI DÙNG `scope.py:160`) | vendor ngoài scope → 403; batch/POST → 403 toàn call, KHÔNG partial, KHÔNG leak |
| **Coerce `assets` qua `_coerce_asset_names` (V10 / D17 — V15 +dedup D19)** — 3 endpoint nhãn (PDF/batch/mark) gọi `names = _coerce_asset_names(assets)` NGAY SAU `rbac.require`, TRƯỚC cap/exists/IDOR | SSoT 1 helper **`api/imm00.py:126`** (⚠️ NOT `services/imm00.py` — drift-note D19.1) — KHÔNG lặp parse 3 chỗ; KHÔNG còn `frappe.parse_json(assets)` trần ở handler. Total-function: bare-code/''/'   '/non-JSON/scalar-str/number/object → `[]` (KHÔNG raise JSONDecodeError/TypeError → no-500/no-traceback-leak); JSON-scalar-string `'"AC-1"'` → `[]` (KHÔNG char-walk 4 ô lỗi / 4 `db.exists` — giữ count==rows); list/JSON-array-string giữ nguyên (lọc element non-str — `[1,'AC-1',None]`→`['AC-1']`). Coerce-`[]`: PDF→`_ERR_LABEL_EMPTY` (422); batch→`_ok([])`; mark→vòng exists rỗng `_ok` no-side-effect. Thứ tự gate KHÔNG đổi — `rbac.require` ĐẦU (403 Guest/thiếu-cap TRƯỚC coerce → no-leak). |
| **Khử trùng-lặp in-call `_coerce_asset_names` (V15 / D19)** — bước cuối `list(dict.fromkeys(...))` giữ-thứ-tự (lần đầu giữ, trùng sau bỏ) | Chặn khuếch đại trong 1 call: `mark_label_printed([a1,a1,a1])`→**1** ALE+1 audit (event_count=1, KHÔNG 3); `print_asset_labels_pdf([a1,a1])`→PDF **1** trang (KHÔNG 2 trùng); `get_asset_label_data_batch([a1,a1])`→**1** phần tử (count==rows). Cap `_MAX_LABEL_BATCH=200` đo TRÊN list dedup (`[a]*300`→KHÔNG 413; `>200 unique`→413 GIỮ). Dedup CHỈ trong-call (no state xuyên-call) → **GIỮ bất biến cross-call** `test_mark_label_printed_idempotent_count` (2 call riêng = 2 event). Malformed→`[]` GIỮ (D17). FE 0 regression (validNames đã unique — lưới-an-toàn BE). |

**Verify acceptance (chống dead-gate + regression):**
```python
from assetcore.services.shared.rbac import CAPABILITY_MAP, CAP_SET_VERSION
assert "asset.read" in CAPABILITY_MAP and "asset.write" in CAPABILITY_MAP  # A2 domain Asset
assert CAP_SET_VERSION == "v95.3388ee5629c1"  # B KHÔNG thêm cap → version KHÔNG đổi
# get_asset_label_data 1 asset → data.qr_url khớp r"^https?://.+/a/[A-Za-z0-9_-]{20,}$"
# get_asset_label_data_batch([a,b]) → len==2, order khớp input, mỗi entry có qr_url HOẶC error
# mark_label_printed([a]) gọi 2 lần → 2 ALE label_printed cho a (N lần = N event)
# RBAC B (đo QUA layer require, user THẬT): user có asset.read NHƯNG KHÔNG asset.write
#   → get_asset_label_data / mark_label_printed raise PermissionError (403);
#   user có asset.write → 200. KHÔNG test false-green (KHÔNG mock require).
# vendor ngoài scope → 403; asset không tồn tại → 404 (KHÔNG 500)
```

> **BR-00-28 (A3): `qr_url` không bao giờ rỗng.** Endpoint dữ liệu nhãn PHẢI đảm bảo asset có `qr_token` (qua `ensure_asset_qr_token` idempotent) trước khi build `qr_url`. Asset legacy/import lọt backfill D5 → sinh token on-demand (emit `qr_generated` 1 lần), KHÔNG trả `qr_url` rỗng → tem in ra luôn quét được. **⚠️ BR-00-28 là contract BUILD-TIER (`build_asset_label_data*`) — KHÔNG đảm bảo RENDER-TIER (`_label_block`) tin tưởng được khi data drift; guard render-tier ở §II.1.8h-LABELQREMPTY (BR-00-49).**

##### II.1.8h-LABELQREMPTY — Guard render-tier `qr_url` rỗng/whitespace → ô-QR-lỗi an toàn ở tem PDF (Vòng 30 — BR-00-49 / FR-00-100 / ADR §D20) — **NEW (Self-Correction `or ''` defense CHẾT, §D7 chưa đóng nhánh #3)**

> **Đề mục Vòng 30 (hardening / patient-safety — junk-QR rỗng dán lên thiết bị).** `_label_block` (`services/imm00.py:1067`) chốt 2 nhánh edge ở §D7 (asset∄ `AC-E001` → ô-lỗi; list-rỗng → 422 ở API) NHƯNG nhánh KHÔNG-error gọi `qr_url = item.get("qr_url") or ""` (`:1094`) **rồi GỌI THẲNG `_qr_svg_inline(qr_url)`** (`:1095`) → `pyqrcode.create('', error='M')` + `create('   ')` **KHÔNG raise** → encode chuỗi RỖNG/whitespace thành QR cú-pháp-hợp-lệ NHƯNG quét ra payload TRỐNG → tem vật-lý mang junk-QR (silent-bad-data, tệ hơn crash). FE `AssetQrLabel.vue:73` ĐÃ guard (on-screen an-toàn); CHỈ server-PDF lệch. **Fix render-tier (BE-only, 1 guard):** rỗng-sau-`.strip()` → ô-QR-lỗi VI `Không tạo được mã QR` (parity AC-E001 shape + FE `:124`), 5 field chữ VẪN render, giữ invariant N→N trang. **Schema/cap-delta: KHÔNG** (`CAP_SET_VERSION` GIỮ; `bench run-tests` fresh-import, KHÔNG reload/migrate).

**Phân biệt 3 nhánh `_label_block` (DỨT KHOÁT — D20 bổ sung nhánh #3):**

| # | Tình huống item | Điều kiện | QR | Field chữ | Block |
|---|---|---|---|---|---|
| 1 | **Asset∄** (batch lỗi) | `item.get("error") == 'AC-E001'` | KHÔNG QR | KHÔNG (chỉ echo `name` + "Không tìm thấy tài sản") | `label-error` (`:1085-1093`) |
| 2 | **Asset OK, qr_url hợp lệ** | KHÔNG `error` ∧ `qr_url.strip()` non-rỗng | `_qr_svg_inline(qr_url)` SVG + `data-qr-url=/a/<token>` | ĐỦ 5 field (D3/D13) | block thường |
| 3 | **Asset OK, qr_url RỖNG/whitespace** (D20 MỚI) | KHÔNG `error` ∧ `qr_url.strip() == ''` | **KHÔNG QR** — ô-QR-lỗi `.qr.qr-error`/`.err` VI `Không tạo được mã QR` (KHÔNG `<svg>`, KHÔNG `data-qr-url` rỗng) | **ĐỦ 5 field** (asset có data) | block-có-field + ô-QR-lỗi |

**Impl (1 guard render-tier, `_label_block` `:1094`):**
```python
# TRƯỚC (defense CHẾT — junk-QR rỗng):
qr_url = item.get("qr_url") or ""
qr_svg = _qr_svg_inline(qr_url)               # pyqrcode.create('') KHÔNG raise → QR rỗng
# SAU (D20 — guard rỗng-sau-strip TRƯỚC create):
qr_url = (item.get("qr_url") or "").strip()   # whitespace ≡ rỗng
if not qr_url:                                 # asset OK nhưng qr_url drift (BR-00-28 build-tier hở)
    qr_cell = '<div class="qr qr-error"><div class="line err">Không tạo được mã QR</div></div>'
else:
    qr_cell = f'<div class="qr" data-qr-url="{_esc(qr_url)}">{_qr_svg_inline(qr_url)}</div>'
# khối return nhánh KHÔNG-error: nhúng {qr_cell} thay khối .qr cứng; {lines} (5 field) GIỮ NGUYÊN
```

| Quy tắc | Lý do |
|---|---|
| Guard `.strip()` TRƯỚC, KHÔNG-gọi `_qr_svg_inline` khi rỗng | `pyqrcode.create()` KHÔNG BAO GIỜ nhận `''`/`'   '`; whitespace ≡ rỗng (parity resolve `_normalize_qr_token` strip) |
| Reuse class `.err`(`:1164`) + `.qr-error` TRONG `.qr`(=`qr_mm` preset) | layout 5-field KHÔNG xô, tem KHÔNG tràn khổ; KHÔNG thêm preset/`@page`; KHÔNG đụng `_label_pdf_options` |
| 5 field chữ `{lines}` VẪN render (KHÁC AC-E001) | asset có data thật — chỉ QR hỏng; AC-E001 = asset∄ nên ẩn field |
| `_qr_svg_inline` chữ-ký + body BẤT ĐỘNG | chỉ KHÔNG-gọi khi rỗng — KHÔNG sửa helper (no-regress đường QR hợp-lệ) |
| Invariant N→N trang GIỮ (§D7) | 1 asset qr_url-rỗng = 1 block `.label` = 1 trang; KHÔNG raise toàn-call (`_ERR_LABEL_RENDER`); batch `[ok, rỗng, ok]`→`pypdf.PdfReader.pages==3` |
| KHÔNG đụng `build_asset_label_data(_batch)`/`_build_qr_url`/gen/rotate/scan/resolve | BR-00-28 build-tier bất động; D20 chỉ thêm lưới-an-toàn render-tier (defense-in-depth) |
| FE re-verify (KHÔNG đổi hành vi) | `AssetQrLabel.vue:73` guard CÒN RĂNG — revert-proof vitest; parity nhãn VI on-screen ≡ PDF |

> **Đo (RED→GREEN, `bench run-tests test_imm00` fresh-import):** `_label_block({"asset_code":"A-1","asset_name":"X","qr_url":""}, "tem-60x100", True)` → HTML CHỨA `Không tạo được mã QR` ∧ `"<svg" not in html` ∧ `"A-1" in html` (trước fix: chứa `<svg>` QR-rác). `render_asset_labels_pdf([a_ok, a_empty_qr, a_ok2])` → `len(pypdf.PdfReader(BytesIO(pdf)).pages)==3` ∧ trang[1] `extract_text()` chứa `Không tạo được mã QR` ∧ KHÔNG `<svg>`-marker ∧ MediaBox portrait đúng khổ (`width<height`, `height/width≈100/60` tol ±2%). `pyqrcode.create` spy 0-call cho `''`/`'   '`. Test §III.6.k-LABELQREMPTY (`07`). No-regress: AC-E001 + đường QR-hợp-lệ + §D2/D3/D7/D13/D17/D19 GIỮ XANH.

##### II.1.8b-LABELRL — Rate-limit `mark_label_printed` (write-audit-amplification) + `get_asset_label_data_batch` (read) (Vòng 14 — BR-00-45 / BR-00-46 / FR-00-96 / FR-00-97) — **NEW (Self-Correction BR-00-29 mục 6 / BR-00-38 mục 8, mirror rotate)**

> **Đề mục Vòng 14 (hardening/security).** Áp `@rate_limit` lên 2 endpoint nhãn còn hở: `mark_label_printed` (POST GHI **2×N record/call** = N ALE `label_printed` + N IMM Audit Trail → write-audit-amplification) + `get_asset_label_data_batch` (GET ĐỌC N asset/call). BR-00-29 mục 6 cố tình miễn nhóm in-nhãn; BR-00-38 đã carve-out rotate nhưng chưa đụng 2 endpoint này → đóng bất đối xứng (PDF đã throttle nhưng mark — bề-mặt tốn-kém hơn per-call — vẫn unthrottled). Thuần thêm 2 decorator + 2 hằng + test — **KHÔNG** cap/field/DocType/patch mới; `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`; FE KHÔNG đổi (429→`RATE_LIMITED`+VI ĐÃ CÓ từ FR-00-87/88). Ngưỡng + lý do chốt: [`05_API_Specification.md`](./05_API_Specification.md) §I.7c + [`02_Analysis_Design.md`](./02_Analysis_Design.md) BR-00-45/46 + [ADR-IMM00-LABEL-PDF §D18](./ADR-IMM00-LABEL-PDF.md).

```python
@frappe.whitelist(methods=["POST"])
@rate_limit(limit=AC_LABEL_MARK_RATE_LIMIT, seconds=60, ip_based=True)   # SÁT def — 429 TRƯỚC rbac
def mark_label_printed(assets=None): ...

@frappe.whitelist()
@rate_limit(limit=AC_LABEL_BATCH_RATE_LIMIT, seconds=60, ip_based=True)  # SÁT def — 429 TRƯỚC rbac
def get_asset_label_data_batch(assets=None): ...
```

| Quy tắc | Lý do |
|---|---|
| Hằng `AC_LABEL_MARK_RATE_LIMIT = 10` + `AC_LABEL_BATCH_RATE_LIMIT = 20` (khối hằng đầu `api/imm00.py`, cạnh `AC_LABEL_PDF_RATE_LIMIT`), `seconds=60`, `ip_based=True` | 1 chỗ chỉnh, KHÔNG literal `10`/`20` rải rác; comment lý do (write-audit-amplification vs read). **KHÔNG tái dùng** resolve(30)/regen(10)/pdf(20) — 2 hằng RIÊNG (TÁCH BIỆT ngữ-nghĩa kể cả batch trùng giá-trị pdf). |
| `AC_LABEL_MARK_RATE_LIMIT ≤ AC_QR_REGEN_RATE_LIMIT (=10)` | mark = GHI write-amplify (2×N record ALE+audit) cùng họ rotate-asymmetry-logic → ngưỡng THẤP. 10 call/60s × tới 200 asset/call = dư cho in-thực-tế hợp lệ. |
| `AC_LABEL_BATCH_RATE_LIMIT (=20) > AC_LABEL_MARK_RATE_LIMIT` | batch read-only (0 side-effect) → ngưỡng CAO hơn mark, song song pdf=20 (FE preview-rồi-mark → batch nhiều call hơn mark). |
| `@rate_limit` bọc NGOÀI thân hàm → 429 **TRƯỚC** `rbac.require("asset.print")` | frappe tăng counter rồi `frappe.throw(RateLimitExceededError)` trước khi gọi `fn` → no-leak (0 byte build/đọc). Layout: `@frappe.whitelist(...)` (trên) → `@rate_limit(...)` (SÁT `def`). |
| Bucket RIÊNG (cache key gồm `frappe.form_dict.cmd`) | `rl:…mark_label_printed:<ip>` và `rl:…get_asset_label_data_batch:<ip>` TÁCH BIỆT counter resolve/scan/regen/pdf — vượt mark KHÔNG bóp batch/pdf. |
| **`mark_label_printed` vượt → 0 side-effect:** **0 ALE `label_printed` + 0 IMM Audit Trail** ở call bị 429 | chặn trước thân hàm ⟹ `emit_label_printed`+`frappe.db.commit()` KHÔNG chạm — đồng nhất no-side-effect 404/403. Đo: COUNT 2 bảng KHÔNG tăng (trước+sau trip). |
| **`get_asset_label_data_batch` vượt → 0 byte payload** | `build_asset_label_data_batch` + IN-query enrich KHÔNG chạy. |
| Vượt → `frappe.RateLimitExceededError` (HTTP **429**), body generic | no-leak parity 404/403; KHÔNG `name`/`asset_code`/số-record/lý-do. |
| Đếm MỌI call kể cả 404/403 | counter tăng TRƯỚC thân hàm → dò asset∄ (mark→404) / ngoài-scope (403) VẪN bị tính → chống grind. |
| `get_asset_label_data` (single) GIỮ unthrottled | 1 record/call, low-amplify → least-surprise preview-từng-tem; CHỈ endpoint nhãn còn miễn ([BACKLOG] hằng RIÊNG nếu đo cần). |
| Test/CLI bypass có chủ đích | `rate_limit` wrapper `if not frappe.request: return fn(...)` → toàn bộ test nhãn QR hiện có (gọi trực tiếp, KHÔNG set `frappe.local.request`) KHÔNG trip → `TestLabelPdfPipeline`/`TestLabelCoerceAssets`/`TestMarkLabelPrinted`/batch suite + 288+ `test_imm00` GIỮ GREEN. |
| Decorator-presence + constant-value guard | introspection assert 2 endpoint mang `@rate_limit` + `AC_LABEL_MARK_RATE_LIMIT==10` ∧ `AC_LABEL_BATCH_RATE_LIMIT==20`; **`test_write_endpoints_not_rate_limited` ĐẢO** (xoá 2 endpoint khỏi list miễn, chỉ còn `get_asset_label_data` single; assert 2 endpoint kia NAY có decorator). Chống tái-gỡ âm thầm. |

**Test 429 (HTTP context):** class test MỚI `TestLabelMarkBatchRateLimit` (mirror `TestQrRegenerateRateLimit`) set `frappe.local.request` truthy + `frappe.local.request_ip` (per-test-uniq) + `frappe.form_dict.cmd` (cache key cần `cmd`), dội >10 mark → call #11 raise `RateLimitExceededError` (+COUNT ALE/audit KHÔNG tăng ở #11); >20 batch → #21 429; ≤ngưỡng → vẫn 200/`_ok`. Teardown PHẢI xoá `rl:*` cache (hoặc dùng IP/cmd duy nhất mỗi test). Xem [`07_Testing_QA.md`](./07_Testing_QA.md) §III.6.i-LABELRL.

> **Import:** `from frappe.rate_limiter import rate_limit` ĐÃ có sẵn (Vòng 12 B, line top-of-file). 2 hằng MỚI thêm vào khối hằng đầu `api/imm00.py` cạnh `AC_LABEL_PDF_RATE_LIMIT`. KHÔNG đụng thân hàm/thứ-tự-gate/coerce/audit-logic của 2 endpoint (chỉ THÊM bậc-0 decorator).

#### II.1.8c — A6: Thông tin thiết bị mobile-first khi quét (`get_asset_scan_info`) — ADR-001 V7

> **Đề mục A6 (V7) — Self-Correction của A2.** A2 redirect màn quét sang `AssetDetail` (admin 926 dòng). A6 đổi đích sang màn info mobile-first MỚI + endpoint payload riêng. Envelope chi tiết ở [`05_API_Specification.md`](./05_API_Specification.md) §III.1 `get_asset_scan_info`. Vị trí code: **`api/imm00.py` + `services/imm00.py`** (cùng nhà `resolve_qr_token`). **KHÔNG cap/field/DocType mới** — tái dùng `asset.read` + `AC Asset.qr_token`/`next_pm_date`/`last_pm_date`.

**Import delta `api/imm00.py`** (thêm vào block `from assetcore.services.imm00 import (...)`): `build_asset_scan_info`. `rbac`, `assert_vendor_can_access`, `_ok`/`_err` đã import sẵn.

**Endpoint (`api/imm00.py`):**
```python
@frappe.whitelist()
@rate_limit(limit=AC_QR_RESOLVE_RATE_LIMIT, seconds=60, ip_based=True)  # Vòng 12 B — 429 TRƯỚC RBAC (BR-00-29, §II.1.8a-RL)
def get_asset_scan_info(token: str = "", name: str = ""):
    rbac.require("asset.read")                                  # 403 nếu thiếu cap — TRƯỚC mọi DB read
    asset_name = name
    if token:                                                   # luồng quét QR → resolve token→name
        asset_name = frappe.db.get_value("AC Asset", {"qr_token": token}, "name") or ""
    if not asset_name or not frappe.db.exists("AC Asset", asset_name):
        return _err(_("Không tìm thấy thiết bị"), 404)          # leak-safe: token sai = name sai = 404
    assert_vendor_can_access("AC Asset", asset_name)            # 403 IDOR — vendor ngoài scope
    return _ok(build_asset_scan_info(asset_name))
```

**Service (`services/imm00.py`) — `build_asset_scan_info(asset_name: str) -> dict` (READ-ONLY):**
- 1 `frappe.db.get_value("AC Asset", asset_name, [...], as_dict=True)` lấy: `name, asset_code, asset_name, manufacturer_sn, lifecycle_status, device_model, location, next_pm_date, next_calibration_date`. **`manufacturer_sn` (Số serial NSX) THÊM vào CÙNG fields-list này (Vòng 37 / FR-00-103, §II.1.8d-SCANSN — KHÔNG round-trip riêng).** **Hai field Date (`next_pm_date`/`next_calibration_date`) trả `datetime.date` object thô từ DB → PHẢI chuẩn hoá qua `_date_str_or_none` → `str\|None` (`'YYYY-MM-DD'`/`None`) trong dict trả về (Vòng 11 / FR-00-86, §II.1.8d-PMDATESTR).**
- Enrich `device_model_name` (1 `get_value` `IMM Device Model.model_name`) + `location_name` (1 `get_value` `AC Location.location_name`).
- `lifecycle_status_label = LIFECYCLE_STATUS_LABEL_VI.get(status, status)` (SSoT VI — xem §III.1c-6 dưới; fallback = mã gốc, KHÔNG để rỗng).
- **Bảo trì gần nhất — 1 truy vấn giới hạn (KHÔNG N+1, KHÔNG load timeline):**
  ```python
  ev = frappe.get_all("Asset Lifecycle Event",
      filters={"asset": asset_name,
               "event_type": ["in", ["pm_completed", "repair_completed", "calibration_passed"]]},
      fields=["event_type", "timestamp"],
      order_by="timestamp desc", limit_page_length=1)
  last_maintenance = None
  if ev:
      last_maintenance = {
          "event_type": ev[0]["event_type"],
          "event_type_label": LIFECYCLE_EVENT_LABEL_VI.get(ev[0]["event_type"], ev[0]["event_type"]),
          "date": str(getdate(ev[0]["timestamp"])),
      }
  ```
- **`manufacturer_sn: str` — SỐ SERIAL NSX (Vòng 37 / A6-hardening, FR-00-103 — parity định danh truy xuất NĐ98 với đường label-PDF D5).** Emit `row.get("manufacturer_sn") or ""` ⇒ str (rỗng/NULL → `''`, KHÔNG None, KHÔNG raw object — đối xứng tuyệt đối `asset_code`/`asset_name`). Định danh truy xuất hợp lệ (D5/NĐ98) để KTV xác nhận đúng thiết bị vật lý TRƯỚC báo hỏng/tạo WO — KHÔNG phải docname/giá/khấu hao. Xem §II.1.8d-SCANSN dưới đây.
- **`next_pm_date: str\|None` — CHUẨN HOÁ QUA `_date_str_or_none` (Vòng 11 / A6-hardening, FR-00-86 — parity với `next_calibration_date`).** Field `AC Asset.next_pm_date` (`fieldtype=Date`) đọc từ `frappe.db.get_value` trả về `datetime.date` object THÔ — KHÔNG được emit thẳng vào payload (FE `formatDate(new Date(d))` cần chuỗi ISO đồng nhất). Payload PHẢI emit `_date_str_or_none(row.get("next_pm_date"))` → `'YYYY-MM-DD'` str (rỗng/NULL → `None`). **Đối xứng HOÀN TOÀN với `next_calibration_date` (đã qua `_date_str_or_none` từ Vòng 28 B).** Xem §II.1.8d-PMDATESTR dưới đây.
- **`pm_overdue: bool` — DERIVE SERVER-SIDE (Vòng 27 B / A6-hardening, BR-00-36).** Field thứ 9 thêm vào payload (sau `next_pm_date`/`recent_maintenance`). Cờ "Quá hạn bảo trì" tính 100% ở BE — xem block riêng §II.1.8c-PMOVERDUE dưới đây. **KHÔNG đổi 8 field hiện có.** **INVARIANT (KHÔNG hồi quy):** cờ `pm_overdue` derive từ giá trị RAW `row.get("next_pm_date")` (date object) — TÍNH TRƯỚC, ĐỘC LẬP với việc normalize string ở key `next_pm_date` của dict trả về. KHÔNG truyền chuỗi đã `_date_str_or_none` vào `_is_pm_overdue` (cờ vẫn so `getdate(raw) < getdate(nowdate())`, vẫn exempt `BLOCKED_FOR_WO`).
- **`next_calibration_date: str\|None` + `calibration_overdue: bool` — DERIVE SERVER-SIDE (Vòng 28 B / A6-hardening, BR-00-37 — chiều HIỆU CHUẨN).** ĐÚNG 2 field thứ 10–11 thêm vào payload (sau `pm_overdue`). `next_calibration_date` đọc field AC Asset **đã có** (`ac_asset.json:453`, chỉ thêm vào fields-list của `db.get_value`); cờ "Quá hạn hiệu chuẩn" tính 100% ở BE qua helper `_is_calibration_overdue` (mirror `_is_pm_overdue`) — xem block riêng §II.1.8e-CALOVERDUE dưới đây. **KHÔNG đổi 9 field FR-00-85.**
- Trả **whitelist tường minh** (chỉ các field A6) — KHÔNG `as_dict()` toàn doc rồi pop. **KHÔNG** trả `gross_purchase_amount`, `current_book_value`, `accumulated_depreciation`, audit chain, `supplier`/internal code, chi tiết `byt_reg_no`.
- **KHÔNG emit lifecycle/audit, KHÔNG gọi `ensure_asset_qr_token`** (read-only — đồng nhất quyết định A2/D4: mỗi lần quét KHÔNG sinh record).

| Quy tắc A6 | Lý do |
|---|---|
| Gate `rbac.require("asset.read")` TRƯỚC resolve token | guest không phân biệt được token tồn tại hay không (403 trước cả 404) |
| token sai/định-dạng-lạ và name sai đều → **404 generic** | leak-safe — KHÔNG phân biệt sai-định-dạng vs không-tồn-tại, KHÔNG 500 |
| `assert_vendor_can_access` SAU khi có name | IDOR — vendor resolve token asset ngoài scope → 403, KHÔNG leak |
| `lifecycle_status_label` từ SSoT VI, KHÔNG ghép chuỗi tại view | KHÔNG leak mã EN thô ra UI; 1 nguồn nhãn cho mọi surface |
| `last_maintenance`/`recent_maintenance` = ALE `ORDER BY timestamp DESC LIMIT 1` (filtered event_type) | bảo trì gần nhất, KHÔNG load toàn timeline (chống N+1) |
| `next_pm_date` đọc field denormalized trên `AC Asset`, chuẩn hoá qua `_date_str_or_none` → `str\|None` | KHÔNG truy PM Schedule/Work Order (đã denormalize ở IMM-08); shape `'YYYY-MM-DD'`/`None` đối xứng `next_calibration_date` (Vòng 11 / FR-00-86 — xem §II.1.8d-PMDATESTR) |
| `pm_overdue` derive SERVER-SIDE (nowdate timezone-safe) | SSoT quá-hạn ở BE; FE KHÔNG so ngày bằng client clock (chống lệch timezone máy quét vs server) |
| `next_calibration_date` đọc field denormalized trên `AC Asset` (đã có) | KHÔNG truy Calibration Schedule/Work Order (đã denormalize ở IMM-11) |
| `calibration_overdue` derive SERVER-SIDE (nowdate timezone-safe) | SSoT quá-hạn hiệu chuẩn ở BE; FE KHÔNG so ngày client (Vòng 28 B / BR-00-37) |
| READ-ONLY — KHÔNG emit event/audit | chống spam audit chain mỗi lần quét (ADR D4) |

> **getdate/nowdate import:** `from frappe.utils import getdate, nowdate` — **đã có sẵn** ở `services/imm00.py:10` (KHÔNG cần thêm import; dùng lại để giữ timezone-safe).

##### II.1.8c-PMOVERDUE — A6-hardening (Vòng 27 B): cờ `pm_overdue` server-side — BR-00-36

> **Đề mục Vòng 27 B (hardening / compliance signal).** Màn THÔNG TIN thiết bị khi quét QR phải báo trực quan **PM quá hạn** cho kỹ thuật viên tại hiện trường. Quyết định kiến trúc: **derive 100% ở BE** (timezone-safe), payload thêm **DUY NHẤT 1 field** `pm_overdue: bool`. **KHÔNG endpoint/cap/schema/DocType mới** — `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`; KHÔNG đổi 8 field payload hiện có (`name, asset_code, asset_name, lifecycle_status, device_model_name, location_name, next_pm_date, recent_maintenance`).

**Vì sao BE là SSoT (KHÔNG để FE so ngày):** thiết bị quét bằng camera điện thoại của KTV/khách — múi giờ + đồng hồ máy client KHÔNG đáng tin (có thể lệch ngày). So sánh `next_pm_date < hôm-nay` bằng `Date()` của trình duyệt → cùng 1 thiết bị có thể "quá hạn" trên máy này, "chưa" trên máy kia. Vì vậy BE chốt cờ bằng `nowdate()` (giờ server, đồng nhất NĐ98 audit) → FE **chỉ render**, TUYỆT ĐỐI KHÔNG tự so ngày.

**Định nghĩa (bất biến BR-00-36):**

```
pm_overdue == True  ⟺  next_pm_date không rỗng (NOT NULL/"")
                       ∧ getdate(next_pm_date) < getdate(nowdate())     # STRICT < (hôm nay CHƯA quá hạn)
                       ∧ lifecycle_status ∉ {Out of Service, Decommissioned}   # = AssetStatus.BLOCKED_FOR_WO (ngừng dùng vĩnh viễn)
mọi nhánh khác  →  False
```

| Nhánh | next_pm_date | so ngày | lifecycle_status | pm_overdue |
|---|---|---|---|---|
| Quá hạn thật | `2026-05-01` | `< nowdate()` | `Active`/`Commissioned`/`Under …` | **True** |
| NULL / rỗng | `None` / `""` | — | bất kỳ | False |
| Hôm nay | `= nowdate()` | KHÔNG `<` (strict) | bất kỳ | False |
| Tương lai | `> nowdate()` | KHÔNG `<` | bất kỳ | False |
| Ngừng dùng | `< nowdate()` | `<` | `Out of Service` | False |
| Ngừng dùng | `< nowdate()` | `<` | `Decommissioned` | False |

> **"ngừng dùng vĩnh viễn" = `AssetStatus.BLOCKED_FOR_WO` = `("Out of Service", "Decommissioned")`** (SSoT `services/shared/constants.py:98`). KHÔNG có status "Retired" riêng trong enum AssetCore — acceptance "retired/decommissioned/ngừng-vĩnh-viễn" map về 2 mã canonical này. Asset ở các trạng thái này KHÔNG còn phải bảo trì → cờ quá-hạn gây nhiễu (false alarm) → ÉP False. (Asset `Under Maintenance`/`Under Repair`/`Calibrating`/`Out of Service`… — chỉ `Out of Service`+`Decommissioned` bị loại; tạm-ngừng-sử-dụng đã `next_pm_date=None` qua BR-00-04 nên rơi vào nhánh NULL→False.)

**Snippet derive (trong `build_asset_scan_info`, SAU khi đã có `row`, trước `return`):**

```python
from assetcore.services.shared.constants import AssetStatus   # AssetStatus.BLOCKED_FOR_WO

def _is_pm_overdue(next_pm_date, lifecycle_status: str) -> bool:
    """Cờ PM quá hạn — DERIVE SERVER-SIDE (timezone-safe, BR-00-36 / Vòng 27 B).

    True ⟺ next_pm_date không rỗng ∧ getdate(next_pm_date) < getdate(nowdate())
            ∧ lifecycle_status ∉ AssetStatus.BLOCKED_FOR_WO.
    Mọi nhánh khác (NULL, hôm-nay/tương-lai, ngừng-dùng) → False. SSoT quá-hạn ở BE;
    FE CHỈ render cờ — KHÔNG so ngày bằng client clock (chống lệch timezone).
    """
    if not next_pm_date:
        return False
    if lifecycle_status in AssetStatus.BLOCKED_FOR_WO:
        return False
    return getdate(next_pm_date) < getdate(nowdate())   # strict <: hôm nay CHƯA quá hạn
```

Trong payload `build_asset_scan_info`:
```python
    return {
        # … 8 field hiện có giữ NGUYÊN …
        "pm_overdue": _is_pm_overdue(row.get("next_pm_date"), row.get("lifecycle_status") or ""),
    }
```

| Quy tắc | Lý do |
|---|---|
| Dùng `getdate(nowdate())` (KHÔNG `datetime.now()`, KHÔNG client date) | nowdate = ngày theo timezone server (NĐ98 audit dùng cùng mốc); timezone-safe |
| STRICT `<` (KHÔNG `<=`) | đồng nhất precedent overdue trong module (`services/imm00.py:1227` "due == ref → CHƯA quá hạn") |
| Loại `BLOCKED_FOR_WO` bằng CONSTANT (KHÔNG literal) | chống status-string drift; SSoT enum 1 chỗ |
| Guard `asset_name` rỗng vẫn trả `None` (KHÔNG đổi) | hành vi cũ giữ nguyên — `pm_overdue` chỉ tồn tại khi có payload |
| READ-ONLY — KHÔNG emit event/audit khi đọc cờ | đồng nhất A2/A6/D4: quét KHÔNG sinh record |

**DoD BE (Vòng 27 B):** `bench --site miyano run-tests test_imm00` GREEN (baseline `TestAssetScanInfo` + class mới `pm_overdue`); `bench migrate` exit 0 (KHÔNG schema/patch); `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. Test xem 07 §III.6.a-PMOVERDUE.

##### II.1.8d-PMDATESTR — A6-hardening (Vòng 11): chuẩn hoá `next_pm_date` → `str\|None` — FR-00-86 (parity)

> **Đề mục Vòng 11 (Self-Correction / parity bug).** Khi thêm `next_calibration_date` (Vòng 28 B) ta đưa nó qua helper `_date_str_or_none` → `'YYYY-MM-DD'` str. Nhưng `next_pm_date` (Vòng 27 B) vẫn emit `row.get("next_pm_date") or None` ⟹ trả **`datetime.date` object THÔ** (vì `frappe.db.get_value` trên `fieldtype=Date` trả `date`, KHÔNG str). **Bất đối xứng này là LỖI THIẾT KẾ GỐC** (spec Vòng 27 B không yêu cầu normalize, Vòng 28 B lại yêu cầu) → hai field cùng bản chất (denormalized Date trên AC Asset) lại có shape khác nhau trong CÙNG payload. **Quyết định: chuẩn hoá `next_pm_date` qua CÙNG helper `_date_str_or_none`** để đối xứng hoàn toàn. **KHÔNG endpoint/cap/schema/DocType/field/enum/patch mới**; `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`; whitelist payload (9 FR-00-85 + `next_calibration_date` + `calibration_overdue` + `available_actions`) KHÔNG đổi — CHỈ đổi **kiểu giá trị** của 1 key đã có.

> **Vì sao parity quan trọng:** FE `AssetScanInfoView.scheduleLabel('next_pm_date')` gọi `formatDate(v)` = `new Date(v)`. Với chuỗi ISO `'2026-07-18'` → parse ổn định; với `date` object serialize-qua-JSON-RPC của Frappe có thể ra `'2026-07-18 00:00:00'` hoặc dạng khác → rủi ro `Invalid Date` / hiển thị lệch. `next_calibration_date` đã an toàn nhờ normalize → `next_pm_date` PHẢI cùng chuẩn.

**Định nghĩa (bất biến FR-00-86, parity):**

```
next_pm_date (trong payload)  ==  _date_str_or_none(row["next_pm_date"])
    • row["next_pm_date"] rỗng/NULL                → None
    • row["next_pm_date"] có giá trị (date object)  → getdate(...).strftime("%Y-%m-%d")  # 'YYYY-MM-DD'
```

| Nhánh | row["next_pm_date"] | payload `next_pm_date` |
|---|---|---|
| Có lịch quá khứ (`add_days(nowdate(), -1)`) | `date(...)` | `'YYYY-MM-DD'` str (== `getdate(...).strftime('%Y-%m-%d')`) |
| Có lịch tương lai/hôm nay | `date(...)` | `'YYYY-MM-DD'` str |
| Chưa lên lịch | `None`/`""` | `None` |

**Delta code (`build_asset_scan_info`, 1 dòng — đổi GIÁ TRỊ key đã có):**

```python
# TRƯỚC (Vòng 27 B — emit date object thô, BẤT đối xứng):
"next_pm_date": row.get("next_pm_date") or None,
# SAU (Vòng 11 — chuẩn hoá str|None qua CÙNG helper như next_calibration_date):
"next_pm_date": _date_str_or_none(row.get("next_pm_date")),
```

**INVARIANT pm_overdue KHÔNG hồi quy (BẮT BUỘC):** cờ `pm_overdue` derive qua `_is_pm_overdue(row.get("next_pm_date"), row.get("lifecycle_status"))` đọc **giá trị RAW từ `row`** (date object) — TÍNH HOÀN TOÀN ĐỘC LẬP với việc normalize string ở key dict. KHÔNG đổi thứ tự để truyền chuỗi đã-normalize vào `_is_pm_overdue`. Cờ vẫn: past+active→`True`, today/future→`False`, blocked (`BLOCKED_FOR_WO`)→`False`, NULL→`False`. (Cùng quy tắc cho `calibration_overdue` đọc raw `row["next_calibration_date"]` — đã đúng.)

| Quy tắc Vòng 11 | Lý do |
|---|---|
| Dùng LẠI helper `_date_str_or_none` (KHÔNG viết hàm thứ 2) | 1 SSoT chuẩn-hoá-ngày cho payload scan-info; đối xứng PM↔hiệu chuẩn |
| Cờ `pm_overdue` đọc RAW `row[...]`, KHÔNG đọc key dict đã normalize | tránh phụ-thuộc thứ tự + tránh re-parse chuỗi → date thừa; logic overdue bất biến |
| Whitelist + `CAP_SET_VERSION` + schema KHÔNG đổi | thuần đổi kiểu 1 value; KHÔNG breaking shape (FE đã chịu được null/str) |
| READ-ONLY — KHÔNG emit event/audit | đồng nhất A6/D4 |

**DoD BE (Vòng 11):** `bench --site miyano run-tests test_imm00` GREEN (baseline 3 class scan-info `TestAssetScanInfo` / `TestAssetScanInfoPmOverdue` / `TestAssetScanInfoCalibrationOverdue` + assertion mới `next_pm_date` là `str\|None` + giá trị `== getdate(...).strftime('%Y-%m-%d')`); KHÔNG `bench migrate` (zero schema); KHÔNG reload gunicorn; `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. Test xem 07 §III.6.f-PMDATESTR.

##### II.1.8d-SCANSN — A6-hardening (Vòng 37): `manufacturer_sn` (Số serial NSX) vào payload `build_asset_scan_info` — FR-00-103 / BR-00-52 (parity định danh truy xuất NĐ98 với label-PDF D5)

> **Đề mục Vòng 37 (Self-Correction lỗi thiết kế gốc — bất đối xứng định danh truy xuất 2 đường song sinh).** Đường label-PDF `build_asset_label_data` ĐÃ mang `manufacturer_sn` (`services/imm00.py:769-782`, D5) làm định danh truy xuất NĐ98 trên tem in; codebase coi `name/asset_code/manufacturer_sn` là 3 định danh nghiệp vụ hợp lệ (đối lập `qr_token` opaque — `:95`). NHƯNG đường scan-info `build_asset_scan_info` (`:596-625`) — payload màn KTV quét tem point-of-care — KHÔNG trả `manufacturer_sn`. Bất đối xứng CÙNG 1 thiết bị: tem có serial NSX, màn quét (nơi xác nhận đúng máy TRƯỚC khi báo hỏng/yêu cầu PM/CM/hiệu chuẩn) thiếu. **Hệ quả:** 2 máy cùng model dán nhầm/bong tem → KTV không đối chiếu được serial khắc thân máy ⇒ rủi ro báo hỏng/WO nhầm thiết bị vật lý = sai hồ sơ truy xuất NĐ98 (UDI/Serial). **Quyết định: payload thêm DUY NHẤT 1 field `manufacturer_sn: str`.** **KHÔNG endpoint/cap/schema/DocType/field/enum/patch mới** — `manufacturer_sn` là field AC Asset **đã có** (`ac_asset.json:296`, `fieldtype=Data`), CHỈ thêm vào fields-list của `frappe.db.get_value` + dict trả về; `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`; KHÔNG đổi các field A6 hiện có. Payload **11→12-field**.

**Định nghĩa (bất biến FR-00-103):**

```
manufacturer_sn (trong payload)  ==  row.get("manufacturer_sn") or ""
    • row["manufacturer_sn"] có giá trị  → str nguyên văn (vd 'SN-12345')
    • row["manufacturer_sn"] rỗng/NULL    → ''  (str — KHÔNG None, KHÔNG raw object)
```

**Delta code (`build_asset_scan_info`, 2 chỗ — 1 cột + 1 key):**

```python
# (1) THÊM "manufacturer_sn" vào CÙNG fields-list của get_value (no extra round-trip / no-N+1):
row = frappe.db.get_value(
    "AC Asset", asset_name,
    ["name", "asset_code", "asset_name", "manufacturer_sn", "lifecycle_status",
     "device_model", "location", "next_pm_date", "next_calibration_date"],
    as_dict=True,
)
# (2) THÊM key vào dict trả về (coalesce '' parity asset_code/asset_name):
"manufacturer_sn": row.get("manufacturer_sn") or "",
```

**INVARIANT KHÔNG hồi quy (BẮT BUỘC):**
- Early-return rỗng-name → `None` (`if not asset_name or not isinstance(asset_name,str): return None`) GIỮ NGUYÊN — payload-key chỉ thêm trong nhánh có-row; KHÔNG query toàn bảng.
- `manufacturer_sn` ⊂ {định danh truy xuất hợp lệ} — payload KHÔNG thêm field tài chính (giá mua/khấu hao/audit chain/supplier/docname); `assert 'qr_token' not in payload` (BR-00-34) GIỮ.
- RBAC `asset.read` / IDOR `assert_vendor_can_access` / rate-limit / read-only no-audit của `get_asset_scan_info` GIỮ NGUYÊN (chỉ làm giàu payload trong nhánh có-row).
- KHÔNG thêm `frappe.db.get_value(..., "manufacturer_sn")` riêng (grep-guard no-N+1).

| Quy tắc Vòng 37 | Lý do |
|---|---|
| `manufacturer_sn` THÊM vào CÙNG get_value (không round-trip riêng) | no-N+1; parity cách `asset_name` được thêm |
| Coalesce `or ""` → str | đối xứng `asset_code`/`asset_name`; FE nhận str ổn định, KHÔNG None/raw-object |
| KHÔNG đụng RBAC/IDOR/rate-limit/no-audit/`CAP_SET_VERSION` | thuần làm giàu payload 1 key; KHÔNG breaking shape (FE additive) |
| Field định danh truy xuất NĐ98 (KHÔNG tài chính/docname) | NĐ98 UDI/Serial — xác nhận đúng thiết bị vật lý; KHÔNG leak field nhạy cảm |
| READ-ONLY — KHÔNG emit event/audit | đồng nhất A6/D4 (chống spam audit chain mỗi lần quét) |

**DoD BE (Vòng 37):** `bench --site miyano run-tests test_imm00` GREEN — class mới `TestScanInfoManufacturerSn`: (1) asset có serial → `payload['manufacturer_sn'] == <giá-trị-thật>` (RED-first: KeyError/absent trước fix); (2) serial rỗng/NULL → `== ''` (KHÔNG None); (3) rỗng-name → `None` no-regress; (4) grep KHÔNG `get_value(..., "manufacturer_sn")` riêng (no-N+1); (5) `'qr_token' not in payload` GIỮ; baseline `TestAssetScanInfo`/PmOverdue/CalibrationOverdue no-regression. KHÔNG `bench migrate` (zero schema); KHÔNG reload gunicorn; `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`. FE serialText: xem 06 §AssetScanInfoView serialText. Test xem 07 §III.6.m-SCANSN. **Verify HTTP/Playwright/quét-QR-thật BLOCKED reload (HARD-STOP USER) → backlog, KHÔNG đánh DONE.**

##### II.1.8e-CALOVERDUE — A6-hardening (Vòng 28 B): cờ `calibration_overdue` + `next_calibration_date` server-side — BR-00-37

> **Đề mục Vòng 28 B (hardening / compliance signal — chiều HIỆU CHUẨN).** Mở rộng CÙNG màn quét QR sang tín hiệu **hiệu chuẩn**. Quyết định kiến trúc: **mirror chính xác** §II.1.8c-PMOVERDUE (derive 100% ở BE, timezone-safe) cho hiệu chuẩn. Payload thêm **ĐÚNG 2 field**: `next_calibration_date: str\|None` + `calibration_overdue: bool`. **KHÔNG endpoint/cap/schema/DocType/field/enum/patch mới** — `next_calibration_date` là field AC Asset **đã có** (`ac_asset.json:453`, `fieldtype=Date`, `read_only`), CHỈ thêm vào fields-list của `frappe.db.get_value` + dict trả về; `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`; KHÔNG đổi 9 field FR-00-85 (`name, asset_code, asset_name, lifecycle_status, device_model_name, location_name, next_pm_date, recent_maintenance, pm_overdue`).

> **DISTINCT với Vòng 27 (non-duplicate guard):** Vòng 27 = chiều PM (`pm_overdue`/`next_pm_date`, nguồn `next_pm_date`); Vòng 28 = chiều HIỆU CHUẨN (`calibration_overdue`/`next_calibration_date`, nguồn `next_calibration_date`). Field + signal khác hẳn; helper `_is_calibration_overdue` SONG SONG `_is_pm_overdue` (KHÔNG tái dùng — nguồn ngày khác). Cùng logic STRICT `<`, cùng loại trừ `BLOCKED_FOR_WO`, cùng `nowdate()`.

**Vì sao BE là SSoT (KHÔNG để FE so ngày):** giống PM — camera điện thoại KTV/khách lệch múi giờ/đồng hồ ⟹ cùng thiết bị "quá hạn hiệu chuẩn" trên máy này, "chưa" trên máy kia nếu FE tự so. BE chốt cờ bằng `nowdate()` (giờ server, đồng nhất NĐ98 audit) → FE **chỉ render**.

**Định nghĩa (bất biến BR-00-37):**

```
calibration_overdue == True  ⟺  next_calibration_date không rỗng (NOT NULL/"")
                                ∧ getdate(next_calibration_date) < getdate(nowdate())   # STRICT < (hôm nay CHƯA quá hạn)
                                ∧ lifecycle_status ∉ {Out of Service, Decommissioned}    # = AssetStatus.BLOCKED_FOR_WO
mọi nhánh khác  →  False
```

| Nhánh | next_calibration_date | so ngày | lifecycle_status | calibration_overdue |
|---|---|---|---|---|
| Quá hạn thật | `2026-05-01` | `< nowdate()` | `Active`/`Commissioned`/`Under …` | **True** |
| NULL / rỗng | `None` / `""` | — | bất kỳ | False |
| Hôm nay | `= nowdate()` | KHÔNG `<` (strict) | bất kỳ | False |
| Tương lai | `> nowdate()` | KHÔNG `<` | bất kỳ | False |
| Ngừng dùng | `< nowdate()` | `<` | `Out of Service` | False |
| Ngừng dùng | `< nowdate()` | `<` | `Decommissioned` | False |

> Cùng quy ước "ngừng dùng vĩnh viễn" = `AssetStatus.BLOCKED_FOR_WO` = `("Out of Service", "Decommissioned")` (SSoT `services/shared/constants.py:98`) như §II.1.8c. Asset `Under Maintenance`/`Under Repair`/`Calibrating` vẫn tính (chỉ 2 mã ngừng-dùng-vĩnh-viễn bị loại).

**Snippet derive (helper SONG SONG `_is_pm_overdue`, cùng file `services/imm00.py`):**

```python
from assetcore.services.shared.constants import AssetStatus   # AssetStatus.BLOCKED_FOR_WO (đã import sẵn ở _is_pm_overdue)

def _is_calibration_overdue(next_calibration_date, lifecycle_status: str) -> bool:
    """Cờ HIỆU CHUẨN quá hạn — DERIVE SERVER-SIDE (timezone-safe, BR-00-37 / Vòng 28 B).

    True ⟺ next_calibration_date không rỗng ∧ getdate(next_calibration_date) < getdate(nowdate())
            ∧ lifecycle_status ∉ AssetStatus.BLOCKED_FOR_WO.
    Mọi nhánh khác (NULL, hôm-nay/tương-lai, ngừng-dùng) → False. SSoT quá-hạn ở BE;
    FE CHỈ render cờ — KHÔNG so ngày bằng client clock. Mirror _is_pm_overdue (chiều hiệu chuẩn).
    """
    if not next_calibration_date:
        return False
    if lifecycle_status in AssetStatus.BLOCKED_FOR_WO:
        return False
    return getdate(next_calibration_date) < getdate(nowdate())   # strict <: hôm nay CHƯA quá hạn
```

**Delta trong `build_asset_scan_info` (2 chỗ):**

1. Thêm `next_calibration_date` vào fields-list `frappe.db.get_value` (hiện: `["name", "asset_code", "asset_name", "lifecycle_status", "device_model", "location", "next_pm_date"]` → thêm `"next_calibration_date"`).
2. Thêm 2 key vào dict trả về (sau `pm_overdue`):
```python
    return {
        # … 9 field FR-00-85 giữ NGUYÊN (… "pm_overdue": _is_pm_overdue(...) ) …
        "next_calibration_date": row.get("next_calibration_date") or None,
        "calibration_overdue": _is_calibration_overdue(
            row.get("next_calibration_date"), row.get("lifecycle_status") or ""
        ),
    }
```

| Quy tắc | Lý do |
|---|---|
| Dùng `getdate(nowdate())` (KHÔNG `datetime.now()`, KHÔNG client date) | timezone-safe; đồng nhất §II.1.8c + NĐ98 audit |
| STRICT `<` (KHÔNG `<=`) | đồng nhất precedent overdue PM (hôm nay CHƯA quá hạn) |
| Loại `BLOCKED_FOR_WO` bằng CONSTANT (KHÔNG literal) | chống status-string drift; SSoT enum 1 chỗ |
| `next_calibration_date` rỗng → `None` (chuẩn hoá `""`→`None`) | parity với `next_pm_date`; FE hiển thị "Chưa lên lịch" |
| Guard `asset_name` rỗng vẫn trả `None` (KHÔNG đổi) | hành vi cũ giữ — 2 field mới chỉ tồn tại khi có payload |
| READ-ONLY — KHÔNG emit event/audit khi đọc cờ | đồng nhất A2/A6/D4: quét KHÔNG sinh record |

**DoD BE (Vòng 28 B):** `bench --site miyano run-tests test_imm00` GREEN (baseline `TestAssetScanInfo` + `TestAssetScanInfoPmOverdue` + class mới `TestAssetScanInfoCalibrationOverdue`, RED-first); `bench migrate` exit 0 (KHÔNG schema/patch — `next_calibration_date` đã tồn tại); `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. Test xem 07 §III.6.b-CALOVERDUE.

##### II.1.8e-SAFEDATE — A6-hardening (Vòng 50): crash-safe `getdate` ở 4 hàm xử-lý-ngày của `build_asset_scan_info` — FR-00-107 / BR-00-56 (degrade graceful ngày drift, bịt HTTP-500 traceback-leak; ADR §D17)

> **Đề mục Vòng 50 (hardening/robustness — Self-Correction lỗi thiết kế gốc).** 4 hàm xử-lý-ngày của `build_asset_scan_info` — `_is_warranty_expired` (`:385`), `_is_pm_overdue` (`:350`), `_is_calibration_overdue` (`:366`), `_date_str_or_none` (`:405`) — gọi `getdate(value)` TRỰC TIẾP sau guard `if not value`. Giả-định ngầm: giá-trị từ `frappe.db.get_value` trên 3 Date col (`warranty_expiry_date`/`next_pm_date`/`next_calibration_date`) luôn `date` hợp lệ HOẶC NULL. **SAI cho dữ-liệu drift** → `getdate('not-a-date')`/`getdate('2020-13-45')` NÉM `frappe.exceptions.ValidationError` → `build_asset_scan_info` raise → endpoint `get_asset_scan_info` **HTTP-500 + traceback-leak** (LL-BE-42). Fix: bọc lời gọi `getdate` (vế giá-trị-từ-DB) trong guard CHỈ-nuốt-parse-error, degrade về `None`/`False`. **BE-only — KHÔNG đổi payload type/key/shape, RBAC, `CAP_SET_VERSION` (GIỮ `v97.c30c69b8974d`); KHÔNG migration/reload.**

**FACT @source (verified 2026-06-12, `bench execute getdate`):**

| Input | `getdate(input)` | Ghi chú |
|---|---|---|
| `'not-a-date'` / `'2020-13-45'` / `'2020-99-99'` / `'garbage'` | **RAISE** `frappe.exceptions.ValidationError` | `"<strong>…</strong> is not a valid date string."` — đây là root crash |
| `''` / `None` | trả **ngày HÔM NAY** (KHÔNG raise) | guard `if not value` đã chặn TRƯỚC ⇒ KHÔNG chạm getdate (no behavior change) |
| `'2020-01-15'` / `date(2020,1,15)` (date-obj) | trả `date` đúng | nhánh hợp-lệ GIỮ |

> ⚠️ **MRO `ValidationError = [ValidationError, Exception, object]` — KHÔNG subclass `ValueError`/`TypeError`** ⇒ `except (ValueError, TypeError)` đơn thuần KHÔNG bắt được (vẫn 500). Guard PHẢI liệt kê `frappe.exceptions.ValidationError` TƯỜNG MINH + `ValueError`/`TypeError` (phòng-thủ input bypass Frappe → Python `datetime`/`str` raise các loại này).

**Vector drift (vì sao Date col chứa chuỗi rác):** `frappe.get_doc(...).insert()` Frappe-validate Date → chặn; NHƯNG **raw SQL** (`UPDATE \`tabAC Asset\` SET warranty_expiry_date='not-a-date'` — MariaDB chấp nhận syntax, verified) / **legacy import bypass-validate** / **migration cũ** ghi được chuỗi rác → `frappe.db.get_value` đọc trả lại chuỗi đó → `getdate` choke.

**Snippet — helper SSoT `_safe_getdate` (khuyến nghị — 1 chỗ, KHÔNG rải `try/except` 4 lần; parity `_str_or_blank`/`_date_str_or_none`):**

```python
import frappe
from frappe.utils import getdate, nowdate


def _safe_getdate(value):
    """getdate() crash-safe — chuỗi ngày dị-dạng (legacy/drift) → None thay vì raise.

    `getdate('not-a-date')` NÉM frappe.exceptions.ValidationError. Date col AC Asset
    có thể chứa chuỗi rác qua raw SQL / legacy import bypass-validate → 1 record xấu
    KHÔNG được làm sập cả màn quét QR (point-of-care). Degrade an toàn: "không-xác-định"
    ⇒ caller coi như None/False (≠ hết hạn/quá hạn, no-false-alarm).
    CHỈ nuốt LỖI PARSE-DATE (ValidationError/ValueError/TypeError) — KHÔNG catch-all
    (no-mask-real-bug: lỗi RBAC/IDOR/DB/logic vẫn propagate).
    """
    try:
        return getdate(value)
    except (frappe.exceptions.ValidationError, ValueError, TypeError):
        return None
```

**Delta 4 helper (vế `getdate(nowdate())` KHÔNG bọc — `nowdate()` luôn ISO hợp lệ; guard `if not value` cũ GIỮ TRƯỚC):**

```python
def _is_warranty_expired(value) -> bool:
    if not value:
        return False
    d = _safe_getdate(value)                 # drift/legacy → None → coi "không-xác-định"
    return bool(d) and d < getdate(nowdate())   # None → False (no-false-alarm)

def _is_pm_overdue(next_pm_date, lifecycle_status) -> bool:
    if not next_pm_date:
        return False
    if (lifecycle_status or "") in _PM_OVERDUE_EXEMPT_STATUSES:
        return False
    d = _safe_getdate(next_pm_date)
    return bool(d) and d < getdate(nowdate())

# _is_calibration_overdue: tương tự _is_pm_overdue (chiều hiệu chuẩn)

def _date_str_or_none(value) -> str | None:
    if not value:
        return None
    d = _safe_getdate(value)                 # drift → None (KHÔNG leak verbatim/crash)
    return d.strftime("%Y-%m-%d") if d else None
```

| Quy tắc | Lý do |
|---|---|
| Guard CHỈ `frappe.exceptions.ValidationError` + `ValueError` + `TypeError` | `getdate` ném ValidationError (KHÔNG subclass ValueError — F20); ValueError/TypeError phòng-thủ input bypass Frappe. KHÔNG `except Exception`/`except:` trần (no-mask-real-bug — RBAC/IDOR/DB/logic vẫn raise) |
| 1 helper SSoT `_safe_getdate` (KHÔNG rải 4 `try/except`) | parity `_str_or_blank`/`_date_str_or_none`; sửa 1 chỗ, test 1 chỗ |
| Bọc CHỈ vế giá-trị-từ-DB, KHÔNG bọc `getdate(nowdate())` | `nowdate()` luôn trả ISO hợp lệ — KHÔNG cần guard (tránh nuốt nhầm) |
| Guard `if not value` cũ GIỮ TRƯỚC `_safe_getdate` | rỗng/None KHÔNG chạm getdate (no-regress; `''`/None → `False`/`None` như cũ) |
| `build_asset_scan_info` GIỮ cấu-trúc dict-build (degrade field-độc-lập) | 1 field-ngày drift → CHỈ field đó về `None`/`False`, 13 field còn lại GIỮ; KHÔNG `try/except` quanh cả dict (sẽ nuốt nhầm field khác) |
| Comment giải-thích degrade-an-toàn (drift/legacy) tại source | red-flag "catch nuốt im lặng" → comment lý do nghiệp vụ bắt buộc |

**DoD BE (Vòng 50):** `bench --site miyano run-tests --module assetcore.tests.imm00.test_imm00` GREEN (fresh-import, KHÔNG reload — service `.py`, test import trực tiếp; KHÁC `api/imm00.py` reload-gated) gồm BE-WAR-EDGE-1..6 RED-first: (1) `_is_warranty_expired('not-a-date'/'2020-13-45')`→`False` no-raise; (2) `_is_pm_overdue('garbage',None)`+`_is_calibration_overdue('2020-99-99',None)`→`False` no-raise; (3) `_date_str_or_none('not-a-date')`→`None` no-raise; (4) **integration** `build_asset_scan_info` asset 1-field-ngày-drift→no-raise+payload 16-key+field-lỗi degrade+13 field GIỮ+tài-chính∩keys=∅ (inject drift qua `frappe.db.sql UPDATE` raw / monkeypatch `get_value`); (5) no-regress date-obj/ISO/None/'' + `TestWarrantyExpiredHelper` BE-WAR-1..5 + `TestWarrantyInScanInfo` BE-WAR-6..8 byte-for-byte; (6) no-mask grep KHÔNG catch-all + comment tồn tại. `CAP_SET_VERSION` GIỮ `v97.c30c69b8974d`; KHÔNG migration/reload. Test xem 07 §III.6.q-SAFEDATE.

##### II.1.8f — D2: `available_actions` = capability ∩ lifecycle + reason VI non-empty (`_build_available_actions`) — ADR §D1/D2/D9 / BR-00-41 / FR-00-92 — **REASON-NON-EMPTY (factory vòng 7, Self-Correction D2)**

> **Đề mục factory vòng 7 (2026-06-11 — scan-action / available_actions reason-when-disabled).** `get_asset_scan_info` (A6) emit field `available_actions: list[dict]` (4 CTA màn quét QR — ADR §D1/D2) derive 100% SERVER-SIDE qua `_build_available_actions(status)`. **Lỗi thiết kế gốc D2** (đặc tả `reason = lifecycle_reason or capability_reason`) hở khi `lifecycle_status` rỗng/lạ + user có cap → `reason=""` mà `enabled=False`. Fix = thêm **bậc-3 fallback** hằng VI `_LIFECYCLE_REASON_UNKNOWN`. **KHÔNG endpoint/cap/schema/DocType/field/enum/patch mới**; `CAP_SET_VERSION` GIỮ; shape `{key,label,route,enabled,reason}` không đổi.

**SSoT 3 hàm (services/imm00.py — đã tồn tại từ Vòng QR-SCAN-ACTION):**

| Hàm | Vai trò | Vị trí |
|---|---|---|
| `_scan_action_specs() -> tuple[dict,…]` | SSoT 4 spec `{key, label VI, route-name, capability}` (nhãn VI literal SSoT BE) | `services/imm00.py:465` |
| `_lifecycle_allows(status, key) -> bool` | 1 predicate: status có cho phép action không. Safe-default **False** cho status rỗng/lạ (KHÔNG KeyError). Out of Service → CHỈ `report_failure`+`request_cm`; Decommissioned/Draft → False; operational (Active/Commissioned/Under Maintenance/Under Repair/Calibrating) → True | `services/imm00.py:475` |
| `_lifecycle_reason(status, key) -> str` | VI giải thích lifecycle chặn. Map 3 nhóm; **rỗng/lạ → `""`** (KHÔNG bịa nhãn — fallback ráp ở caller). **KHÔNG đổi** (D9 không đụng hàm này) | `services/imm00.py:490` |
| `_build_available_actions(status) -> list[dict]` | Lặp specs → derive `enabled`+`reason`. **Điểm sửa D9 DUY NHẤT** | `services/imm00.py:511` |

**Hằng reason VI (literal SSoT BE — services/imm00.py:457-462, +1 hằng MỚI D9):**

```python
_LIFECYCLE_REASON_DECOMMISSIONED = "Thiết bị đã thanh lý"
_LIFECYCLE_REASON_OUT_OF_SERVICE = (
    "Thiết bị đang ngừng hoạt động — chỉ cho phép báo hỏng / yêu cầu sửa chữa"
)
_LIFECYCLE_REASON_DRAFT = "Thiết bị chưa đưa vào vận hành"
_CAPABILITY_REASON = "Bạn không có quyền thực hiện thao tác này"
# ── NEW (D9 / BR-00-41) — fallback bậc-3 cho status rỗng/lạ + user CÓ cap ──
_LIFECYCLE_REASON_UNKNOWN = "Thiết bị không ở trạng thái cho phép thao tác này"
```

**Derive reason 3 bậc (trong `_build_available_actions`, CHỈ khi `enabled=False`) — DELTA D9:**

```python
enabled = bool(has_cap and lifecycle_ok)
if enabled:
    reason = ""
else:
    # D9: 3 bậc — lifecycle (3 nhóm) > capability (thiếu cap) > unknown (rỗng/lạ + có cap).
    # Bịt lỗ disabled-không-lý-do: status rỗng/lạ + has_cap → bậc 1 & 2 rỗng → bậc 3.
    reason = (
        _lifecycle_reason(status, key)              # bậc 1
        or ("" if has_cap else _CAPABILITY_REASON)  # bậc 2
        or _LIFECYCLE_REASON_UNKNOWN                 # bậc 3 (NEW)
    )
```

> **DELTA chính xác:** trước D9 nhánh `else` là `reason = _lifecycle_reason(...) or ("" if has_cap else _CAPABILITY_REASON)`. D9 THÊM **đúng 1** ` or _LIFECYCLE_REASON_UNKNOWN` ở cuối + **1 hằng**. KHÔNG đụng `_lifecycle_reason`/`_lifecycle_allows`/`_scan_action_specs`/loop/append/shape.

| Quy tắc | Lý do |
|---|---|
| Bậc 3 đặt ở **caller** (`_build_available_actions`), KHÔNG trong `_lifecycle_reason` | `_lifecycle_reason` không biết về capability; giữ contract trả `""` khi không-khớp-nhóm. Ráp 3 bậc 1 chỗ = SSoT derive |
| Bậc 2 ưu tiên bậc 3 (thiếu cap → reason quyền, KHÔNG nhảy unknown) | reason quyền cụ thể hơn; unknown CHỈ khi đã có cap mà status rỗng/lạ |
| `_LIFECYCLE_REASON_UNKNOWN` literal VI ở **BE** | reason SSoT BE — FE KHÔNG bịa/dịch (no-EN-leak) |
| Bậc 3 KHÔNG chạm path `enabled=True` | bất biến `enabled=True ⟹ reason==""` GIỮ |

**Bất biến đo được (BR-00-41 / FR-00-92):**
- `for a in _build_available_actions(s): a["enabled"] is False ⟹ a["reason"] != ""` — ∀ `s ∈ {Active, Commissioned, Under Maintenance, Under Repair, Calibrating, Out of Service, Decommissioned, Draft, '', '<mã-lạ>'}` × 4 action.
- `s ∈ {'', '<mã-lạ>'}` + đủ cap → 4 action `reason == _LIFECYCLE_REASON_UNKNOWN`.
- `s ∈ {'', '<mã-lạ>'}` + thiếu cap action đó → `reason == _CAPABILITY_REASON`.
- 5 status đã biết (Active/Commissioned/Decommissioned/Out of Service/Draft) reason **byte-for-byte** như trước D9.

**DoD BE (Vòng 7):** `bench --site miyano run-tests test_imm00` GREEN — `TestScanInfoAvailableActions` bổ sung TC unknown/empty-status→`_LIFECYCLE_REASON_UNKNOWN` + bất biến `enabled=False ⟹ reason!=""` quét 7+ status; siết `test_unknown_status_safe_default` assert `reason != ""` (RED-first). `CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`. KHÔNG `bench migrate` (logic-level — fresh-import; HTTP-live reload-pending 🔴 STATE#1). Test xem 07 §III.6.d-REASONNONEMPTY.

#### II.1.8d — B-2: Sinh-lại (rotate) `qr_token` (`regenerate_asset_qr_token`) — ADR-001 D1/D3/D4

> **Đề mục B item 2 (hardening).** Vô hiệu hoá QR bị lộ + cấp token MỚI. **KHÁC `ensure_asset_qr_token`** (idempotent if-empty — KHÔNG overwrite token đang có). Envelope chi tiết ở [`05_API_Specification.md`](./05_API_Specification.md) §III.1 `regenerate_asset_qr_token`. Vị trí code: **`api/imm00.py` + `services/imm00.py`** (cùng nhà `resolve_qr_token`/`ensure_asset_qr_token`). **KHÔNG cap/field/DocType mới** (tái dùng `asset.write` + `AC Asset.qr_token`); schema-delta DUY NHẤT = **+1 option `qr_regenerated`** vào `Asset Lifecycle Event.event_type` (xem §II.6 / §II.1d-B2).

**Import delta `api/imm00.py`** (thêm vào block `from assetcore.services.imm00 import (...)`): `regenerate_asset_qr_token as _svc_regenerate_qr_token`. `rbac`, `assert_vendor_can_access`, `_ok`/`_err`, `_ERR_ASSET_NOT_FOUND`, `_DT_ASSET`, `ServiceError` đã import sẵn.

**Service (`services/imm00.py`) — thêm cạnh `emit_label_printed`:**
- `QR_REGENERATED_EVENT = "qr_regenerated"` (cạnh `LABEL_PRINTED_EVENT` line 100/233).
- `emit_qr_regenerated(asset_name, actor=None) -> None`: 1 `create_lifecycle_event(event_type=QR_REGENERATED_EVENT, root_doctype="AC Asset", root_record=asset_name, from_status="", to_status="", notes="Sinh lại mã QR cấp tài sản — vô hiệu hoá nhãn QR cũ.")` + 1 `log_audit_event(event_type="System", ref_doctype="AC Asset", ref_name=asset_name, change_summary="Sinh lại (rotate) mã QR cấp tài sản; nhãn QR cũ bị vô hiệu hoá.")`. **KHÔNG nuốt lỗi** (≠ `emit_qr_generated` best-effort — đây là sự kiện bảo mật, audit BẮT BUỘC ghi được; lỗi → raise). **TUYỆT ĐỐI KHÔNG đưa token thô (cũ/mới) vào `notes`/`change_summary`** (token = khoá tra cứu mờ; log token = leak deep-link).
- `regenerate_asset_qr_token(asset_name: str, actor=None) -> dict`:
  ```python
  def regenerate_asset_qr_token(asset_name: str, actor: str | None = None) -> dict:
      """SERVICE (B-2): rotate qr_token — overwrite token cũ bằng token MỚI.

      KHÁC ensure_asset_qr_token (idempotent if-empty). LUÔN sinh token mới + GHI ĐÈ
      (vô hiệu hoá nhãn QR đã in). Gate quyền + IDOR do API tier (require asset.write
      + assert_vendor_can_access) — service chỉ rotate + emit.
      """
      old = frappe.db.get_value(_DOCTYPE_ASSET, asset_name, "qr_token") or ""
      new = generate_unique_qr_token(exclude=old)        # SSoT collision-safe (§II.1.8-COLL):
                                                         # != old (rotate đổi) VÀ != qr_token asset khác (UNIQUE)
      frappe.db.set_value(_DOCTYPE_ASSET, asset_name, "qr_token", new,
                          update_modified=False)         # overwrite, KHÔNG bump modified
      emit_qr_regenerated(asset_name, actor=actor)       # KHÔNG nuốt lỗi
      return {"name": asset_name, "qr_url": frappe.utils.get_url(f"/a/{new}")}
  ```
  - **Collision-safe (Vòng 17 B):** delegate **CÙNG** SSoT `generate_unique_qr_token(exclude=old)` (§II.1.8-COLL) — pre-write check `frappe.db.exists` đảm bảo `new` KHÔNG trùng token asset khác (UNIQUE) **TRƯỚC** set_value → KHÔNG IntegrityError thô. `exclude=old` guard thêm token cũ (rotate phải đổi). BỎ vòng `while new == old` cũ (chỉ guard token cũ, hở token asset khác). Khi nâng cấp `_build_qr_url` (D2.1) → dòng `qr_url` dùng `_build_qr_url(new)`.
  - **Token cũ chết:** lookup `resolve_qr_token` qua field `qr_token` đã đổi → `resolve_qr_token(old)` → `None` → 404; `resolve_qr_token(new)` → asset đúng (acceptance).

**Endpoint (`api/imm00.py`) — thêm cạnh `mark_label_printed`:**
```python
@frappe.whitelist(methods=["POST"])
@rate_limit(limit=AC_QR_REGEN_RATE_LIMIT, seconds=60, ip_based=True)  # Vòng 27 B — 429 TRƯỚC rbac.require (BR-00-38); bucket RIÊNG (cmd), ngưỡng RIÊNG (KHÔNG dùng chung resolve=30)
def regenerate_asset_qr_token(asset: str = ""):
    # 0. @rate_limit (BR-00-38): vượt AC_QR_REGEN_RATE_LIMIT/60s/IP → RateLimitExceededError (429)
    #    TRƯỚC thân hàm ⇒ KHÔNG side-effect (0 token mới, 0 ALE qr_regenerated, 0 audit), no-leak.
    rbac.require("asset.qr.rotate")                      # D6: rotate=GHI →(AC Asset,write); 403 nếu chỉ-đọc/chỉ-print/Guest
    if not asset or not frappe.db.exists(_DT_ASSET, asset):
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)        # 404 leak-safe, KHÔNG 500
    try:
        assert_vendor_can_access(_DT_ASSET, asset)        # 403 IDOR — vendor ngoài scope
    except ServiceError as e:
        return _err(e.message, e.code)
    result = _svc_regenerate_qr_token(asset)
    frappe.db.commit()
    return _ok(result)                                   # {name, qr_url} — qr_url deep-link MỚI
```

> **Hằng RIÊNG (BR-00-38) — đặt cạnh `AC_QR_RESOLVE_RATE_LIMIT` đầu `api/imm00.py`:** `AC_QR_REGEN_RATE_LIMIT = 10` (10 req/60s/IP — rotate hiếm hơn quét, ngưỡng THẤP hơn 30 do BA chốt; **KHÔNG** tái dùng `AC_QR_RESOLVE_RATE_LIMIT`). `from frappe.rate_limiter import rate_limit` đã import sẵn (Vòng 12). Bucket RIÊNG: cache key frappe gồm `frappe.form_dict.cmd` ⟹ counter rotate TÁCH BIỆT resolve/scan.

| Quy tắc B-2 | Lý do |
|---|---|
| **`@rate_limit(AC_QR_REGEN_RATE_LIMIT/60s/IP)` ĐẶT NGOÀI thân hàm, sát `def` (Vòng 27 B / BR-00-38)** | đóng bất đối xứng read-throttled/write-rotate-unthrottled. Decorator bọc ngoài → 429 chạy TRƯỚC `rbac.require("asset.qr.rotate")` ⇒ vượt ngưỡng → KHÔNG side-effect (0 token mới, 0 ALE, 0 audit), no-leak. Hằng + bucket RIÊNG (KHÔNG chung resolve=30). Thứ tự: `@frappe.whitelist(methods=["POST"])` (trên) → `@rate_limit(...)` (sát `def`). |
| Gate `rbac.require("asset.qr.rotate")` ĐẦU HÀM (D6 EXECUTED — đổi từ `asset.write`) | rotate = overwrite token + emit event/audit ⇒ GHI rõ nghĩa. Cap `asset.qr.rotate`→(AC Asset,"write") qua DocPerm (KHÔNG hardcode role — chống dead-gate); KHÔNG đủ với `asset.print` (in ≠ rotate). `CAP_SET_VERSION` v95.3388ee5629c1→**v97.c30c69b8974d** (cap mới), FE `auth.ts` ĐÃ bump. |
| Token mới qua SSoT `generate_unique_qr_token(exclude=old)` (Vòng 17 B) | enumeration-safe (CSPRNG, không tuần tự); guard CẢ token cũ (`exclude=old` — rotate phải đổi) CẢ token asset khác (pre-write `frappe.db.exists` → UNIQUE-safe, KHÔNG 500). Thay vòng `while new == old` cũ (guard-một-nửa). |
| GHI ĐÈ `qr_token` `update_modified=False` | KHÁC `ensure_asset_qr_token` (chỉ set if-empty). Rotate LUÔN overwrite → nhãn QR cũ chết. KHÔNG bump `modified` (metadata kỹ thuật, không phải sửa nghiệp vụ — tránh nhiễu "Sửa lần cuối"). |
| `emit_qr_regenerated` KHÔNG nuốt lỗi (≠ `emit_qr_generated`) | sự kiện bảo mật (ứng phó lộ token) → audit BẮT BUỘC ghi được; lỗi ghi event → raise → 422/500, KHÔNG để asset đổi token mà thiếu audit (NĐ98 truy xuất). |
| `change_summary`/`notes` KHÔNG chứa token thô | token = khoá tra cứu mờ; ghi token vào audit chain = leak deep-link (audit có thể export/đọc rộng hơn). Chỉ ghi hành động "rotate/vô hiệu hoá". |
| `assert_vendor_can_access` TRƯỚC rotate | IDOR — vendor KHÔNG rotate được asset ngoài scope → 403. Đồng nhất leak-safe với `resolve_qr_token`. |
| Thứ tự gate: **`@rate_limit` (429)** → `require("asset.qr.rotate")` (403) → tồn-tại (404) → IDOR (403) → rotate | **429 chạy NGOÀI/TRƯỚC thân hàm** (BR-00-38) ⇒ vượt ngưỡng → 0 side-effect (KHÔNG dò được, KHÔNG ghi). Sau RL: gate ROTATE ĐẦU TIÊN → user chỉ-đọc/chỉ-print KHÔNG dò được asset nào tồn tại; all-or-nothing (commit sau khi rotate+emit OK). |
| `qr_url` trả về = deep-link MỚI; nhãn (A3 `get_asset_label_data`) tự phản ánh token mới | FE refetch asset → preview/print dùng deep-link mới (acceptance). KHÔNG cần đụng A3 (đọc `qr_token` field hiện tại). KHÔNG trả token thô trong envelope. |

> **BR-00-29 (B-2): Rotate vô hiệu hoá nhãn cũ.** `regenerate_asset_qr_token` PHẢI sinh token KHÁC token cũ + GHI ĐÈ (KHÔNG idempotent). Sau rotate: `resolve_qr_token(old_token)` → 404 (nhãn đã in chết), `resolve_qr_token(new_token)` → asset đúng. Mỗi rotate ghi đúng **1** ALE `qr_regenerated` + **1** audit (no raw token). Phân biệt rõ với BR-00-28 (`ensure_asset_qr_token` idempotent if-empty — KHÔNG overwrite).

> **BR-00-38 (Vòng 27 B): Rate-limit rotate.** `regenerate_asset_qr_token` mang `@rate_limit(limit=AC_QR_REGEN_RATE_LIMIT=10, seconds=60, ip_based=True)` — hằng + bucket RIÊNG (KHÔNG chung resolve=30). Vượt ngưỡng/60s/IP → `RateLimitExceededError` (429) NGOÀI/TRƯỚC thân hàm ⇒ **0 side-effect** (KHÔNG token mới, KHÔNG ALE `qr_regenerated`, KHÔNG audit), no-leak. Happy-path ≤10/60s rotate vẫn 200 `{name, qr_url}` no-raw-token (regression B-2). Đóng bất đối xứng read-throttled (BR-00-29) / write-rotate-unthrottled. FE cặp: FR-00-87/88 (429→RATE_LIMITED + message VI). Test: `TestQrRegenerateRateLimit` (07 §III.6.d-ROTATERL).

### II.1d-B2. Schema-delta của B item 2 (regenerate)

| DocType | Field | Thay đổi | Migration |
|---|---|---|---|
| `Asset Lifecycle Event` | `event_type` (Select) | **THÊM** option `qr_regenerated` vào cuối chuỗi options (`...\nqr_generated\nlabel_printed\nqr_regenerated`) | `bench migrate` (Select option add — KHÔNG đổi cột DB, KHÔNG destructive) |
| `IMM Audit Trail` | `event_type` (Select) | **KHÔNG đổi** — dùng `System` đã có sẵn | Không |

> **KHÔNG field mới trên `AC Asset`** (tái dùng `qr_token` đã có từ A1). **KHÔNG cap mới** (`CAP_SET_VERSION` GIỮ `v95.3388ee5629c1`). **KHÔNG patch backfill** (rotate là on-demand, không backfill). Migration B-2 = duy nhất Select-option add + deploy code.

Khi `to_status = Decommissioned`, nhánh cuối `transition_asset_status` chạy **2** hành động chốt sổ:
1. `_suspend_all_schedules(asset_name)` — set `is_pm_required=0`, `is_calibration_required=0`, `next_pm_date=None`, `next_calibration_date=None` (BR-00-04, lịch PM/Hiệu chuẩn).
2. `_cancel_pending_depreciation_on_decommission(asset_name)` — **MỚI (RC-07, Vòng 8 — BR-00-24):** hủy mọi kỳ khấu hao `Pending` còn lại của asset. Xem §II.1c.

> **RC-07 — vì sao cần.** Trước Vòng 8, `transition_asset_status(Decommissioned)` CHỈ gọi `_suspend_all_schedules` — hàm này KHÔNG đụng child table `AC Asset Depreciation Schedule`. Asset thanh lý **mid-life** (còn kỳ chưa chạy) bị kẹt `Pending` vĩnh viễn: `run_due_depreciation` đã lọc `lifecycle_status NOT IN ('Decommissioned','Out of Service')` (`depreciation.py:416`) nên kỳ Pending KHÔNG bao giờ chạy NHƯNG cũng KHÔNG bao giờ đóng → "phantom overdue" treo mãi trong KPI/drill (`pending_periods > 0`). Helper mới chốt sổ tại thời điểm thanh lý.

### II.1c. `_cancel_pending_depreciation_on_decommission(asset_name)` — BR-00-24 (RC-07)

> **BE prerequisites trong `services/imm00.py`** (hiện chưa có — phải thêm khi implement):
> - import `flt`: đổi `from frappe.utils import add_days, nowdate` → `from frappe.utils import add_days, flt, nowdate`.
> - định nghĩa hằng cạnh `_DOCTYPE_ASSET`: `_DT_DEPR_SCHED = "AC Asset Depreciation Schedule"`.
> - `create_lifecycle_event` / `log_audit_event` đã re-export sẵn trong cùng file (dùng trực tiếp).

```python
def _cancel_pending_depreciation_on_decommission(asset_name: str) -> int:
    """Hủy mọi kỳ khấu hao Pending còn lại khi asset bị thanh lý (BR-00-24).

    - Chỉ đụng dòng status='Pending' → 'Cancelled'. Dòng 'Executed' BẤT BIẾN.
    - KHÔNG ghi lại accumulated_depreciation / current_book_value (chốt tại giá trị
      hiện hành — lũy kế đã-Executed không đổi).
    - Idempotent: 0 Pending → return 0, không event/audit.
    - cancelled_count >= 1 → 1 ALE 'depreciation_stopped' + 1 IMM Audit Trail 'System'
      (best-effort try/except; lỗi audit KHÔNG vỡ transition).

    Returns: số kỳ Pending đã chuyển sang Cancelled.
    """
    pending = frappe.get_all(
        _DT_DEPR_SCHED,                       # "AC Asset Depreciation Schedule"
        filters={"parent": asset_name, "parenttype": _DOCTYPE_ASSET,
                 "status": "Pending"},
        fields=["name"], limit_page_length=0,
    )
    if not pending:
        return 0
    for row in pending:
        frappe.db.set_value(_DT_DEPR_SCHED, row["name"], "status", "Cancelled",
                            update_modified=False)
    cancelled = len(pending)

    # Audit/lifecycle — best-effort (CLAUDE.md §5). Lỗi KHÔNG vỡ transition.
    try:
        book = flt(frappe.db.get_value(_DOCTYPE_ASSET, asset_name,
                                       "current_book_value") or 0)
        notes = (f"Thanh lý tài sản: hủy {cancelled} kỳ khấu hao chưa chạy "
                 f"(Pending → Cancelled). Giá trị còn lại chốt sổ: {book:,.0f} VND.")
        create_lifecycle_event(
            asset=asset_name, event_type="depreciation_stopped",
            actor=frappe.session.user, from_status="", to_status="",
            root_doctype=_DOCTYPE_ASSET, root_record=asset_name, notes=notes,
        )
        log_audit_event(
            asset=asset_name, event_type="System", actor=frappe.session.user,
            ref_doctype=_DOCTYPE_ASSET, ref_name=asset_name,
            change_summary=notes,
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(),
                         "_cancel_pending_depreciation_on_decommission audit failed")
    return cancelled
```

**INVARIANT:**
- Hủy chạy **SAU** khi `lifecycle_status` đã set `Decommissioned` và **SAU** event `decommissioned` (state-change) — event `depreciation_stopped` SONG SONG, KHÔNG thay thế.
- Dòng `Executed` không nằm trong filter `status='Pending'` ⇒ bất biến tuyệt đối.
- `event_type='depreciation_stopped'` PHẢI có trong Select options của `Asset Lifecycle Event` (schema-delta — xem §II.1d). `event_type='System'` của IMM Audit Trail đã có sẵn.

### II.1d. Schema-delta DUY NHẤT của Vòng 8

| DocType | Field | Thay đổi | Migrate? |
|---|---|---|---|
| `Asset Lifecycle Event` | `event_type` (Select) | **THÊM** option `depreciation_stopped` vào cuối chuỗi options hiện hữu (`...\ndepreciated\ndepreciation_rules_inherited\ndepreciation_stopped`) | `bench migrate` (Select option add — không đổi cột DB) |
| `AC Asset Depreciation Schedule` | `status` (Select) | **KHÔNG đổi** — option `Cancelled` đã có sẵn (`Pending\nExecuted\nCancelled`) | Không |
| `IMM Audit Trail` | `event_type` (Select) | **KHÔNG đổi** — dùng `System` đã có sẵn | Không |

Downtime log (AC Asset Downtime Log) tự động open/close qua `_sync_downtime_log()`: các status `Under Maintenance, Under Repair, Calibrating, Out of Service` là downtime states; chuyển vào → open log, chuyển ra → close log.

### II.1e. Out of Service ↔ Active: PAUSE + RESCHEDULE khấu hao — BR-00-25 (RC-08, Vòng 9)

> **Ghi chú naming-drift (Self-Correction phụ).** Doc §II.1c gọi helper decommission là `_cancel_pending_depreciation_on_decommission`, **NHƯNG code thật** (`services/imm00.py:246`) tên là **`_cancel_pending_depreciation`** + audit tách ra `_record_depreciation_stopped` (gọi trong nhánh Decommissioned của `transition_asset_status`). Vòng 9 dùng **tên hàm thật của code** cho 2 helper mới để BE wire chính xác, KHÔNG đổi tên hàm cũ.

> **RC-08 — vì sao cần.** Trước Vòng 9, `Out of Service` chỉ "pause-không-dời": executor lọc `lifecycle_status NOT IN ('Decommissioned','Out of Service')` (`depreciation.py:422`) nên trong window OoS không kỳ nào bị trích (đúng). NHƯNG khi `Out of Service → Active`, các kỳ Pending có `scheduled_date < restore_date` (quá hạn trong lúc OoS) lập tức "đến hạn" → lần `run_due_depreciation(today)` kế tiếp **trích bù 1 lần toàn bộ N kỳ idle** (back-dated catch-up) → `current_book_value` tụt đột ngột. Vi phạm nguyên tắc: tài sản tạm ngừng KHÔNG trích KH trong kỳ ngừng, phải DỜI lịch (kéo dài vòng đời) tương ứng số ngày ngừng. Fix: tại transition về `Active` từ `Out of Service`, DỜI `scheduled_date` của mọi kỳ Pending thêm `oos_days` → mọi kỳ idle đẩy sang tương lai → executor KHÔNG còn back-dated catch-up.

**Wire vào `transition_asset_status` (2 nhánh mới, sau khối state-change/audit/downtime đã có):**

```python
# ... cuối transition_asset_status, sau _sync_downtime_log(...) ...

    if to_status == _STATUS_DECOMMISSIONED:
        _suspend_all_schedules(asset_name)
        cancelled = _cancel_pending_depreciation(asset_name)        # đã có (BR-00-24)
        if cancelled >= 1:
            _record_depreciation_stopped(asset_name, cancelled, actor=actor)

    # ── BR-00-25 (RC-08): PAUSE khi vào OoS ─────────────────────────────────
    elif to_status == _STATUS_OUT_OF_SERVICE:
        _pause_depreciation_on_oos(asset_name, actor=actor)         # best-effort

    # ── BR-00-25 (RC-08): RESCHEDULE khi khôi phục Out of Service → Active ───
    elif to_status == _STATUS_ACTIVE and prev_status == _STATUS_OUT_OF_SERVICE:
        _reschedule_pending_depreciation_on_restore(asset_name, actor=actor)
```

> **INVARIANT wire:** dùng `prev_status` (đã đọc đầu hàm `transition_asset_status`) để phân biệt "Active từ OoS" (dời lịch) với "Active từ Under Repair / Calibrating / Commissioned" (KHÔNG dời — các đường đó không pause khấu hao). Guard same-status `prev_status == to_status → return` đầu hàm đã chặn `Active→Active` / `OoS→OoS` no-op (idempotent — không dời kép, không pause kép).

**Helper 1 — `_resolve_oos_start_date` (SoT mốc bắt đầu OoS, FR-00-67):**

```python
_DT_DOWNTIME_LOG = "AC Asset Downtime Log"
_DT_LIFECYCLE_EVENT = "Asset Lifecycle Event"

def _resolve_oos_start_date(asset_name: str):
    """SoT mốc 'asset bắt đầu Out of Service' (BR-00-25 / FR-00-67).

    Thứ tự ưu tiên (an toàn, KHÔNG raise):
      1. start_time của AC Asset Downtime Log Out-of-Service GẦN NHẤT của asset
         (reason='Hỏng hóc' = reason map cho OoS — _DOWNTIME_REASON_MAP[OUT_OF_SERVICE]).
         **KHÔNG lọc is_open=1** — xem ORDERING dưới: tại nhánh restore, log OoS đã bị
         `_sync_downtime_log` ĐÓNG (is_open=0) TRƯỚC khi reschedule chạy. Lấy log mới
         nhất theo start_time (bất kể đóng/mở) → vẫn đúng mốc bắt đầu ngừng.
      2. fallback: creation của Asset Lifecycle Event event_type='out_of_service'
         GẦN NHẤT của asset (khi không có downtime log OoS nào).
    Cả 2 thiếu → trả None (caller no-op, KHÔNG raise).
    Trả về `date` (getdate) hoặc None.
    """
    row = frappe.get_all(
        _DT_DOWNTIME_LOG,
        filters={"asset": asset_name,
                 "reason": _DOWNTIME_REASON_MAP[_STATUS_OUT_OF_SERVICE]},  # 'Hỏng hóc'
        fields=["start_time"], order_by="start_time desc", limit=1,
    )
    if row and row[0].get("start_time"):
        return getdate(row[0]["start_time"])

    ev = frappe.get_all(
        _DT_LIFECYCLE_EVENT,
        filters={"asset": asset_name, "event_type": "out_of_service"},
        fields=["creation"], order_by="creation desc", limit=1,
    )
    if ev and ev[0].get("creation"):
        return getdate(ev[0]["creation"])
    return None
```

> **Lưu ý import:** thêm `getdate` vào `from frappe.utils import ...` của `services/imm00.py` (hiện có `add_days, flt, nowdate`). `_DT_LIFECYCLE_EVENT`/`_DT_DOWNTIME_LOG` đặt cạnh `_DT_DEPR_SCHED`. `_DOWNTIME_REASON_MAP` + `_STATUS_OUT_OF_SERVICE` đã có sẵn trong file.

> **⚠️ ORDERING (CHÍ MẠNG — BA chỉ rõ để BE wire đúng).** Trong `transition_asset_status`, `_sync_downtime_log(...)` chạy **TRƯỚC** khối trailing (nhánh Decommissioned/OoS/restore). Khi `Out of Service → Active`, `_sync_downtime_log` thấy `was_down=True` → gọi `_close_open_downtime_log(asset)` → set `is_open=0` cho log OoS **TRƯỚC KHI** `_reschedule_pending_depreciation_on_restore` chạy. ⟹ Nếu `_resolve_oos_start_date` lọc `is_open=1` sẽ **KHÔNG tìm thấy** log (đã đóng) → luôn rơi vào fallback ALE. Để priority-1 (downtime log) hoạt động đúng, helper **KHÔNG lọc `is_open`** mà lấy log OoS mới nhất theo `start_time` (đóng hay mở đều được — `start_time` không đổi khi đóng log). Fallback ALE vẫn giữ cho trường hợp downtime log bị tắt/không có. **TUYỆT ĐỐI KHÔNG** đảo thứ tự gọi (đặt reschedule trước `_sync_downtime_log`) — sẽ phá vỡ semantics đóng/mở downtime hiện hữu.

**Helper 2 — `_pause_depreciation_on_oos` (PAUSE audit, FR-00-64, best-effort):**

```python
def _pause_depreciation_on_oos(asset_name: str, actor: str | None = None) -> int:
    """Best-effort: đánh dấu khấu hao TẠM DỪNG khi asset vào Out of Service.

    KHÔNG đụng dữ liệu khấu hao (PAUSE thực thi bởi filter executor — FR-00-63).
    Chỉ ghi 1 ALE 'out_of_service' note 'depreciation paused' + số kỳ Pending bị
    tạm dừng (audit rõ ràng). 0 kỳ Pending → no-op (không event rác). Lỗi audit
    KHÔNG vỡ transition (status đã 'Out of Service' trước khi gọi).

    Returns: số kỳ Pending đang bị tạm dừng (để test/assert).
    """
    pending = frappe.db.count(_DT_DEPR_SCHED, {
        "parent": asset_name, "parenttype": _DOCTYPE_ASSET, "status": "Pending",
    })
    if not pending:
        return 0
    try:
        create_lifecycle_event(
            asset=asset_name, event_type="out_of_service",
            actor=actor or frappe.session.user, from_status="", to_status="",
            root_doctype=_DOCTYPE_ASSET, root_record=asset_name,
            notes=(f"depreciation paused — tạm dừng trích khấu hao trong thời gian "
                   f"tạm ngừng sử dụng ({pending} kỳ Pending chờ dời lịch khi khôi phục)."),
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(),
                         "_pause_depreciation_on_oos audit failed")
    return pending
```

**Helper 3 — `_reschedule_pending_depreciation_on_restore` (RESCHEDULE, FR-00-65/66/68):**

```python
def _reschedule_pending_depreciation_on_restore(
    asset_name: str, actor: str | None = None,
) -> dict:
    """DỜI scheduled_date mọi kỳ Pending += oos_days khi Out of Service → Active.

    Diệt phantom catch-up (BR-00-25 / FR-00-65): mọi kỳ Pending quá hạn trong lúc
    OoS được đẩy sang tương lai (cũ + oos_days) → executor KHÔNG trích bù 1 lần.

    INVARIANT:
      - CHỈ dời kỳ status='Pending'. Executed/Cancelled BẤT BIẾN.
      - GIỮ NGUYÊN depreciation_amount, period_number, accumulated_amount,
        remaining_value, số kỳ. Chỉ đổi scheduled_date.
      - oos_days = restore_date(today) − oos_start_date (số ngày nguyên).
      - oos_start_date None (FR-00-67) HOẶC oos_days <= 0 → no-op (rescheduled=0).
        KHÔNG raise.
      - Idempotent (GUARD chính = transition same-status): helper CHỈ chạy trong
        nhánh transition `Active←Out of Service`, MỘT lần/khôi phục. Gọi lại
        `transition_asset_status(asset,'Active')` khi asset đã Active → guard đầu hàm
        `prev_status == to_status → return` chặn (KHÔNG vào nhánh reschedule) ⇒ KHÔNG
        dời kép. ⟹ Helper KHÔNG @frappe.whitelist (không expose standalone) để tránh
        gọi trực tiếp lần 2 (với mốc OoS cũ vẫn còn) gây dời kép. Test idempotent =
        re-call transition Active→Active (no-op qua guard prev==to), KHÔNG gọi helper
        trực tiếp 2 lần.

    Returns: {"rescheduled": N, "oos_days": int}
    """
    oos_start = _resolve_oos_start_date(asset_name)
    if oos_start is None:
        return {"rescheduled": 0, "oos_days": 0}

    oos_days = (getdate(nowdate()) - oos_start).days
    if oos_days <= 0:                       # đồng hồ lệch / cùng ngày → no-op
        return {"rescheduled": 0, "oos_days": 0}

    pending = frappe.get_all(
        _DT_DEPR_SCHED,
        filters={"parent": asset_name, "parenttype": _DOCTYPE_ASSET,
                 "status": "Pending"},
        fields=["name", "scheduled_date"], limit_page_length=0,
    )
    if not pending:
        return {"rescheduled": 0, "oos_days": oos_days}

    for row in pending:
        new_date = add_days(getdate(row["scheduled_date"]), oos_days)
        frappe.db.set_value(_DT_DEPR_SCHED, row["name"], "scheduled_date",
                            new_date, update_modified=False)
    rescheduled = len(pending)

    # Audit — best-effort (FR-00-68). Lỗi KHÔNG vỡ transition.
    # ⚠️ RC-09 (Vòng 14): KHÔNG còn create_lifecycle_event('restored') ở đây —
    # ALE 'restored' DUY NHẤT do transition_asset_status emit (single-emit SoT).
    # Helper CHỈ giữ log_audit_event 'State Change' với note chi-tiết-dời-kỳ để
    # audit trail vẫn truy được số kỳ đã dời + oos_days (chi tiết khấu hao).
    try:
        notes = (f"Khôi phục sau tạm ngừng sử dụng: dời {rescheduled} kỳ khấu hao "
                 f"Pending thêm {oos_days} ngày (oos_days={oos_days}). Không trích bù "
                 f"kỳ ngừng — vòng đời khấu hao kéo dài tương ứng.")
        log_audit_event(
            asset=asset_name, event_type="State Change",
            actor=actor or frappe.session.user,
            ref_doctype=_DOCTYPE_ASSET, ref_name=asset_name, change_summary=notes,
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(),
                         "_reschedule_pending_depreciation_on_restore audit failed")
    return {"rescheduled": rescheduled, "oos_days": oos_days}
```

**INVARIANT tổng (BR-00-25):**

| # | Bất biến | Đo |
|---|---|---|
| INV-DEP-OOS-1 | PAUSE: `run_due_depreciation` khi asset OoS → `executed_rows=0` cho asset đó; `accumulated_depreciation`/`current_book_value` bất biến (chạy 1+ lần) | filter `lifecycle_status NOT IN (...)` (đã có) |
| INV-DEP-OOS-2 | NO PHANTOM CATCH-UP: sau restore + `run_due_depreciation(today)`, `delta_accumulated == 0` cho kỳ rơi trong khoảng OoS | dời lịch đẩy mọi kỳ Pending > today |
| INV-DEP-OOS-3 | RESCHEDULE: `count(Pending) trước==sau`; `sum(depreciation_amount Pending) trước==sau`; mỗi `scheduled_date += oos_days` | so 2 snapshot Pending |
| INV-DEP-OOS-4 | Executed/Cancelled BẤT BIẾN (scheduled_date/amount/accumulated/remaining không đổi) | filter chỉ `status='Pending'` |
| INV-DEP-OOS-5 | AUDIT (RC-09, Vòng 14 — SỬA): 1 chu kỳ OoS→Active → ≥1 ALE `out_of_service` (pause) + **ĐÚNG 1** ALE `restored` (resume, emit bởi `transition_asset_status` — KHÔNG còn từ helper reschedule) + **0** ALE `activated` + ≥1 IMM Audit Trail `State Change`. Bất kể có kỳ Pending để dời hay không (consistency) | đếm event sau chu kỳ — xem INV-ALE-RESTORE-1 |
| INV-DEP-OOS-6 | IDEMPOTENT: `Active→Active` no-op (guard prev==to) → KHÔNG dời kép | re-call transition |
| INV-DEP-OOS-7 | FALLBACK: `oos_start_date` không xác định → `{rescheduled:0}`, KHÔNG raise | xóa downtime log + ALE out_of_service → restore |
| INV-DEP-OOS-8 | 0 kỳ Pending / asset không cấu hình KH → no-op không lỗi | asset không schedule → restore |

**Schema-delta Vòng 9:** **KHÔNG có.** `event_type` `out_of_service` + `restored` đã có trong `Asset Lifecycle Event` (round-1); `IMM Audit Trail.event_type='State Change'` đã có; child `AC Asset Depreciation Schedule.scheduled_date` (Date) + `status` (Pending/Executed/Cancelled) đã đủ — **KHÔNG `bench migrate` cho schema** (chỉ deploy code).

## II.2. AC Supplier

**Autoname:** `AC-SUP-.YYYY.-.####` · **is_submittable:** 1 · **track_changes:** 1

| Field                      | DB Type       | Required | Description                                               | BR/Note                                         |
| -------------------------- | ------------- | -------- | --------------------------------------------------------- | ----------------------------------------------- |
| `supplier_name`          | varchar(140)  | YES      | Tên NCC                                                  | in_list_view                                    |
| `supplier_code`          | varchar(140)  | NO       | Mã NCC nội bộ                                          | UNIQUE nếu có                                 |
| `vendor_type`            | varchar(50)   | YES      | Manufacturer/Distributor/Calibration Lab/Service Provider | IDX                                             |
| `iso_17025_cert`         | varchar(140)  | NO       | Số chứng chỉ ISO/IEC 17025                             | BR-00-06: warning nếu Calibration Lab + trống |
| `iso_17025_expiry`       | date          | NO       | Hết hạn ISO 17025                                       | —                                              |
| `iso_13485_cert`         | varchar(140)  | NO       | Số chứng chỉ ISO 13485                                 | —                                              |
| `contract_start`         | date          | NO       | Ngày bắt đầu HĐ                                      | —                                              |
| `contract_end`           | date          | NO       | Ngày kết thúc HĐ                                      | IDX; scheduler cảnh báo                       |
| `contract_value`         | decimal(21,9) | NO       | Giá trị HĐ (VND)                                       | Currency                                        |
| `is_active`              | tinyint(1)    | NO       | Còn hoạt động                                         | default 1                                       |
| `authorized_technicians` | Table         | NO       | Child → AC Authorized Technician                         | —                                              |

## II.3. AC Asset Category

**Autoname:** `by category_name` · **track_changes:** 1

> **Nguồn dữ liệu GMDN.** Mỗi danh mục thiết bị gắn với một mã GMDN — đây là cấp đầu tiên trong chuỗi kế thừa: `Category → Device Model → Asset`.

| Field                                 | DB Type      | Required | Description                                  | BR/Note                                                                                                                                                                              |
| ------------------------------------- | ------------ | -------- | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `category_name`                     | varchar(140) | YES      | Tên danh mục                               | Unique; autoname source                                                                                                                                                              |
| `gmdn_code`                         | varchar(20)  | NO       | **Mã GMDN (5–6 chữ số)**           | **Nguồn kế thừa** — Device Model sẽ copy khi tạo mới nếu để trống; **UNIQUE constraint** (patch 006, 2026-05-16) — NULL được phép, non-NULL phải unique |
| `gmdn_term`                         | varchar(140) | NO       | Tên thuật ngữ GMDN                        | Mô tả text tương ứng với `gmdn_code`                                                                                                                                         |
| `description`                       | text         | NO       | Mô tả danh mục                            | —                                                                                                                                                                                   |
| `default_pm_required`               | tinyint(1)   | NO       | PM là bắt buộc theo mặc định?          | Check; kế thừa xuống Device Model                                                                                                                                                 |
| `default_pm_interval_days`          | int(11)      | COND     | Chu kỳ PM mặc định (ngày)               | > 0 nếu default_pm_required=1                                                                                                                                                       |
| `default_calibration_required`      | tinyint(1)   | NO       | Calibration là bắt buộc theo mặc định? | Check; kế thừa xuống Device Model                                                                                                                                                 |
| `default_calibration_interval_days` | int(11)      | COND     | Chu kỳ calibration mặc định (ngày)      | —                                                                                                                                                                                   |
| `default_depreciation_method`       | varchar(50)  | NO       | Phương pháp khấu hao                     | Select: Straight Line / WDV / Double Declining                                                                                                                                       |
| `total_depreciation_months`         | int(11)      | NO       | Tổng số tháng khấu hao                   | —                                                                                                                                                                                   |
| `depreciation_frequency`            | varchar(20)  | NO       | Tần suất tính khấu hao                   | Monthly / Quarterly / Yearly                                                                                                                                                         |
| `default_residual_value_pct`        | decimal      | NO       | Tỉ lệ giá trị thu hồi (%)               | —                                                                                                                                                                                   |
| `has_radiation`                     | tinyint(1)   | NO       | Thiết bị bức xạ?                         | Ảnh hưởng risk_classification ở Device Model                                                                                                                                     |
| `is_active`                         | tinyint(1)   | NO       | Còn sử dụng                               | default 1                                                                                                                                                                            |

## II.4. IMM Device Model

**Autoname:** `IMM-MDL-.YYYY.-.####` · **track_changes:** 1

> Kế thừa `gmdn_code` + PM/Calibration defaults từ `AC Asset Category` khi tạo mới (`before_insert → _inherit_pm_calibration_defaults()`). Người dùng có thể override `gmdn_code` thủ công — khi đó cờ `gmdn_inherited` tự chuyển 0 và Model được bảo vệ khỏi cascade (P3 Hybrid, xem dưới).

| Field                         | DB Type      | Required | Description                    | BR/Note                                                                                           |
| ----------------------------- | ------------ | -------- | ------------------------------ | ------------------------------------------------------------------------------------------------- |
| `model_name`                | varchar(140) | YES      | Tên model thiết bị          | —                                                                                                |
| `manufacturer`              | varchar(140) | YES      | Nhà sản xuất                | —                                                                                                |
| `asset_category`            | varchar(140) | YES      | Link → AC Asset Category      | Nguồn kế thừa GMDN + PM defaults                                                               |
| `medical_device_class`      | varchar(20)  | YES      | Class I/II/III                 | BR-00-01 mapping                                                                                  |
| `risk_classification`       | varchar(20)  | YES      | Low/Medium/High/Critical       | auto-set theo class + is_radiation_device                                                         |
| `gmdn_code`                 | varchar(20)  | NO       | **Mã GMDN 5–6 số**    | **Kế thừa từ `asset_category.gmdn_code`** khi tạo nếu để trống; có thể override |
| `gmdn_inherited`            | tinyint(1)   | NO       | Cờ kế thừa GMDN (P3)         | read_only, default 1; hệ thống tự đặt trong `validate()`. 1 = kế thừa (cascade khi Category đổi); 0 = override cố ý (KHÔNG cascade) |
| `emdn_code`                 | varchar(20)  | NO       | Mã EMDN (European)            | —                                                                                                |
| `hsn_code`                  | varchar(20)  | NO       | Mã HSN (hải quan)            | —                                                                                                |
| `is_pm_required`            | tinyint(1)   | NO       | Cần PM                        | inherit từ category.default_pm_required                                                          |
| `pm_interval_days`          | int(11)      | COND     | Chu kỳ PM (ngày)             | inherit từ category nếu trống                                                                  |
| `is_calibration_required`   | tinyint(1)   | NO       | Cần calibration               | inherit từ category                                                                              |
| `calibration_interval_days` | int(11)      | COND     | Chu kỳ calibration (ngày)    | inherit từ category nếu trống                                                                  |
| `spare_parts_list`          | Table        | NO       | Child → IMM Device Spare Part | BOM                                                                                               |
| `is_active`                 | tinyint(1)   | NO       | Còn active                    | default 1                                                                                         |

**Controller — `_inherit_pm_calibration_defaults()` (before_insert):**

```python
def _inherit_pm_calibration_defaults(self) -> None:
    """Kế thừa từ AC Asset Category: gmdn_code + PM/Calibration defaults.
    Chỉ fill nếu field đang trống — không ghi đè input thủ công.
    """
    if not self.asset_category:
        return
    cat = frappe.db.get_value(
        "AC Asset Category", self.asset_category,
        ["gmdn_code", "default_pm_required", "default_pm_interval_days",
         "default_calibration_required", "default_calibration_interval_days"],
        as_dict=True,
    )
    if not cat:
        return
    # GMDN inheritance
    if not self.gmdn_code and cat.get("gmdn_code"):
        self.gmdn_code = cat["gmdn_code"]
    # PM defaults
    if not self.is_pm_required and cat.get("default_pm_required"):
        self.is_pm_required = 1
        if not self.pm_interval_days and cat.get("default_pm_interval_days"):
            self.pm_interval_days = cat["default_pm_interval_days"]
    # Calibration defaults
    if not self.is_calibration_required and cat.get("default_calibration_required"):
        self.is_calibration_required = 1
        if not self.calibration_interval_days and cat.get("default_calibration_interval_days"):
            self.calibration_interval_days = cat["default_calibration_interval_days"]
```

**P3 Hybrid — GMDN cascade Category → Model → Asset (2026-05-19):**

`AC Asset Category.gmdn_code` là single source of truth. Cơ chế chống drift:

| Thành phần | File | Vai trò |
| --- | --- | --- |
| `gmdn_inherited` (Check, default 1, read_only) | `imm_device_model.json` | Phân biệt Model kế thừa vs override |
| `IMMDeviceModel._set_gmdn_inherited_flag()` (`validate`) | `imm_device_model.py` | Đặt cờ: rỗng/`==Category` → 1; khác → 0 |
| `ACAssetCategory.on_update()` + `has_value_changed("gmdn_code")` | `ac_asset_category.py` | Trigger cascade CHỈ khi gmdn_code thực sự đổi (idempotent, không đệ quy) |
| `cascade_category_gmdn(category, old, new)` | `services/imm00.py` | Cascade tới Model `gmdn_inherited=1`; bỏ qua Model override (log danh sách) |
| `resync_assets_gmdn_from_model(model, code)` | `services/imm00.py` | Re-sync `AC Asset.gmdn_code` + `log_audit_event(event_type="System")` mỗi Asset đổi |
| Patch `v3_1/009_set_gmdn_inherited_flag` (post_model_sync) | `patches/v3_1/` | Backfill cờ cho Model cũ; CHỈ set cờ, KHÔNG đụng gmdn_code |

Quy tắc: Model `gmdn_inherited=0` (override cố ý) **không bao giờ bị cascade đè**. Audit trail: mỗi Asset thực sự đổi giá trị → 1 dòng `IMM Audit Trail` (`change_summary` mô tả from→to, ref = Device Model). Idempotent: chạy lại với cùng giá trị không sinh audit thừa. Ref: [docs/res/plans/2026-05-19-gmdn-code-sync-strategy.md](../res/plans/2026-05-19-gmdn-code-sync-strategy.md) §5/§6, [gmdn-asset-category-analysis.md §2.2](../res/analysis/gmdn-asset-category-analysis.md).

**Business Rule BR-00-01:**

| medical_device_class | risk_classification |
| -------------------- | ------------------- |
| Class I              | Low                 |
| Class II             | Medium              |
| Class III            | High hoặc Critical |

## II.4. IMM Audit Trail

**Autoname:** `IMM-AUD-.YYYY.-.#######` · **append-only** (no Update/Delete perm)

| Field              | DB Type      | Required | Description                                  | BR/Note            |
| ------------------ | ------------ | -------- | -------------------------------------------- | ------------------ |
| `asset`          | varchar(140) | YES      | Link → AC Asset                             | IDX                |
| `event_type`     | varchar(140) | YES      | State Change / CAPA Opened / Incident / etc. | IDX                |
| `actor`          | varchar(200) | YES      | session.user                                 | IDX                |
| `timestamp`      | datetime     | YES      | now()                                        | IDX; auto          |
| `from_status`    | varchar(50)  | NO       | Trạng thái trước                         | —                 |
| `to_status`      | varchar(50)  | NO       | Trạng thái sau                             | —                 |
| `ref_doctype`    | varchar(140) | NO       | DocType nguồn gây ra sự kiện             | —                 |
| `ref_name`       | varchar(140) | NO       | Name của record nguồn                      | —                 |
| `change_summary` | text         | NO       | Mô tả thay đổi                           | —                 |
| `hash_sha256`    | varchar(64)  | YES      | SHA-256 của payload                         | BR-00-03; VR-00-27 |
| `prev_hash`      | varchar(64)  | NO       | Hash của record trước                     | Tạo hash chain    |

**Controller rule:** `validate()` throws nếu `not is_new()` — record không thể sửa (BR-00-03).

### II.4a. Chuỗi hash có khoá + hash v2 (Đợt 0 P1)

Field mới: `hash_version` (Int, read-only) — `2` cho dòng ghi từ Đợt 0 P1; `0`/NULL là dòng cũ (v1). `asset` không bắt buộc: sự kiện không gắn tài sản ghi `asset=""` và đi chung một chuỗi. `log_audit_event` giữ named lock MariaDB theo chuỗi tới hết transaction, đọc dòng cuối bằng `FOR UPDATE`, rồi tính hash v2 phủ đủ trường nghiệp vụ; `verify_audit_chain` kiểm từng dòng theo đúng phiên bản. `event_type` phải thuộc Select options (guard `tests/guards/test_audit_event_type_options.py`). Đặc tả đầy đủ: [`../imm-16/04_Backend_Design.md`](../imm-16/04_Backend_Design.md) Phần VIII (BR-16-AUD-01…05).

## II.5. IMM CAPA Record

**Autoname:** `CAPA-.YYYY.-.#####` · **is_submittable:** 1

| Field                   | DB Type      | Required | Description                                          | BR/Note               |
| ----------------------- | ------------ | -------- | ---------------------------------------------------- | --------------------- |
| `asset`               | varchar(140) | YES      | Link → AC Asset                                     | IDX                   |
| `source_type`         | varchar(50)  | YES      | Incident / PM / Audit / Calibration                  | —                    |
| `source_ref`          | varchar(140) | YES      | Tham chiếu nguồn (IR name hoặc WO name)           | —                    |
| `severity`            | varchar(20)  | YES      | Minor / Major / Critical                             | —                    |
| `status`              | varchar(50)  | YES      | Open/In Progress/Pending Verification/Overdue/Closed | IDX                   |
| `responsible`         | varchar(200) | YES      | Link → User                                         | IDX                   |
| `opened_date`         | date         | YES      | Ngày mở                                            | auto = today()        |
| `due_date`            | date         | YES      | Hạn hoàn thành                                    | >= opened_date        |
| `description`         | text         | YES      | Mô tả vấn đề                                    | —                    |
| `root_cause`          | text         | COND     | Phân tích nguyên nhân gốc rễ                   | reqd before_submit    |
| `corrective_action`   | text         | COND     | Hành động khắc phục                             | reqd before_submit    |
| `preventive_action`   | text         | COND     | Hành động phòng ngừa                            | reqd before_submit    |
| `effectiveness_check` | varchar(50)  | COND     | Kết quả xác minh hiệu quả: `Effective` / `Partially Effective` / `Not Effective` (null = chưa xác minh) | **GATE đóng CAPA** (VR-06/VR-07) — reqd & phải = `Effective` để Close |
| `closed_date`         | date         | NO       | Ngày đóng                                         | auto khi close_capa() |
| `linked_incident`     | varchar(140) | NO       | Link → Incident Report                              | bidirectional         |

**CAPA State Machine:**

```
Draft → Open (auto-submit khi tạo)
Open → In Progress (cập nhật root_cause)
In Progress → Pending Verification (gửi QA Officer)
Pending Verification → Closed (close_capa() + docstatus=1) ── GATE: assert_capa_effectiveness_gate()
Open/In Progress/Pending Verification → Overdue (scheduler daily; idempotent; due_date NULL không flip)
```

### II.5.a. CAPA Effectiveness Gate — Single Source of Truth (VR-06 / VR-07) — round 12

> **Self-Correction (round 12):** thiết kế gốc để `close_capa()` (legacy path) đóng CAPA **không qua bất kỳ cổng hiệu quả nào** — chỉ kiểm 3-field `root_cause/corrective_action/preventive_action` (BR-00-08) qua `capa_record_before_submit`. Điều này cho phép đóng CAPA với `effectiveness_check = None` hoặc `'Not Effective'`, vi phạm VR-06/VR-07 vốn đã enforce đúng ở `services/imm16.py::advance_capa_state`. Đường `capa_record_validate` thì để **điều kiện kép** `status=='Closed' AND workflow_state=='Closed'` → save-to-Closed nào không set `workflow_state` lọt cổng. → Hợp nhất 1 SoT.

**INVARIANT-1 — Predicate duy nhất:** tồn tại 1 guard
`services/imm00.py::assert_capa_effectiveness_gate(doc) -> None` định nghĩa điều kiện đóng CAPA. KHÔNG lặp literal điều kiện effectiveness ở >1 nơi với độ chặt khác nhau.

```python
def assert_capa_effectiveness_gate(doc) -> None:
    """SoT cổng hiệu quả CAPA (VR-06/VR-07). Raise ServiceError(VALIDATION, 'FIN-007')
    nếu CAPA chưa đủ điều kiện đóng. Idempotent, không side-effect, không DB write."""
    ec = (getattr(doc, "effectiveness_check", None) or "").strip()
    if not ec:
        raise ServiceError(ErrorCode.VALIDATION,
                           _("VR-06: Phải xác minh hiệu quả (effectiveness_check) "
                             "trước khi đóng CAPA."),
                           message_code="FIN-007")
    if ec != "Effective":
        raise ServiceError(ErrorCode.VALIDATION,
                           _("VR-07: effectiveness_check phải = 'Effective' để đóng CAPA "
                             "(hiện tại: {0}).").format(ec),
                           message_code="FIN-007")
```

**Hai field code — KHÔNG nhầm lẫn (quyết định SoT round 12):**

| Trường envelope | Giá trị | Vai trò |
|---|---|---|
| `code` (ErrorCode bucket) | `VALIDATION` (HTTP 422) | FE phân nhánh UX coarse-grained (`isUserFacing` = true → toast/inline, không modal lỗi hệ thống). `FIN-007` KHÔNG nằm trong enum `ErrorCode`/`_HTTP_FOR_CODE` (nếu dùng làm `code` → default HTTP 400 + FE rơi vào nhánh `UNKNOWN`/system-error → leak). |
| `message_code` | `FIN-007` | Domain code ổn định, FE match để render thông báo VI cố định "Chưa xác minh hiệu quả — không thể đóng CAPA" + audit/log. Đồng bộ với `docs/imm-16/05_API_Specification.md` (FIN-007 = VR-07, 422). |

> **Lưu ý:** AC vòng 12 ghi *"RAISE ServiceError VALIDATION code 'FIN-007'"* — đây là gộp 2 field: bucket = `VALIDATION`, domain code = `FIN-007` (qua `message_code`). `advance_capa_state` hiện raise `ServiceError("FIN-007", ...)` (code=`FIN-007` thuần) — giữ NGUYÊN hành vi (AC-4: "advance_capa_state KHÔNG đổi hành vi"), nhưng `assert_capa_effectiveness_gate` là guard MỚI cho 2 path legacy, dùng bucket `VALIDATION` + `message_code='FIN-007'` để API `close_capa_record` bắt được `ServiceError` và trả 422 đúng cho FE.

**Cả 2 đường đóng gọi CÙNG predicate:**

1. `close_capa()` (legacy, `services/imm00.py:539`) — gọi `assert_capa_effectiveness_gate(doc)` **TRƯỚC** `doc.submit()` (sau khi set `effectiveness_check` từ tham số).
2. `capa_record_validate()` (`services/imm16.py:600`) — fire gate khi `status=='Closed'` **BẤT KỂ** `workflow_state` (bỏ điều kiện kép `AND workflow_state=='Closed'`); gọi cùng `assert_capa_effectiveness_gate(doc)` thay literal `if not doc.effectiveness_check`. Vì là controller `validate` (Frappe `frappe.throw`), wrap: bắt `ServiceError` → `frappe.throw(e.message)` để giữ semantics controller (mọi save-to-Closed: controller UI, `set_value` submit đều qua cổng).

**KHÔNG đụng (giữ nguyên hành vi — AC-4/AC-5):**
- `advance_capa_state` (VR-06/VR-07 đã đúng) — workflow API path, KHÔNG đổi.
- `_open_capa_filter()` / `is_capa_open()` — CAPA chưa qua effectiveness vẫn `status NOT IN ('Closed')` → vẫn đếm "mở"; KPI `capa_open`/`capa_overdue` KHÔNG đổi; không CAPA nào kẹt trạng thái lai.
- `perform_effectiveness_check` (IMM-16) — đường set `effectiveness_check` + workflow, không phải đường đóng legacy.

## II.6. Asset Lifecycle Event

**Autoname:** `ALE-.YYYY.-.#######` · **append-only** (in_create=1, no Update/Delete perm)

| Field            | DB Type      | Required | Description                                               | BR/Note |
| ---------------- | ------------ | -------- | --------------------------------------------------------- | ------- |
| `asset`        | varchar(140) | YES      | Link → AC Asset                                          | IDX     |
| `event_type`   | varchar(140) | YES      | commissioned/pm_completed/repair_opened/decommissioned/… | IDX     |
| `timestamp`    | datetime     | YES      | auto = now()                                              | IDX     |
| `actor`        | varchar(200) | YES      | session.user                                              | —      |
| `from_status`  | varchar(50)  | NO       | lifecycle_status trước                                  | —      |
| `to_status`    | varchar(50)  | NO       | lifecycle_status sau                                      | —      |
| `root_doctype` | varchar(140) | NO       | Module gây ra event                                      | —      |
| `root_record`  | varchar(140) | NO       | WO name / IR name / …                                    | —      |
| `notes`        | text         | NO       | Ghi chú bổ sung                                         | —      |

**Event type enum (live — verify `asset_lifecycle_event.json`):**
`commissioned, activated, pm_started, pm_completed, repair_opened, repair_completed, parts_hold_started, parts_hold_resumed, calibration_started, calibration_passed, calibration_failed, incident_reported, out_of_service, restored, decommissioned, transferred, registered, depreciated, depreciation_rules_inherited, depreciation_stopped`

**Schema-delta ADR-001 (A1/A3 + B-2):** QR cấp tài sản — `qr_generated`+`label_printed` đã có trong enum `event_type` (A1/A3 sync JSON; verify `asset_lifecycle_event.json` line 54). **B-2 THÊM option thứ 3 `qr_regenerated`** (verify enum live 2026-06-04: CHƯA có — schema-delta DUY NHẤT của B-2, xem §II.1d-B2):

| event_type | Emit khi | Emit bởi | root_doctype / root_record | Vòng |
|---|---|---|---|---|
| `qr_generated` | Lần đầu sinh `qr_token` (`before_insert` / backfill / token-less on-demand) | `emit_qr_generated` qua `ensure_asset_qr_token` (best-effort) | `AC Asset` / `<asset name>` | A1 |
| `label_printed` | In nhãn QR (1 hoặc batch — **1 event / asset / lần in**) | `emit_label_printed` qua `mark_label_printed` (KHÔNG nuốt lỗi — all-or-nothing) | `AC Asset` / `<asset name>` | **A3** |
| `qr_regenerated` | **Rotate** (sinh-lại) `qr_token` — vô hiệu hoá token cũ + cấp token mới | `emit_qr_regenerated` qua `regenerate_asset_qr_token` (**KHÔNG nuốt lỗi** — sự kiện bảo mật) | `AC Asset` / `<asset name>` | **B-2** |

> Nguồn: [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) D3. Helper: `create_lifecycle_event(...)` (`utils/lifecycle.py:72`). `get_asset_label_data[_batch]` (GET preview) **KHÔNG** emit `label_printed` — chỉ `mark_label_printed` (POST, người dùng thực sự in) ghi. Xem §II.1.8b. `qr_regenerated` ghi **1 event / lần rotate**, `change_summary`/`notes` **KHÔNG chứa token thô** (xem §II.1.8d). Xem §II.1.8d.

### II.6a. 8 loại sự kiện cho các epic P1 (Đợt 0)

Thêm 8 option vào `Asset Lifecycle Event.event_type` theo tài liệu BA 16 yêu cầu §10.1 mục 4 (enum từ 30 lên 38 loại). Slug theo quy ước snake_case sẵn có (tài liệu BA ghi dạng nhãn `Inspection Passed`…). Đợt 0 chỉ thêm schema; nơi phát do từng epic làm.

| event_type | Nghĩa | Epic phát |
|---|---|---|
| `inspection_passed` | Kiểm định đạt | E2 |
| `inspection_failed` | Kiểm định không đạt (thiết bị chuyển Out of Service) | E2 |
| `stocktake_found` | Kiểm kê: thiết bị có mặt | E3 |
| `stocktake_missing` | Kiểm kê: thiết bị thiếu | E3 |
| `recall_blocked` | Khoá sử dụng do thu hồi | E8 |
| `recall_cleared` | Gỡ khoá thu hồi (đã khắc phục / không bị ảnh hưởng) | E8 |
| `donation_received` | Tiếp nhận thiết bị tài trợ, viện trợ, tặng cho | E7 |
| `disposal_decided` | Có quyết định thanh lý / tiêu huỷ | E4 |

Test: `tests/imm00/test_imm00_lifecycle_event_types.py` (JSON + meta sau migrate). Nhãn tiếng Việt trên timeline thêm khi epic bắt đầu phát sự kiện.

## II.7. Incident Report

**Autoname:** `IR-.YYYY.-.####` · **is_submittable:** 1

| Field                          | DB Type      | Required | Description                           | BR/Note                     |
| ------------------------------ | ------------ | -------- | ------------------------------------- | --------------------------- |
| `asset`                      | varchar(140) | YES      | Link → AC Asset                      | IDX                         |
| `severity`                   | varchar(20)  | YES      | Minor / Major / Critical              | —                          |
| `status`                     | varchar(50)  | YES      | Draft/Open/Under Investigation/Closed | IDX                         |
| `incident_datetime`          | datetime     | YES      | Thời điểm xảy ra                  | —                          |
| `reporter`                   | varchar(200) | YES      | Link → User; auto = session.user     | —                          |
| `description`                | text         | YES      | Mô tả sự cố                       | —                          |
| `patient_affected`           | tinyint(1)   | NO       | Có bệnh nhân bị ảnh hưởng      | —                          |
| `patient_impact_description` | text         | COND     | reqd nếu patient_affected=1          | VR-00-24                    |
| `reported_to_byt`            | tinyint(1)   | NO       | Đã báo cáo BYT                    | reqd nếu severity=Critical |
| `byt_report_date`            | date         | COND     | Ngày báo cáo BYT                   | reqd nếu reported_to_byt=1 |
| `linked_capa`                | varchar(140) | NO       | Link → IMM CAPA Record               | bidirectional               |
| `linked_repair_wo`           | varchar(140) | NO       | Link → Repair Work Order             | —                          |
| `resolution_notes`           | text         | COND     | reqd khi close incident               | —                          |
| `closed_date`                | date         | NO       | auto khi close                        | —                          |

## II.8. Service Contract

**Autoname:** naming_series · **is_submittable:** 0 (không submit — quản lý qua workflow_state trực tiếp) · **track_changes:** 1

| Field                    | DB Type      | Required | Description                                              | BR/Note                                                                    |
| ------------------------ | ------------ | -------- | -------------------------------------------------------- | -------------------------------------------------------------------------- |
| `contract_code`        | varchar(140) | YES      | Mã hợp đồng                                          | Unique key hiển thị                                                      |
| `contract_title`       | varchar(140) | YES      | Tiêu đề hợp đồng                                   | —                                                                         |
| `supplier`             | varchar(140) | YES      | Link → AC Supplier                                      | NCC cung cấp dịch vụ                                                    |
| `contract_type`        | varchar(50)  | YES      | Loại: Bảo hành/Bảo trì/Hiệu chuẩn/Dịch vụ khác | —                                                                         |
| `contract_start`       | date         | YES      | Ngày bắt đầu                                         | —                                                                         |
| `contract_end`         | date         | YES      | Ngày kết thúc                                         | IDX; scheduler `check_service_contract_expiry` cảnh báo 90/60/30 ngày |
| `sign_date`            | date         | NO       | Ngày ký                                                | —                                                                         |
| `contract_value`       | decimal      | NO       | Giá trị HĐ (VND)                                      | Currency                                                                   |
| `amount_in_words`      | Small Text   | NO       | Số tiền bằng chữ (VN)                                | Auto-gen bởi `num_to_words_vi()` trong Wave 2                           |
| `auto_renew`           | tinyint(1)   | NO       | Tự gia hạn?                                            | Check                                                                      |
| `sla_response_hours`   | int          | NO       | Cam kết phản hồi SLA (giờ)                           | Bổ sung Wave 2                                                            |
| `coverage_description` | text         | NO       | Phạm vi dịch vụ                                       | —                                                                         |
| `covered_assets`       | Table        | NO       | Child → Service Contract Asset                          | Danh sách thiết bị được bao phủ                                     |
| `notes`                | Text Editor  | NO       | Ghi chú                                                 | —                                                                         |

> `amount_in_words` và `sla_response_hours` được bổ sung trong Wave 2 (commit `41fabd8`, 2026-05-16).
> Controller: `service_contract.py` — tự điền `amount_in_words` qua `num_to_words_vi(contract_value)` trước khi lưu.

## II.9. AC Location

**File:** `assetcore/assetcore/doctype/ac_location/ac_location.json`
**Autoname:** `AC-LOC-.YYYY.-.####` · **is_tree:** 1 (NestedSet, `parent_location`) · **track_changes:** 1

| Field | DB Type | Required | Description | BR/Note |
|---|---|---|---|---|
| `location_name` | varchar(140) | YES | Tên vị trí | in_list_view |
| `location_code` | varchar(140) | NO | Mã vị trí | UNIQUE; set_only_once; trống → tự sinh series |
| `parent_location` | varchar(140) | NO | Link → AC Location | NestedSet parent |
| `is_group` | tinyint(1) | NO | Là node nhóm (tree) | default 0 |
| `clinical_area_type` | varchar(50) | NO | ICU/OR/Lab/Imaging/General Ward/Storage/Office | search_index |
| `infection_control_level` | varchar(50) | NO | Standard/Enhanced/Isolation | — |
| `power_backup_available` | tinyint(1) | NO | Có UPS/máy phát | — |
| `dept_head` | varchar(140) | NO | Link → User, label **"Người phụ trách"** | Người chịu trách nhiệm vị trí |
| `contact_phone` | varchar(140) | NO | Data, label **"Số liên hệ"** | `fetch_from: dept_head.phone` — tự điền từ SĐT người phụ trách, có thể override |
| `notes` | Small Text | NO | Ghi chú | — |

> **Đổi schema (2026-05-19, patch `v3_1.007_ac_location_simplify_contacts`):** Bỏ `emergency_contact` (Data) và `technical_contact` (Link User). Gộp về 1 người phụ trách (`dept_head`) + 1 số liên hệ tự fetch (`contact_phone`). Migrate dữ liệu: `emergency_contact → contact_phone`, `technical_contact → dept_head` (nếu trống) trước khi drop cột.
>
> **Ghi chú FE:** `fetch_from: dept_head.phone` là cơ chế Frappe Desk. Vue FE (`ReferenceDataView.vue`) tự fetch phía client qua `frappe.client.get_value` (lấy `phone`, fallback `mobile_no`) khi đổi người phụ trách — không ghi đè khi đang load dữ liệu edit.

---

## II.10. User Account & Approval (Frappe User extension)

IMM-00 KHÔNG tạo DocType riêng cho người dùng — mở rộng Frappe **User** bằng Custom Fields (`assetcore/setup/install.py::_USER_CUSTOM_FIELDS`). Quản lý qua API `assetcore/api/user.py` + view FE `/user-profiles`.

| Field | DB Type | Description | BR/Note |
|---|---|---|---|
| `imm_approval_status` | Select | `''` / Pending / Approved / Rejected | **default `''`** (KHÔNG phải Pending — xem invariant) |
| `imm_approved_by` | Link → User | Người duyệt | read_only, stamp khi approve |
| `imm_approved_at` | Datetime | Thời điểm duyệt | read_only |
| `imm_rejection_reason` | Small Text | Lý do từ chối | set khi reject |
| `ac_department` | Link → AC Department | Khoa/phòng | — |

**Invariant trạng thái duyệt (BR-00-USR-01):**
`Pending ⟺ enabled=0` — chỉ user qua luồng **self-signup** (`auth_service.register_user` → tạo User `enabled=0` + `Pending`) mới mang trạng thái này; user `enabled=1` LUÔN đã có quyền truy cập ⇒ phải là `Approved` (hoặc `''` nếu nằm ngoài luồng IMM, vd Administrator).

**Luồng:**
1. **Self-signup** (`/register`, guest) → `register_user` → User `enabled=0`, `imm_approval_status=Pending` → notify admin.
2. **Admin duyệt** (`/user-profiles/:user`, view `UserProfileFormView.vue`, nút Duyệt/Từ chối chỉ hiện khi `Pending`) → `approve_registration` → approve: `enabled=1` + `Approved` + stamp `approved_by/at`; reject: `enabled=0` + `Rejected` + reason.
3. **Admin tạo trực tiếp** (`create_system_user`) → bỏ qua luồng duyệt → `enabled=1` + `Approved` ngay.

> **Sửa thiết kế (2026-06-01, patch `v3_2.007_reconcile_user_approval_status`):** Custom Field cũ đặt `default='Pending'`. Hậu quả: mọi User tạo ngoài 3 luồng trên (test fixture, ERPNext desk, bench, import) inherit `Pending` dù `enabled=1` → badge "Chờ duyệt" giả trên `/user-profiles`, không có gate duyệt thật phía sau (root-cause user phản ánh "không thấy logic"). Fix: (a) `default` → `''`; (b) `_reconcile_approval_status_field()` ép default lệch về `''` trên Custom Field đã tồn tại (idempotent, chạy trong `after_migrate`); (c) patch backfill `enabled=1 AND Pending → Approved` (stamp `approved_by=Administrator`), Administrator → `''`. Self-signup `enabled=0 + Pending` giữ nguyên.

---

## II.x. Bảo mật endpoint tra trạng thái đăng nhập (BR-00-USR-02 — chống user enumeration)

> **Sửa thiết kế bảo mật (2026-06-01, security finding MEDIUM — user enumeration / information disclosure).**

**Vấn đề gốc (thiết kế cũ G5):** `auth.check_account_status(email)` là endpoint `allow_guest` trả nhãn **phân biệt** cho BẤT KỲ email nào mà **không cần chứng minh biết mật khẩu**:
- `not_found` (email chưa đăng ký) **vs** `active`/`pending`/`rejected`/`disabled` (email đã đăng ký) → kẻ tấn công liệt kê được email nào tồn tại trong hệ thống.
- `pending`/`rejected`/`disabled` → lộ trạng thái tài khoản của email bất kỳ.
- Rate-limit chỉ theo IP (10/60s), không theo email.

**Bằng chứng luồng login thật (frappe/auth.py `LoginManager.authenticate`, dòng 270-281):**
- Frappe xác thực **mật khẩu TRƯỚC** (`find_by_credentials`). Sai mật khẩu → `fail("Invalid login credentials")`.
- **Chỉ khi mật khẩu đúng** mà `enabled=0` (bao trùm MỌI Pending/Rejected/Disabled vì các trạng thái này luôn `enabled=0`) → `fail("User disabled or missing")` — nhãn KHÁC, nhưng **chỉ phát ra sau khi mật khẩu đúng**.
- Kết luận: **đã có sẵn tín hiệu hậu-xác-thực**. Không cần (và không được) một endpoint guest để phân biệt trạng thái nhạy cảm trước khi user chứng minh biết mật khẩu.

**Nguyên tắc thiết kế (MANDATORY):**
- Endpoint guest **KHÔNG** được phân biệt "email tồn tại hay không" và **KHÔNG** lộ trạng thái nhạy cảm (pending/rejected/disabled) trước khi user chứng minh biết mật khẩu.
- Trạng thái nhạy cảm chỉ được surface **SAU KHI mật khẩu đúng**.

**Thiết kế mới (2 endpoint tách bạch):**

1. **`check_account_status(email)`** — `allow_guest`, **non-enumerable**:
   - Trả **một nhãn đồng nhất `unknown`** cho cả email không tồn tại VÀ email active/pending/rejected/disabled. Không bao giờ tiết lộ tồn tại hay trạng thái.
   - Rate-limit kép: per-IP (10/60s) **và** per-email (5/60s) để chống dò hàng loạt.
   - Giữ lại chỉ để FE có một probe "không cần phân biệt gì" — vì nó không còn lộ gì, không còn là vector enumeration.

2. **`account_state(usr, pwd)`** — endpoint MỚI, `allow_guest` nhưng **password-gated**:
   - Bước 1: xác thực mật khẩu qua `frappe.utils.password.check_password(usr, pwd)`. **Sai mật khẩu / email không tồn tại** → trả nhãn ĐỒNG NHẤT `invalid_credentials` (timing đồng nhất, không phân biệt email tồn tại hay không).
   - Bước 2 (chỉ khi mật khẩu ĐÚNG): trả trạng thái chính xác `pending`/`rejected`/`disabled`/`active` để FE render thông báo đăng nhập đúng.
   - Rate-limit kép per-IP (10/60s) + per-email (5/60s). Không trả role/profile/dữ liệu nghiệp vụ — chỉ 1 nhãn trạng thái.
   - Lý do dùng `account_state` thay vì đọc message `"User disabled or missing"` từ `/api/method/login`: tránh phụ thuộc chuỗi message nội bộ của Frappe (dễ vỡ khi nâng cấp core) và Frappe login với `enabled=0` không tạo session — `account_state` là contract ổn định, không sửa core.

**Luồng FE login mới (`LoginView.vue`):**
1. Gọi `/api/method/login(usr, pwd)`.
2. Thành công → vào app.
3. Thất bại → gọi `account_state(usr, pwd)` (đưa CHÍNH mật khẩu user vừa nhập):
   - `pending`/`rejected`/`disabled` → hiển thị thông báo trạng thái tương ứng (chỉ tới được đây khi mật khẩu đúng ⇒ thông báo chính xác, an toàn).
   - `invalid_credentials` (sai mật khẩu HOẶC email không tồn tại) → thông báo trung lập "email/mật khẩu không đúng" — KHÔNG phân biệt được email tồn tại hay không.
   - `active` → mật khẩu đúng + tài khoản bình thường nhưng login vẫn fail (vd 2FA / IP / giờ login) → thông báo chung.

**Tradeoff UX:** không còn phân biệt "email chưa đăng ký" vs "sai mật khẩu" (cả hai → cùng thông báo trung lập) — đây là chuẩn an toàn (GitHub/Google đều làm vậy). Thông báo pending/rejected/disabled **vẫn hiện đúng** nhưng chỉ khi user nhập đúng mật khẩu, đó là hành vi mong muốn.

---

# Phần III — Service Layer

## III.1. File: `assetcore/services/imm00.py`

| Function                            | Signature thực (từ code)                                                                                      | Output                            | Caller modules           | Mô tả                                                                                                                            |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------- | --------------------------------- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| `log_audit_event()`               | `(**kwargs) -> str`                                                                                           | audit_trail_name: str             | Tất cả IMM modules     | Re-export từ `utils.lifecycle`; tạo IMM Audit Trail bất biến SHA-256 chain                                                   |
| `create_lifecycle_event()`        | `(**kwargs) -> str`                                                                                           | event_name: str                   | IMM-04, 09, 11, 12, 13   | Re-export từ `utils.lifecycle`; tạo Asset Lifecycle Event append-only                                                          |
| `verify_audit_chain()`            | `(asset: str) -> dict`                                                                                        | `{valid, count, broken_at?}`    | QA, API                  | Re-export từ `utils.lifecycle`; duyệt SHA-256 chain                                                                            |
| `transition_asset_status()`       | `(asset_name, to_status, actor=None, reason="", root_doctype=None, root_record=None) -> None`                 | None                              | IMM-09, 12, 13           | Đổi lifecycle_status + gọi `create_lifecycle_event(event_type=_lifecycle_event_for(to, **from**=prev))` + log_audit_event + _sync_downtime_log. **RC-09 (Vòng 14):** event nhãn theo (from,to) ⇒ `Out of Service→Active`=`restored` (ĐÚNG 1 ALE, single-emit SoT), các đường khác về Active=`activated`. **Decommissioned:** `_suspend_all_schedules` + `_cancel_pending_depreciation` + `_record_depreciation_stopped` (BR-00-24); **Out of Service:** `_pause_depreciation_on_oos` (BR-00-25); **Active từ prev=Out of Service:** `_reschedule_pending_depreciation_on_restore` (BR-00-25, KHÔNG còn emit ALE — chỉ audit) |
| `_lifecycle_event_for()`          | `(to_status, from_status="") -> str`                                                                          | event_type: str                   | (internal — `transition_asset_status` + `ac_asset.on_update`) | **SỬA (RC-09, BR-00-27, Vòng 14).** Thêm tham số `from_status`. Map (from,to)→event_type: `to='Active'` ∧ `from='Out of Service'`→`restored`; `to='Active'` ∧ from khác→`activated`; còn lại theo bảng §II.1. SoT nhãn `restored`/`activated` cho 2 call-site (service + controller workflow path) — fix tại helper áp dụng đồng nhất. Thuần (no I/O). |
| `_cancel_pending_depreciation()` | `(asset_name) -> int`                                                                          | `cancelled_count: int`            | (internal, gọi bởi `transition_asset_status`) | **(RC-07, BR-00-24).** Tên hàm THẬT trong code (doc §II.1c dùng `_..._on_decommission` là drift). Hủy mọi kỳ `AC Asset Depreciation Schedule.status='Pending'` → `'Cancelled'`; `Executed` bất biến; idempotent. Audit tách ở `_record_depreciation_stopped` (≥1 hủy → 1 ALE `depreciation_stopped` + 1 IMM Audit Trail). Xem §II.1c. |
| `_resolve_oos_start_date()` | `(asset_name) -> date \| None`                                                                          | `date` hoặc `None`            | (internal, BR-00-25) | **MỚI (RC-08, BR-00-25).** SoT mốc bắt đầu OoS: (1) `start_time` Downtime Log đang mở; (2) fallback `creation` ALE `out_of_service` gần nhất; cả 2 thiếu → `None` (caller no-op, KHÔNG raise). Xem §II.1e. |
| `_pause_depreciation_on_oos()` | `(asset_name, actor=None) -> int`                                                                          | `pending_count: int`            | (internal, gọi bởi `transition_asset_status` nhánh Out of Service) | **MỚI (RC-08, BR-00-25).** Best-effort: ghi 1 ALE `out_of_service` note `'depreciation paused'` + số kỳ Pending tạm dừng. 0 Pending → no-op. KHÔNG đụng dữ liệu KH (PAUSE thực thi bởi filter executor). Lỗi audit KHÔNG vỡ transition. Xem §II.1e. |
| `_reschedule_pending_depreciation_on_restore()` | `(asset_name, actor=None) -> dict`                                                                          | `{rescheduled:N, oos_days:int}`            | (internal, gọi bởi `transition_asset_status` nhánh Active từ prev=Out of Service) | **MỚI (RC-08, BR-00-25).** Dời `scheduled_date` mọi kỳ Pending `+= oos_days`; `Executed`/`Cancelled` bất biến; GIỮ `depreciation_amount`/`period_number`/số kỳ. `oos_start` None / `oos_days<=0` → no-op không raise. ≥1 dời → **CHỈ** 1 IMM Audit Trail `State Change` (best-effort) — **RC-09 (Vòng 14): KHÔNG còn emit ALE `restored`** (ALE `restored` do `transition_asset_status` emit, single-emit). Diệt phantom catch-up. Xem §II.1e. |
| `validate_asset_for_operations()` | `(asset_name) -> None`                                                                                        | None / raises                     | IMM-08, 09, 11           | Gate: frappe.throw nếu lifecycle_status ∈ {Out of Service, Decommissioned}                                                       |
| `get_sla_policy()`                | `(priority, risk_class=None) -> dict`                                                                         | policy_dict hoặc `{}`          | IMM-08, 09, 11           | Tra SLA exact (priority × risk_class) rồi fallback is_default                                                                    |
| `create_capa()`                   | `(asset, source_type, source_ref, severity, description, responsible, due_days=30) -> str`                    | capa_name: str                    | IMM-09, 11, 12, 16       | Tạo IMM CAPA Record status=Open, ghi Audit Trail. **⚠️ SoT severity note (Vòng 13, RC-CAPA-ESC):** hàm này CHỈ set field `severity` (Minor/Major/Critical) — KHÔNG set `imm_risk_level`. Do đó escalation IMM-16 (`_escalate_capa`) phải đọc **effective-risk** = `imm_risk_level` khi High/Critical else fallback `severity` normalized (`_capa_escalation_severity`, xem `docs/imm-16/04 §VI.2.1`), nếu không CAPA `severity=Critical` sẽ không bao giờ leo thang. KHÔNG đổi chữ ký `create_capa` round này. |
| `assert_capa_effectiveness_gate()` | `(doc) -> None`                                                                                             | None / raises ServiceError       | SoT guard (round 12)     | **SoT cổng hiệu quả (INVARIANT-1, VR-06/VR-07).** Raise `ServiceError(VALIDATION, message_code='FIN-007')` nếu `effectiveness_check` null/rỗng (VR-06) hoặc != `Effective` (VR-07). Idempotent, no DB write. Gọi bởi `close_capa()` + `capa_record_validate()`. Xem §II.5.a |
| `close_capa()`                    | `(capa_name, root_cause, corrective_action, preventive_action, effectiveness_check=None, actor=None) -> None` | None / raises                     | IMM-12, QA               | Đóng CAPA: set 3-field + effectiveness_check → **`assert_capa_effectiveness_gate(doc)` (round 12, TRƯỚC submit)** → status=Closed, submit, ghi Audit Trail (change_summary có effectiveness) + ALE. RAISE FIN-007 nếu chưa qua cổng (KHÔNG submit, KHÔNG đổi Closed) |
| `create_transfer_request()`       | `(data: dict) -> dict`                                                                                        | `{name, status}`                | API                      | Tạo phiếu luân chuyển Asset Transfer status=Pending Approval                                                                   |
| `approve_transfer_request()`      | `(name: str) -> dict`                                                                                         | `{name, status}`                | API                      | Phê duyệt phiếu: cập nhật vị trí asset + notify requester                                                                   |
| `reject_transfer_request()`       | `(name, rejection_reason) -> dict`                                                                            | `{name, status}`                | API                      | Từ chối phiếu luân chuyển                                                                                                     |
| `confirm_receipt()`               | `(name, handover_notes="") -> dict`                                                                           | `{name, status, received_by}`   | API                      | Bên nhận xác nhận tiếp nhận (status → Received)                                                                             |
| `cancel_transfer_request()`       | `(name) -> dict`                                                                                              | `{name, status}`                | API                      | Hủy phiếu (chỉ Pending/Rejected)                                                                                                |
| `transfer_asset()`                | `(asset_name, to_location, to_department=None, to_custodian=None, transfer_doc=None, actor=None) -> None`     | None                              | approve_transfer_request | Cập nhật location/department/custodian + ghi lifecycle event + audit                                                             |
| `is_capa_overdue()`               | `(status, due_date, ref_date=None) -> bool`                                                                   | bool                              | SoT predicate            | **SoT thuần** CAPA overdue: `status NOT IN ('Closed') AND due_date IS NOT NULL AND due_date < ref_date` (strict `<`)               |
| `_overdue_capa_filter()`          | `(ref_date=None) -> dict`                                                                                     | dict filter                       | SoT filter-builder       | **SoT filter** cho count/get_all/get_list — KPI/scorecard/quality-dash/drill ĐỀU gọi (byte-for-byte). Null-guard qua `between [floor, ref-1]` |
| `is_capa_open()`                  | `(status) -> bool`                                                                                            | bool                              | SoT predicate            | **SoT thuần** CAPA open (chưa đóng): `status NOT IN ('Closed')`. `'open'` = SUPERSET của `'overdue'` (Overdue VẪN open). None/rỗng → open |
| `_open_capa_filter()`             | `() -> dict`                                                                                                  | dict filter                       | SoT filter-builder       | **SoT filter** capa_open cho count/get_all/get_list — KPI dashboard / scorecard `capa_open_count` / quality-dash `capa_open` / drill `list_capas(not_closed=1)` / `get_capa_aging` `total_open` / **IMM-16 gate** (`check_asset_compliance_status` BR-16-09: Critical-CAPA-open ENFORCEMENT — `gate_wo_submit` IMM-08/09 + commissioning IMM-04) ĐỀU gọi (byte-for-byte). Bất biến dưới cron flip ('Overdue' VẪN ∈ tập mở → gate VẪN block). |

**Filter composition tại API layer — `list_capas` (BR-00-16, Self-Correction bug #4 Vòng 12).** `api/imm00.py::list_capas` nhận `status` (explicit) + `not_closed`/`overdue` (virtual). Cả hai đặt điều kiện trên field `status` ⇒ KHÔNG được dùng `filters.update(_open_capa_filter())` lên một filter-**dict** đã có `filters["status"]` (key trùng → clobber, biến AND thành either-or). Cách build đúng:

```python
conds = [[_DT_CAPA, "status", "=", status]] if status else []
if capa_type: conds.append([_DT_CAPA, "capa_type", "=", capa_type])
if asset:     conds.append([_DT_CAPA, "asset", "=", asset])
if int(overdue):          # overdue ⊂ open → thắng not_closed
    from assetcore.services.imm00 import _overdue_capa_filter
    for f, op, val in _as_conditions(_overdue_capa_filter()):
        conds.append([_DT_CAPA, f, op, val])
elif int(not_closed):
    from assetcore.services.imm00 import _open_capa_filter
    for f, op, val in _as_conditions(_open_capa_filter()):
        conds.append([_DT_CAPA, f, op, val])
# frappe.db.count(_DT_CAPA, filters=conds) và frappe.get_list(_DT_CAPA, filters=conds, ...)
# DÙNG CÙNG `conds` → pagination.total == len(items).
```

`_as_conditions(d)` = helper biến SoT dict (`{"status": ["not in", ["Closed"]], "due_date": ["between", [...]]}`) thành các tuple `(field, op, value)` để spread vào list-of-conditions. List-format cho phép 2 điều kiện cùng field `status` ⇒ AND thật. SoT filter-builder (`_open_capa_filter`/`_overdue_capa_filter`) **giữ nguyên** dict shape (không đổi — KPI dashboard/scorecard vẫn dùng trực tiếp); chỉ riêng `list_capas` (nơi có thể trùng field với explicit `status`) chuyển sang list-format.
| `check_capa_overdue()`            | `() -> None`                                                                                                  | None                              | Scheduler daily          | Flip {Open, In Progress, Pending Verification} quá hạn → Overdue + email QA. Idempotent + null-guard. Cùng INVARIANT SoT. KHÔNG đổi capa_open count (Overdue vẫn open) |
| `check_vendor_contract_expiry()`  | `() -> None`                                                                                                  | None                              | Scheduler daily          | Cảnh báo HĐ NCC 90/60/30 ngày                                                                                                  |
| `byt_expiry_filter()`             | `(bucket: str) -> dict`                                                                                       | dict filter                       | SoT filter-builder       | **SoT filter** số ĐKLH BYT sắp/đã hết hạn (BR-00-17). `'expiring'` → `{"byt_reg_expiry": ["between", [today, today+BYT_EXPIRY_SOON_DAYS]]}`; `'expired'` → `{"byt_reg_expiry": ["<", today]}`. CẢ HAI bucket loại bản ghi `byt_reg_expiry IS NULL/''` (chưa khai ĐKLH ≠ hết hạn). KPI `dashboard.get_overview` (count) + drill `list_assets(byt_status=…)` (list) gọi CÙNG helper → card == drill byte-for-byte. `BYT_EXPIRY_SOON_DAYS = 30` (named const, KHÔNG literal). |
| `check_registration_expiry()`     | `() -> None`                                                                                                  | None                              | Scheduler daily          | Cảnh báo BYT expiry 90/60/30/7 ngày                                                                                             |
| `check_insurance_expiry()`        | `() -> None`                                                                                                  | None                              | Scheduler daily          | Cảnh báo bảo hiểm 90/60/30/7 ngày                                                                                             |
| `check_service_contract_expiry()` | `() -> None`                                                                                                  | None                              | Scheduler daily          | Cảnh báo hợp đồng dịch vụ 90/60/30 ngày                                                                                    |
| `rollup_asset_kpi()`              | `() -> None`                                                                                                  | None                              | Scheduler monthly        | Rollup MTTR avg + uptime_pct cho từng asset                                                                                       |

### III.1a. SoT predicate — số ĐKLH BYT sắp/đã hết hạn (`byt_expiry_filter`, BR-00-17)

**Bối cảnh / lỗi thiết kế gốc (Self-Correction Vòng 31):** KPI "Đăng ký lưu hành Bộ Y tế" được đếm bằng **literal inline** trong `api/dashboard.py:62-63`
(`{"byt_reg_expiry": ["between", [today, today+30]]}` và `{"byt_reg_expiry": ["<", today]}`), trong khi `list_assets` (`api/imm00.py`) **không có** param `byt_status`
→ ô KPI **không drill được** (FE `get_overview` field `byt_expiring_30d`/`byt_expired` không có tile tiêu thụ; `AssetListView.vue` không có chip lọc theo ĐKLH).
Hệ quả: count KPI tồn tại nhưng không kiểm chứng được bằng danh sách → vi phạm INVARIANT "count == drill" (giống bug BR-08-12 PM due-soon & BR-05-15 depreciation).

**Fix:** rút predicate về **một** hàm SoT module-level `byt_expiry_filter(bucket)` (đặt cạnh `due_soon_filter`/`_overdue_capa_filter` trong `services/imm00.py`), gọi từ CẢ HAI read-path:
KPI count (`dashboard.get_overview`) **và** drill list (`list_assets(byt_status=…)`).

```python
BYT_EXPIRY_SOON_DAYS = 30  # NĐ98/2021 — cửa-sổ cảnh báo trước hạn cho dashboard quản trị (named const, KHÔNG literal)

def byt_expiry_filter(bucket: str) -> dict:
    """SoT (BR-00-17): filter dict cho 'số ĐKLH BYT sắp/đã hết hạn'.

    bucket = 'expiring' → byt_reg_expiry BETWEEN [today, today + BYT_EXPIRY_SOON_DAYS] (2 biên inclusive).
    bucket = 'expired'  → byt_reg_expiry < today (strict '<'; expiry == today CHƯA hết hạn).
    CẢ HAI bucket LOẠI bản ghi byt_reg_expiry IS NULL/'' — thiết bị CHƯA khai số ĐKLH
    KHÔNG phải 'hết hạn' (NĐ98: nghĩa vụ khai báo khác với nghĩa vụ gia hạn). Loại NULL/''
    qua điều kiện `["is", "set"]` (Frappe) — KHÔNG để between/`<` ngầm bắt chuỗi rỗng.

    INVARIANT (đo được): cùng DB →
      get_overview().assets.byt_expiring_30d == total của list_assets(byt_status='expiring')
      get_overview().assets.byt_expired     == total của list_assets(byt_status='expired')
    byte-for-byte (cùng predicate, cùng vendor scope). bucket khác → caller bỏ qua (no-op, KHÔNG throw).

    Ý nghĩa NĐ98/2021: số đăng ký lưu hành (ĐKLH) là điều kiện pháp lý để thiết bị y tế
    được lưu hành/sử dụng. ĐKLH hết hạn → thiết bị có thể phải dừng khai thác lâm sàng →
    tile danh sách phải drill được để Phòng QLTBYT rà soát & khởi tạo gia hạn kịp thời.
    """
```

**Khung tham chiếu (giống pattern đã ship):** `due_soon_filter` (BR-08-12, IMM-08) và `is_fully_depreciated` (BR-05-15, IMM-05) — cùng nguyên tắc "một predicate SoT, count == drill".

**Grep-guard (CI / review):** sau fix, `grep -n "byt_reg_expiry.*between\|byt_reg_expiry.*\[\"<\"" assetcore/api/dashboard.py assetcore/api/imm00.py` → **0 occurrence** literal-window NGOÀI thân `byt_expiry_filter`. `check_registration_expiry` (scheduler daily 90/60/30/7 — exact-day match, KHÔNG window) KHÔNG bị guard này tác động (predicate khác mục đích → giữ nguyên).

### III.1b. SoT — Giá trị còn lại "hiệu dụng" (`effective_book_value`, BR-05-13 / RC-06)

**Bối cảnh / lỗi thiết kế gốc (Self-Correction 2026-06-03 — falsy-zero):** giá trị còn lại của tài sản (`current_book_value`) được suy ra ở **3 nơi BE** bằng idiom `float(a.get("current_book_value") or gross)`:

| # | Call-site | File:line | Dùng book để |
|---|---|---|---|
| 1 | `compute_depreciation` (payload sau khi chạy KH 1 asset) | `api/imm00.py:1640` | trả `book_value` cho FE |
| 2 | `_depr_enrich_row` (làm giàu mỗi dòng list) | `api/imm00.py:2232` | gán `current_book_value` enriched cho drill + nuôi `is_fully_depreciated` |
| 3 | `get_depreciation_stats` (KPI tổng) | `api/imm00.py:2355` | cộng `total_book` + `by_category[cat]` + nuôi `is_fully_depreciated` (đếm `fully_depreciated`) |

**Lỗi:** `or` là toán tử **falsy**, KHÔNG phân biệt 2 trạng thái KHÁC NHAU của `current_book_value`:

- `None` (asset CHƯA từng chạy KH → field NULL) → **đúng** phải fallback `gross` (nguyên giá ban đầu).
- `0.0` (asset đã khấu hao **hết** về 0 — `residual=0`, giá trị đã chạy & lưu hợp lệ) → `0.0 or gross` **trả nhầm `gross`** (phantom).

Hệ quả (đếm sai + cộng sai khi asset khấu hao hết về đúng 0):

1. **`fully_depreciated` đếm thiếu:** asset `gross>0, residual=0, configured, current_book_value=0.0` đáng lẽ `is_fully_depreciated()=True` (book `0 ≤ residual+1`). Nhưng book bị thổi về `gross > residual+1` → predicate trả **False** → KHÔNG được đếm.
2. **`total_book_value` over-count phantom:** cùng asset cộng nhầm `gross` thay vì `0.0` → tổng "Giá trị còn lại" của Hub bị thổi phồng. `by_category[cat]` cũng over-count `gross`.
3. **FE hiện sai:** cột "Giá trị còn lại" của asset đã KH hết hiện `gross` thay vì `0đ`.

**Fix — SoT DUY NHẤT** đặt trong `services/depreciation.py`:

```python
def effective_book_value(asset_row: dict) -> float:
    """SoT (BR-05-13): giá trị còn lại "hiệu dụng" của tài sản.

    Phân biệt rõ None vs 0.0 — KHÔNG dùng idiom falsy `current_book_value or gross`:
      - current_book_value IS NONE (NULL — asset CHƯA từng chạy KH) → trả gross
        (nguyên giá; hành vi cũ với asset chưa khấu hao GIỮ NGUYÊN, không regression).
      - current_book_value đã set (kể cả 0.0) → trả float(current_book_value)
        (giá trị thật đã lưu; asset KH hết về 0 trả 0.0, KHÔNG phantom gross).

    gross = float(gross_purchase_amount or 0). Pure (không đụng DB) — caller đã
    có sẵn current_book_value & gross_purchase_amount trong dict.

    SoT DUY NHẤT: cả 3 call-site BE (compute_depreciation, _depr_enrich_row,
    get_depreciation_stats) PHẢI gọi hàm này — KHÔNG inline lại `or gross`
    (drift risk → count/total sai kiểu falsy-zero). is_fully_depreciated cũng
    suy book qua hàm này (nhất quán count == drill).
    """
    gross = flt(asset_row.get("gross_purchase_amount") or 0)
    raw_book = asset_row.get("current_book_value")
    return flt(raw_book) if raw_book is not None else gross
```

**Wiring (3 call-site BE + 1 predicate SoT — XOÁ idiom `or gross` inline):**
- `compute_depreciation()` (api/imm00.py:~1640): `book_value = effective_book_value(a)` (lazy-import). `a` đã có `current_book_value` + `gross_purchase_amount` từ `frappe.db.get_value`.
- `_depr_enrich_row()` (api/imm00.py:~2232): `book_value = effective_book_value(a)` → gán `a["current_book_value"]`. Dòng enriched này nuôi cả drill rows lẫn `is_fully_depreciated` (list_assets path).
- `get_depreciation_stats()` (api/imm00.py:~2355): `book = effective_book_value(a)` → cộng `total_book` + `by_category[cat]` + truyền `current_book_value=book` vào dict gọi `is_fully_depreciated`.
- `is_fully_depreciated()` / SoT predicate (services/depreciation.py): nhánh suy book hiện tại (`book = flt(raw_book) if raw_book is not None else gross`, dòng ~188) **gọi lại** `effective_book_value(asset_row)` → 1 chỗ DUY NHẤT định nghĩa "None→gross, set→giá-trị-thật". Hành vi predicate KHÔNG đổi (logic byte-for-byte) — chỉ rút về SoT chung.

**INVARIANT (sau fix — đo trên data-live):**

| ID | Phát biểu |
|---|---|
| INV-DEP-6 | asset `gross>0 ∧ residual=0 ∧ configured ∧ current_book_value=0.0` → `is_fully_depreciated()=True` → được `get_depreciation_stats().fully_depreciated` đếm (trước: bị loại do book thổi về gross). |
| INV-DEP-7 | `total_book_value` & `by_category[cat]` KHÔNG cộng phantom `gross` cho asset book=0.0 (cộng đúng `0.0`). |
| INV-DEP-8 | `current_book_value IS NULL/None` → `effective_book_value == gross` (asset chưa chạy KH GIỮ hành vi cũ, no regression); `current_book_value=0.0` → `== 0.0`. |
| INV-DEP-5 | (giữ nguyên) `get_depreciation_stats().fully_depreciated == de-dup len(list_assets_depreciation(depreciation_filter='fully_depreciated') mọi trang)` — count == drill. Cả hai cùng dùng SoT mới (trước cùng-sai-cùng-kiểu, nay cùng-đúng). |

**Grep-guard (CI / review):** sau fix, `grep -n 'current_book_value") or gross' assetcore/api/imm00.py` → **0 occurrence**. Mọi suy `current_book_value` ngoài đường ghi DB phải qua `effective_book_value` (HOẶC qua `is_fully_depreciated` đã route về nó). Đường GHI book value (cron / `run_due_depreciation` → `_clamp_book_value`) KHÔNG bị guard này tác động (đó là persister, không phải read-derive).

**RED-proven (DoD test gate):** revert SoT về `or gross` → test `fully_depreciated`-count (INV-DEP-6) + `total_book`-no-phantom (INV-DEP-7) **FAIL**; restore → **GREEN**. Full BE suite KHÔNG regression (asset có book>0 / book=None giữ y nguyên số).

### III.1c. SoT — Kế thừa luật khấu hao Category → Asset (`inherit_depreciation_rules_from_category`, BR-00-18..21 / RC-03)

**Bối cảnh / lỗi thiết kế gốc (Self-Correction 2026-06-03):** luật khấu hao (`total_depreciation_months`, `residual_value`) CHỈ được điền khi asset đi qua đường `create_ac_asset` (IMM-04, `services/imm04.py:541-544,556-561`). Asset tạo trực-tiếp `frappe.get_doc("AC Asset",...).insert()` / import:
- `ACAsset.before_insert()` chỉ gọi `_inherit_gmdn_from_device_model()` — KHÔNG đụng months/residual.
- `ACAsset.before_save()` (RC-02) chỉ điền `depreciation_method` / `depreciation_frequency` / `depreciation_start_date` — **KHÔNG** điền `total_depreciation_months` / `residual_value`.

Hệ quả (verify LIVE site miyano 2026-06-03 — Category `CAT-0659` rule=120 tháng; asset in-memory sau `before_insert` vẫn `total_depreciation_months=None`): gọi `regenerate_depreciation_schedule` → **422 "Thiếu: Số tháng khấu hao (total_depreciation_months)"** dù Category đã có luật. **Đây là lỗi user báo.**

**Fix — SoT DUY NHẤT** đặt trong `services/depreciation.py`:

```python
def inherit_depreciation_rules_from_category(asset) -> bool:
    """SoT (BR-00-18): copy luật khấu hao từ AC Asset Category xuống Asset
    KHI field đang thiếu. Mutate `asset` in-place, trả True nếu ≥1 field
    (months hoặc residual) được backfill, ngược lại False (no-op / không đủ điều kiện).
    [Round-2 align — implementation thực trả `bool`, KHÔNG `int`: did_inherit semantics.]

    Điều kiện điền (gate chung):
      - gross_purchase_amount > 0  (asset không có nguyên giá → không khấu hao).
      - asset_category trỏ tới Category tồn tại & có luật (total_depreciation_months > 0).

    Per-field (độc lập, KHÔNG clobber — BR-00-19):
      - months:   chỉ điền khi int(asset.total_depreciation_months or 0) <= 0.
                  → asset.total_depreciation_months = Category.total_depreciation_months
      - residual: chỉ điền khi flt(asset.residual_value or 0) == 0.
                  → asset.residual_value = round(gross * Category.default_residual_value_pct/100, 2)
      - method/frequency: tận dụng RC-02 (before_save) — KHÔNG trùng lặp ở đây
                  (helper tập trung 2 field bị bỏ sót: months + residual).

    KHÔNG raise khi Category thiếu luật (BR-00-20) → trả 0 (asset lưu với months=0;
    422 ở regenerate là ĐÚNG — lỗi master-data, không che).
    Idempotent (BR-00-18): asset đã đủ luật → 0 field đổi → trả 0.

    Công thức residual CHUẨN HOÁ = round(gross * pct/100, 2). Đối chiếu:
      - imm04.create_ac_asset (:543-544): gross*pct/100 (KHÔNG round) → đường insert-path
        hợp lệ duy nhất ngoài SoT; đối chiếu để KHÔNG lệch công thức.
      - depreciation.bulk_regenerate_by_category: Round-4 RC-05 ĐÃ route qua SoT này
        (KHÔNG còn inline copy gross*pct/100) → residual luôn round(...,2) nhất quán.
    """
```

**Wiring (4 caller SoT — KHÔNG có nhánh tự copy months/residual ngoài insert-path):**
- `ACAsset.before_insert()` thêm 1 dòng **sau** `self._inherit_gmdn_from_device_model()`:
  `from assetcore.services.depreciation import inherit_depreciation_rules_from_category; inherit_depreciation_rules_from_category(self)` (lazy-import tránh circular). → fix asset MỚI tạo/import.
- `compute_all_depreciation()` (api/imm00.py) gọi cùng helper trên asset thiếu method/months **trước** `generate_schedule` (xem dưới III.1c-1). → fix HÀNG LOẠT (nút global).
- **`regenerate_depreciation_schedule()` (api/imm00.py) — Round-2 RC-04, per-asset self-heal:** gọi cùng helper trên asset CŨ (tạo trước round-1, chưa từng kế thừa) **trước** pre-check 4-field (xem dưới III.1c-2). → fix 1 asset cũ ngay tại nút "Sinh lịch khấu hao" mà KHÔNG cần admin / KHÔNG cần chạy backfill global.
- **`bulk_regenerate_by_category()` (services/depreciation.py) — Round-4 RC-05, bulk theo Danh mục:** gọi cùng helper cho từng asset thuộc Category, thay 4 dòng inline gán method/months/frequency/residual (xem dưới III.1c-3). → fix nút "Áp dụng khấu hao theo từng Danh mục" mà KHÔNG clobber giá trị user.

**Grep-guard (CI / review — cập nhật Round-4 RC-05):** ngoài `inherit_depreciation_rules_from_category`, **chỉ `create_ac_asset` (IMM-04, insert-path)** được copy `total_depreciation_months`/`residual_value` từ Category. `grep -rn "total_depreciation_months\s*=\|residual_value\s*=" assetcore/services assetcore/api assetcore/assetcore/doctype` → mọi gán months/residual-từ-Category phải nằm trong SoT helper **HOẶC** `create_ac_asset`; nhánh thứ 3 = vi phạm SoT. Đặc biệt: **`bulk_regenerate_by_category` KHÔNG còn được phép inline copy** (round-1 từng cho phép — round-4 đã route qua SoT). 2 đường copy còn lại PHẢI cùng công thức residual `round(gross*pct/100, 2)`.

#### III.1c-1. `compute_all_depreciation` — backfill-rồi-sinh (BR-00-21)

Thay hành vi cũ **skip** asset thiếu method/months bằng **backfill-rồi-generate**. Pseudo-code:

```python
def compute_all_depreciation():
    _assert_system_admin()                      # RBAC: non-admin → 403 (không leak)
    from assetcore.services.depreciation import (
        inherit_depreciation_rules_from_category, generate_schedule, run_due_depreciation,
    )
    res = {"inherited": 0, "generated": 0, "executed_rows": 0,
           "updated_assets": 0, "skipped_has_history": 0, "skipped_no_rule": 0}
    for a in assets(docstatus != 2):
        if has_executed_period(a):              # ≥1 kỳ Executed → bảo toàn lịch sử
            res["skipped_has_history"] += 1; continue
        doc = frappe.get_doc("AC Asset", a.name)
        if missing_method_or_months(doc):
            n = inherit_depreciation_rules_from_category(doc)   # SoT
            if n: doc.save(ignore_permissions=True); res["inherited"] += 1
        if still_missing_rule(doc):             # Category cũng không có luật
            res["skipped_no_rule"] += 1; continue
        if not has_schedule(doc.name):
            generate_schedule(doc.name, force=False); res["generated"] += 1
    run = run_due_depreciation(None)
    res["executed_rows"]  = run["executed_rows"]
    res["updated_assets"] = run["updated_assets"]
    # Audit trail (BR-00-21 / CLAUDE.md §5): 1 lifecycle/audit event tổng cho hành động
    # backfill global (actor, inherited count, generated count) — hoặc per-asset inherited.
    if res["inherited"] or res["generated"]:
        log_audit_event(... event_type="Depreciation Backfill",
                        change_summary=f"inherited={res['inherited']} generated={res['generated']}")
    return _ok(res)
```

**Idempotent:** lần chạy thứ 2 — mọi asset đã đủ luật → `inherit_...` trả 0 → `inherited=0`; `has_schedule` True → `generated=0`; asset Executed vẫn `skipped_has_history` (không đổi `accumulated`). **Không tạo trùng schedule.**

**Payload shape (thay payload cũ 4-key):** `{inherited, generated, executed_rows, updated_assets, skipped_has_history, skipped_no_rule}` — `skipped_no_rule` = asset không có cả luật ở Category (master-data chưa cấu hình). FE map sang toast (06 §III.10b-bis).

#### III.1c-2. `regenerate_depreciation_schedule` — per-asset self-heal (BR-00-22 / RC-04, Round-2)

**Lỗi user báo (goal C):** asset CŨ tạo TRƯỚC round-1 (khi `before_insert` chưa wire SoT inherit) có `gross>0` + `asset_category` CÓ luật (`total_depreciation_months>0`) NHƯNG `asset.total_depreciation_months=0` (chưa kế thừa). Bấm nút **"Sinh lịch khấu hao"** → `regenerate_depreciation_schedule` chạy pre-check 4-field → fail ngay ở months=0 → **422 "Thiếu: Số tháng khấu hao (total_depreciation_months)"** dù Category đã có luật. Nút global `compute_all_depreciation` đã fix hàng-loạt nhưng chỉ admin chạy được; user muốn self-heal **1 asset cũ tại chỗ**.

**Fix — chèn 1 lần gọi SoT TRƯỚC pre-check, KHÔNG inline lại copy months/residual:**

```python
@frappe.whitelist(methods=["POST"])
def regenerate_depreciation_schedule(asset_name, force=1):
    from assetcore.services import depreciation as depr_svc
    if not frappe.db.exists(_DT_ASSET, asset_name):
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)

    # ── RC-04 self-heal: asset CŨ chưa kế thừa luật → nạp doc, gọi SoT DUY NHẤT.
    #    KHÔNG copy months/residual inline ở đây (grep-guard: 0 occurrence trong
    #    api/imm00.py ngoài lời gọi này). did_inherit=True ⇒ save + audit.
    asset_doc = frappe.get_doc(_DT_ASSET, asset_name)
    did_inherit = depr_svc.inherit_depreciation_rules_from_category(asset_doc)   # SoT (round-1)
    if did_inherit:
        asset_doc.flags.ignore_links = True
        asset_doc.flags.ignore_mandatory = True
        asset_doc.save(ignore_permissions=True)
        _log_regenerate_selfheal_audit(asset_name)        # ALE + IMM Audit Trail

    # ── Pre-check CHẠY LẠI SAU inherit — đọc state SAU self-heal (KHÔNG đọc trước).
    a = frappe.db.get_value(_DT_ASSET, asset_name,
        ["depreciation_method", "total_depreciation_months", "gross_purchase_amount",
         "depreciation_start_date", "in_service_date", "commissioning_date"], as_dict=True) or {}
    missing = [...]   # 4-field check Y NGUYÊN (method / months>0 / gross>0 / start_date)
    if missing:
        return _err(_("Không đủ thông tin để sinh lịch khấu hao. Thiếu: {0}.")
                    .format("; ".join(missing)), 422)
    ...   # generate_schedule(...) Y NGUYÊN từ đây
```

**INVARIANT (BR-00-22):**

| # | GIVEN | WHEN regenerate | THEN |
|---|---|---|---|
| 1 | asset gross>0, Category CÓ luật, `asset.months=0` (chưa kế thừa) | self-heal | inherit → `did_inherit=True` → save → pre-check **pass** → **200**, `periods>0`. KHÔNG còn 422 "Thiếu: Số tháng". (Lỗi user.) |
| 2 | asset gross>0 NHƯNG Category cũng thiếu luật (`cat.months<=0`) HOẶC asset không `asset_category` | self-heal no-op | `did_inherit=False` → pre-check chạy lại → **VẪN 422** liệt kê đúng field thiếu (months / start_date / gross / method). KHÔNG che lỗi master-data (BR-00-20). |
| 3 | asset đã có `months>0` HOẶC `residual_value` do user nhập tay | inherit no-op trên field đã có | giá trị user **GIỮ NGUYÊN** (BR-00-19 no-clobber) → chỉ sinh lịch theo giá trị hiện hữu. |
| 4 | asset đã có ≥1 kỳ **Executed** | self-heal KHÔNG override months/residual đã chạy | giữ invariant không phá lịch sử (BR-00-21). `force=1` xoá-sinh-lại các kỳ **Pending** nhưng months/residual đã-Executed bất biến (inherit no-op vì field đã có). |
| 5 | gọi regenerate **2 lần liên tiếp** cùng asset | idempotent | cùng số `periods`; lần 2 `did_inherit=False` (đã đủ luật) → KHÔNG sinh audit event rác. |

**Pre-check chạy LẠI SAU inherit (KHÔNG trước):** điểm mấu chốt RC-04 — round-1 đọc 4-field MỘT LẦN ở đầu rồi 422. Round-2 phải **nạp doc + inherit + save TRƯỚC**, rồi `db.get_value` lại để pre-check thấy months đã được điền. Nếu vẫn đọc-trước-inherit → 422 oan như cũ.

**Audit (BR-00-22 / CLAUDE.md §5) — chỉ khi `did_inherit=True`:**

```python
def _log_regenerate_selfheal_audit(asset_name: str) -> None:
    """1 ALE 'depreciation_rules_inherited' + 1 IMM Audit Trail 'System' cho self-heal
    per-asset. Best-effort (try/except) — KHÔNG để lỗi audit chặn sinh lịch."""
    try:
        from assetcore.services.imm00 import create_lifecycle_event, log_audit_event
        actor = frappe.session.user or "Administrator"
        create_lifecycle_event(asset=asset_name, event_type="depreciation_rules_inherited",
            actor=actor, from_status="", to_status="",
            root_doctype=_DT_ASSET, root_record=asset_name,
            notes="Self-heal: kế thừa luật khấu hao từ Category khi sinh lịch (RC-04).")
        log_audit_event(asset=asset_name, event_type="System", actor=actor,
            ref_doctype=_DT_ASSET, ref_name=asset_name,
            change_summary=f"Self-heal kế thừa luật khấu hao từ Category cho {asset_name} "
                           f"khi 'Sinh lịch khấu hao'.")
    except Exception:
        frappe.log_error(frappe.get_traceback(), "regenerate self-heal audit failed")
```

- `event_type='depreciation_rules_inherited'` = Select option HỢP LỆ (đã thêm round-1 vào `asset_lifecycle_event.json`) — KHÔNG cần migrate thêm.
- IMM Audit Trail `event_type='System'` = enum governance hiện hữu (KHÔNG mở rộng).
- **inherit no-op (did_inherit=False) → KHÔNG sinh event** → tránh audit rác khi user bấm lại trên asset đã đủ luật (invariant #5).

**Grep-guard (CI / review, mở rộng round-1):** trong `api/imm00.py`, **0 occurrence** copy `total_depreciation_months`/`residual_value` từ Category NGOÀI lời gọi `inherit_depreciation_rules_from_category(...)`. `regenerate_depreciation_schedule` + `compute_all_depreciation` đều CHỈ qua SoT. (Đường copy hợp lệ duy nhất ngoài SoT vẫn là `create_ac_asset` (imm04) + `bulk_regenerate_by_category` (depreciation) — KHÔNG nằm trong api/imm00.py.)

**Regression bất biến:** đường `before_insert` (RC-03 round-1) KHÔNG đổi hành vi — RC-04 chỉ thêm self-heal ở endpoint regenerate, không đụng controller. `force=1` xoá-sinh-lại Pending Y NGUYÊN. Các trả-về 404/422-link/500 hiện hữu giữ nguyên format VI (nhãn field trong ngoặc — đúng round-1, KHÔNG leak raw method/token).

#### III.1c-3. `bulk_regenerate_by_category` — hợp nhất về SoT (BR-00-23 / RC-05, Round-4)

**Lỗi thiết kế gốc (Self-Correction 2026-06-03, Round-4):** `services/depreciation.py::bulk_regenerate_by_category` (`:454-521`) — nút **"Áp dụng khấu hao theo từng Danh mục"** — vẫn **inline 4 dòng** copy luật từ Category xuống asset (`:495-504`):

```python
# ❌ TRƯỚC (round-1): inline copy — clobber + N+1 + no audit
asset_doc.depreciation_method      = cat.get("default_depreciation_method") or ""
asset_doc.total_depreciation_months = int(cat.get("total_depreciation_months") or 0)
asset_doc.depreciation_frequency   = cat.get("depreciation_frequency") or "Monthly"
asset_doc.residual_value           = round(gross * residual_pct / 100, 2) if residual_pct else 0
```

3 lỗi: (a) **clobber** — ghi đè `months/residual/method/frequency` user đã nhập tay (gán vô điều kiện, không check field đã có); (b) **N+1** — `frappe.db.count(_DT_SCHED, {parent, status:'Executed'})` chạy per-asset trong loop (`:485-488`); (c) **không audit/lifecycle**, payload thiếu `inherited` + `skipped_no_rule` (lệch `compute_all`).

**Fix — route 100% qua SoT + mirror N+1 fix `compute_all` round-3:**

```python
def bulk_regenerate_by_category(category_name: str) -> dict:
    if not frappe.db.exists(_DT_CATEGORY, category_name):
        return {"error": "Category not found"}

    assets = frappe.get_all(_DT_ASSET,
        filters={"asset_category": category_name, "docstatus": ("!=", 2)},
        fields=["name"], limit_page_length=10000)

    # ── N+1 fix: 1 query GROUP BY parent (executed-history) chạy MỘT LẦN trước loop
    #    (mirror compute_all round-3). Set lookup O(1) trong loop → KHÔNG db.count per-asset.
    executed_parents = {
        r["parent"] for r in frappe.get_all(_DT_SCHED,
            filters={"parenttype": _DT_ASSET, "status": "Executed"},
            fields=["parent"], group_by="parent")
    }

    inherited = regenerated = skipped_has_history = skipped_no_rule = errors = 0
    inherited_assets: list[str] = []
    for a in assets:
        try:
            if a.name in executed_parents:          # bảo toàn lịch sử (BR-00-23)
                skipped_has_history += 1; continue

            asset_doc = frappe.get_doc(_DT_ASSET, a.name)
            did_inherit = inherit_depreciation_rules_from_category(asset_doc)  # SoT — KHÔNG inline
            if did_inherit:
                asset_doc.flags.ignore_links = True
                asset_doc.flags.ignore_mandatory = True
                asset_doc.save(ignore_permissions=True)
                inherited += 1
                inherited_assets.append(a.name)

            # asset gross<=0 HOẶC Category cũng thiếu luật → KHÔNG có gì sinh → skipped_no_rule
            if int(asset_doc.total_depreciation_months or 0) <= 0 \
               or flt(asset_doc.gross_purchase_amount or 0) <= 0:
                skipped_no_rule += 1; continue

            generate_schedule(a.name, force=True)    # force=True: asset chưa-Executed → xoá-sinh-lại
            regenerated += 1
        except Exception as e:
            frappe.logger().warning(f"Bulk regen failed for {a.name}: {e}")
            errors += 1

    frappe.db.commit()
    _log_bulk_regen_audit(category_name, inherited, regenerated, inherited_assets)  # best-effort
    return {
        "category": category_name, "total_assets": len(assets),
        "inherited": inherited, "regenerated": regenerated,
        "skipped_has_history": skipped_has_history,
        "skipped_no_rule": skipped_no_rule, "errors": errors,
    }
```

**INVARIANT (BR-00-23):**

| # | GIVEN | WHEN bulk theo Danh mục | THEN |
|---|---|---|---|
| 1 | asset thiếu luật, Category CÓ luật | SoT inherit | `inherited++`, `regenerated++`; `months/residual` == Category (round 2dp). |
| 2 | asset đã có `months>0` / `residual≠0` / `method` / `frequency` user nhập | SoT no-op trên field đã có | giá trị user **GIỮ NGUYÊN** (no-clobber — BR-00-19). KHÔNG còn 4 dòng inline ghi đè. |
| 3 | asset có ≥1 kỳ **Executed** | bỏ qua qua `executed_parents` prefetch | `skipped_has_history++`; `accumulated_depreciation/current_book_value` **bất biến**. |
| 4 | asset `gross<=0` HOẶC Category cũng thiếu luật (`cat.months<=0`) | SoT no-op | `skipped_no_rule++` (KHÔNG bịa số, KHÔNG che lỗi master-data — BR-00-20). |
| 5 | chạy bulk **lần 2** trên cùng dataset | idempotent | `inherited=0` (đã đủ luật) + `regenerated=0` (asset đã có schedule rows → `generate_schedule` skip) → payload ổn định. |

> **`force=True` vs idempotent (#5):** asset chưa-Executed dùng `generate_schedule(force=True)` để áp luật Category MỚI (xoá-sinh-lại Pending). Idempotent #5 đúng vì sau lần 1 luật đã khớp Category ⇒ lần 2 `inherited=0`; `regenerated` đếm số asset thực sự sinh lại — nếu dataset KHÔNG đổi luật Category giữa 2 lần, dùng cùng đầu vào ⇒ schedule giống hệt (số `periods` bất biến, `accumulated` không đổi vì chưa Executed). Test idempotent kiểm `inherited=0` + payload-stable; nếu spec QA muốn `regenerated=0` tuyệt đối ở lần 2, chuyển nhánh sang `generate_schedule(force=False)` (skip khi đã có rows) — **quyết định:** giữ `force=True` cho asset chưa-Executed (đúng mục đích "áp luật MỚI"), assert idempotent ở `inherited=0` + `skipped_has_history` bất biến + `accumulated` bất biến.

**N+1 đóng (mirror `compute_all` round-3):** `frappe.db.count(parent=…, status='Executed')` per-asset (2×? → N query) bị thay bằng **ĐÚNG 1 query** `frappe.get_all(_DT_SCHED, filters={parenttype, status:'Executed'}, group_by='parent')` → `executed_parents` set, lookup O(1) trong loop. Số query cho phép kiểm executed-history KHÔNG còn phụ thuộc tuyến tính vào N.

**Audit (BR-00-23 / CLAUDE.md §5) — best-effort, KHÔNG chặn payload:**

```python
def _log_bulk_regen_audit(category, inherited, regenerated, inherited_assets):
    """Per-asset ALE 'depreciation_rules_inherited' + 1 IMM Audit Trail 'System' TỔNG.
    Best-effort try/except — lỗi audit KHÔNG để chặn payload trả về (CLAUDE.md §5)."""
    try:
        from assetcore.services.imm00 import create_lifecycle_event, log_audit_event
        actor = frappe.session.user or "Administrator"
        for asset_name in inherited_assets:                 # per-asset guard riêng
            try:
                create_lifecycle_event(asset=asset_name,
                    event_type="depreciation_rules_inherited",   # option có sẵn round-1
                    actor=actor, from_status="", to_status="",
                    root_doctype=_DT_ASSET, root_record=asset_name,
                    notes=f"Kế thừa luật khấu hao từ Category {category} (bulk theo Danh mục).")
            except Exception:
                frappe.logger().warning(f"bulk regen ALE failed for {asset_name}")
        if inherited or regenerated:
            log_audit_event(asset=(inherited_assets[0] if inherited_assets else category),
                event_type="System", actor=actor,
                ref_doctype=_DT_CATEGORY, ref_name=category,
                change_summary=f"Áp dụng khấu hao theo Danh mục {category}: "
                               f"inherited={inherited}, regenerated={regenerated}.")
    except Exception:
        frappe.log_error(frappe.get_traceback(), "bulk regen audit failed")
```

- `event_type='depreciation_rules_inherited'` = Select option HỢP LỆ (đã thêm round-1 vào `asset_lifecycle_event.json`) — **KHÔNG migrate thêm**.
- IMM Audit Trail `event_type='System'` = enum governance hiện hữu (KHÔNG mở rộng).
- IMM Audit Trail TỔNG chỉ sinh khi `inherited or regenerated` (có thay đổi thật) → KHÔNG audit rác khi bulk no-op trên Category đã đồng bộ.

**Payload chuẩn hoá (7-key, khớp `compute_all`):** `{category, total_assets, inherited, regenerated, skipped_has_history, skipped_no_rule, errors}` — thêm `inherited` + `skipped_no_rule` so với payload cũ 5-key `{category, total_assets, regenerated, skipped_has_history, errors}`. FE map sang toast (06 §III.10d) + `api/imm00.ts` type (06 §V.1).

**Grep-guard (CI / review):** trong thân `bulk_regenerate_by_category`, **0 occurrence** copy `total_depreciation_months`/`residual_value`/`depreciation_method`/`depreciation_frequency` từ Category NGOÀI lời gọi `inherit_depreciation_rules_from_category(...)` (giống guard round-1 cho regenerate path). `grep -n "asset_doc\.\(total_depreciation_months\|residual_value\|depreciation_method\|depreciation_frequency\)\s*=" services/depreciation.py` → 0 dòng trong hàm này.

**TDD (RED→GREEN):** test `test_no_clobber` (asset months=24 user-nhập + Category months=120 → sau bulk months **vẫn 24**) PHẢI **RED-proven** trước GREEN (chứng minh bug clobber cũ thật). Test `test_n1_query_count` (đếm `frappe.db.sql`/`get_all` call cho executed-history == 1 bất kể N asset) PHẢI **RED-proven** trên code inline `db.count` cũ trước GREEN. `bench --site miyano run-tests` cho `test_depreciation` + `test_imm00` PASS.

## III.1b. File: `assetcore/services/notifications.py` (Notification Framework — Wave N1)

> 3-tier: hook listener (entry) → service logic (recipient resolution + channel dispatch) → repository = Frappe core API (`enqueue_create_notification`, `Notification Settings`, `_safe_sendmail`). **KHÔNG modify core, KHÔNG DocType mới.** Type hints + docstring bắt buộc. Logic KHÔNG nằm trong controller.

| Function | Signature | Output | Caller | Mô tả |
|---|---|---|---|---|
| `notify_assignment` | `(doc, method=None) -> None` | None | hook `PM Work Order`/`Asset Repair` on_update+on_submit | Đọc `assigned_to`; nếu set & khác actor → `_dispatch` cho assignee. Idempotent: skip nếu assigned_to không đổi (so `doc.get_doc_before_save()`). |
| `notify_approval_pending` | `(doc, method=None) -> None` | None | hook `PM Work Order`/`Asset Repair` on_update+on_submit | Detect `workflow_state` đổi VÀO một state "cần duyệt" (xác định **động** qua metadata Workflow — xem §III.1b-1). Resolve approver(s) theo allowed-role của transition rời state đó → `_dispatch`. Idempotent: skip nếu workflow_state không đổi. |
| `resolve_recipients` | `(doc, role_or_field: str, include_self: bool = False) -> list[str]` | list[user] | service | Lấy recipient từ **field user** trên doc (vd `supervisor`, `assigned_to`); **mặc định loại bỏ actor** (`frappe.session.user`) để tránh self-notify (FR-00-NTF-04). **MỞ RỘNG (self-confirm, §III.1b-2b):** param opt-in `include_self=True` GIỮ actor lại để gửi xác nhận cho chính người báo. Mặc định `False` → hành vi cũ KHÔNG đổi (mọi caller hiện tại an toàn). Trả list duy nhất. |
| `resolve_approvers_by_workflow` | `(doc) -> list[str]` | list[user] | `notify_approval_pending` | **MỚI (vòng 2).** Đọc Workflow metadata của `doc.doctype`; với `doc.workflow_state` hiện tại, tìm các transition rời state này; lấy tập `allowed` role của các transition đó; resolve user enable đang giữ role (qua `frappe.get_users_with_role` hoặc tương đương). **Bổ sung** field `supervisor` nếu doc có & set. Loại actor + dedupe. |
| `_state_needs_approval` | `(doctype: str, state: str) -> bool` | bool | `notify_approval_pending` | **MỚI (vòng 2).** True nếu `state` là "cần duyệt" theo §III.1b-1: tồn tại ≥1 transition rời `state` mà `allowed` role thuộc tập role quản trị (mặc định `{"System Manager"}`, mở rộng được per-doctype qua `_APPROVAL_ROLES`). |
| `notify_incident_created` | `(doc, method=None) -> None` | None | hook `Incident Report` after_insert | **MỚI (vòng 3 — E3, IMM-12); MỞ RỘNG (vòng 9 — self-confirm).** Khi Incident Report vừa tạo → `_dispatch` cho người phụ trách. Recipient resolve động: (1) `assigned_to` nếu set (cross-assign — loại self như cũ); (2) nếu chưa assign → `reported_by`, **GỌI với `include_self=True`** để chính người tự báo nhận xác nhận "Đã ghi nhận sự cố của bạn" (self-confirm, FR-00-NTF-07). Subject/message phân nhánh: cross-assign = "Sự cố mới cần xử lý" vs self-confirm = "Đã ghi nhận sự cố của bạn". Skip docstatus=2. Xem §III.1b-2 + §III.1b-2b. |
| `notify_calibration_due` | `(asset_name, old_status, new_status) -> None` | None | service `imm11.check_calibration_expiry` (scheduler daily) | **MỚI (vòng 3 — E4, IMM-11).** Bắn 1 lần khi `calibration_status` của asset **chuyển VÀO** `DUE_SOON` hoặc `OVERDUE` (state-change guard: `old != new and new ∈ {DUE_SOON, OVERDUE}`) → chống spam mỗi ngày. Recipient: `responsible_technician` (primary), fallback `custodian` của AC Asset. Loại self-notify. Xem §III.1b-2. |
| `notify_escalation` | `(doc, method=None) -> None` | None | hook `PM Work Order` on_update | **MỚI (vòng 7 — E5, IMM-08).** Khi `workflow_state` **chuyển VÀO** một state ESCALATION (nguy cấp do role vận hành báo, KHÔNG phải finalize) → `_dispatch` cho supervisor + role quản trị để can thiệp. "State escalation" xác định **động** qua metadata Workflow (xem §III.1b-5), KHÔNG hard-code: state nháp (`doc_status=0`) kiểu `Danger` mà role vận hành (không phải role quản trị) chuyển VÀO. Bù khoảng trống E2 (E2 chỉ bắt state finalize do role quản trị → bỏ sót halt nguy cấp do KTV báo). Idempotent: skip nếu workflow_state không đổi; skip docstatus=2. Xem §III.1b-5. |
| `_state_is_escalation` | `(doctype: str, state: str) -> bool` | bool | `notify_escalation` | **MỚI (vòng 7).** True nếu `state`: (a) `doc_status=="0"` (chưa finalize, loại E2); (b) được **VÀO** bởi ≥1 transition do **role vận hành** (không thuộc `_approval_roles_for`); (c) có ≥1 transition **GỠ** rời state do **role quản trị** với `next_state` không thuộc `_NON_APPROVAL_NEXT_STATES`. KHÔNG dùng `State.type` "Danger" (không persist DB runtime — xem §III.1b-5). |
| `resolve_escalation_recipients` | `(doc) -> list[str]` | list[user] | `notify_escalation` | **MỚI (vòng 7).** Approver/can-thiệp = union(user giữ role quản trị có transition rời escalation-state) + field `supervisor` của doc nếu set. Tái dùng `get_users_with_role` + dedupe + loại actor (FR-00-NTF-04). |
| `_dispatch` | `(users: list[str], subject: str, message: str, doc) -> None` | None | service | Gọi `enqueue_create_notification(users, {subject, email_content, type:"Alert", document_type, document_name, from_user})` (bell — `email_content` giữ `message` ngắn như cũ). Với mỗi user, nếu `_user_wants_email(user)` → gửi **HTML** dựng qua `_render_email(subject, message, doc)` bằng `_safe_sendmail(recipients=[user], subject, message=<html>)`. **MỞ RỘNG (vòng 4):** email body là HTML có cấu trúc + deep-link, KHÔNG còn plain `message` thô. Xem §III.1b-3. |
| `_render_email` | `(subject: str, body_html: str, doc) -> str` | str (HTML) | `_dispatch` | **MỚI (vòng 4 — E5 template).** Dựng HTML email tái sử dụng cho **cả 4 event**: header (tiêu đề = `subject`), body (`body_html` — chính là `message` đã có `<b>`), **nút deep-link** tới record qua `frappe.utils.get_url_to_form(doc.doctype, doc.name)` khi doc có cả `doctype`+`name`, footer branding nhẹ "AssetCore". KHÔNG hard-code nội dung nghiệp vụ (subject/body do từng listener truyền vào). Frappe core tự sinh **plain-text fallback** từ HTML (`set_html_as_text` → `to_markdown`) → KHÔNG cần `text_content` thủ công. Xem §III.1b-3. |
| `run_sla_breach_scan` | `() -> None` | None | scheduler `hourly` | **MỚI (vòng 8 — E6, IMM-09).** Quét Asset Repair non-terminal (`docstatus=0`, `status ∉ {Completed, Cannot Repair, Cancelled}`), tính `pct = elapsed_h/sla×100` (deadline = `open_datetime + sla_target_hours`). WARNING khi `≥80%` & `<100%`; BREACH khi `≥100%` hoặc `sla_breached=1`. Anti-spam: BREACH dùng `sla_breached 0→1` state-change (set `sla_breached=1` đồng thời bắn 1 lần — giữ tương thích dashboard `cm_sla_breached`); WARNING dedupe qua Notification Log đã tồn tại cho WO. Per-WO try/except. Supersede `imm09.check_repair_sla_breach`. Xem §III.1b-6. |
| `_sla_recipients` | `(wo: dict) -> list[str]` | list[user] | `run_sla_breach_scan` | **MỚI (vòng 8).** Recipient động: `assigned_to` (primary), fallback `supervisor` + `get_users_with_role("Repair Manager")`. Loại self/Administrator + dedupe (FR-00-NTF-04). |
| `_warning_already_sent` | `(wo_name: str) -> bool` | bool | `run_sla_breach_scan` | **MỚI (vòng 8).** True nếu đã có Notification Log `document_type='Asset Repair' AND document_name=wo_name AND subject LIKE '%sắp vi phạm SLA%'` (dedupe WARNING Frappe-first, không field mới). |
| `notify_needs_overdue` | `(overdue_rows: list[dict]) -> None` | None | `imm01.check_pending_request_overdue` (scheduler daily) | **MỚI (E7 — IMM-01 Needs Request quá hạn).** Escalation **digest** cho phiếu nhu cầu Submitted/Reviewing quá 30 ngày: resolve recipient (`_needs_stale_recipients`), dựng subject + message tiếng Việt (tổng số phiếu + breakdown theo `requesting_department`), lọc recipient đã nhận digest hôm nay (`_needs_digest_already_sent`), `_dispatch` phần còn lại. 1 thông báo/recipient/ngày (KHÔNG per-record). 0 recipient → log warning, không dispatch. Xem §III.1b-7. |
| `_needs_stale_recipients` | `() -> list[str]` | list[user] | `notify_needs_overdue` | **MỚI (E7).** Union `get_users_with_role(r)` cho `r ∈ notify_roles.NEEDS_STALE_ESCALATION` (= `Needs Manager`); loại Administrator + rỗng + dedupe. Rỗng → `frappe.logger("imm01").warning(...)` (anti dead-gate). |
| `_needs_digest_already_sent` | `(user: str) -> bool` | bool | `notify_needs_overdue` | **MỚI (E7).** True nếu đã có Notification Log `for_user=user AND subject LIKE '%<marker NR quá hạn>%' AND DATE(creation)=CURDATE()` (dedup 1 digest/recipient/ngày, Frappe-first — pattern `_warning_already_sent`, không field mới). |
| `notify_workflow_transition` | `(doc, method=None) -> None` | None | hook `on_update` cho 11 doctype governance (NR, Procurement Plan/Decision, Tech Spec, AVL Entry, Vendor Evaluation, CAPA, Compliance Finding, Internal Audit, Management Review, RCA) | **MỚI (E8 — audit 2026-07-02).** Bù khoảng trống: 19/22 doctype workflow KHÔNG bắn notification khi chuyển state (NR "Trình BGĐ"/"Phê duyệt" không ai nhận). Khi `workflow_state` **đổi**, bắn (1) **người xử lý bước kế** = user giữ role `allowed` của transition RỜI state mới (`resolve_next_actor_recipients`, loại role admin-override) + (2) **người tạo** (`owner`) khi finalize (Được duyệt/Không được duyệt) hoặc tiến trình — loại actor + người đã ở (1). Idempotent (skip nếu state không đổi / tạo mới / docstatus=2). `on_update` chạy cả trong `submit()` nên bắt finalize; KHÔNG wire on_submit song song (tránh double). KHÔNG wire cho PM Work Order/Asset Repair/Incident (đã có E1/E2/E3/E5) hay AC Asset (lifecycle vận hành, quá nhiều transition). |
| `resolve_next_actor_recipients` | `(doc) -> list[str]` | list[user] | `notify_workflow_transition` | **MỚI (E8).** Union `get_users_with_role(r)` cho mọi `r ∈ _next_actor_roles(doctype, state)` (role `allowed` rời state hiện tại, TRỪ `_WF_ADMIN_OVERRIDE_ROLES` để không spam toàn bộ quản trị viên do backfill admin-override). Loại actor + Administrator + rỗng, dedupe. |
| `_user_wants_email` | `(user: str) -> bool` | bool | `_dispatch` | True nếu `Notification Settings` của user có `enabled=1 AND enable_email_notifications=1` (default Frappe = bật). Tạo settings doc nếu chưa có (Frappe auto on user create). |
| `get_notification_preferences` | `(user: str \| None = None) -> dict` | `{email_enabled: bool}` | API | Service đọc toggle cho user hiện tại (hoặc truyền user). |
| `set_email_enabled` | `(enabled: bool, user: str \| None = None) -> dict` | `{email_enabled: bool}` | API | Set `enable_email_notifications` trên Notification Settings của user (chỉ self trừ System Manager). |

**Wiring `hooks.py::doc_events` (cùng commit với service):**
```python
"PM Work Order": {  # bổ sung vào entry hiện có
    "on_update": "assetcore.services.notifications.notify_assignment",
    "on_submit": "assetcore.services.notifications.notify_assignment",
},
"Asset Repair": {
    "on_update": "assetcore.services.notifications.notify_assignment",
    "on_submit": "assetcore.services.notifications.notify_assignment",
},
"Asset Repair": {  # notify_approval_pending wired cùng notify_assignment
    "on_update": "assetcore.services.notifications.notify_approval_pending",
},
"PM Work Order": {
    "on_update": "assetcore.services.notifications.notify_approval_pending",
},
# Vòng 3 — E3 Incident created
"Incident Report": {  # bổ sung vào entry hiện có (đã có validate gate IMM-12)
    "after_insert": "assetcore.services.notifications.notify_incident_created",
},
# Vòng 3 — E4 Calibration due: KHÔNG qua doc_events. Gọi trong scheduler
# imm11.check_calibration_expiry ngay sau khi set calibration_status mới.
# Vòng 7 — E5 Escalation: bổ sung listener vào on_update của PM Work Order
# (cùng entry đã có notify_assignment + notify_approval_pending).
"PM Work Order": {
    "on_update": "assetcore.services.notifications.notify_escalation",
},
```

### III.1b-1. Quy ước "state cần duyệt" + approver resolution (vòng 2 — sửa root-cause)

> **Bối cảnh / lý do thay đổi.** Bản Wave-N1 hard-code `_PENDING_APPROVAL_STATES = {"Pending Approval", "Chờ duyệt", ...}` và resolve approver qua field `supervisor`. Verify thực tế:
> - Cả 2 workflow Wave-1 (`imm_09_repair_workflow.json`, `imm_08_pm_workflow.json`) **KHÔNG có state nào** trùng whitelist trên → `notify_approval_pending` **chưa từng kích hoạt** trên dữ liệu thật (silent dead-code).
> - `Asset Repair` **không có field `supervisor`** (chỉ `requested_by`, `assigned_to`, `assigned_by`) → kể cả khi trúng state, approver luôn rỗng.
>
> Đây là lỗi thiết kế từ gốc (hard-code không khớp state machine thật). Sửa root, không vá triệu chứng.

**Quy ước chính thức (BA chốt):**

1. **"State cần duyệt" xác định ĐỘNG từ Workflow metadata, KHÔNG hard-code tên state.** Một `workflow_state` `S` của doctype `D` là "cần duyệt" khi: tồn tại ≥1 **Workflow Transition** rời `S` (`state == S`) thoả CẢ 3 điều kiện:
   - (a) `allowed` role thuộc tập **role phê duyệt** của doctype (mặc định `{"System Manager"}`, mở rộng per-doctype qua `_APPROVAL_ROLES: dict[str, frozenset[str]]`);
   - (b) `next_state` KHÔNG phải state hủy/từ chối (`_NON_APPROVAL_NEXT_STATES = {"Cancelled", "Đã hủy", "Rejected", "Từ chối"}`);
   - (c) **`next_state` là state finalize** — tức `doc_status == "1"` (submit) trong định nghĩa Workflow State. Đây là tín hiệu phân biệt **phê duyệt/chốt phiếu** với **phân công/điều phối** (dispatch giữ `doc_status=0`).

   Quy ước: *bước chuyển kế tiếp đưa phiếu sang trạng thái finalize (submit), không phải hủy, do vai trò quản trị thực hiện ⇒ state hiện tại đang chờ vai trò đó duyệt.*
   - **Vì sao cần điều kiện (c) — root-cause của false-positive (phát hiện khi chạy test thật TC-NTF-10):** Repair `Open` có transition `Open → Assigned` do `System Manager` (phân công KTV) — `next_state` không phải hủy, nên chỉ (a)+(b) sẽ coi `Open` là "cần duyệt" SAI. Nhưng `Assigned` có `doc_status=0` (vẫn nháp) → điều kiện (c) loại đúng. Còn `Pending Inspection → Completed` có `Completed.doc_status=1` (chốt phiếu) → giữ đúng.
   - Áp dụng thực tế (verify trên workflow Wave-1 thật): Repair `Pending Inspection` (`→ Completed`, System Manager, doc_status=1) ⇒ **cần duyệt**. Repair `Open` (`→ Assigned` doc_status=0; `→ Cancelled`) ⇒ KHÔNG. PM `In Progress` (tiến triển do `PM User`; `→ Cancelled` do System Manager) ⇒ KHÔNG. Repair `In Repair → Cannot Repair` (System Manager, doc_status=1) cũng là quyết định finalize của quản lý ⇒ cần duyệt (chấp nhận được — quản lý đang chốt kết luận).

2. **Approver = union(user giữ allowed-role phê duyệt của transition rời state) + field `supervisor` nếu có & set.** Resolve user theo role bằng API Frappe core (`frappe.get_users_with_role(role)` / `frappe.utils.user`), chỉ lấy user **enabled**. Loại actor hiện tại (FR-00-NTF-04) + dedupe. Nếu sau resolve không còn ai → không gửi (không lỗi).

3. **Đọc Workflow metadata Frappe-first.** Lấy Workflow active của doctype qua `frappe.get_all("Workflow", filters={"document_type": D, "is_active": 1})` rồi `frappe.get_doc("Workflow", name).transitions`. KHÔNG đọc trực tiếp JSON file. Cache trong request scope nếu cần. KHÔNG modify core, KHÔNG DocType mới.

4. **Idempotent + an toàn listener** (giữ nguyên contract Wave-N1): skip `docstatus==2`; chỉ bắn khi `workflow_state` thực sự đổi (so `get_doc_before_save()`); bọc `try/except` + `frappe.log_error`, KHÔNG làm vỡ luồng save.

5. **Hằng `_PENDING_APPROVAL_STATES` cũ bị loại bỏ** (thay bằng `_state_needs_approval` động). Đây là breaking-internal nhưng không đổi API public.

**Data model:** KHÔNG DocType mới. Notification Log (Frappe core) = record in-app + audit. Notification Settings (Frappe core) = per-user email toggle. Workflow / Workflow Transition (Frappe core) = nguồn metadata read-only cho resolution.

### III.1b-2. Mở rộng event vòng 3 — E3 Incident created (IMM-12) & E4 Calibration due (IMM-11)

> **Bối cảnh.** Engine vòng 1-2 (`_dispatch`, `resolve_recipients`) đã ổn định + 13 test xanh. Vòng 3 chỉ **tái dùng engine** + thêm 2 listener/recipient-mapping mới — KHÔNG viết lại dispatch, KHÔNG DocType mới, KHÔNG modify core. Cả 2 sự kiện nằm trong giai đoạn WHO HTM #5 (Maintenance), là loại sự kiện liên quan an toàn bệnh nhân (NĐ98 Art.67 incident reporting; Art.56 calibration).

**E3 — `notify_incident_created` (IMM-12, hook `Incident Report` after_insert):**

1. **Trigger:** `after_insert` — Incident vừa được tạo. Vì là after_insert nên KHÔNG cần idempotent-by-before-save (chỉ chạy đúng 1 lần/record); vẫn skip `docstatus==2` để an toàn.
2. **Recipient resolution (động):** `assigned_to` (Link User) nếu set → đó là người phụ trách xử lý; **fallback** `reported_by` nếu chưa phân công (để sự cố không "rơi"). Dùng `resolve_recipients(doc, "assigned_to")` (mặc định loại actor — cross-assign noise); nếu rỗng → `resolve_recipients(doc, "reported_by", include_self=True)`. **Cập nhật vòng 9 (self-confirm):** nhánh fallback `reported_by` DÙNG `include_self=True` để chính người tự báo (`reported_by == actor`) vẫn nhận xác nhận. Phân biệt 2 nhánh để chọn subject/message — xem §III.1b-2b. Loại Administrator + dedupe.
3. **Nội dung:** subject gồm `severity` + asset + incident number; message dẫn người nhận tới phiếu. `_dispatch` lo 2 kênh (bell luôn, email theo toggle).
4. **Audit:** Notification Log (Frappe core) = record bất biến → audit trail tự nhiên (FR-00-NTF-03). KHÔNG tạo lifecycle event riêng (Incident đã có audit chuỗi riêng của IMM-12).
5. **An toàn listener:** bọc `try/except` + `frappe.log_error`, KHÔNG làm vỡ luồng insert (LL-BE-20). Signature `(doc, method=None)` (LL-BE-6).

**E4 — `notify_calibration_due` (IMM-11, scheduler-driven):**

1. **Trigger:** gọi TRONG `imm11.check_calibration_expiry` (scheduler `daily` đã tồn tại). Scheduler này duyệt asset có `next_calibration_date`, tính `days_left`, set `calibration_status` ∈ {`OVERDUE`, `DUE_SOON`, `ON_SCHEDULE`}. Ngay TRƯỚC khi `AssetRepo.set_values`, đọc status cũ; sau khi xác định status mới, gọi `notify_calibration_due(asset_name, old_status, new_status)`.
2. **Anti-spam state-change guard (BẮT BUỘC):** chỉ `_dispatch` khi `old_status != new_status AND new_status ∈ {DUE_SOON, OVERDUE}`. Nhờ scheduler set ON_SCHEDULE/DUE_SOON/OVERDUE mỗi ngày, điều kiện "chuyển VÀO" đảm bảo mỗi lần escalation chỉ báo **đúng 1 lần** (ON_SCHEDULE→DUE_SOON báo 1 lần; DUE_SOON→OVERDUE báo lại 1 lần vì là escalation tăng mức; DUE_SOON→DUE_SOON KHÔNG báo). Đây là biến thể của idempotent-by-state-change đã dùng ở E1/E2.
3. **Recipient resolution (động):** đọc AC Asset → `responsible_technician` (Link User) primary; **fallback** `custodian` nếu chưa gán kỹ thuật viên. Loại actor (scheduler chạy dưới Administrator → thường không trùng) + dedupe.
4. **Nội dung:** subject phân biệt DUE_SOON ("sắp đến hạn hiệu chuẩn") vs OVERDUE ("QUÁ HẠN hiệu chuẩn"); message gồm asset + `next_calibration_date`.
5. **Audit + an toàn:** Notification Log = audit. Bọc `try/except` per-asset trong scheduler để 1 asset lỗi KHÔNG dừng cả batch.

**Data model (vòng 3):** KHÔNG DocType mới. Đọc field sẵn có: `Incident Report.assigned_to / reported_by / severity / asset`; `AC Asset.calibration_status / next_calibration_date / responsible_technician / custodian`. Audit = Notification Log (core).

### III.1b-2b. Self-confirm — xác nhận cho người tự báo (vòng 9 — FR-00-NTF-07)

> **Bối cảnh / lý do thay đổi (BA chốt).** FR-00-NTF-04 mặc định loại actor khỏi recipient để người gây action KHÔNG tự nhận noise (đúng cho assignment/approval/escalation/calibration/SLA — actor đã biết mình vừa làm gì). NHƯNG với **Incident Report tự báo** (`reported_by == actor`, chưa phân công người khác), `notify_incident_created` resolve `assigned_to` rỗng → fallback `reported_by` → `resolve_recipients` loại actor → **rỗng → không ai nhận**. Hệ quả thực tế: người vừa báo sự cố KHÔNG có bất kỳ phản hồi nào trên chuông, không rõ phiếu đã ghi nhận chưa (UX yếu, và với incident an toàn bệnh nhân — NĐ98 Art.67 — việc thiếu xác nhận đã-ghi-nhận là rủi ro). Đây là **lỗi thiết kế từ gốc của semantics recipient**, sửa root tại spec trước, không vá ở code.

**Quy ước chính thức (BA chốt):**

1. **Định nghĩa "self-confirm".** Là NGOẠI LỆ có kiểm soát của FR-00-NTF-04: với **event mà người báo chính là bên cần được xác nhận đã ghi nhận**, gửi 1 Notification Log cho chính actor dù actor == recipient. Đây KHÔNG phải "tự-notify mọi action": chỉ áp đúng các event được liệt kê (whitelist), KHÔNG mở cho action điều phối/phê duyệt.

2. **Phạm vi áp dụng (whitelist — đóng kín).** Vòng 9 self-confirm chỉ áp cho **Incident Report tự báo**: `notify_incident_created` nhánh fallback `reported_by` khi KHÔNG có `assigned_to`. Tất cả event còn lại GIỮ NGUYÊN FR-00-NTF-04 (mặc định loại actor):
   - `notify_assignment` — actor tự gán mình: KHÔNG self-notify (đã chủ động chọn, không cần xác nhận).
   - `notify_approval_pending` / `notify_escalation` — actor là người đẩy phiếu/báo lỗi: approver/cấp trên nhận, KHÔNG phải actor.
   - `notify_calibration_due` / `run_sla_breach_scan` — scheduler/Administrator: không có "self" thật, vẫn loại actor + Administrator.
   - **Khi Incident CÓ `assigned_to` (bất kể bằng ai, kể cả tự gán mình):** đi nhánh cross-assign như cũ — assignee≠actor nhận; nếu assignee==actor (tự gán) thì KHÔNG ai nhận (self-assign noise bị chặn, TC-NTF-16). Self-confirm CHỈ kích hoạt khi **field `assigned_to` thực sự rỗng/None** (chưa phân công ai). Phân biệt "assigned_to rỗng" với "assigned_to set nhưng resolve rỗng do là actor" là BẮT BUỘC để TC-NTF-16 (self-assign) không lọt sang nhánh self-confirm.

3. **Cơ chế (opt-in, KHÔNG đổi mặc định).** Thêm param `include_self: bool = False` cho `resolve_recipients`. Mặc định `False` ⇒ hành vi cũ giữ nguyên (mọi caller hiện hữu KHÔNG đổi). Chỉ nhánh self-confirm gọi `resolve_recipients(doc, "reported_by", include_self=True)`. KHÔNG thêm DocType/field; KHÔNG đổi `_dispatch`; KHÔNG modify core.

4. **Phân nhánh nội dung (subject/message).** `notify_incident_created` phải phân biệt:
   - **Cross-assign** (có `assigned_to` ≠ actor): subject "Sự cố mới [<severity>]: <name>", message "… Vui lòng kiểm tra và xử lý." (như cũ).
   - **Self-confirm** (fallback `reported_by`, recipient gồm actor): subject "Đã ghi nhận sự cố: <name>", message "Sự cố <name> bạn vừa báo đã được ghi nhận (mức độ …). Bộ phận kỹ thuật sẽ tiếp nhận xử lý." → ngữ nghĩa **xác nhận**, không phải "cần xử lý".
   - Lưu ý mixed-list: nếu fallback `reported_by` resolve ra **cả** reporter-là-actor **và** user khác (hiếm — `reported_by` là single Link, thực tế chỉ 1 user) → ưu tiên thông điệp self-confirm cho actor; giữ đơn giản: chọn template theo "recipient chứa actor".

5. **Idempotent + an toàn (giữ contract).** `after_insert` chạy 1 lần/record → không spam. Bọc `try/except` + `frappe.log_error`. Self-confirm chỉ sinh **1** Notification Log cho actor; KHÔNG gửi email nếu actor tắt toggle (FR-00-NTF-03 vẫn áp). Audit = Notification Log (FR-00-NTF-03).

**Test contract (BA chốt — KHÔNG phá test cũ):**

| TC | Trạng thái | Ý nghĩa |
|---|---|---|
| **TC-NTF-16** | **GIỮ NGUYÊN ngữ nghĩa, làm rõ scope** | `actor == assigned_to` (cross-assign tự gán) → KHÔNG dispatch (self-notify noise vẫn bị chặn). Setup: doc CÓ `assigned_to == actor`. Đây là nhánh cross-assign, KHÔNG phải self-confirm → assertion cũ đúng nguyên. |
| **TC-NTF-15** | GIỮ NGUYÊN | không `assigned_to`, `reported_by` ≠ actor → fallback reported_by nhận (cross-report). |
| **TC-NTF-24** (MỚI) | THÊM | **Self-confirm:** `assigned_to=None`, `reported_by == actor` → tạo **đúng 1** Notification Log cho actor; `subject` chứa "Đã ghi nhận". Đây là case trước đây trả rỗng (bug). |
| **TC-NTF-25** (MỚI) | THÊM | `resolve_recipients(doc, "reported_by", include_self=True)` trả list chứa actor; `include_self=False` (mặc định) loại actor → bảo vệ hành vi mặc định không đổi. |

> **Lưu ý ID:** TC-NTF-17/18 ĐÃ thuộc test calibration E4 — KHÔNG tái dùng. ID mới = TC-NTF-24/25 (kế tiếp sau TC-NTF-23 hiện hữu).

> **Phân biệt rạch ròi (chống hiểu nhầm khi code):** TC-NTF-16 (self-assign → chặn) và TC-NTF-17 (self-report → xác nhận) KHÔNG mâu thuẫn: khác nhau ở **field** (assigned_to vs reported_by) và **ngữ nghĩa nghiệp vụ** (điều phối vs ghi nhận). `include_self=True` CHỈ bật ở nhánh `reported_by`-fallback, nên self-assign vẫn bị `assigned_to`-resolve (mặc định) loại đúng.

**Data model (vòng 9):** KHÔNG DocType mới, KHÔNG field mới, KHÔNG sửa workflow/JSON. Chỉ thêm param `include_self` (default False) cho `resolve_recipients` + phân nhánh nội dung trong `notify_incident_created`. Audit = Notification Log (core).

### III.1b-3. HTML email template + deep-link (vòng 4 — nâng chất 4 event đã có)

> **Bối cảnh.** Engine vòng 1-3 gửi email bằng `message` thô (chuỗi có vài tag `<b>`) → trải nghiệm thật kém: không tiêu đề rõ, không link tới phiếu, không branding. Vòng 4 **chỉ nâng chất kênh email** của 4 event đã có, KHÔNG đổi recipient resolution, KHÔNG đổi anti-spam guard, KHÔNG DocType mới, KHÔNG modify core. Email là sự kiện liên quan vận hành (NĐ98 — thông báo phân công/duyệt/sự cố/hiệu chuẩn tới đúng người).

**Quy ước chính thức (BA chốt):**

1. **Một builder tái sử dụng cho CẢ 4 event — KHÔNG hard-code template trong từng listener.** `_render_email(subject, body_html, doc) -> str` nhận `subject` + `body_html` (chính là `message` mà listener đã dựng, đã có `<b>`) + `doc`, trả HTML hoàn chỉnh. Mỗi listener vẫn chỉ truyền subject + message như cũ → builder lo trình bày. Đây là điểm tái dùng duy nhất; thêm event mới chỉ cần gọi `_dispatch` như cũ.

2. **Cấu trúc HTML (Frappe-first, inline CSS — email client không đọc `<style>` ngoài):**
   - **Header**: dải tiêu đề chứa `subject` (đậm, nền nhạt).
   - **Body**: `body_html` nguyên văn (giữ `<b>` của listener).
   - **Deep-link** (điều kiện): nếu `doc` có CẢ `doctype` và `name` → nút "Mở phiếu" trỏ `frappe.utils.get_url_to_form(doctype, name)`. Đây là URL desk Frappe-native (`/app/<doctype>/<name>`) — luôn hợp lệ cho user Frappe đã đăng nhập; FE Vue SPA decoupled không có route ổn định cho mọi doctype nên KHÔNG dùng làm link email. Nếu doc thiếu doctype/name (vd `_dict` rời rạc) → bỏ nút, không vỡ.
   - **Footer**: dòng branding nhẹ "AssetCore — Hệ thống quản lý vòng đời thiết bị y tế" + lưu ý "email tự động, có thể tắt trong Cài đặt thông báo".

3. **Plain-text fallback = Frappe core, KHÔNG thủ công.** `frappe.sendmail`/email body khi nhận `message` là HTML và KHÔNG có `text_content` sẽ tự dựng phần `text/plain` qua `set_html_as_text` → `to_markdown(html)` (verify: `apps/frappe/frappe/email/email_body.py:186-190, 243-245`). Vì vậy `_dispatch` chỉ truyền `message=<html>`; multipart/alternative (html + text) sinh tự động. KHÔNG truyền `text_content`.

4. **Bell (in-app) KHÔNG đổi.** `enqueue_create_notification` vẫn nhận `email_content = message` ngắn như vòng 1-3 (Notification Log hiển thị chuông, không cần wrapper HTML). Chỉ kênh email dùng `_render_email`.

5. **An toàn:** builder thuần hàm dựng chuỗi, không I/O nghiệp vụ; `get_url_to_form` bọc trong try/except → lỗi sinh URL KHÔNG được làm vỡ `_dispatch` (vẫn gửi email không nút). Không escape `body_html` (đã do listener kiểm soát, không phải user input tự do).

**Data model (vòng 4):** KHÔNG DocType mới, KHÔNG field mới. Tái dùng `Notification Settings` (toggle email), `Notification Log` (bell + audit). Email Queue (core) lưu vết email đã gửi (cho KPI vòng sau, ngoài scope vòng 4).

### III.1b-4. KPI Notification Delivery — delivery rate & opt-out rate (vòng 5)

> **Bối cảnh (CLAUDE.md §18 — KPI bắt buộc).** Sau 4 vòng đã có engine 4 event + email HTML, nhưng KHÔNG đo được: email AssetCore có thực sự gửi đi không, và bao nhiêu user đã tắt email (giảm độ phủ thông báo). Vòng 5 thêm 2 KPI quản trị cho **System Manager**, đóng kín, **Frappe-first (KHÔNG DocType mới, KHÔNG modify core)**. Đây chính là phần "cho KPI vòng sau" mà §III.1b-3 đã hoãn.

**Vấn đề audit-linkage (BA chốt — quyết định thiết kế then chốt):**
Email do AssetCore gửi vòng 1-4 KHÔNG truy nguyên được trong `Email Queue` vì `_safe_sendmail` không truyền `reference_doctype`/`reference_name` → mọi record Email Queue có `reference_doctype = NULL`. Không thể tách email AssetCore khỏi email hệ thống khác → KPI delivery rate trên toàn bộ Email Queue sẽ nhiễu.

**Giải pháp (Frappe-first, nhẹ):** `_dispatch` truyền **reference của chính doc nghiệp vụ** vào `_safe_sendmail(reference_doctype=doc.doctype, reference_name=doc.name)`. `frappe.sendmail` ghi 2 field này vào Email Queue (verify: `apps/frappe/frappe/email/queue.py` — `add()` nhận `reference_doctype`/`reference_name`). Để tách riêng email AssetCore (vs email module khác có cùng doctype) ta lọc theo **tập doctype mà engine notify** (`AC Asset`, `Incident Report`, `PM Work Order`, `Asset Repair` — danh sách `_NOTIFY_REF_DOCTYPES`, mở rộng được). KHÔNG cần audit DocType riêng → audit trail = Email Queue (core, bất biến) + Notification Log (core). Email gửi từ vòng 5 trở đi sẽ linkable; email cũ (ref NULL) bị loại khỏi mẫu đo (nêu rõ giới hạn ở docstring + KPI response field `window_from`).

**Công thức KPI (BA chốt):**

| KPI | Công thức | Nguồn dữ liệu | Ngưỡng (màu) |
|-----|-----------|---------------|--------------|
| `delivery_rate` | `sent / (sent + failed)` × 100 | Email Queue: `status='Sent'` = sent; `status='Not Sent' AND error IS NOT NULL` = failed (Frappe ghi lỗi gửi vào `error`, status vẫn 'Not Sent'). Mẫu = chỉ email có `reference_doctype ∈ _NOTIFY_REF_DOCTYPES` trong cửa sổ `days` gần nhất (mặc định 30). `Not Sent` chưa có `error` = đang chờ queue → KHÔNG tính vào mẫu (tránh hạ tỷ lệ giả). | ≥95% xanh · 80–95% vàng · <80% đỏ |
| `opt_out_rate` | `opted_out / total_users` × 100 | `total_users` = User `enabled=1 AND user_type='System User'` (loại Administrator). `opted_out` = trong số đó, user có `Notification Settings` với `enable_email_notifications=0` OR `enabled=0`. User chưa có Notification Settings = mặc định nhận email (KHÔNG tính opt-out — Frappe default bật). | ≤10% xanh · 10–30% vàng · >30% đỏ |

**Edge cases (BẮT BUỘC xử lý — TDD):**
- Mẫu rỗng (chưa có email AssetCore nào trong cửa sổ) → `delivery_rate = None` (FE hiển thị "—", KHÔNG chia 0).
- `total_users = 0` → `opt_out_rate = None`.
- Cửa sổ `days` < 1 → clamp về 1.

**3-tier (CONVENTIONS §3):**

| Tier | Hàm | Chữ ký | Trách nhiệm |
|------|-----|--------|-------------|
| Repository | `notification_repo.count_email_delivery(ref_doctypes, days)` | `(frozenset[str], int) -> dict` | Đếm `sent`/`failed` từ Email Queue (raw count, KHÔNG tính tỷ lệ). |
| Repository | `notification_repo.count_email_opt_out()` | `() -> dict` | Đếm `total_users`/`opted_out` từ User + Notification Settings. |
| Service | `notifications.get_delivery_kpi(days=30)` | `(int) -> dict` | Gọi 2 repo, tính tỷ lệ + gắn ngưỡng màu, xử lý chia-0. Chỉ System Manager (kiểm tra `is_admin()`). |
| API | `api.notifications.get_delivery_kpi` | `@frappe.whitelist()` | Envelope `handle(svc.get_delivery_kpi, days)`. |

**KPI response shape:**
```jsonc
{
  "delivery_rate": 97.5,      // null nếu mẫu rỗng
  "sent": 39, "failed": 1,
  "opt_out_rate": 5.0,        // null nếu total_users=0
  "total_users": 20, "opted_out": 1,
  "window_days": 30,
  "delivery_status": "good",  // good|warn|bad|na — drive màu KPI card
  "opt_out_status": "good"
}
```

**Quyền:** chỉ System Manager (KPI quản trị toàn hệ thống) → `get_delivery_kpi` raise `ServiceError(FORBIDDEN)` nếu không phải admin. Repository đọc Email Queue/User là dữ liệu hệ thống — không thuộc vendor isolation.

**Data model (vòng 5):** KHÔNG DocType mới, KHÔNG field mới. Đọc: `Email Queue` (core — `status`, `error`, `reference_doctype`, `reference_name`, `creation`), `User` (core), `Notification Settings` (core). Ghi: chỉ thêm `reference_doctype`/`reference_name` vào email AssetCore gửi đi (đã có chỗ trong Email Queue, không thêm field).

### III.1b-5. E5 — Escalation lifecycle event (vòng 7 — IMM-08 Halted–Major Failure)

> **Bối cảnh / verify (đọc workflow JSON thật, không đoán).** Engine vòng 1-6 đã ổn định (36 test xanh, e2e production-ready). Khảo sát backlog "báo duyệt ở bước PM completion": đọc `imm_08_pm_workflow.json` → transition chốt phiếu `Hoàn thành PM` (`In Progress → Completed`) do **`PM User`** với `allow_self_approval=1`, **KHÔNG có approver gate** ở completion. Vậy việc "báo duyệt PM completion" **không tồn tại** trong state machine → loại đúng. (IMM-09 `Pending Inspection → Completed` do System Manager **đã** được E2 phủ — xem §III.1b-1 dòng "Áp dụng thực tế".)
>
> **Khoảng trống thật sự được tìm thấy:** PM Workflow có state `Halted–Major Failure` (`doc_status=0`, type=`Danger`): KTV (`PM User`) báo lỗi nghiêm trọng (`In Progress → Halted–Major Failure`), và chỉ **System Manager** mới gỡ được (`Tiếp tục sau xử lý → In Progress`) hoặc hủy (`Hủy phiếu → Cancelled`). Đây là **escalation vòng đời** đúng nghĩa (sự kiện có actor + from→to status, cần cấp trên can thiệp) nhưng **hiện KHÔNG bắn notification nào**: E1 chỉ bắt assignment, E2 cố ý loại state non-finalize (điều kiện (c) §III.1b-1). Vòng 7 đóng khoảng trống này = **E5 `notify_escalation`**.

**Quy ước chính thức (BA chốt):**

1. **"State escalation" xác định ĐỘNG từ Workflow metadata, KHÔNG hard-code tên state.** Một `workflow_state` `S` của doctype `D` là ESCALATION khi thoả CẢ 3:
   - (a) `S` có `doc_status == "0"` (chưa finalize) — **phân biệt rạch ròi với E2**: E2 chỉ bắt `doc_status==1` (finalize/chốt phiếu). Mỗi state thuộc đúng 1 trong 2 event → KHÔNG double-notify.
   - (b) `S` được **VÀO** bởi ≥1 transition do **role vận hành** (role KHÔNG thuộc `_approval_roles_for(D)`, vd `PM User`) — tức chính người thực thi đã đẩy phiếu vào trạng thái này (báo lỗi/sự cố), khác state khởi tạo (`Open` — không có transition VÀO) hay state do quản trị đặt (`Overdue` — vào bởi System Manager).
   - (c) tồn tại ≥1 transition **GỠ** rời `S` (`state == S`) do **role quản trị** (`_approval_roles_for(D)`) mà `next_state` KHÔNG thuộc `_NON_APPROVAL_NEXT_STATES` (hủy/từ chối) → cần cấp quản trị **can thiệp tích cực** để thoát (không phải chỉ còn nước hủy).
   - **Vì sao KHÔNG dùng `Workflow State.type == "Danger"` (sửa root-cause vòng 7 — phát hiện khi chạy test thật TC-NTF-30):** field style/`type` "Danger" CHỈ tồn tại trong file JSON fixture, **KHÔNG persist vào DB runtime** — `Workflow Document State` (child của Workflow) không có field `style`/`type`, và `Workflow State` master lưu `style=""` rỗng. Đọc `type` lúc runtime luôn None ⇒ điều kiện (b) cũ không bao giờ đúng. Thay bằng tín hiệu **có thật trong metadata transitions**: "vào bởi role vận hành + gỡ bởi role quản trị".
   - Áp dụng thực tế (verify workflow Wave-1 thật, đọc DB runtime): PM `Halted–Major Failure` (doc_status=0; VÀO bởi `PM User`; GỠ `Tiếp tục sau xử lý → In Progress` do System Manager) ⇒ **escalation**. PM `Open` (không có transition VÀO — state khởi tạo) ⇒ loại bởi (b). PM `Overdue` (VÀO bởi System Manager, không phải role vận hành) ⇒ loại bởi (b). PM `In Progress`/`Pending–Device Busy` (VÀO bởi PM User nhưng KHÔNG có lối GỠ do role quản trị — chỉ `Cancelled`) ⇒ loại bởi (c). PM `Completed`/Repair `Cannot Repair` (doc_status=1) ⇒ loại bởi (a), thuộc E2.

2. **Recipient = union(user giữ role quản trị của transition gỡ rời `S`) + `supervisor` của doc nếu set.** Tái dùng `get_users_with_role` (Frappe core) + dedupe + loại actor hiện tại (KTV vừa báo lỗi — FR-00-NTF-04) + loại Administrator. Rỗng → không gửi (không lỗi).

3. **Đọc Workflow metadata Frappe-first** (`_active_workflow` / `_active_workflow_transitions` / Workflow State con) — tái dùng helper §III.1b-1, KHÔNG đọc JSON file, KHÔNG modify core, KHÔNG DocType mới.

4. **Idempotent + an toàn listener:** skip `docstatus==2`; chỉ bắn khi `workflow_state` thực sự đổi VÀO `S` (so `get_doc_before_save()`); bọc `try/except` + `frappe.log_error`, KHÔNG làm vỡ luồng save. Signature `(doc, method=None)` (LL-BE-6).

5. **Nội dung:** subject `"Cảnh báo nâng cấp: <doctype> <name>"` (state nguy cấp); message nêu state + dẫn tới phiếu. `_dispatch` lo 2 kênh (bell luôn + email theo toggle), email HTML + deep-link tái dùng `_render_email`.

**Audit:** Notification Log (Frappe core) = record bất biến → audit trail tự nhiên (FR-00-NTF-03). KHÔNG tạo lifecycle event riêng (workflow_state đã là chuỗi audit của WO).

**Data model (vòng 7):** KHÔNG DocType mới, KHÔNG field mới, KHÔNG sửa workflow JSON. Đọc field/metadata sẵn có: `PM Work Order.workflow_state / supervisor`; `Workflow State.type / doc_status`; `Workflow Transition.state / allowed / next_state`. Audit = Notification Log (core). Email reference doctype `PM Work Order` đã có trong `_NOTIFY_REF_DOCTYPES` (vòng 5) → KPI delivery tự bao phủ E5.

### III.1b-6. E6 — SLA-about-to-expire / breach warning (vòng 8 — IMM-09 Asset Repair)

> **Bối cảnh / verify data model THẬT (đọc DocType JSON + service, không đoán).** Backlog "SLA-about-to-expire" cần per-record live deadline. Khảo sát 2 ứng viên:
> - **PM Work Order (IMM-08):** field thời gian là `due_date`/`scheduled_date`/`completion_date` kiểu **Date** (không phải Datetime), KHÔNG có link tới SLA Policy, KHÔNG có `sla_status`, KHÔNG có duration response/resolution per-WO. ⇒ **KHÔNG đủ** để tính deadline động chính xác theo giờ → **DEFER** (xem "Phần defer" cuối mục).
> - **Asset Repair (IMM-09):** CÓ ĐỦ data model live-SLA: `open_datetime` (Datetime, read_only, set lúc tạo qua `imm09.create_repair`) = mốc bắt đầu đồng hồ SLA; `sla_target_hours` (Float, read_only, set lúc tạo qua ma trận `get_sla_target(risk_class, priority)` — BR-09-05); `sla_breached` (Check, read_only); `status` có nhóm non-terminal (`Open/Assigned/Diagnosing/Pending Parts/In Repair/Pending Inspection`) và terminal (`Completed/Cannot Repair/Cancelled`); `assigned_to`. ⇒ **deadline = `open_datetime + sla_target_hours`**, `% đã trôi = elapsed_h / sla_target_hours × 100`. Đủ tính live, **KHÔNG cần migration / field mới**.
>
> **Khoảng trống thật sự được tìm thấy:** đã tồn tại scheduler `imm09.check_repair_sla_breach` (hourly) NHƯNG (1) **KHÔNG được đăng ký** trong `hooks.scheduler_events` (dead code — chỉ block `hourly` của imm16 đang chạy); (2) **chỉ** set `sla_breached=1` + `publish_realtime("cm_sla_breached")` — KHÔNG đi qua notification engine (không bell Notification Log, không email theo toggle, không deep-link, không vào KPI delivery); (3) **không có tầng cảnh báo "sắp hết hạn"** (warning ở ngưỡng %) — chỉ báo khi đã breach; (4) **không có anti-spam state-change guard** → bắn lại mỗi giờ. Vòng 8 đóng khoảng trống này = **E6 `notify_sla_breach_warning`** (scheduler-driven, biến thể idempotent-by-state giống E4).

**Quy ước chính thức (BA chốt):**

1. **Hai mức cảnh báo (tier), ngưỡng cấu hình ở service (KHÔNG hard-code rải rác):**
   - `WARNING` khi `pct_elapsed ≥ _SLA_WARN_PCT` (mặc định **80%**) và `< 100%` (chưa breach).
   - `BREACH` khi `pct_elapsed ≥ 100%` (đã quá deadline) **hoặc** `sla_breached == 1`.
   - WO terminal (`status ∈ {Completed, Cannot Repair, Cancelled}`) hoặc `docstatus != 0` → bỏ qua (đồng hồ SLA đã dừng).

2. **Anti-spam state-change guard (BẮT BUỘC — biến thể E4 idempotent-by-state, vì scheduler chạy lặp).** Mỗi WO chỉ báo đúng 1 lần cho MỖI mức leo thang. Vì Asset Repair KHÔNG có field lưu "đã báo SLA mức nào" và quy ước Frappe-first KHÔNG thêm field, dùng **2 tín hiệu CÓ THẬT, idempotent tự nhiên**:
   - **BREACH** dùng `sla_breached` (Check sẵn có) làm cờ state: chỉ bắn BREACH khi WO **vừa chuyển** `sla_breached 0→1` trong cùng lần quét (scheduler set `sla_breached=1` → đồng thời bắn 1 lần). Lần quét sau `sla_breached` đã =1 → KHÔNG bắn lại. Đây là "state-change" đúng nghĩa, bền vững qua restart.
   - **WARNING** (chưa có cờ DB) → dùng **dedupe qua Notification Log** (Frappe core, đã là audit): trước khi bắn WARNING, kiểm tra đã tồn tại Notification Log `document_type='Asset Repair' AND document_name=<wo> AND subject LIKE '%sắp vi phạm SLA%'` trong cửa sổ đời WO chưa; có rồi → skip. Frappe-first, không field mới, không state ngoài luồng. (BREACH dùng `sla_breached` vì rẻ hơn query; WARNING dùng Notification Log vì không có cờ.)

3. **Recipient (động, FR-00-NTF-04):** `assigned_to` (KTV đang xử lý) là primary; nếu chưa phân công → fallback `supervisor` (nếu có) rồi role quản trị Repair. Tái dùng `resolve_recipients(doc_like, "assigned_to")`; với union role quản trị dùng `get_users_with_role("Repair Manager")`. Loại self-notify + Administrator + dedupe. Rỗng → không gửi (không lỗi).

4. **Tính deadline Frappe-first:** `elapsed_h = time_diff_in_seconds(now_datetime(), open_datetime)/3600`; `sla = sla_target_hours or get_sla_target(risk_class, priority)` (tái dùng ma trận BR-09-05 đã có — KHÔNG nhân bản logic); `pct = elapsed_h / sla × 100` (guard chia-0: `sla <= 0` → bỏ qua WO đó).

5. **Idempotent + an toàn batch:** per-WO bọc `try/except` + `frappe.log_error` — 1 WO lỗi KHÔNG dừng cả batch (giống E4). `_dispatch` lo 2 kênh (bell luôn + email theo toggle), email HTML + deep-link tái dùng `_render_email`.

6. **Nội dung:** WARNING subject `"Sắp vi phạm SLA: Asset Repair <name>"`; BREACH subject `"VI PHẠM SLA: Asset Repair <name>"`; message nêu `% đã trôi` + giờ còn lại / giờ quá hạn + dẫn tới phiếu.

7. **Đăng ký scheduler:** thêm `assetcore.services.notifications.run_sla_breach_scan` vào `hooks.scheduler_events["hourly"]` (đồng bộ nhịp với scheduler `check_repair_sla_breach` cũ). E6 **supersede** `check_repair_sla_breach`: `run_sla_breach_scan` đảm nhiệm cả việc set `sla_breached=1` (giữ tương thích dashboard `cm_sla_breached`) **và** bắn notification — KHÔNG đăng ký song song 2 job để tránh trùng. `check_repair_sla_breach` cũ vẫn để nguyên (chưa từng được đăng ký nên không đụng) — không xoá file ngoài scope notification.

**Audit:** Notification Log (Frappe core) = record bất biến → audit trail tự nhiên (FR-00-NTF-03). Email reference doctype `Asset Repair` đã có trong `_NOTIFY_REF_DOCTYPES` (vòng 5) → KPI delivery tự bao phủ E6.

**Data model (vòng 8):** KHÔNG DocType mới, KHÔNG field mới, KHÔNG sửa workflow/DocType JSON. Đọc field sẵn có: `Asset Repair.open_datetime / sla_target_hours / sla_breached / status / priority / risk_class / assigned_to / supervisor`. Tái dùng `imm09.get_sla_target` (ma trận SLA BR-09-05) + engine `_dispatch`/`resolve_recipients`/`_render_email`.

**Phần DEFER — PM Work Order live-SLA (DESIGN, KHÔNG implement vòng 8):**

PM Work Order hiện KHÔNG đủ data để cảnh báo SLA động theo giờ. Để bật E6 cho PM WO ở vòng sau cần (đề xuất, chưa làm):
- **Field mới (migration patch):** `sla_policy` (Link → IMM SLA Policy) hoặc tối thiểu `resolution_due` (Datetime — deadline tuyệt đối tính lúc tạo WO); `started_at` (Datetime — mốc bắt đầu thực, thay `scheduled_date` kiểu Date thiếu giờ); `sla_breached` (Check). IMM SLA Policy đã có `response_time_minutes` + `resolution_time_hours` + `priority` (P1-P4) → nguồn duration sẵn sàng, chỉ thiếu liên kết WO↔Policy + mốc thời gian giờ.
- **Mapping priority:** PM WO chưa có field `priority`/`risk_class` riêng → cần thêm hoặc fetch từ asset/PM Schedule để chọn SLA Policy đúng.
- **Migration:** patch set `resolution_due` cho WO đang mở (backfill = `creation + resolution_time_hours` theo policy default).
- **Scheduler + ngưỡng:** tái dùng đúng `run_sla_breach_scan` (tổng quát hoá doctype) với cùng tier 80%/100% + anti-spam.
- **Lý do defer:** thêm field + migration trên DocType submittable đang Live (IMM-08) = thay đổi schema có rủi ro cao hơn nhiều so với reuse data sẵn có của IMM-09; vượt phạm vi "một vòng = một vấn đề". Ưu tiên giao trị thực (IMM-09 đóng kín) vòng này, PM WO làm vòng riêng sau khi review.

### III.1b-7. E7 — Needs Request quá hạn xử lý (IMM-01, scheduler-driven, digest)

**Khoảng trống (xem `../imm-01/02_Analysis_Design.md` ADR-IMM-01-01):** scheduler `imm01.check_pending_request_overdue` bản cũ chỉ `frappe.logger().info(...)` — cảnh báo tồn tại nhưng KHÔNG tới người xử lý (biến thể *log-only* của RBAC dead-gate); spec cũ mô tả recipient bằng **tên persona không phải role thật** ("PTP Khối 1 / KH-TC Officer"). E7 thay bằng escalation thật qua Notification Framework.

1. **Trigger:** `check_pending_request_overdue` (scheduler `daily`, đã đăng ký `scheduler_events`) query NR `docstatus=0 AND workflow_state IN ('Submitted','Reviewing') AND DATEDIFF(CURDATE(), request_date) > 30`. **Giữ early-return** `if not rows: return` (0 phiếu → 0 thông báo, 0 email). Có rows → gọi `notify_needs_overdue(rows)`.
2. **Recipient (SSoT, anti dead-gate):** `_needs_stale_recipients()` = union `get_users_with_role(r)` cho `r ∈ notify_roles.NEEDS_STALE_ESCALATION` (khai báo mới `= ["Needs Manager"]`, cộng vào `ALL_NOTIFY_ROLES`). Loại Administrator + rỗng + dedupe. KHÔNG literal / KHÔNG persona-name. Rỗng → `frappe.logger("imm01").warning(...)` rõ ràng (KHÔNG raise), 0 dispatch.
3. **Digest (KHÔNG per-record):** 1 thông báo/recipient tổng hợp toàn bộ phiếu quá hạn. Subject + message **tiếng Việt đầy đủ** (không rò acronym EN — ui_copy_language_policy): tổng số phiếu + breakdown theo `requesting_department` (vd "Khoa Hồi sức: 3 phiếu; Khoa Xét nghiệm: 2 phiếu"); liệt kê mã phiếu để truy nguồn. Lý do digest thay vì N thông báo: chống spam + escalation dễ đọc (ADR-IMM-01-01 Alternatives).
4. **Anti-spam / idempotent (1 digest/recipient/ngày):** trước `_dispatch`, lọc bỏ recipient đã nhận digest hôm nay qua `_needs_digest_already_sent(user)` (Notification Log `for_user` + subject-marker + `DATE(creation)=CURDATE()`). Chạy scheduler 2 lần cùng ngày cho cùng tập NR → recipient KHÔNG nhận đôi. Frappe-first, KHÔNG field/DocType mới (pattern `_warning_already_sent` của E6).
5. **Kênh + audit:** tái dùng engine `_dispatch` (in-app Notification Log LUÔN + email theo Notification Settings toggle). Notification Log = record bất biến → audit truy về source (nội dung liệt kê count + phòng ban). Bọc scheduler try/except fail-safe (1 lỗi KHÔNG dừng cron). Doc-ref cho `_dispatch` = `frappe._dict(doctype="IMM Needs Request", name=None)` (digest span nhiều NR → không deep-link 1 record; dedup dựa `for_user`+marker+ngày, KHÔNG dựa `document_name`).

**Data model (E7):** KHÔNG DocType mới, KHÔNG field mới, KHÔNG sửa workflow/DocType JSON. Đọc field sẵn có: `IMM Needs Request.workflow_state / docstatus / request_date / requesting_department / name`. Thêm 1 hằng SSoT `notify_roles.NEEDS_STALE_ESCALATION`. Tái dùng engine `_dispatch` + `get_users_with_role`. Guard `test_notify_roles_exist` phủ role mới; test mới `test_imm01.py::TestNeedsOverdueEscalation` assert: (a) resolve ≥1 user thật; (b) có NR quá hạn → ≥1 Notification Log; (c) 0 NR → 0 log; (d) chạy 2 lần cùng ngày → không double; (e) 0 recipient → không raise, không log.

## III.1c. RBAC Capability Layer — `assetcore/services/shared/rbac.py` (stale-safe)

> **SSoT của resolution capability.** Code hỏi *capability* (`pm.write`, `decommission.create`…), KHÔNG so role-name (tránh anti-pattern "RBAC dead-gate"). Binding `capability → (DocType, ptype)` ở `CAPABILITY_MAP`; quyền THẬT do DocPerm/Workflow (data) quyết qua `frappe.has_permission`. Đổi quyền = sửa DocPerm ở `/app`, KHÔNG deploy code.
> **Self-Correction (2026-06-04, USER REWORK IMM-14):** thiết kế gốc gãy end-to-end trên gunicorn worker đang chạy. Mục này định nghĩa hành vi **stale-safe** thay cho hành vi cũ. Đổi gì / vì sao → bảng "Delta thiết kế" cuối mục.

### III.1c-1. CAPABILITY_MAP — auto-gen + override

`CAPABILITY_MAP: dict[str, tuple[str, str]]` sinh từ `_DOMAIN_PRIMARY` × `_PTYPES` (`read/write/create/delete/submit/cancel`) rồi `.update()` các override đặc thù. Các cap IMM-14 (override):

| Capability | (DocType, ptype) | Ý nghĩa |
|---|---|---|
| `decommission.read` | `("Asset Decommission", "read")` | Xem hồ sơ giải nhiệm |
| `decommission.create` | `("Asset Decommission", "create")` | Tạo hồ sơ giải nhiệm |
| `decommission.approve` | `("Asset Decommission", "submit")` | Duyệt = giải nhiệm thật (submit) |

#### III.1c-1a. A2 (ADR-001 D4) — domain `asset.*` cho QR resolve

> **Đề mục QR A2 (V3).** Trước A2: `asset.read` **KHÔNG tồn tại** — `AC Asset` chỉ ở `_DOMAIN_DOCTYPES["_shared"]` (rbac.py:55, dùng cho `DOCTYPE_DOMAIN` grouping), KHÔNG có khóa `"Asset"` trong `_DOMAIN_PRIMARY` → 0 cap bind `AC Asset`. Gate `resolve_qr_token` bằng cap chưa tồn tại = RBAC dead-gate (lesson r1-25) → BẮT BUỘC thêm trước.

**Thay đổi A2 (`services/shared/rbac.py`):** thêm 1 khóa vào `_DOMAIN_PRIMARY`:
```python
_DOMAIN_PRIMARY = {
    ...,
    "Compliance": "IMM CAPA Record",
    "Asset": "AC Asset",          # ← A2: auto-sinh asset.read/write/create/delete/submit/cancel
}
```
Vòng lặp `for _dom, _dt in _DOMAIN_PRIMARY.items()` (rbac.py:79) tự sinh 6 cap bind `("AC Asset", <ptype>)`:

| Capability | (DocType, ptype) | Dùng ở |
|---|---|---|
| `asset.read` | `("AC Asset", "read")` | **A2** — gate read-only: `resolve_qr_token`, `get_asset_scan_info`, `get_asset`; route FE `/a/:token`, `/assets/:id`, `/assets/:id/info` |
| `asset.write` | `("AC Asset", "write")` | gate sửa asset: nút "Chỉnh sửa" (`AssetDetailView`), transition trạng thái. *(KHÔNG còn gate in nhãn — D6 tách sang `asset.print`.)* |
| `asset.create` / `delete` / `submit` / `cancel` | `("AC Asset", <ptype>)` | sinh kèm (chưa wire endpoint riêng — dùng dần) |
| `asset.print` | `("AC Asset", "print")` | **D6 (EXECUTED Vòng 3)** — gate in nhãn: `get_asset_label_data[_batch]`, `mark_label_printed`; route FE `AssetLabelPrint`; nút "In nhãn QR" + "In nhãn hàng loạt". DocPerm print=1 sẵn cho mọi role vận hành. |
| `asset.qr.rotate` | `("AC Asset", "write")` | **D6 (EXECUTED Vòng 3)** — gate rotate token: `regenerate_asset_qr_token`; nút "Sinh lại mã QR". Rotate=GHI ⇒ bind "write" (chỉ Super Admin/role được cấp). |

- **KHÔNG đụng `_shared`:** giữ `"AC Asset"` trong `_DOMAIN_DOCTYPES["_shared"]`. Hai map độc lập (grouping vs cap-primary) — không xung đột.
- **Resolve thật:** `can("asset.read")` → `frappe.has_permission("AC Asset", "read", doc)` theo DocPerm `AC Asset` (KHÔNG hardcode role-name).
- **Cap-set version (lesson IMM-14):** thêm 6 cap `asset.*` → `len(CAPABILITY_MAP)` 89→95 → `CAP_SET_VERSION` `v89.2df4c16c2bbd` → `v95.3388ee5629c1`. **D6 (Vòng 3) thêm 2 cap `asset.print`+`asset.qr.rotate`** → 95→**97** → `CAP_SET_VERSION` **`v95.3388ee5629c1` → `v97.c30c69b8974d`** (giá trị hiện hành). Hệ quả wiring (xem III.1c-3):
  - BE: `after_migrate` (`assetcore.setup.install.after_migrate`, đã wired install.py:156) gọi `rbac.invalidate_capabilities()` bust `ac_caps::*` → user lấy cap-set mới (có `asset.*`) ngay lần gọi đầu sau migrate.
  - FE: hằng số `auth.ts::CAP_SET_VERSION` PHẢI bump khớp giá trị BE mới → `isCapCacheStale()` bỏ persisted-caps cũ (rỗng `asset.*`) lúc init → nút/route `asset.read` hoạt động KHÔNG cần xóa localStorage tay.
- **Acceptance guard:** `from assetcore.services.shared.rbac import CAPABILITY_MAP; assert "asset.read" in CAPABILITY_MAP`.

### III.1c-2. Hàm — contract chuẩn (stale-safe)

| Hàm | Signature | Trả | Hành vi BẮT BUỘC |
|---|---|---|---|
| `can` | `(cap: str, doc=None) -> bool` | bool | **Cap LẠ (không có trong `CAPABILITY_MAP`) → trả `False`** (dùng `CAPABILITY_MAP.get(cap)`), TUYỆT ĐỐI KHÔNG `KeyError`. Cap hợp lệ → `bool(frappe.has_permission(dt, ptype, doc))`. |
| `require` | `(cap: str, doc=None) -> None` | None | `if not can(cap): frappe.throw(_("Khong du quyen: {0}").format(cap), frappe.PermissionError)` → **HTTP 403** VI, KHÔNG 500. Cap lạ đi qua `can()=False` → cũng 403 (deny-by-default), KHÔNG KeyError. |
| `get_capabilities` | `(user=None) -> dict[str,bool]` | dict | Resolve TOÀN BỘ key trong `CAPABILITY_MAP`. Cache Redis `ac_caps::<user>` TTL **3600s** (1h). Cache-hit → trả ngay; miss → compute `{c: can(c) for c in CAPABILITY_MAP}` rồi set. |
| `invalidate_capabilities` | `(user=None) -> None` | None | `user` set → `delete_value(ac_caps::<user>)`; `user=None` → `delete_keys("ac_caps::*")` (bust toàn bộ). |

> **AC1 fix (no-500 on unknown cap):** thay `dt, ptype = CAPABILITY_MAP[cap]` (fail-loud KeyError → 500) bằng:
> ```python
> def can(cap: str, doc=None) -> bool:
>     binding = CAPABILITY_MAP.get(cap)
>     if binding is None:
>         return False          # cap lạ → deny, KHÔNG KeyError→500
>     dt, ptype = binding
>     return bool(frappe.has_permission(dt, ptype, doc=doc))
> ```
> Lý do đổi từ fail-loud → deny-safe: cap lạ chỉ xảy ra khi worker gunicorn cũ chưa nạp `CAPABILITY_MAP` mới (deploy chưa reload). Fail-loud biến lỗi-vận-hành thành HTTP 500 traceback lọt UI (vi phạm "KHÔNG leak Internal Server Error"). Deny-safe = đúng ngữ nghĩa RBAC (không biết cap ⇒ không cấp) + trả 403 VI sạch.

### III.1c-3. Cache-bust on deploy (AC2)

Cache Redis `ac_caps::*` TTL 1h ⇒ sau khi thêm capability mới (vd `decommission.*`) hoặc đổi DocPerm, FE có thể chờ tới 1h mới thấy cap mới. Fix: `after_migrate` PHẢI bust cache.

- **`assetcore/setup/install.py::after_migrate()`** thêm bước cuối:
  ```python
  from assetcore.services.shared import rbac
  rbac.invalidate_capabilities()   # bust ac_caps::* — cap mới có hiệu lực lần gọi đầu sau migrate
  ```
- Đặt SAU `_apply_rbac_matrix()` / `_apply_core_permissions()` (đảm bảo DocPerm đã sync rồi mới xóa cache cũ).
- **Invariant:** sau `bench migrate`, `get_capabilities(<user có DocPerm Asset Decommission>)` trả dict CHỨA `decommission.read/create/approve = True` ngay **lần gọi đầu**, KHÔNG đợi TTL.
- Cache vẫn được bust khi đổi Role/Has Role/Role Profile runtime qua hook `role_hooks.invalidate_caps` (đã có ở `hooks.py` cho `User.on_update/on_trash`, `Has Role`, `Role Profile`). `after_migrate` phủ trường hợp deploy code (map đổi) mà runtime hook KHÔNG bắt được.

### III.1c-4. Delta thiết kế (so với bản trước)

| Hành vi cũ (gãy) | Hành vi mới (stale-safe) | AC |
|---|---|---|
| `can()` dùng `CAPABILITY_MAP[cap]` → KeyError → HTTP 500 khi cap lạ | `.get()` → trả `False` (deny) | AC1 |
| `require()` cap lạ → 500 traceback | qua `can()=False` → `PermissionError` 403 VI | AC1 |
| `after_migrate` KHÔNG bust `ac_caps::*` → cap mới chờ TTL 1h | `after_migrate` gọi `invalidate_capabilities()` | AC2 |
| TTL 1h cho cap hợp lệ | **GIỮ NGUYÊN** 1h (không regression AC5) | AC5 |

### III.1c-6. SSoT nhãn VI — `assetcore/services/shared/labels.py` (A6 — chống leak mã EN)

> **Đề mục A6.** Payload `get_asset_scan_info` trả `lifecycle_status_label` + `last_maintenance.event_type_label` bằng tiếng Việt — **KHÔNG leak mã EN thô** ra UI mobile. Hiện FE có `constants/labels.ts` (SSoT phía FE) và `api/dashboard.py::_STATUS_LABELS_VI` (map module-local) → **2 nguồn rời rạc, dễ drift**. A6 promote 1 SSoT BE dùng chung.

**File MỚI `assetcore/services/shared/labels.py`** (chỉ là map hằng + getter — KHÔNG I/O, KHÔNG DB):
```python
# SSoT nhãn VI cho AC Asset.lifecycle_status — đồng bộ FE constants/labels.ts::LIFECYCLE_STATUS_LABEL.
LIFECYCLE_STATUS_LABEL_VI: dict[str, str] = {
    "Active":          "Đang hoạt động",
    "Under Maintenance": "Đang bảo trì",
    "Under Repair":    "Đang sửa chữa",
    "Calibrating":     "Đang hiệu chuẩn",
    "Out of Service":  "Ngừng hoạt động",
    "Commissioned":    "Đã đưa vào sử dụng",
    "Decommissioned":  "Đã thanh lý",
}

# SSoT nhãn VI cho Asset Lifecycle Event.event_type (chỉ các loại bảo trì A6 dùng + thông dụng).
LIFECYCLE_EVENT_LABEL_VI: dict[str, str] = {
    "pm_completed":       "Hoàn tất bảo trì định kỳ",
    "repair_completed":   "Hoàn tất sửa chữa",
    "calibration_passed": "Hiệu chuẩn đạt",
    # (mở rộng dần khi surface khác cần)
}

def status_label_vi(status: str) -> str:
    """Nhãn VI cho lifecycle_status; fallback = mã gốc (KHÔNG rỗng, KHÔNG raise)."""
    return LIFECYCLE_STATUS_LABEL_VI.get(status or "", status or "")

def event_label_vi(event_type: str) -> str:
    """Nhãn VI cho event_type; fallback = mã gốc."""
    return LIFECYCLE_EVENT_LABEL_VI.get(event_type or "", event_type or "")
```

**Quy tắc:**
- `build_asset_scan_info` import từ đây (`from assetcore.services.shared.labels import status_label_vi, event_label_vi`).
- **Fallback = mã gốc** (KHÔNG để rỗng): status enum mới chưa map → vẫn hiển thị mã thay vì trống (degrade an toàn). Bổ sung key khi thêm enum.
- **Chống drift (light-touch, KHÔNG bắt buộc refactor cùng vòng):** `dashboard.py::_STATUS_LABELS_VI` NÊN re-export từ `labels.py` ở vòng dọn (ghi `[ROADMAP]` — không ép trong A6 để giữ scope). FE `constants/labels.ts` giữ bản FE; 2 bản PHẢI khớp value — guard bằng test so khớp khoá/nhãn (xem 07 §A6).
- **KHÔNG** thêm DocType/field — chỉ hằng số Python.

## III.2. Shared utilities

### `assetcore/utils/response.py`

```python
from assetcore.utils.response import _ok, _err, ErrorCode

def _ok(data: dict | list) -> dict:
    """Wrap response thành format chuẩn AssetCore."""
    return {"success": True, "data": data}

def _err(msg: str, code: int | str = 400, **kwargs) -> dict:
    """Wrap error thành format chuẩn AssetCore."""
    return {"success": False, "error": msg, "code": code, **kwargs}
```

### `assetcore/utils/lifecycle.py`

```python
from assetcore.utils.lifecycle import (
    log_audit_event,
    create_lifecycle_event,
    verify_audit_chain,
)

def create_lifecycle_event(
    asset: str,
    event_type: str,
    actor: str,
    from_status: str | None = None,
    to_status: str | None = None,
    root_doctype: str | None = None,
    root_record: str | None = None,
    notes: str | None = None,
) -> str:
    """Tạo Asset Lifecycle Event append-only. Trả về tên record mới."""
    ...

def verify_audit_chain(asset: str) -> dict:
    """Duyệt SHA-256 chain của IMM Audit Trail cho 1 asset."""
    ...
```

### `assetcore/utils/email.py`

```python
from assetcore.utils.email import get_role_emails, safe_sendmail

def get_role_emails(roles: list[str]) -> list[str]:
    """Lấy email của tất cả user có role trong danh sách."""
    ...

def safe_sendmail(
    recipients: list[str],
    subject: str,
    message: str,
) -> None:
    """Gửi email an toàn — bắt exception, ghi log nếu thất bại."""
    ...
```

### `assetcore/utils/pagination.py`

```python
from assetcore.utils.pagination import paginate

def paginate(
    total: int,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """Trả về pagination metadata: {total, page, page_size, total_pages, offset}."""
    ...
```

### `assetcore/repositories/base.py` — `BaseRepository.list(scope=…)` (INV-ROWSCOPE)

> **SSoT quyết định:** [`ADR-IMM00-LIST-SCOPE.md` §8](./ADR-IMM00-LIST-SCOPE.md) (D4–D7). Mục này chỉ là **contract tóm tắt cho BE**; mọi chi tiết/ngoại lệ đọc ADR.

```python
LIST_SCOPE_USER   = "user"     # rows + total qua frappe.get_list  (permission-aware)
LIST_SCOPE_SYSTEM = "system"   # rows + total qua frappe.get_all   (ignore permissions)

@classmethod
def list(cls, filters=None, *, fields=None, or_filters=None,
         page=1, page_size=20, order_by=DEFAULT_ORDER,
         scope: str = LIST_SCOPE_USER) -> tuple[list[dict], dict]:
    """Trả (rows, pagination_meta).

    scope="user"   → total = count_with_or(...)             rows = frappe.get_list(...)
    scope="system" → total = count_ignore_permissions(...)  rows = frappe.get_all(...)

    INVARIANT (ADR §8.3): total và rows LUÔN cùng MỘT engine ⇒ `total == len(rows)`
    khi total ≤ page_size, ở CẢ 2 chế độ. Giá trị scope khác {"user","system"} →
    ValueError (fail-fast, chống typo biến thành silent-permissive).
    """
```

| Quy tắc | Nội dung |
|---|---|
| Mặc định | `"user"` — **fail-safe**: call site quên khai báo thì bị SIẾT, không bị NỚI |
| Counter cặp | `count_with_or` (permission-aware) ⇄ `count_ignore_permissions` (mới, đặt **cạnh** nó trong `services/shared/filters.py`, mirror byte-for-byte trừ `frappe.get_all` thay `frappe.get_list`) |
| Khai báo | Mọi call site trên 5 DocType row-scoped (`AC Asset`, `Asset Repair`, `PM Work Order`, `Asset Commissioning`, `Incident Report`) PHẢI khai `scope=` **tường minh** + comment 1 dòng lý do — ma trận 16 call site ở **ADR §8.4** |
| Chế độ nào | endpoint list người-dùng / chip LIVE / card pair-với-drill → `user`; scheduler / denorm-enrich / KPI tổng hợp / device-centric (D6) → `system` |
| Lỗi quyền | `frappe.get_list` raise `PermissionError` khi thiếu DocPerm read → service chuyển thành `ServiceError(FORBIDDEN, http_status=403)` ⇒ **HTTP-200 + Error envelope** (BR-00-ROWSCOPE-403, ADR §8.5). KHÔNG 500, KHÔNG list rỗng giả |
| Cấm | Sửa `*_query` trong `permissions.py`, nới DocPerm, đổi `CAP_SET_VERSION` (ADR §8.6 Never) |

> **Companion D7 (BẮT BUỘC cùng vòng):** helper đếm mà FE drill vào list `scope="user"` phải permission-aware — `cm_sla_breach_count()` (`services/imm09.py:601`) và `count_overdue_pm()` (`services/imm08.py:287`) đổi `frappe.db.count` → `count_with_or(...)`. Đóng TODO BA-gated tại `api/dashboard.py:101-103`.

### `assetcore/services/shared/` — Centralized constants & errors

```python
# assetcore/services/shared/constants.py
from assetcore.services.shared.constants import Roles, AssetStatus, ErrorCode

class Roles:        # 30 roles — 4 System + 26 Domain (13 module × Manager/User); see services/shared/constants.py::Roles
class AssetStatus:  # lifecycle_status constants (DRAFT, COMMISSIONED, ACTIVE, …)
class ErrorCode:    # string codes: NOT_FOUND, FORBIDDEN, VALIDATION, CONFLICT, …

# assetcore/services/shared/errors.py
from assetcore.services.shared.errors import ServiceError, not_found, forbidden, validation

class ServiceError(Exception):
    def __init__(self, code: str, message: str, *, http_status: int = 400): ...

# assetcore/services/shared/permissions.py
from assetcore.services.shared.permissions import require_role, has_any_role, is_admin
```

## III.3. Service error pattern

```python
from assetcore.services.shared.errors import ServiceError
from assetcore.services.shared.constants import ErrorCode

# Ví dụ raise lỗi trong service
def validate_asset_for_operations(asset_name: str) -> None:
    """Gate function: block nếu thiết bị không vận hành được."""
    status = frappe.db.get_value("AC Asset", asset_name, "lifecycle_status")
    if status in ("Out of Service", "Decommissioned"):
        frappe.throw(
            frappe._("Khong the tao Work Order - thiet bi dang o trang thai '{0}' (BR-00-05).").format(status)
        )
```

> **Lưu ý:** `validate_asset_for_operations()` dùng `frappe.throw()` trực tiếp (không raise `ServiceError`) — API layer bắt `frappe.exceptions.ValidationError`.

ErrorCode string identifiers (từ `assetcore/services/shared/constants.py`):

| ErrorCode          | Mô tả                              |
| ------------------ | ------------------------------------ |
| `NOT_FOUND`      | Record không tồn tại              |
| `FORBIDDEN`      | Không đủ quyền                   |
| `UNAUTHORIZED`   | Chưa đăng nhập                   |
| `VALIDATION`     | Vi phạm validation rule             |
| `BUSINESS_RULE`  | Gate / VR nghiệp vụ (HTTP 422)     |
| `CONFLICT`       | Vi phạm uniqueness / conflict state |
| `BAD_STATE`      | Sai trạng thái (HTTP 409)          |
| `DUPLICATE`      | Trùng lặp                          |
| `INVALID_PARAMS` | Tham số không hợp lệ             |
| `INTERNAL`       | Lỗi server không xác định       |

---

# Phần IV — Setup Guide (Installation & Migration)

## IV.1. Yêu cầu hệ thống

| Thành phần     | Phiên bản tối thiểu  | Ghi chú                                              |
| ---------------- | ------------------------ | ----------------------------------------------------- |
| OS               | Ubuntu 22.04 / Debian 12 | LTS khuyến nghị                                     |
| Python           | 3.10+                    | Frappe v15 yêu cầu                                  |
| MariaDB          | 10.6+                    | hoặc MySQL 8.0+                                      |
| Redis            | 6.0+                     | Queue + cache + socketio                              |
| Node.js          | 18.x                     | FE build (Vite)                                       |
| Frappe Framework | v15+                     | **Dependency DUY NHẤT — không cần ERPNext** |

## IV.2. Fresh install

```bash
# Tạo site mới (không install ERPNext)
bench new-site assetcore.local \
  --mariadb-root-password <root-pw> \
  --admin-password <admin-pw>

# Get và install app
bench get-app https://github.com/<org>/assetcore.git --branch master
bench --site assetcore.local install-app assetcore
bench --site assetcore.local migrate
```

## IV.3. Migration patch (từ v2 ERPNext-based)

**File:** `assetcore/patches/v3_0/001_migrate_from_v2.py`

Patch thực hiện:

1. Copy dữ liệu `IMM Asset Profile` → `AC Asset`
2. Copy `IMM Vendor Profile` → `AC Supplier`
3. Copy `IMM Location Ext` → `AC Location`
4. Drop 3 bảng sidecar cũ
5. Xóa 16 custom fields `custom_imm_*` trên tabAsset ERPNext

Đăng ký trong `assetcore/patches.txt`:

```
assetcore.patches.v3_0.001_migrate_from_v2
```

### IV.3a. Patch backfill `qr_token` — ADR-001 D5 (A1, chưa scaffold)

**File:** `assetcore/patches/v3_2/008_backfill_asset_qr_token.py` · đăng ký `assetcore.patches.v3_2.008_backfill_asset_qr_token`

Sinh `qr_token` cho mọi `AC Asset` cũ/import/legacy có `qr_token` rỗng:

- `frappe.get_all("AC Asset", filters={"qr_token": ["in", ["", None]]}, pluck="name")` → mỗi asset: `generate_unique_qr_token()` (SSoT §II.1.8-COLL) → `frappe.db.set_value("AC Asset", name, "qr_token", token)` → `commit`.
- **Idempotent:** chỉ chạm asset `qr_token` rỗng → re-run = no-op.
- **Collision-safe (Vòng 17 B):** `_set_token_collision_safe(name)` DELEGATE **CÙNG** SSoT `generate_unique_qr_token()` (pre-write check `frappe.db.exists`) — KHÔNG còn tự loop `secrets.token_urlsafe` + catch Duplicate riêng (root-cause dedup: 1 bản logic collision-safe, KHÔNG 2 song song). Helper cạn-retry raise `ServiceError` → patch `log_error` + bỏ qua asset đó (best-effort, GIỮ idempotent). Import đổi: `from assetcore.services.imm00 import generate_unique_qr_token, emit_qr_generated`.
- **Lifecycle:** emit `qr_generated` event/asset (best-effort try/except — lỗi audit KHÔNG vỡ patch).
- Nguồn: [`../imm-04/ADR-001-asset-qr.md`](../imm-04/ADR-001-asset-qr.md) D5 + D1.1.

## IV.4. Load fixtures

```bash
# Fixtures được apply tự động qua migrate
bench --site <site> migrate

# Manual verify roles — canonical 30 roles (post patch v3_2.001_module_role_redesign)
bench --site <site> console <<'PY'
import frappe
system_roles = ["AssetCore Super Admin", "AssetCore System User",
                "AssetCore Auditor", "Vendor Engineer"]
domain_managers = ["Data Manager", "Needs Manager", "Spec Manager", "Procurement Manager",
                   "Commissioning Manager", "Document Manager", "Training Manager",
                   "PM Manager", "Repair Manager", "Calibration Manager",
                   "Corrective Manager", "Inventory Manager", "Compliance Manager"]
domain_users = ["Data User", "Needs User", "Spec User", "Procurement User",
                "Commissioning User", "Document User", "Training User",
                "PM User", "Repair User", "Calibration User",
                "Corrective User", "Inventory User", "Compliance User"]
for r in system_roles + domain_managers + domain_users:
    print(r, "→", "OK" if frappe.db.exists("Role", r) else "MISSING")
PY
```

Fixtures shipped (verified vs `assetcore/fixtures/` 2026-05-27):

```
assetcore/fixtures/
├── role.json                          # 30 roles (4 System + 26 Domain) — patch v3_2.001
├── has_role.json                      # Role↔User pre-seed
├── role_profile.json                  # Role Profile (Frappe core) — gom bộ role chọn sẵn; persona là khái niệm FE (xem FE_Persona_Navigation.md §7.quinquies)
├── module_profile.json                # Workspaces/sidebar grouping
├── workflow.json                      # Tất cả workflows AssetCore module
├── workflow_state.json                # State catalog (Open, In Progress, …)
├── workflow_action_master.json        # Action labels VN
├── workspace.json                     # Sidebar workspaces
├── imm_sla_policy.json                # SLA policy defaults (P1–P4 × risk_class)
├── imm15_custom_fields.json           # IMM-15 Spare Parts custom fields
└── imm16_custom_field_capa_record.json # IMM-16 CAPA custom field
```

> Fixture roles trước đây tên `imm_roles.json` đã được thay bằng `role.json` + `has_role.json` (commit `5b4158e` "install assetcore with fixtures/has_role").

## IV.5. SLA Policy defaults

Priority chỉ còn **4 mức `P1..P4`** (P1 = khẩn cấp nhất). Bỏ tách `P1 Critical / P1 High` (dư thừa) — phân biệt mức độ đã do `risk_class` đảm nhận. Fixtures ship 5 policy active, mỗi priority có 1 `is_default=1`:

| Priority | Risk Class | Response (min) | Resolution (h) | is_default |
| -------- | ---------- | -------------- | -------------- | ---------- |
| P1       | Critical   | 15             | 4              | 1          |
| P1       | High       | 30             | 8              | 0          |
| P2       | Medium     | 240            | 48             | 1          |
| P3       | Low        | 480            | 120            | 1          |
| P4       | Low        | 1440           | 240            | 1          |

`get_sla_policy(priority, risk_class)` khớp chính xác `(priority, risk_class)` trước, fallback về policy `is_default=1` của priority đó (BR-00-05: mỗi `(priority, risk_class)` chỉ 1 policy active).

---

# Phần V — Hooks Registration

## V.1. `assetcore/hooks.py` — Scheduler

```python
scheduler_events = {
    "daily": [
        # IMM-00 foundation alerts
        "assetcore.services.imm00.check_capa_overdue",
        "assetcore.services.imm00.check_vendor_contract_expiry",
        "assetcore.services.imm00.check_registration_expiry",
        "assetcore.services.imm00.check_insurance_expiry",
        "assetcore.services.imm00.check_service_contract_expiry",
        # ... (các module IMM-05/08/11/12/15/16 + Wave 2 đăng ký thêm)
    ],
    "monthly": [
        "assetcore.services.imm00.rollup_asset_kpi",
    ],
}
```

> Foundation IMM-00 đóng góp **5 daily jobs** + **1 monthly job** (`rollup_asset_kpi`). Các IMM-05/08/11/12/15/16 đăng ký thêm scheduler riêng — xem `hooks.py::scheduler_events` để có danh sách đầy đủ.

## V.2. `assetcore/hooks.py` — Permission Query

```python
# Thực tế (hooks.py:382-394): 5 DocType + bộ has_permission song hành (IDOR gate).
permission_query_conditions = {
    "AC Asset":            "assetcore.permissions.ac_asset_query",
    "Incident Report":     "assetcore.permissions.incident_report_query",
    "Asset Repair":        "assetcore.permissions.asset_repair_query",
    "PM Work Order":       "assetcore.permissions.pm_work_order_query",
    "Asset Commissioning": "assetcore.permissions.asset_commissioning_query",
}
has_permission = {  # detail/IDOR gate — frappe.has_permission KHÔNG tự áp query-conditions
    "AC Asset":            "assetcore.permissions.ac_asset_has_permission",
    "Incident Report":     "assetcore.permissions.incident_report_has_permission",
    "Asset Repair":        "assetcore.permissions.asset_repair_has_permission",
    "PM Work Order":       "assetcore.permissions.pm_work_order_has_permission",
    "Asset Commissioning": "assetcore.permissions.asset_commissioning_has_permission",
}
```

> **⚠️ ĐÃ ĐỔI WIRING & PREDICATE (đính chính 2026-06-08):** wiring thực tế trỏ `assetcore.permissions.ac_asset_query` (file `permissions.py`, KHÔNG phải `permission.py`); ngoài ra còn `Incident Report`/`Asset Repair`/`PM Work Order`/`Asset Commissioning` + bộ `has_permission` (IDOR gate). Snippet cũ dưới đây (chỉ technician scope) **STALE** — thay bằng predicate chốt ở **[`ADR-IMM00-LIST-SCOPE.md`](./ADR-IMM00-LIST-SCOPE.md)**.

**`assetcore/permissions.py::ac_asset_query` (sau ADR-IMM00-LIST-SCOPE — D1/D2 chốt 2026-06-08):**

```python
# Senior (Super Admin + Manager) + Auditor → read-all (return "").
# KTV NỘI BỘ (PM/Repair/Calibration/Corrective User = _TECHNICIAN_ROLES,
#   = Role Profile "Kỹ thuật viên") → read-all (D1). KHÔNG scope responsible_technician.
# VENDOR ENGINEER (role gán thủ công cho nhân sự NCC, KHÔNG thuộc 8 Role Profile)
#   → GIỮ isolation: responsible_technician = <user> (D2 — bất biến CLAUDE.md §5).
def ac_asset_query(user=None):
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""
    if roles & _TECHNICIAN_ROLES:           # KTV nội bộ → read-all (D1)
        return ""
    if _VENDOR_ROLE in roles:               # Vendor → isolation (D2)
        safe = _esc(user)
        return f"(`tabAC Asset`.responsible_technician = '{safe}')"
    return ""
```

> **INVARIANT `count == rows` (ADR-IMM00-LIST-SCOPE §4b):** count trong `list_assets` phải permission-aware như `get_list` → `count_with_or` dùng `frappe.get_list(..., limit_page_length=0)` (KHÔNG `frappe.db.count`/`frappe.get_all` — 2 hàm này bỏ qua `permission_query_conditions` ⟹ đếm 1430 trong khi `get_list` scoped 0 = lỗi P1 factory run2). `apply_vendor_scope` + reserved-exclusion (RC-LIST-VENDORCLOBBER) GIỮ NGUYÊN, ADR này CỘNG THÊM permission-awareness. `ac_asset_has_permission` (IDOR detail gate) sửa đồng bộ: KTV nội bộ `ptype=read` → `True` (read-all); vendor → GIỮ scope. Chi tiết role nội-bộ vs vendor + 7 invariant test: [`ADR-IMM00-LIST-SCOPE.md`](./ADR-IMM00-LIST-SCOPE.md).

## V.3. `assetcore/hooks.py` — Fixtures

Fixtures hiện đăng ký qua file JSON trong `assetcore/fixtures/` (bench tự sync khi `bench migrate`):

| Fixture                                 | Doctype gốc           | Mục đích                  |
| --------------------------------------- | ---------------------- | ---------------------------- |
| `role.json`                           | Role                   | 30 roles (4 System + 26 Domain) |
| `has_role.json`                       | Has Role               | Default role assignments     |
| `role_profile.json`                   | Role Profile           | Gom bộ role chọn sẵn (Frappe core; persona = FE-only) |
| `module_profile.json`                 | Module Profile         | Workspace grouping           |
| `workflow.json`                       | Workflow               | Tất cả AssetCore workflows |
| `workflow_state.json`                 | Workflow State         | State catalog                |
| `workflow_action_master.json`         | Workflow Action Master | Action labels VN             |
| `workspace.json`                      | Workspace              | Sidebar layout               |
| `imm_sla_policy.json`                 | IMM SLA Policy         | SLA defaults                 |
| `imm15_custom_fields.json`            | Custom Field           | IMM-15 fields                |
| `imm16_custom_field_capa_record.json` | Custom Field           | IMM-16 CAPA field            |

## V.4. Database indexes

| Table                        | Index                             | Mục đích                   |
| ---------------------------- | --------------------------------- | ----------------------------- |
| `tabAC Asset`              | `lifecycle_status, docstatus`   | Dashboard filter              |
| `tabAC Asset`              | `next_pm_date`                  | PM due query                  |
| `tabAC Asset`              | `byt_reg_expiry`                | Registration expiry scheduler |
| `tabAC Asset`              | `responsible_technician`        | Permission Query              |
| `tabIMM Audit Trail`       | `asset, timestamp DESC`         | History per asset             |
| `tabIMM Audit Trail`       | `hash_sha256`                   | Verify chain lookup           |
| `tabAsset Lifecycle Event` | `asset, timestamp DESC`         | Timeline per asset            |
| `tabIMM CAPA Record`       | `status, due_date`              | Overdue scheduler             |
| `tabAC Supplier`           | `contract_end`                  | Expiry scheduler              |
| `tabAC Spare Part Stock`   | `UNIQUE(warehouse, spare_part)` | Stock integrity               |

---

## V.5. Đồ thị liên kết (dashboard connections) — SSoT dùng chung Desk + Vue

> Bổ sung 2026-07-22 theo `docs/architecture/SPEC_core_refinement_frappe_native.md` §3 P1.

Trước đây **0/110** DocType khai liên kết ⇒ mở một tài sản không thấy phiếu bảo trì /
sửa chữa / hiệu chuẩn / sự cố / hồ sơ nào, dù quan hệ đã có sẵn trong CSDL. Mỗi màn chi
tiết phải tự viết API riêng để lấy "bản ghi liên quan" (33 màn = 33 chỗ khai trùng).

**Cơ chế.** Mỗi hub DocType khai đồ thị MỘT LẦN trong
`assetcore/assetcore/doctype/<snake>/<snake>_dashboard.py`, hàm **`get_data()`**
(đúng tên Frappe gọi — `frappe/model/meta.py::get_dashboard_data`). Hai tầng hiển thị
cùng đọc một nguồn:

| Tầng | Đường đọc |
| --- | --- |
| Desk | `Meta.get_dashboard_data()` → tab **Connections**, không cần code thêm |
| Vue SPA | `GET assetcore.api.connections.get_connections(doctype, name)` → component chung `RelatedRecords.vue` |

**Ba cách khai một liên kết** (chọn sai ⇒ badge luôn bằng 0, trông y hệt "chưa có dữ liệu"):

| Chiều | Khai bằng | Ý nghĩa |
| --- | --- | --- |
| Ngược (phổ biến) | `fieldname` / `non_standard_fieldnames[dt]` | DocType kia có Link trỏ **về** hub |
| Xuôi | `internal_links[dt] = "<field trên hub>"` | Hub có Link trỏ **tới** DocType kia |
| Qua bảng con | `internal_links[dt] = ["<table_field>", "<link_field>"]` | Gom qua dòng con của hub |

**Phân quyền.** `get_connections` đếm bằng `frappe.get_list` dưới `frappe.session.user`,
**không** `ignore_permissions`, **không** `frappe.db.count` — nên số đếm luôn bằng số
dòng người dùng thấy khi bấm vào (bất biến `count == drill`, ADR-IMM00-LIST-SCOPE §4b).
DocType người dùng không có quyền đọc bị **ẩn hẳn** khỏi kết quả.

**Guard.** `tests/test_doctype_connectivity.py` chặn hai lớp lỗi câm: (1) file dashboard
lỗi import hoặc sai tên hàm — Frappe nuốt `ImportError` nên mất tab Connections mà không
báo lỗi; (2) mục trỏ tới DocType/field không tồn tại. 12 hub đợt đầu: `AC Asset`,
`PM Work Order`, `Asset Repair`, `IMM Asset Calibration`, `Incident Report`,
`Asset Commissioning`, `Asset Document`, `Asset Transfer`, `AC Supplier`,
`IMM Device Model`, `AC Spare Part`, `IMM CAPA Record`.

> ⚠️ Nợ kỹ thuật đã lộ ra khi làm việc này: đồ thị liên kết của AC Asset còn **2 bản
> chép tay** khác — `ac_asset.py::on_trash._RELATED` (chặn xoá cứng) và
> `tests/_asset_cleanup.py::_ASSET_DEPENDENTS` (dọn fixture). Bản trong `on_trash` có 2
> mục **không tồn tại** (`CM Work Order`, `IMM Calibration Order`) đang bị `except:
> continue` nuốt lặng. Gộp về SSoT dashboard là việc của một vòng sau.

---

## V.6. AC-CR-80 — `list_assignable_users` bồi truncation-meta (code shape cho [BE] Bước-4)

> Spec đầy đủ: [`05_API_Specification.md` §III.23](./05_API_Specification.md) · ADR + invariants: [`ADR-IMM00-TRUNCATION-SSOT.md` §7](./ADR-IMM00-TRUNCATION-SSOT.md).
> Phạm vi sửa: **DUY NHẤT** `assetcore/api/user.py::list_assignable_users` (+ test đi kèm). **0 DocType, 0 migrate, 0 service mới.**
>
> ✅ **ĐÃ LAND 2026-07-27 ([BE] Bước-4).** Dòng THẬT sau khi land: `list_assignable_users` @`api/user.py:1057-1137`
> (`items = capable[:limit]` @`:1130` · `truncation_meta(...)` @`:1136` · `_ok({...})` @`:1137` · clamp @`:1101` ·
> lọc capability @`:1125-1129` GIỮ NGUYÊN) · hằng PUBLIC MỚI `ASSIGNABLE_CONTEXT_KEYS` @`:1051-1053` (nguồn DUY NHẤT
> cho nhánh validate @`:1097` **và** enum OAS) · `_ANY_USER_CONTEXT` @`:1036` · `_ASSIGNABLE_CONTEXTS` @`:1038-1044`.
> Chọn **phương án (a)** ở §V.6.3: import top-level + refresh **9 cite** trong OAS (và 5 trong `05 §III.23`).
> Test: `test_imm00_base_role` **34 OK** (13 TC mới) · `test_mobile_oas` **975 OK** · `test_mobile_docset` **9 OK** ·
> `test_ac_user_source` 14 · `test_imm00_user_approval` 4 · `test_imm08` 196 · `test_imm09` 243 — tất cả **OK**.
> ⚠️ Bảng §V.6.1 dưới đây giữ nguyên khung "Hiện tại → Sau" của Bước-2 (**giá trị lịch sử**, KHÔNG cập dòng).

### V.6.1 Điểm sửa (grounded @source 2026-07-27)

| Vị trí | Hiện tại (TRƯỚC khi land) | Sau AC-CR-80 |
|---|---|---|
| `api/user.py:1094` (dòng cuối hàm) | `return _ok(capable[:limit])` — cắt IM LẶNG | `items = capable[:limit]` → `total, truncated = truncation_meta(len(items), limit, lambda: len(capable))` → `return _ok({"items": items, "total": total, "truncated": truncated, "limit": limit})` |
| import | — | `from assetcore.services.shared.truncation import truncation_meta` |

Phần **lọc năng lực** (`api/user.py:1086-1093`) **GIỮ NGUYÊN** — nó đã đúng (capability/DocPerm, mirror `services/imm09.py:1657 _is_repair_capable`). AC-CR-80 **KHÔNG** đổi tập người, chỉ **thôi giấu** phần bị cắt.

### V.6.2 Khuôn code

```python
# api/user.py — cuối list_assignable_users
    items = capable[:limit]
    # SSoT truncation (ADR-IMM00-TRUNCATION-SSOT D1). count_fn đếm SAU lọc năng lực
    # (ADR-IMM00-ASSIGN-02): `capable` là danh sách in-memory ⇒ 0 query thêm; dùng
    # count_ac_users() ở đây sẽ đếm CẢ người KHÔNG đủ năng lực ⇒ total nói phóng đại.
    total, truncated = truncation_meta(len(items), limit, lambda: len(capable))
    return _ok({"items": items, "total": total, "truncated": truncated, "limit": limit})
```

**3 bẫy PHẢI tránh:**

1. **Đếm sai mẫu** — `count_fn=lambda: count_ac_users(...)` (COUNT DB trước lọc) ⇒ `total` phóng đại ⇒ dải cảnh báo nói dối (tái sinh `count != rows`, ADR-IMM00-LIST-SCOPE §8.3).
2. **`limit` chưa clamp** — phải truyền `limit` **sau** `max(1, min(int(limit), 100))` (dòng `api/user.py:1065` hiện hành) vào cả `truncation_meta` lẫn `data.limit` (INV-TRUNC-LIMIT / D5).
3. **`truncated` thành `bool`** — `truncation_meta` đã trả `int`; đừng "làm sạch" thành `bool(...)` (crash codegen Dart/Kotlin, CR-01).

### V.6.3 Cite-refresh (bắt buộc trong CÙNG vòng)

OAS mirror cite `api/user.py:1035 _ANY_USER_CONTEXT` · `:1037 _ASSIGNABLE_CONTEXTS` · `:1047 list_assignable_users`. Thêm **import top-level** làm mọi dòng dịch xuống ⇒ guard `test_mobile_oas::cr80_e` ĐỎ **đúng thiết kế**. Hai lựa chọn, chọn 1:

- **(a)** import top-level rồi **cập lại 3 cite** trong `docs/mobile/openapi/assetcore-mobile.openapi.yaml` theo dòng THẬT (mẫu AC-CR-79/AC-CR-78); hoặc
- **(b)** `from ... import truncation_meta` **trong thân hàm** (lazy) ⇒ 3 cite giữ nguyên (dòng phía trên hàm không dịch).

### V.6.4 Test BE phải cập nhật (nếu bỏ sót ⇒ suite ĐỎ)

- `assetcore/tests/imm00/test_imm00_base_role.py::TestListAssignableUsers._names` (`:301`): `res["data"]` **là mảng** → đổi `res["data"]["items"]`.
- Bổ sung TC theo [`07_Testing_QA.md` §XVII](./07_Testing_QA.md): TC-00-ASSIGN-01..12 (truncation, clamp, kiểu int, parity display⟺enforcement 2 chiều, 400 in-envelope).

## V.7. AC-CR-87 — `get_connections` thành CÂY DỮ LIỆU LIÊN QUAN THẬT (code shape cho [BE] Bước-4)

> Spec đầy đủ: [`05_API_Specification.md` §III.24](./05_API_Specification.md) · ADR + invariants: [`ADR-IMM00-CONNECTIONS-TREE.md`](./ADR-IMM00-CONNECTIONS-TREE.md) · yêu cầu: [`02 §IV.39`](./02_Analysis_Design.md).
> **0 DocType change ⇒ 0 migrate.** Sửa `api/*.py` ⇒ live-HTTP cần **USER reload gunicorn** (`--preload`, HARD-STOP) — chấm bằng `run-tests`, KHÔNG curl (LL-DEPLOY-07/08).
> Phạm vi file (đóng kín — A11): `assetcore/api/connections.py` · `assetcore/services/connections.py` **(MỚI)** · `assetcore/services/shared/connection_meta.py` **(MỚI)** · `assetcore/tests/connections/test_connections_tree.py` **(MỚI)** · `frontend/src/api/connections.ts` (**chỉ thêm kiểu optional**) · file guard count. **KHÔNG** chạm `RelatedRecords.vue`, 5 màn Detail, `test_connections.py`, `test_doctype_connectivity.py`.

### V.7.1 Kiến trúc 3 lớp (CLAUDE.md §15 — không viết logic trong controller)

| File | Trách nhiệm | CẤM tuyệt đối |
|---|---|---|
| `api/connections.py` | `@frappe.whitelist()`; coerce + clamp tham số; gác đầu vào (allowlist / tồn tại / quyền đọc); envelope `_ok`/`_err`; **cổng I/O** `_row_scoped_rows` (ngoại lệ có guard — xem dưới); **không** chứa vòng lặp dựng cây | dựng ô · quyết định nghiệp vụ · `frappe.db.count` · `frappe.get_all` · `ignore_permissions` |
| `services/connections.py` **(MỚI)** | derive `_ALLOWED_SOURCE_DOCTYPES` / `_ALLOWED_DEEP_LINK_KEYS`; đọc `Meta.get_dashboard_data()`; dựng ô từ `list_fn` **được tiêm** (0 truy vấn đọc-theo-tập); ghép **9** khoá (AC-CR-92 — trước là 12) | `frappe.get_list` · `frappe.get_all` · `frappe.db.get_all` · `frappe.db.get_list` · `frappe.db.count` · `frappe.db.sql` · `ignore_permissions` |
| `services/shared/connection_meta.py` **(MỚI)** | bảng tĩnh `LABEL_VI` (41) · `PREVIEW_FIELDS` (41) · `STATUS_LABEL_VI` + `_COMMON_STATUS_VI` · `CREATE_CONTEXT` (8) · `PREVIEW_LIMIT=5` · `PREVIEW_LIMIT_MAX=10` · helper thuần `label_vi()` / `status_label()` / `preview_spec()` | truy vấn DB; `import frappe` mức module (chỉ lazy trong hàm) |

Bảng giá trị **chốt sẵn** (BE chép nguyên, KHÔNG tự đặt thêm): `ADR-IMM00-CONNECTIONS-TREE.md` §3.1 (LABEL_VI) · §3.2 (PREVIEW_FIELDS) · §3.3 (CREATE_CONTEXT).

#### NGOẠI LỆ "cổng I/O" — ratify AC-CR-92 (ADR §17 D-CR92-6), có **điều kiện đo được**

Luật chung của bảng trên (*"`api/` không truy vấn"*) có **đúng một** ngoại lệ, và nó có tên: `api/connections.py::_row_scoped_rows` — lời gọi `frappe.get_list` **duy nhất** của họ file này, được **TIÊM** vào `services/connections.py::build_connections` qua tham số `list_fn`. Đây là **adapter I/O** (không chứa quyết định nghiệp vụ nào: *"đọc ≤ `CAP+1` dòng dưới `frappe.session.user`, hỏng thì trả `[]`"*), nên đặt ở lớp ngoài là **đúng chiều phụ thuộc** — tầng nghiệp vụ không được biết ORM nào đang chạy, và nhờ vậy test **đếm được** số lời gọi (chứng minh 1 truy vấn/ô, 0 COUNT) lẫn **tiêm được** reader giả 150 dòng mà không cần fixture.

Ngoại lệ **chỉ có hiệu lực khi ĐỦ 2 điều kiện dưới đây cùng xanh** (đo bằng test, không bằng lời — hết 1 điều kiện là hết ngoại lệ):

| # | Điều kiện | Guard (tên đúng — trích nguyên, đừng đổi) |
|---|---|---|
| (a) | `services/connections.py` có **0** lời gọi `frappe.get_list` · `frappe.get_all` · `frappe.db.get_all` · `frappe.db.get_list` · `frappe.db.count` · `frappe.db.sql` | `assetcore/tests/connections/test_connections_tree.py::test_t27_service_layer_has_zero_row_reading_orm` |
| (b) | `api/connections.py` có `frappe.get_list` **đúng 1 lần** và lời gọi đó nằm **trong thân `_row_scoped_rows`** | `assetcore/tests/connections/test_connections_tree.py::test_t28_api_layer_has_exactly_one_get_list_inside_the_port` |

**Được phép ở service (allowlist của (a), đừng "dọn" tiếp):** `frappe.get_doc` (bản ghi **cha**, quyền đọc đã kiểm ở `api/`) · `frappe.has_permission` · `frappe.get_meta` (đọc **schema**) · `frappe.db.get_value` (**một** field vô hướng của **chính** bản ghi cha) · `frappe.log_error` · `frappe._` · `frappe.utils.getdate`. Ranh giới của luật là **cấm đọc THEO TẬP**, không phải cấm mọi lần chạm `frappe` — siết rộng hơn sẽ đẩy 4 lời gọi vô hại xuống `api/` và làm service mỏng thành lớp trung chuyển (đúng thứ CLAUDE.md §15 muốn tránh).

⚠️ **KHÔNG dời** `frappe.get_list` xuống service: `tests/test_connections.py::test_counts_run_under_session_user_not_administrator` (hợp đồng cũ, **cấm sửa một dòng**) assert bằng AST `assertIn('frappe.get_list', …)` trên **chính** `api/connections.py`. Dời mã ⇒ TC đó ĐỎ ⇒ mất oracle "không phá FE hiện tại". Mâu thuẫn ADR ⇄ guard tan bằng **ngoại lệ có guard**, không bằng dời mã.

### V.7.2 Khuôn code — vòng dựng một ô (phần dễ sai nhất)

```python
# services/connections.py
PREVIEW_ORDER_BY = "modified desc"

def _fetch_rows(linked_dt: str, filters: dict, fields: list[str]) -> list[dict]:
    """MỘT truy vấn duy nhất: vừa là nguồn preview, vừa là nguồn đếm.

    limit = CAP+1 để phân biệt "đúng 100" với "hơn 100" mà không cần COUNT thứ hai.
    KHÔNG ignore_permissions ⇒ áp CÙNG permission_query_conditions với lúc người
    dùng bấm drill (bất biến count == rows, ADR-IMM00-LIST-SCOPE §4b).
    """
    try:
        return frappe.get_list(
            linked_dt, filters=filters, fields=fields,
            order_by=PREVIEW_ORDER_BY,
            limit_page_length=CONNECTION_COUNT_CAP + 1,
            ignore_ifnull=True,
        )
    except frappe.PermissionError:
        return []
    except Exception:
        frappe.log_error(title="connections: truy vấn nhóm thất bại",
                         message=frappe.get_traceback())
        return []

# … trong vòng lặp mỗi linked_dt:
rows = _fetch_rows(linked_dt, filters, _preview_field_list(linked_dt))
count = min(len(rows), CONNECTION_COUNT_CAP)          # legacy — GIỮ nghĩa cũ
capped = len(rows) > CONNECTION_COUNT_CAP             # legacy — GIỮ nghĩa cũ
items = [_preview_row(linked_dt, r) for r in rows[:preview_limit]]
# SSoT truncation (ADR-IMM00-TRUNCATION-SSOT D1). count_fn thuần in-memory ⇒
# 0 query COUNT ở MỌI ca (mạnh hơn ZERO-COST D4). CẤM `frappe.db.count` ở đây.
total, truncated = truncation_meta(len(items), preview_limit, lambda: count)
```

### V.7.3 Sáu bẫy PHẢI tránh (mỗi bẫy đã có tiền lệ đỏ trong repo)

1. **Hai predicate** — lấy preview bằng truy vấn A rồi đếm bằng truy vấn B. Đây là khuôn sinh bug production *"Tổng 1430 / bảng RỖNG"*. Một `get_list`, derive tất cả.
2. **`frappe.db.count` cho "chính xác hơn"** — bỏ qua `permission_query_conditions` ⇒ rò tổng số toàn viện. Test `test_connections.py::test_counts_run_under_session_user_not_administrator` bắt bằng **AST** (không lách được bằng cách tách chuỗi) và guard mới mở rộng sang `services/connections.py`.
3. **`limit` chưa clamp truyền vào `truncation_meta`** — INV-TRUNC-LIMIT/D5: client gửi `preview_limit=500`, rows cắt ở 5 mà báo "không cắt" = nói dối đúng thứ CR-69 sinh ra để xoá.
4. **`truncated` thành `bool`** — `truncation_meta` đã trả `int`; đừng "làm sạch" thành `bool(...)`. `isinstance(True, int) is True` nên assert phải là `isinstance(x, bool) is False` (CR-01).
5. **Field preview không tồn tại / `permlevel > 0`** — `get_list` sẽ strip câm hoặc raise; badge im lặng về rỗng, trông y hệt "chưa có dữ liệu". Khoá bằng INV-CONN-12.
6. **Chép lại bản dịch lifecycle** — `AC Asset.lifecycle_status` đã có bản VI ở `services/imm00.py:1335 _LIFECYCLE_VI`. **Lazy-import** trong thân hàm (tránh circular `shared ← imm00`), KHÔNG chép 8 dòng, KHÔNG `try/except` nuốt lỗi import.

### V.7.4 Derive allowlist — KHÔNG khai tay danh sách thứ hai

```python
# services/connections.py — derive tại import, nguồn DUY NHẤT là chính các module dashboard
def _iter_dashboard_modules() -> Iterator[tuple[str, ModuleType]]:
    """Duyệt assetcore/assetcore/doctype/*/*_dashboard.py THẬT (12 file, 2026-07-27).

    KHÔNG hardcode danh sách hub: thêm một dashboard mới là tự động vào allowlist,
    và test parity nhãn VI (INV-CONN-7) cũng tự động phủ theo.
    """
```

- `_ALLOWED_SOURCE_DOCTYPES` = tập DocType có module dashboard (**12** hub — *lưu ý: acceptance ghi "13 file", con số THẬT trên đĩa là **12**; hit thứ 13 của `find` là `assetcore/tests/dashboard/test_dashboard.py`, không phải module dashboard*).
- `_ALLOWED_DEEP_LINK_KEYS[dt]` = union `fieldname` / `non_standard_fieldnames[dt]` trỏ tới `dt` trên **mọi** hub, ∪ `{"name"}`.
- Tổng doctype đích xuất hiện trong `transactions`: **41** (đếm thật 2026-07-27) ⇒ `LABEL_VI` phải có đủ 41 khoá.

### V.7.5 Test BE

- **File MỚI** `assetcore/tests/connections/test_connections_tree.py` — INV-CONN-1..14 (map sang test case ở [`07 §XVIII`](./07_Testing_QA.md)).
- `test_connections.py` (11 TC) và `test_doctype_connectivity.py`: **KHÔNG sửa một dòng nào** — đó chính là oracle "không phá FE hiện tại".
- Guard count (`_EXPECTED_TEST_COUNT` @`tests/test_mobile_oas.py:212` · `_GUARD_SUITE_SUM` @`tests/test_mobile_docset.py:956` · bảng per-file @`:788`): cập theo **DELTA** — đọc lại số **trên đĩa** ngay trước khi sửa (số trong STATE/spec luôn có thể stale; giá trị đọc 2026-07-27: `1024` / `1167` / `_MOBILE_OAS_TOTAL 1193`). Endpoint này **không** có mirror OAS ⇒ nếu `test_connections_tree.py` không thuộc guard-suite thì **KHÔNG** đụng 3 hằng này; chỉ sửa khi suite thật lệch.

## V.8. AC-CR-90 — `can_create` thành GƯƠNG của enforcement + `create_prefill` (code shape cho [BE] Bước-4, vòng 4/5)

> Hợp đồng: [`05 §III.24.7`](./05_API_Specification.md) · quyết định + invariants: [ADR §12](./ADR-IMM00-CONNECTIONS-TREE.md) (D-CR4-1..10 · INV-CONN4-1..10) · nghiệp vụ: [`02 §IV.39`](./02_Analysis_Design.md) BR-00-CONN-25..34 · test: [`07 §XVIII.6`](./07_Testing_QA.md).
> **0 DocType change ⇒ 0 `bench migrate`.** Sửa `api/*.py` ⇒ live-HTTP cần **USER reload gunicorn** (HARD-STOP) — chấm bằng `run-tests` module-isolated, **KHÔNG curl**.
> Phạm vi file (đóng kín): `services/shared/connection_meta.py` · `services/connections.py` · `api/imm00.py` (**chỉ** `create_incident`) · `services/imm12.py` (**chỉ** cổng EC-12-05) · `utils/messages.py` (**chỉ** +1 mã) · test. **Sạch tuyệt đối:** `api/imm08|imm09|imm11|imm12|purchase.py` · `services/shared/rbac.py` · `router/index.ts` · 12 `*_dashboard.py` · 5 màn Detail.

### V.8.1 Bảng tĩnh mới trong `services/shared/connection_meta.py`

```python
#: Token capability của màn tạo — PHẢI trùng chuỗi mà tầng API gác VÀ
#: `meta.requiredCapabilities` của route tạo (parity 3 điểm, INV-CONN4-3).
#: Khai token mà `rbac.CAPABILITY_MAP[token] != (doctype, "create")` ⇒ test ĐỎ
#: (INV-CONN4-2) — token trỏ nhầm doctype là khuôn "RBAC dead-gate" đã có tiền lệ P1.
#: Doctype VẮNG MẶT ⇒ giữ nguyên `frappe.has_permission(dt, "create")` (hành vi vòng 1);
#: 3 doctype cố ý vắng vì route-guard của chúng gác token trỏ DOCTYPE KHÁC — xem ADR §12.9.
CREATE_CAPABILITY: dict[str, str] = {
    "PM Work Order":         "pm.create",
    "Asset Repair":          "repair.create",
    "IMM Asset Calibration": "calibration.create",
    "Incident Report":       "corrective.create",
    "AC Purchase":           "purchase.create",
}
```

`CreateContext` thêm **một** trường (NamedTuple — thêm field có default để không phá call-site cũ):

```python
class CreateContext(NamedTuple):
    route: str
    parents: Mapping[str, str]        # {DocType cha: Link fieldname trên doctype đích}
    query_keys: Mapping[str, str] = {}  # {DocType cha: QUERY KEY mà chính màn tạo đó đọc}
```

> **Hai bản đồ, hai không gian tên — KHÔNG gộp.** `parents` là **schema BE** (Link fieldname, dùng để lọc/nối); `query_keys` là **hợp đồng URL của FE** (khoá `route.query.*`). Chính vì lẫn hai thứ này mà mệnh đề prefill cũ của D8 sai (xem ADR §12.7). `asset_ref` (fieldname) ≠ `asset` (query key).

Giá trị `query_keys` (verify @source `frontend/src/views/**` 2026-07-28 — chỉ khai khoá màn **thật sự đọc**):

| DocType đích | `query_keys` |
|---|---|
| `PM Work Order` | `{"AC Asset": "asset"}` |
| `Asset Repair` | `{"AC Asset": "asset", "Incident Report": "incident", "PM Work Order": "pm_wo"}` |
| `IMM Asset Calibration` | `{"AC Asset": "asset"}` |
| `Incident Report` | `{"AC Asset": "asset"}` |
| `Asset Document` | `{"AC Asset": "asset"}` |
| `Asset Transfer` · `AC Purchase` · `Service Contract` | `{}` — 3 màn tạo **không đọc khoá query nào** |

### V.8.2 Vị-từ vòng đời PER-DOCTYPE trong `services/connections.py`

```python
def _create_lifecycle_allows(linked_dt: str, asset_status: str) -> bool:
    """Thiết bị cha ở trạng thái này có cho phép TẠO loại phiếu đó không.

    Mỗi nhánh DÙNG LẠI đúng hằng/hàm mà service tạo dùng để CHẶN — advertise là
    *tấm gương*, không phải bản diễn giải thứ hai (lesson display⇔enforcement parity).
    Lazy-import (Pattern B) tránh circular ``services.connections ← services.imm00``.
    Doctype không khai ⇒ True (gương của "service không có cổng vòng đời nào").
    """
    if not asset_status:
        return True
    if linked_dt in ("PM Work Order", "IMM Asset Calibration"):
        # imm00.validate_asset_for_operations (BR-00-05) / imm11.create_calibration
        return asset_status not in AssetStatus.BLOCKED_FOR_WO
    if linked_dt == "Asset Repair":
        from assetcore.services.imm00 import is_valid_asset_transition  # imm09.create_work_order
        return is_valid_asset_transition(asset_status, AssetStatus.UNDER_REPAIR)
    if linked_dt == "Incident Report":
        return asset_status != AssetStatus.DECOMMISSIONED  # imm12.report_incident, EC-12-05
    return True
```

`_parent_blocks_creation` (cổng chặn-tất cũ) **bị thay**: `build_connections` đọc `lifecycle_status` **ĐÚNG MỘT LẦN cho cả cây** (khi `doctype == "AC Asset"`) rồi truyền `asset_status` xuống từng ô. **CẤM** đọc lại per-ô (19 ô ⇒ 19 truy vấn phụ, phá ZERO-COST INV-CONN-6/INV-CONN4-10).

### V.8.3 `_create_affordance` — trả **BA** giá trị

```python
def _create_affordance(source_doctype, linked_dt, fieldname, is_internal, asset_status, name):
    """``(can_create, create_route_hint, create_prefill)`` — giao của 4 vị-từ, mặc định ĐÓNG.

    Bất biến BA CHIỀU (INV-CONN4-1): False ⇒ ``("", {})``. KHÔNG có nhánh nào trả
    route rỗng kèm prefill non-empty, hay ngược lại — ba khoá sinh ra tại CÙNG MỘT
    câu lệnh return để không thể lệch.
    """
    if is_internal:
        return False, "", {}
    ctx = cmeta.CREATE_CONTEXT.get(linked_dt)
    if not ctx or ctx.parents.get(source_doctype) != fieldname:
        return False, "", {}
    cap = cmeta.CREATE_CAPABILITY.get(linked_dt)
    allowed = rbac.can(cap) if cap else frappe.has_permission(linked_dt, ptype="create")
    if not allowed:
        return False, "", {}
    if not _create_lifecycle_allows(linked_dt, asset_status):
        return False, "", {}
    query_key = ctx.query_keys.get(source_doctype) or ""
    prefill = {query_key: name} if query_key else {}
    return True, ctx.route, prefill
```

Ô ghép thêm **đúng một** khoá: `"create_prefill": prefill` (12 → 13 khoá).

### V.8.4 Năm bẫy PHẢI tránh

1. **Đọc `lifecycle_status` trong vòng lặp ô** ⇒ +19 truy vấn/màn. Đọc 1 lần, truyền xuống.
2. **Trả `prefill` mà quên đồng bộ với `can_create`** ⇒ vỡ INV-CONN4-1. Ba khoá phải cùng một `return`.
3. **Khai `query_keys` bằng Link fieldname** (`asset_ref`) ⇒ màn tạo không đọc ⇒ "đã điền sẵn" mà ô trống — lời hứa giả.
4. **`rbac.can()` với cap chưa có trong `CAPABILITY_MAP`** ⇒ trả `False` **im lặng** (stale-safe của `rbac.can`) ⇒ nút biến mất toàn hệ thống mà không ai đỏ. Guard INV-CONN4-2 chặn đúng ca này — chạy nó **trước** khi tin kết quả trên UI.
5. **Import `rbac` ở mức module của `connection_meta.py`** ⇒ phá luật D9 (bảng tĩnh không được `import frappe`). `CREATE_CAPABILITY` chỉ là **chuỗi**; việc gọi `rbac.can` nằm ở `services/connections.py`.

### V.8.5 `api/imm00.py::create_incident` — 3 tầng gác + whitelist

```python
@frappe.whitelist(methods=["POST"])
def create_incident():
    """POST …imm00.create_incident — TẠO có gác (AC-CR-90, BR-00-CONN-33).

    Ba tầng theo thứ tự: (1) cap-gate là câu lệnh ĐẦU (PermissionError→403);
    (2) trường bắt buộc (VALIDATION, giữ hành vi cũ); (3) thiết bị cha PHẢI tồn tại
    (NOT_FOUND in-envelope HTTP-200 — KHÔNG để insert ném FK → 417 thô).
    Ở cả hai ca từ chối: count("Incident Report") TRƯỚC == SAU.
    """
    rbac.require("corrective.create")
    data = frappe.local.form_dict
    ...
    if not frappe.db.exists(_DT_ASSET, data.get("asset")):
        return _err(_("Không tìm thấy thiết bị: {0}").format(...), ErrorCode.NOT_FOUND)
    doc = frappe.new_doc(_DT_INCIDENT)
    for key in _CREATE_INCIDENT_FIELDS:          # tập ĐÓNG — thay doc.update(form_dict)
        if data.get(key) not in (None, ""):
            doc.set(key, data.get(key))
    doc.insert()
```

`_CREATE_INCIDENT_FIELDS` = 12 khoá liệt kê ở [`05 §III.9`](./05_API_Specification.md). Khoá ngoài tập: **bỏ im lặng** (đường tương thích cũ, không raise). **CẤM** có mặt trong tập: `status` · `reported_by` · `reported_at` · `docstatus` · `workflow_state` · `name` · `owner` · `rca_record` · `reported_to_byt`.

### V.8.6 `services/imm12.py::report_incident` — land EC-12-05 (BR-12-29)

Ngay **sau** guard `IMM12_ASSET_NOT_FOUND`, **trước** mọi phép gán:

```python
if frappe.db.get_value(_DT_ASSET, asset, "lifecycle_status") == AssetStatus.DECOMMISSIONED:
    nthrow(MSG.IMM12_ASSET_DECOMMISSIONED, asset=asset)
```

Mã MỚI trong `utils/messages.py` (khuôn của `IMM11_ASSET_BLOCKED`):

| Hằng | `message_code` | severity | `http_status` | title | template | action_hint |
|---|---|---|---|---|---|---|
| `IMM12_ASSET_DECOMMISSIONED` | `IMM12-ASSET-DECOMMISSIONED` | `warning` | **422** | Thiết bị đã thanh lý | Không thể báo sự cố cho thiết bị đã thanh lý: {asset}. | Chọn thiết bị đang trong danh mục sử dụng. |

Chỉ chặn `Decommissioned`. **KHÔNG** chặn `Out of Service` (thiết bị ngừng dùng vẫn phải báo được sự cố — thường đó là **lý do** nó ngừng dùng).

### V.8.7 Guard count

`_EXPECTED_TEST_COUNT` (`tests/test_mobile_oas.py`) và `_GUARD_SUITE_SUM` (`tests/test_mobile_docset.py`) là counter của **guard-suite MOBILE/OAS 7 module**. Vòng này **0 op OAS** ⇒ **delta = 0 cho cả hai** — test mới nằm ở `test_connections_tree.py` / `test_connections_create.py` / `test_imm12.py`, **không** thuộc suite đó. Bump nhầm = làm đỏ meta-guard `TestMobileGuardSuiteCountParity`. Đọc số **trên đĩa** trước khi kết luận (số trong spec luôn có thể stale).

---

## V.9. AC-CR-92 — ô **12 → 9 khoá** + `capped: bool` → `total_capped: int` (code shape cho [BE] Bước-4)

> Hợp đồng: [`05 §III.24.10`](./05_API_Specification.md) · quyết định + invariants: [ADR §17](./ADR-IMM00-CONNECTIONS-TREE.md) (D-CR92-1..9 · **INV-CONN-29..34**) · nghiệp vụ: [`02 §IV.39`](./02_Analysis_Design.md) BR-00-CONN-59..66 · FE: [`06 §VIII.12`](./06_Frontend_Design.md) · test: [`07 §XVIII.11`](./07_Testing_QA.md).
> **BREAKING** (gỡ khoá) ⇒ BE + FE **cùng vòng**. **0 DocType ⇒ 0 `bench migrate`.** Sửa `api/*.py`/`services/*.py` ⇒ live-HTTP cần **USER `bench restart`** (`gunicorn --preload`, HARD-STOP) — chấm bằng `run-tests` module-isolated (`timeout` tool ≥ 600000ms), **KHÔNG curl** (LL-DEPLOY-07/08).
> Phạm vi BE (đóng kín): `services/connections.py` · `api/connections.py` (**chỉ** docstring) · `tests/test_connections.py` · `tests/test_connections_tree.py`. **Sạch tuyệt đối:** `services/shared/connection_meta.py` · 12 `*_dashboard.py` · mọi `api/imm*.py` · OAS · 3 counter guard (delta **0**).

### V.9.1 Vòng dựng một ô — diff **đúng 6 dòng** (thay khối `services/connections.py:402-426`)

```python
# … trong vòng lặp mỗi linked_dt, SAU `rows = list_fn(linked_dt, filters, fields)`:
count = min(len(rows), CONNECTION_COUNT_CAP)
# `> CAP` chứ KHÔNG `>= CAP`: dùng `>=` biến "đúng 100" thành "100+" = bịa thêm dữ liệu.
# `1 if … else 0` chứ KHÔNG `len(rows) > CAP`: bool là subclass của int ⇒ CR-01 (codegen
# mobile crash khi một khoá lúc `true` lúc `1`). ĐÂY là khoá thay `capped` đã gỡ.
total_capped = 1 if len(rows) > CONNECTION_COUNT_CAP else 0
preview = [_preview_row(linked_dt, row, spec) for row in rows[:preview_limit]]
item_total, truncated = truncation_meta(len(preview), preview_limit, lambda c=count: c)
can_create, route_hint = _create_affordance(doctype, linked_dt, fieldname, is_internal, blocked)

total += item_total          # ← cộng dồn CHÍNH biến được phát ra (D-CR92-3), KHÔNG tính lại
items.append({
    "doctype": linked_dt,
    "label_vi": cmeta.label_vi(linked_dt),
    "total": item_total,
    "truncated": truncated,          # int 0|1 — `items` bị cắt so với preview_limit
    "total_capped": total_capped,    # int 0|1 — `total` là CẬN DƯỚI (≥ CAP)
    "items": preview,
    "deep_link_filters": _safe_deep_link(linked_dt, deep_link),
    "can_create": can_create,
    "create_route_hint": route_hint,
})
```

**Bốn khoá BIẾN MẤT:** `label` (ô) · `count` · `capped` · `filters`. **`filters` vẫn là biến cục bộ** (nó là đầu vào của `list_fn`) — chỉ **không phát ra payload** nữa.

### V.9.2 Năm bẫy PHẢI tránh (mỗi bẫy = 1 mutation đã khai ở ADR §17.8)

1. **`total_capped = len(rows) > CAP`** — trả `bool`, `t01` ĐỎ (`type(v) is int` thất bại). `assertIsInstance(v, int)` **không** bắt được vì `bool ⊂ int` ⇒ oracle phải là `type(v) is int` **và** `not isinstance(v, bool)`.
2. **`>=` thay `>`** — mốc "đúng CAP dòng" phải cho `total_capped == 0`. Lệch dấu `=` ở đây là nói dối 1 bit ở con số duy nhất người dùng đọc.
3. **`total += count` rồi phát `item_total`** (hai biểu thức cùng nghĩa) — hôm nay bằng nhau, mai một nhánh đổi là lệch câm. Cộng dồn **đúng biến đã phát**.
4. **Gỡ `label` của NHÓM** — phá `test_groups_carry_vietnamese_labels` (11 TC hợp đồng) + `:key="group.label"` ở FE. Nhóm giữ **3** khoá `{label, label_vi, items}`.
5. **Bồi `create_prefill` "cho khớp doc"** — BE **chưa bao giờ** cài khoá này (ADR §17 D-CR92-7); thêm vào là phá oracle set-equality vừa dựng. Nợ có tên: `AC-CR-90(b)`.

### V.9.3 Docstring `api/connections.py` — cập **cùng vòng** (nếu không là cite-drift)

`api/connections.py:97-99` đang viết *"mỗi ô gồm 12 khoá (`doctype`/`label`/`label_vi`/`count`/`capped`/…)"* ⇒ đổi thành **9 khoá** liệt kê đúng bộ ở [ADR §17.2.1](./ADR-IMM00-CONNECTIONS-TREE.md). Docstring `services/connections.py` (module + `build_connections`) cũng còn nhắc *"5 khoá legacy giữ nguyên nghĩa"* / *"``count``, ``capped``, … đều derive từ CHÍNH kết quả đó"* ⇒ cập theo bộ mới. Docstring sai là tài liệu sai ở nơi dev đọc trước nhất.

### V.9.4 Test BE — **DỜI**, không xoá (map đầy đủ: [ADR §17.2.2](./ADR-IMM00-CONNECTIONS-TREE.md))

- `tests/test_connections.py`: giữ **ĐÚNG 11** `def test_`; `test_counts_run_under_session_user_not_administrator` **0 dòng sửa** (nó vẫn xanh vì `frappe.get_list` **vẫn ở** `api/`); `test_filters_let_frontend_drill` sau khi dời phải **query lại thật** bằng `deep_link_filters` và khẳng định `len(rows) == item["total"]`.
- `tests/test_connections_tree.py`: `_ITEM_KEYS` 12 → **9**; `t01` đổi tên/nội dung sang so sánh **TẬP** trên **mọi hub đã seed**; `t21` đổi 3 mốc sang `total_capped` (150 / `CAP+1` ⇒ `1`; `CAP` ⇒ `0`) và assert thêm `total_capped == 1 ⇒ truncated == 1`; **thêm** `t27` (a) + `t28` (b) theo §V.7.1 NGOẠI LỆ.
- 3 counter guard (`_EXPECTED_TEST_COUNT` **1024** `tests/test_mobile_oas.py:212` · `_GUARD_SUITE_SUM` **1167** · `_MOBILE_OAS_TOTAL` **1193** `tests/test_mobile_docset.py:1145`): **delta 0** — `test_connections*.py` không thuộc guard-suite mobile và `get_connections` có **0 hit** trong OAS. Đọc lại **từ đĩa** trước khi kết luận; **chạm vào là sai**.

## V.10. AC-CR-105 — LAND `create_prefill` (khoá thứ 10) + token `CREATE_CAPABILITY` (code shape cho [BE] Bước-4)

> Hợp đồng: [`05 §III.24.11`](./05_API_Specification.md) · quyết định + invariants: [ADR §18](./ADR-IMM00-CONNECTIONS-TREE.md) (D-CR105-1..9 · INV-CONN105-1..4 · INV-CONN4-1/2/3/7/10) · nghiệp vụ: [`02 §IV.42`](./02_Analysis_Design.md) BR-00-CONN-67..76 · FE: [`06 §VIII.14`](./06_Frontend_Design.md) · test: [`07 §XXI`](./07_Testing_QA.md).
> **Đây là LAND, không phải thiết kế lại**: bảng + chữ ký đã ratify ở **§V.8.1 / §V.8.3** (2026-07-28). Mục này chỉ chốt **diff tối thiểu** và **những gì KHÔNG làm**.
> **0 DocType mới ⇒ 0 `bench migrate`.** 4 file BE: `services/shared/connection_meta.py` · `services/connections.py` · `api/connections.py` (**chỉ docstring**) · `tests/test_connections_tree.py`.
> ⛔ **KHÔNG land trong vòng này** (ADR §18.6): `_CREATE_LIFECYCLE` per-doctype (§V.8.2) · `api/imm00.py::create_incident` (§V.8.5) · `services/imm12.py` EC-12-05 (§V.8.6) · `utils/messages.py`.

### V.10.1 `services/shared/connection_meta.py` — 2 thay đổi, cả hai là **bảng tĩnh** (0 `import frappe`)

**(a)** `CreateContext` thêm **một** trường có **default** (NamedTuple ⇒ 8 call-site positional hiện có **không** phải sửa chữ ký):

```python
class CreateContext(NamedTuple):
    route: str
    parents: Mapping[str, str]           # {DocType cha: Link fieldname trên doctype đích}
    query_keys: Mapping[str, str] = {}   # {DocType cha: QUERY KEY mà chính màn tạo đó đọc}
```

**(b)** `CREATE_CONTEXT` (`:342-363`) bổ sung `query_keys` cho **5** entry; 3 entry còn lại **để trống có chủ đích**:

| Entry | `query_keys` |
|---|---|
| `PM Work Order` | `{"AC Asset": "asset"}` |
| `Asset Repair` | `{"AC Asset": "asset", "PM Work Order": "pm_wo", "Incident Report": "incident"}` |
| `IMM Asset Calibration` | `{"AC Asset": "asset"}` — **không** khai `PM Work Order`/`AC Supplier` (màn đọc `asset`,`schedule`) |
| `Incident Report` | `{"AC Asset": "asset"}` |
| `Asset Document` | `{"AC Asset": "asset"}` — **không** khai `IMM Device Model`/`Asset Commissioning` |
| `Asset Transfer` · `AC Purchase` · `Service Contract` | *(không khai — 3 màn tạo đọc **0** khoá query)* |

**(c)** Bảng token **MỚI** (nguyên văn §V.8.1 — 5 doctype):

```python
CREATE_CAPABILITY: dict[str, str] = {
    "PM Work Order":         "pm.create",
    "Asset Repair":          "repair.create",
    "IMM Asset Calibration": "calibration.create",
    "Incident Report":       "corrective.create",
    "AC Purchase":           "purchase.create",
}
```

> `CREATE_CAPABILITY` chỉ chứa **chuỗi**. Việc gọi `rbac.can` nằm ở `services/connections.py` — `connection_meta.py` **không** được `import frappe`/`rbac` ở mức module (luật D9; `frappe` chỉ lazy-import trong thân hàm `status_label`).

### V.10.2 `services/connections.py` — `_create_affordance` trả **BA** giá trị

Thay khối `:317-340`. **Giữ nguyên** vị-từ P4 của vòng 1 (`blocked` từ `_parent_blocks_creation`) — đổi P4 là việc của `AC-CR-90(c)`:

```python
def _create_affordance(
    source_doctype: str, linked_dt: str, fieldname: str, is_internal: bool,
    blocked: bool, name: str,
) -> tuple[bool, str, dict[str, str]]:
    """``(can_create, create_route_hint, create_prefill)`` — giao của 4 vị-từ, mặc định ĐÓNG.

    Bất biến (INV-CONN4-1, ADR §18 D-CR105-2): False ⇒ ``("", {})``; ba khoá sinh ra tại
    CÙNG MỘT ``return`` nên không thể lệch. Chiều "True ⇒ prefill non-empty" **KHÔNG** tồn
    tại: màn tạo không đọc khoá query nào thì nút vẫn sống, chỉ không điền sẵn (D-CR105-4).
    """
    if is_internal or blocked:
        return False, "", {}
    context = cmeta.CREATE_CONTEXT.get(linked_dt)
    if not context or context.parents.get(source_doctype) != fieldname:
        return False, "", {}
    cap = cmeta.CREATE_CAPABILITY.get(linked_dt)
    allowed = rbac.can(cap) if cap else frappe.has_permission(linked_dt, ptype="create")
    if not allowed:
        return False, "", {}
    query_key = context.query_keys.get(source_doctype) or ""
    prefill = {query_key: name} if query_key else {}
    return True, context.route, prefill
```

Kèm **đúng 3** thay đổi cơ học khác trong cùng file:

| # | Chỗ | Diff |
|---|---|---|
| 1 | import (`:50-52`) | `+ from assetcore.services.shared import rbac` (module-level — `rbac` là leaf, chỉ phụ thuộc `frappe`; **không** đặt trong `connection_meta.py`) |
| 2 | call-site (`:426-428`) | `can_create, route_hint, prefill = _create_affordance(doctype, linked_dt, fieldname, is_internal, blocked, name)` |
| 3 | dict ô (`:431-441`) | `+ "create_prefill": prefill,` — **đúng 1 dòng**, đặt **sau** `create_route_hint` (thứ tự khoá là hợp đồng đọc-hiểu, không phải JSON) |

Docstring module (`:11-19`) và docstring `build_connections` (`:371`) đổi **9 khoá → 10 khoá** + liệt kê khoá mới; `api/connections.py:112-118` (docstring `get_connections`) cũng đổi **9 → 10** — bỏ sót = **cite-drift** (luật §V.9.3), và là loại nợ đã sinh ra drift D-CR92-7.

### V.10.3 Bảy bẫy PHẢI tránh

1. **Trả prefill mà quên đồng bộ `can_create`** ⇒ **prefill mồ côi** (rò mã bản ghi cha ra client trong khi nút tắt). Ba khoá phải ở CÙNG một `return` — đừng "tính prefill trước rồi quyết nút sau".
2. **Khai `query_keys` bằng Link fieldname** (`asset_ref`, `source_pm_wo`) ⇒ màn tạo không đọc ⇒ "đã điền sẵn" mà ô trống = **lời hứa giả**. Khoá thuộc **hợp đồng URL của FE**, không phải schema BE.
3. **`rbac.can()` với cap chưa có trong `CAPABILITY_MAP`** ⇒ trả `False` **im lặng** (stale-safe của `rbac.can:183-185`) ⇒ nút biến mất toàn hệ thống mà **không test nào đỏ**. Guard INV-CONN4-2 chặn đúng ca này — chạy nó **trước** khi tin kết quả trên UI.
4. **Đọc thêm bất kỳ truy vấn nào** để dựng prefill (tra tồn tại cha, đọc field cha) ⇒ phá ZERO-COST (INV-CONN-6/INV-CONN4-10). `name` **đã** nằm trong tay hàm; `lifecycle_status` vẫn đọc **đúng 1 lần/cây** ở `:386`.
5. **Đổi `_ITEM_KEYS_V2` mà quên `tests/test_connections_tree.py:63`** (hoặc ngược lại) ⇒ hợp đồng mới **không ai canh** — đúng gốc drift D-CR92-7. Đổi **cùng vòng**.
6. **Thứ tự tham số `_create_affordance`**: `name` là tham số **cuối**; hàm này gọi trong vòng lặp ô nên đảo tham số sẽ truyền `blocked`/`name` lẫn nhau mà Python **không** báo lỗi (cả hai truthy) ⇒ prefill mang giá trị `True`. Dùng **keyword** cho `name=` nếu thấy chưa chắc.
7. **`CREATE_CONTEXT` đang bị một guard FE PARSE bằng văn bản** (`frontend/src/guards/connectionsCreateParity.guard.test.ts:117-128`): nó cắt khối bằng `py.indexOf('\n}', start)` (dấu `}` ở **cột 0** đầu tiên sau tên symbol) rồi bắt route bằng `/CreateContext\(\s*"([^"]+)"/g`. Vì vậy khi thêm `query_keys`: **(a)** giữ mọi dict con **thụt lề** (đóng bằng `    }`, **không** đưa `}` về cột 0); **(b)** giữ `route` là **đối số vị trí đầu tiên**, literal nháy **kép**; **(c)** khối `CREATE_CONTEXT` vẫn đóng bằng `}` ở cột 0. Vi phạm (a)/(c) làm guard cắt khối **sớm** ⇒ nó kiểm **ít route hơn** mà **vẫn XANH** (yếu đi âm thầm — false-green), vi phạm (b) làm nó parse **0 route** ⇒ ĐỎ ngay (đỡ hơn).

### V.10.4 Guard count

**Delta 0** cho `_EXPECTED_TEST_COUNT` (**1024**, `tests/test_mobile_oas.py:212`) · `_GUARD_SUITE_SUM` (**1167**) · `_MOBILE_OAS_TOTAL` (**1193**): `get_connections` **không** có mirror OAS (verify 2026-07-30: `grep -c connections docs/mobile/openapi/*.yaml` = 0) và vòng này **0** op OAS. TC mới nằm ở `test_connections_tree.py` — **không** thuộc guard-suite MOBILE/OAS 7 module ⇒ bump counter = làm đỏ meta-guard `TestMobileGuardSuiteCountParity`.

---

## VI. P1 Đợt 0 (gói S3) — Hồ sơ bệnh viện, cấu hình pháp lý, ngày làm việc

> Nguồn: `docs/PLAN_trien_khai_16_yeu_cau_P1.md` (H2/H3, điểm 4, D1/D3, Đợt 0); tài liệu BA 16 yêu cầu §10.1, §11.1. Role theo D3: [02 §I.4a](./02_Analysis_Design.md). Không thêm endpoint `@frappe.whitelist` (Đợt 0 chưa có màn SPA).

### VI.1 `IMM Hospital Profile` — bản tối thiểu (BR-00-63)

| Field | Kiểu | Ghi chú |
|---|---|---|
| `ownership_type` | Select, bắt buộc | `Công lập` · `Ngoài công lập` · `Công lập liên doanh liên kết` (`OwnershipType`) |
| `public_asset_rules_apply` | Check | Đổi `ownership_type` ⇒ tự đặt: bật khi Công lập, tắt khi loại khác. Không đổi loại hình thì giữ lựa chọn tay |
| `governing_body` | Data, bắt buộc | Cơ quan chủ quản |
| `accounting_regime` | Select, bắt buộc | `TT 24/2024/TT-BTC (hành chính, sự nghiệp)` · `TT 99/2025/TT-BTC (doanh nghiệp)` · `Khác` (`AccountingRegime`) |
| `company` | **Data**, tuỳ chọn | Tên Company ERPNext cho adapter kế toán (D1) |
| `holidays` | Table `IMM Hospital Holiday` | `holiday_date` (bắt buộc), `description`, `legal_reference` — nguồn của `working_days` |

**Quyết định thiết kế.**
1. **DocType Single** thay vì "một bản ghi mỗi Company" (BA 11.1): AssetCore chạy một bệnh viện mỗi site và không dùng `Company` (H2). Single cho sẵn tính duy nhất, không cần khoá unique, service không phải chọn "bản ghi nào". Nếu sau này một site phục vụ nhiều pháp nhân thì chuyển sang DocType thường có khoá `company` bằng patch.
2. **`company` là Data, không Link.** Frappe v15 kiểm tra `options` của Link phải là DocType có thật (`frappe/core/doctype/doctype/doctype.py::check_link_table_options`, chỉ bỏ qua khi `in_patch`/`in_fixtures`) ⇒ Link `Company` làm site không cài ERPNext không cài/sửa được DocType, và `get_invalid_links` truy vấn bảng `tabCompany` không tồn tại. Validate mềm: chỉ khi `"erpnext" in frappe.get_installed_apps()` mới bắt Company phải tồn tại (`IMM00-HOSPITAL-PROFILE-COMPANY-NOT-FOUND`); không có ERPNext thì lưu nguyên văn.
3. `ownership_type`/`accounting_regime` có **option đầu rỗng**: Frappe gán option đầu cho Select không có `default` (`frappe/model/create_new.py`) ⇒ thiếu dòng rỗng thì hồ sơ mới tự mang "Công lập" mà `public_asset_rules_apply` vẫn tắt (đã gặp khi test). Field vẫn bắt buộc khi lưu.
4. Quyền: `System Manager`, `AssetCore Super Admin`, `Data Manager` đọc/ghi; `AssetCore System User`, `AssetCore Auditor` chỉ đọc. Miền `Data` trong `rbac._DOMAIN_DOCTYPES`.

**Service** `services/hospital_profile.py` (repo `repositories/config_repo.py::HospitalProfileRepo`):

| Hàm | Mô tả |
|---|---|
| `validate_hospital_profile(doc)` | Hook `validate`: mặc định `public_asset_rules_apply`, cắt khoảng trắng + kiểm tra mềm `company`, bỏ ngày lễ trùng |
| `get_hospital_profile(use_cache=True)` | Dict `{ownership_type, public_asset_rules_apply: bool, accounting_regime, governing_body, company: str\|None, holidays: [ISO], is_complete}`. Cache Redis `ac_hospital_profile` (1 giờ), trả **bản sao** |
| `invalidate_hospital_profile_cache()` | Gọi từ `on_update` của controller |
| `public_asset_rules_apply()` / `is_profile_complete()` | Tiện ích đọc |
| `require_complete_profile()` | `nthrow(IMM00-HOSPITAL-PROFILE-INCOMPLETE)` khi thiếu `ownership_type`/`accounting_regime`/`governing_body` — để E3/E4/E5/E7 chặn khi chưa khai báo (BA 11.1) |
| `get_configured_holidays()` | `frozenset[date]` cho `working_days` |

Phần còn lại của BA 11.1 (`governing_level`, `autonomy_level`, `default_proceeds_handling`, `wear_posting_frequency`, `report_deadlines`, `disposal_authority_rules`, `donation_authority_rules`) thêm theo epic dùng đến (E4/E5/E7). Màn thiết lập ban đầu trên SPA: chưa làm (cần endpoint mới — báo trước khi thêm vì đụng ledger OAS).

### VI.2 Bảng cấu hình pháp lý — `services/shared/legal_config.py` (BR-00-64)

Hợp đồng chung cho 5 DocType: `IMM Inspection Regulation` (E2), `IMM Disposal Authority Rule` (E4), `IMM TT57 Reference Authority` (E6a — **đã có, giữ nguyên schema**, là mẫu), `IMM Donation Checklist Template` (E7), `IMM Report Template` (E5). Mỗi DocType PHẢI có `legal_reference` (Data, bắt buộc), `effective_from` (Date, bắt buộc), `effective_to` (Date, trống = còn hiệu lực). Văn bản đổi ⇒ đặt `effective_to` cho dòng cũ, thêm dòng mới; không sửa code. Dữ liệu khởi tạo bằng fixture (như `fixtures/imm_tt57_reference_authority.json`).

| Hàm | Mô tả |
|---|---|
| `is_effective(row, on_date)` | `effective_from <= on_date <= effective_to` (hai đầu đóng; `effective_to` trống = mở) |
| `ranges_overlap(a_from, a_to, b_from, b_to)` | Hai khoảng có giao nhau |
| `get_effective_records(doctype, on_date=None, filters, fields)` | Mọi dòng hiệu lực vào ngày (mặc định hôm nay), mới nhất trước; luôn trả `name` + 3 field hợp đồng |
| `get_effective_record(...)` | Dòng có `effective_from` lớn nhất, hoặc `None` |
| `require_effective_record(...)` | Như trên, không có thì `nthrow(IMM00-LEGAL-CONFIG-NOT-FOUND)` |
| `validate_legal_config(doc, key_fields=(), scope_filters=None)` | Dùng trong `validate` của DocType mới: thiếu căn cứ / thiếu ngày hiệu lực / `effective_to < effective_from` / trùng khoảng hiệu lực với dòng khác cùng `key_fields` ⇒ `nthrow_in_hook` |
| `missing_legal_fields(doctype)` | Field hợp đồng còn thiếu (dùng trong test của DocType mới) |

Mã thông báo: `IMM00-LEGAL-CONFIG-{NOT-FOUND,REFERENCE-REQUIRED,EFFECTIVE-FROM-REQUIRED,RANGE-INVALID,OVERLAP}`.

#### VI.2b Cơ chế mẫu in chung — `services/shared/report_print.py` (#19, 16/12/2026)

Mọi bản in/xuất tệp mới đi qua `IMM Report Template` (đổi mẫu = thêm phiên bản, không sửa code):

| Hàm | Việc |
|---|---|
| `resolve_template(report_code, on_date=None, regime=None)` | Phiên bản hiệu lực (ưu tiên chế độ kế toán, rồi «Tất cả»); không có ⇒ `IMM00-LEGAL-CONFIG-NOT-FOUND` |
| `template_columns(name)` | Cột `{key,label,source,fmt}` theo bảng con |
| `render(report_code, context, rows=…)` | Trả `{html, template{name,report_code,report_name,form_no,version,legal_reference}, columns, rows}`; `rows` tự đánh `stt`, khoá theo `columns[].key` để xuất CSV |

An toàn: `template_path` chỉ nhận `assetcore/templates/reports/<a-z0-9_>.html`; tệp mẫu **phải** tự bọc `{% autoescape true %}` (Jinja không truyền autoescape qua `include`) — thiếu ⇒ từ chối render; guard `tests/guards/test_report_template_autoescape.py` (cấm cả `|safe`). FE hiện HTML trong `<iframe sandbox>` KHÔNG `allow-scripts` (`components/common/ReportPrintModal.vue`, cùng nút «In» + «Xuất tệp (CSV)»).

| `report_code` | Bản in | Endpoint |
|---|---|---|
| `INSPECTION_LOG` | Sổ theo dõi kiểm định theo thiết bị (E2) | `imm11.get_inspection_log_print(asset)` |
| `RECALL_AFFECTED_BY_DEPT` | Danh sách thiết bị bị ảnh hưởng theo khoa (E8) | `imm10.get_recall_print(name, report_code, department?)` |
| `RECALL_RESULT` | Báo cáo kết quả thực hiện thu hồi (E8) | như trên |

Chưa chuyển sang cơ chế này (giữ nguyên, ngoài phạm vi #19): biên bản kiểm kê E3 (đã dùng `IMM Report Template` theo cách riêng), mẫu in giải nhiệm E4 (`_PRINT_TEMPLATES` trong Python), phiếu tài trợ E7.

### VI.3 Ngày làm việc — `services/shared/working_days.py`

Thay cho `Holiday List` của ERPNext (BA §10.1 điểm 5) theo D1. Nghỉ Thứ Bảy + Chủ nhật (`DEFAULT_WEEKEND=(5,6)`, đổi được qua tham số `weekend`) + ngày lễ ở `IMM Hospital Profile.holidays`. Mọi hàm nhận `holidays` tường minh; bỏ trống thì đọc cấu hình (có cache).

| Hàm | Quy ước |
|---|---|
| `add_working_days(start, n)` | Không tính `start`; n âm lùi; n = 0 trả `start`. Ví dụ E4: 04/01/2027 + 20 ⇒ 01/02/2027 |
| `count_working_days(start, end)` | Nghịch đảo của `add_working_days`: end ≥ start ⇒ số ngày làm việc trong (start, end]; end < start ⇒ `-(số ngày trong [end, start))` |
| `is_working_day(d)` / `next_working_day(d)` | Kiểm tra / ngày làm việc gần nhất từ `d` trở đi |
| `normalize_holidays(iterable)` | Chuẩn hoá date/str/datetime, bỏ rỗng |

Test: `tests/utils/test_working_days.py`, `tests/utils/test_legal_config.py`, `tests/hospital_profile/test_hospital_profile.py`, `tests/guards/test_role_catalog_d3.py`.

### VI.4 Mã BR

| Mã | Nội dung |
|---|---|
| BR-00-61 | Role miền P1 có trước DocType; capability chỉ khai báo (`PLANNED_DOMAIN_PRIMARY`) cho tới khi có DocPerm thật — xem 02 §I.4a |
| BR-00-62 | Tác nhân BA là Role Profile, không là role (D3) — bảng 02 §I.4a |
| BR-00-63 | Một hồ sơ bệnh viện mỗi site; `company` không phụ thuộc ERPNext (D1) |
| BR-00-64 | Mọi bảng cấu hình pháp lý theo hợp đồng `legal_reference` + khoảng hiệu lực; chọn dòng theo ngày nghiệp vụ |

## DoD — File 04 hoàn chỉnh

> Reviewed vs codebase 2026-05-08. Tất cả thông tin dưới đây đã được cross-check với code thực tế.

### I. DocType catalog

- [X] 27 DocTypes foundation IMM-00 đã liệt kê (verified vs `assetcore/assetcore/doctype/`)
- [X] Naming conventions AC / IMM / ALE / IR / CAPA
- [X] Trạng thái Live ✅

### II. DocType schemas

- [X] AC Asset (7 field groups + state machine)
- [X] AC Supplier (HTM fields + contract)
- [X] IMM Device Model (BR-00-01 mapping)
- [X] IMM Audit Trail (append-only + SHA-256)
- [X] IMM CAPA Record (state machine)
- [X] Asset Lifecycle Event (append-only + event type enum)
- [X] Incident Report (NĐ98 fields)
- [X] AC Location (tree + contact gộp `dept_head`/`contact_phone`, patch v3_1.007)

### III. Service layer

- [X] imm00.py: 22 public functions (verified vs code: lifecycle re-exports ×3, `transition_asset_status`, GMDN update/toggle, `validate_asset_for_operations`, `get_sla_policy`, CAPA open/close, 5 scheduler jobs, transfer CRUD ×5 + `transfer_asset`, monthly `rollup_asset_kpi`)
- [X] services/shared/: constants.py, errors.py, permissions.py (verified)
- [X] utils/: response, lifecycle, email, pagination (verified import paths)
- [X] ErrorCode string constants (verified vs constants.py)

### IV. Setup guide

- [X] System requirements (Frappe only, no ERPNext)
- [X] Fresh install + migration patch
- [X] Fixture load + SLA defaults

### V. Hooks registration

- [X] Scheduler events (daily + monthly)
- [X] Permission query condition
- [X] Fixtures
- [X] Database indexes

---

## §P1-E5 — Backend phần tài chính E5 + adapter kế toán §11.2 (bổ sung 15/12/2026)

> Nghiệp vụ, BR-00-65…87, gap và OQ: [`02_Analysis_Design.md` §P1-E5](./02_Analysis_Design.md). Trạng thái: **đã cài (nhánh `feat/p1-e5-cost-depreciation`, 15/12/2026)** — `services/cost_ledger.py`, `services/depreciation_tt141.py`, `services/asset_finance.py`, `services/accounting/erpnext_adapter.py`, `repositories/finance_repo.py`, `api/finance.py`; patch `v3_3/003_e5_asset_finance_fields`, `004_e5_backfill_cost_ledger`. **[CHƯA KIỂM TRÊN ERPNEXT THẬT]**: tạo Journal Entry, `ensure_erpnext_setup`, đối chiếu GL — bench test không cài ERPNext (UNVERIFIED). **[ĐỢT 5]**: xuất BC-15 theo `IMM Report Template`, `report_deadlines`; chi phí `Hợp đồng dịch vụ` (OQ-E5-09) và hook ghi giảm của E4 (`post_disposal` đã có, chưa nối). (OQ-E5 đã chốt 15/12/2026.) Mọi DocType là JSON trong app (không Custom Field qua UI — COO §0), module `AssetCore`. Patch đặt ở `patches/v3_3/NNN_e5_*.py`.

### §P1-E5.1 DocType mới

| DocType | Loại | Naming | DocPerm (D3, D2: khớp workflow) |
|---|---|---|---|
| `IMM Asset Cost Entry` | Thường, không submittable, `track_changes` | `ACE-.YYYY.-.#####` | `Asset Accountant`: read, write (chỉ dòng `is_manual`), create (chỉ `is_manual`), report, export · `PM Manager`, `Repair Manager`, `Calibration Manager`, `Norm Manager`, `Procurement Manager`: read, report · `AssetCore Auditor`: read · `AssetCore Super Admin`: all. **Không ai có delete** |
| `IMM Wear Rate Rule` | Cấu hình pháp lý (legal_config) | `field:rule_code` | `Asset Accountant`: read, write, create · `AssetCore Super Admin`: all · `AssetCore System User`: read |
| `IMM Accounting Mapping` | Cấu hình | `MAP-.#####` | `Asset Accountant`: read, write, create, delete · `AssetCore Super Admin`: all |
| `IMM Accounting Posting` | Hàng đợi, chỉ service ghi | `ACP-.YYYY.-.#####` | `Asset Accountant`: read, report · `AssetCore Super Admin`: read, write (chạy lại `Failed`) |
| `IMM Legal Parameter` | Cấu hình pháp lý (legal_config) | `LP-.#####` (khoá nghiệp vụ `param_code` + hiệu lực) | `AssetCore Super Admin`: all · `Asset Accountant`, `Norm Manager`, `Procurement Manager`: read |
| `IMM Report Deadline` | Bảng con của `IMM Hospital Profile.report_deadlines` (tên DocType thực tế, đã cài 16/12/2026) | — | theo cha |

Trường chi tiết: 02 §P1-E5.3a, d, f, g. Ràng buộc DB: `IMM Asset Cost Entry` có unique index `(source_doctype, source_name, cost_type, status='Active')` thực thi ở service (MariaDB không có partial index) bằng `SELECT … FOR UPDATE` trước khi ghi.

### §P1-E5.2 Trường thêm vào DocType có sẵn

| DocType | Trường | Ghi chú kỹ thuật |
|---|---|---|
| `AC Asset` | `asset_origin` (Select), `is_public_asset` (Check, `read_only`), `funding_source` (Select), `national_db_code` (Data), `national_db_synced_on` (Date), `wear_rate_rule` (Link), `annual_wear_rate` (Percent, `fetch_from: wear_rate_rule.annual_wear_rate`), `equipment_type` (Link, `read_only`, xem IMM-01) | Thêm mục "Kê khai tài sản công" sau mục khấu hao hiện có (`ac_asset.json:536-549`). `useful_life_years` (:236) giữ |
| `AC Asset Category` | `wear_rate_rule` (Link), `default_equipment_type` (Link) | Trong `section_finance` (:90) |
| `PM Work Order` | `labor_cost`, `parts_cost`, `external_service_cost`, `total_cost` (read_only), `cost_bearer` | Mục "Chi phí" sau `duration_minutes` (:151); `allow_on_submit = 0` |
| `Asset Repair` | `labor_cost`, `external_service_cost`, `total_repair_cost` (read_only), `cost_bearer` | Sau `total_parts_cost` (:277) |
| `IMM Asset Calibration` | `calibration_cost`, `cost_bearer` | |
| `IMM Hospital Profile` | `wear_posting_frequency`, `pause_wear_when_out_of_service`, `norm_check_enabled`, `erpnext_posting_enabled`, `report_deadlines` (Table) | **Mục mới** "Tài chính & kê khai (P1-E5)" sau `section_holidays` (:75); không động vào mục Đợt 0 |
| `AC Supplier` | `erpnext_supplier` (Data) | |
| `AC Purchase` | `purchase_invoice` (Data) | |
| `AC Department` | `cost_center` (Data) | |

### §P1-E5.3 Service

**`services/cost_ledger.py` (mới)** — điểm ghi duy nhất của sổ chi phí (ADR-IMM00-E5-01).

| Hàm | Mô tả |
|---|---|
| `record(source_doc, cost_type: str, amount: float, *, parts_component: float = 0, posting_date=None) -> str \| None` | BR-00-65, 67, 69: bỏ qua khi `amount == 0` hoặc `cost_bearer ≠ Bệnh viện` hoặc tài sản bên thứ ba và nguồn là mua sắm; idempotent theo khoá; chụp `department`, `device_model`, `funding_source`; ghi audit `cost_entry_recorded` |
| `cancel_for_source(source_doctype: str, source_name: str, reason: str) -> int` | BR-00-66: chuyển `Cancelled`, trả số dòng |
| `record_manual(asset, amount, period_from, period_to, note) -> str` | Dòng `Năng lượng, vận hành`; gate `rbac.require("cost.create_manual")` (cap mới bind `IMM Asset Cost Entry` create) |
| `get_tco(asset: str \| None = None, *, device_model=None, department=None, from_date=None, to_date=None) -> dict` | Tổng theo `cost_type`, COSR = (Bảo trì dự phòng + Sửa chữa + Phụ tùng + Hiệu chuẩn + Kiểm định + Hợp đồng dịch vụ) / nguyên giá, so `IMM Needs Request.tco_5y` khi truy được NR |
| `monthly_repair_cost_alert() -> None` | BR-00-77 (scheduler `monthly`) |

Bảng nguồn (doc_events trong `hooks.py`):

| Nguồn | Sự kiện | `cost_type` | `amount` |
|---|---|---|---|
| `Asset Commissioning` (qua `imm04.create_ac_asset`) | mint thành công | `Mua sắm` | `gross_purchase_amount` |
| `PM Work Order` | `on_submit` / `on_cancel` | `Bảo trì dự phòng` | `total_cost` |
| `Asset Repair` | `on_submit` / `on_cancel` | `Sửa chữa` | `total_repair_cost` (`parts_component = total_parts_cost`) |
| `IMM Asset Calibration` | `on_submit` / `on_cancel` | `Hiệu chuẩn` | `calibration_cost` |
| `IMM Asset Inspection` (E2) | `on_submit` / `on_cancel` | `Kiểm định` | `inspection_cost` |
| `Service Contract` | `on_update` khi đủ `sign_date` + `contract_value` (OQ-E5-09) | `Hợp đồng dịch vụ` | chia theo `covered_assets` |
| `Asset Decommission` (E4) | sang `Completed` / cancel | `Xử lý cuối đời`, `Thu từ thanh lý` | `disposal_cost`, `-proceeds_amount` |

**`services/depreciation.py` (sửa)**

| Vị trí | Thay đổi | BR |
|---|---|---|
| `generate_schedule` (:294) | Nếu chế độ TT 24/2024: lấy `wear_rate_rule` hiệu lực ở ngày nghiệm thu (`legal_config.get_effective_record`), `total_months = years × 12`, `residual = 0`, method `Straight Line`; thiếu luật → trả `skipped`, reason "Chưa cấu hình hao mòn TT 141/2025" | BR-00-72 |
| `generate_schedule`, `generate_schedule_on_insert` (:402-424) | Bỏ qua tài sản `ownership` bên thứ ba | BR-00-75, BR-03-15 |
| `run_due_depreciation` (:427) | SQL (:454-464) thêm `a.ownership = 'Sở hữu của bệnh viện'`; điều kiện `Out of Service` đọc cờ `pause_wear_when_out_of_service`; gom theo `wear_posting_frequency`; khi adapter bật: kiểm tra BR-00-82 trước khi chạy, sau khi chạy `enqueue_posting("Hao mòn", period)` | BR-00-74, 75, 82 |
| docstring đầu file (:9) | Sửa "daily" → "monthly" | G-E5-12 |
| `ACAsset.before_save` (`ac_asset.py:124-129`) | Bỏ `or nowdate()`; thiếu ngày → để trống `depreciation_start_date`, `msgprint` cảnh báo | BR-00-73 |
| `_reschedule_pending_depreciation_on_restore` (`services/imm00.py:2024`) | Không dời kỳ khi `pause_wear_when_out_of_service = 0` | OQ-E5-12 |

**`services/accounting/erpnext_adapter.py` (mới, D1)**

| Hàm | Mô tả |
|---|---|
| `is_enabled(company: str \| None = None) -> tuple[bool, str]` | BR-00-78: kiểm 4 điều kiện, trả lý do khi tắt |
| `enqueue_posting(event_type, source_doctype, source_name, amount, *, period=None) -> str` | Ghi `IMM Accounting Posting` `Pending` (idempotent) — được gọi kể cả khi adapter tắt để giữ lịch sử, khi tắt ghi luôn `Skipped` |
| `process_pending(limit: int = 200) -> dict` | Worker (`scheduler_events.cron "*/15 * * * *"` + gọi ngay sau `run_due_depreciation`): resolve mapping theo `(company, regime, asset_category, funding_source)`, tạo `Journal Entry` Draft qua `frappe.get_doc({"doctype": "Journal Entry", ...}).insert()`, gắn `cost_center`, accounting dimension, `assetcore_ref_*`; ghi `journal_entry` vào posting và vào dòng lịch hao mòn (`AC Asset Depreciation Schedule.journal_entry`, :80) |
| `on_source_cancel(source_doctype, source_name)` | BR-00-80: JE Draft → `delete_doc`; đã submit → `cancel` |
| `sync_journal_status()` | Cron ngày: cập nhật `Drafted → Submitted/Cancelled` theo `docstatus` JE |
| `reconcile(company, period) -> dict` | BR-00-84: so tổng nguyên giá/hao mòn luỹ kế với `GL Entry` theo TK ánh xạ, nguồn vốn |
| `ensure_erpnext_setup()` | Tạo custom field `assetcore_ref_doctype/name` trên `Journal Entry` + Accounting Dimension "Nguồn kinh phí" nếu chưa có; gọi từ `after_migrate` khi ERPNext có cài (mẫu `setup/install.py:613`) |
| `post_disposal(...)`, `post_stocktake_adjustment(...)` | Điểm nối cho E4, E3 (chỉ định nghĩa chữ ký) |

Nguyên tắc: adapter **không import `erpnext` ở cấp module** (import trong hàm sau `is_enabled`), để app cài được trên site không có ERPNext. Mọi lỗi adapter bắt lại, ghi `Failed` + `frappe.log_error`, không raise vào giao dịch nghiệp vụ.

**`services/shared/legal_config.py` (thêm)**: `get_parameter(code: str, on_date=None, *, cast=None) -> Any` đọc `IMM Legal Parameter` hiệu lực; thiếu dòng → `ServiceError` mã `CFG-LEGAL-PARAM-MISSING` nêu mã tham số (không fallback số cứng).

### §P1-E5.4 Scheduler (`hooks.py`)

| Tần suất | Job |
|---|---|
| `monthly` (đã có, :406) | `depreciation.run_due_depreciation` (sửa như trên); thêm `cost_ledger.monthly_repair_cost_alert`; thêm `erpnext_adapter.reconcile_all` |
| `daily` | `erpnext_adapter.sync_journal_status` |
| `cron */15` | `erpnext_adapter.process_pending` |

### §P1-E5.5 Patch

| Patch | Nội dung |
|---|---|
| `v3_3/NNN_e5_asset_finance_fields.py` | Đặt `asset_origin = Mua sắm` cho tài sản có `commissioning_ref`, còn lại để trống; tính `is_public_asset`; không gán `wear_rate_rule` (kế toán gán) |
| `v3_3/NNN_e5_legal_parameter_fixture.py` | Nạp fixture `IMM Legal Parameter` (02 §P1-E5.3f) |
| `v3_3/NNN_e5_backfill_cost_ledger.py` | (OQ-E5-06 đã chốt: có patch) dựng sổ từ PM/Repair/Calibration đã submit có chi phí > 0 |

### §P1-E5.6 Audit trail và sự kiện

- `log_audit_event` cho: `cost_entry_recorded`, `cost_entry_cancelled`, `wear_rule_changed` (BR-00-76), `accounting_posting_{drafted,skipped,failed,cancelled}`, `legal_parameter_changed`.
- `Asset Lifecycle Event`: giữ `depreciated` hiện có; thêm `wear_rule_changed` (tài sản đổi luật). Không thêm event cho từng dòng chi phí (tránh nhiễu dòng thời gian).

### §P1-E5.7 Capability (rbac)

| Cap mới | Bind | Ghi chú |
|---|---|---|
| `cost.read`, `cost.create_manual` | `IMM Asset Cost Entry` read / create | Đổi `CAP_SET_VERSION` (mobile) — cần chạy guard `test_mobile_capability_map` và cập nhật |
| `accounting.read`, `accounting.configure` | `IMM Accounting Mapping` read / write | Ẩn màn khi adapter tắt |

### §P1-E5.8 Boundaries

- **Always:** mọi ghi sổ chi phí đi qua `cost_ledger`; mọi ngưỡng đọc `get_parameter`/`IMM Wear Rate Rule`; adapter tắt thì AssetCore chạy đủ.
- **Never:** tạo/sửa DocType `Asset` của ERPNext; viết số tài khoản trong code; để lỗi ERPNext chặn submit chứng từ thiết bị; xoá `IMM Asset Cost Entry`.

### VI.1-bis `IMM Hospital Profile.report_deadlines` + màn SPA (bổ sung 16/12/2026, P1 #3/#7/#28)

Bảng con `IMM Report Deadline`: `report_code` (Data, bắt buộc) · `report_name` (Data, bắt buộc) · `frequency` (Select `Năm`/`Quý`/`Tháng`, mặc định Năm) · `due_month` (Int, bắt buộc với kỳ Năm) · `due_day` (Int 1–31) · `remind_days_before` (Int, mặc định 15) · `notify_role` (Link Role, trống ⇒ `Asset Accountant`) · `legal_reference` · `is_active` · `last_reminded_for` (Date, chỉ đọc — chống nhắc lặp).

* Validate trong `services/hospital_profile.validate_report_deadlines` (mã lỗi 05 §P1-HP). Không có hạn mặc định trong mã — hạn kê khai (Q6) do kế toán / cơ quan chủ quản khai.
* `services/report_deadline.py`: `next_due_date` (kỳ Quý theo ngày của tháng 1/4/7/10; tháng ngắn ⇒ ngày cuối tháng), `due_reminders` (thuần), job ngày `remind_report_deadlines` (bảng trống ⇒ 0; chỉ đánh dấu `last_reminded_for` khi gửi được — không có người nhận thì hôm sau thử lại).
* SPA: `get_profile_for_edit` / `update_profile` (whitelist 12 trường + 4 bảng; khoá lạc quan theo `modified`). Endpoint ở `api/imm00.py` (HP-01/HP-02).
* BC-15 lấy hạn từ dòng `report_code = BC15_PUBLIC_ASSET`.

### VI.1-ter Sổ chi phí — nguồn bổ sung (P1 #26)

`Asset Commissioning.installation_cost` / `training_cost` (Currency) ⇒ `cost_ledger.record_commissioning_extras` khi tạo tài sản (bỏ qua thiết bị bên thứ ba và tài trợ); `on_commissioning_cancel` huỷ dòng. `Service Contract.on_update` ⇒ `sync_service_contract_costs` (chia đều, phần lẻ dồn dòng cuối; đổi phân bổ ⇒ huỷ + ghi lại). `get_tco_report` so `tco_5y` theo nhóm (`_tco_estimates` truy vấn gộp). `default_cost_bearer` xét thiết bị đặt có trách nhiệm NCC (`imm03_placed_maintenance.is_supplier_borne`).
