# IMM-10 — Backend Design

| Mục | Giá trị |
|---|---|
| Module | IMM-10 — Hậu kiểm và tuân thủ |
| Đợt | 3 |
| Trạng thái | Skeleton (BE chưa scaffold) |
| Cập nhật | 2026-05-10 |

> File này là **skeleton**. DocType field, workflow JSON cụ thể, service signature chi tiết sẽ được scaffold trong Sprint Wave 3 sau khi IMM-16 ready. Các giá trị `*(Thiết kế trong sprint Wave 3)*` không được tự ý fill nếu chưa có user story chốt.

---

## I. DocType (dự kiến)

Tham chiếu skill `assetcore-doctype-designer` + CONVENTIONS §1. 3 prefix song song: `AC ` (master), `IMM ` (module-only), không prefix (cross-module).

### I.1 — DocType mới

| DocType | Submittable | Naming | Mục đích |
|---|---|---|---|
| `IMM Compliance Case` | Yes | `CC-.YYYY.-.#####` *(Sprint Wave 3 — chốt naming series)* | Bản ghi case post-market: Recall / FSCA / PMS Signal |
| `IMM Affected Asset` (child of Compliance Case) | — | — | Danh sách asset trong scope + action_required |
| `IMM Disclosure Log` (child) | — | — | Log gửi công văn tới regulator |
| `IMM Effectiveness Check` (child hoặc standalone) | *(Sprint Wave 3)* | — | Check 30/60/90 ngày sau close |
| `IMM Recall Action Template` | No | `field:template_name` | Template communication / công văn |

*(Field detail — fieldname, fieldtype, mandatory, link target — Thiết kế trong sprint Wave 3 sau khi BA chốt user stories.)*

### I.2 — DocType reuse (bắt buộc)

| DocType | Wave | Vai trò trong IMM-10 |
|---|---|---|
| `AC Asset` | 1 | Master scope finder query |
| `IMM Device Model` | 1 | Scope by model |
| `AC Supplier` | 2 | Vendor liaison |
| `IMM CAPA Record` | 1 | CAPA preventive cho case (link parent_case) |
| `Incident Report` | 1 | Source PMS signal |
| `IMM RCA Record` | 1 | RCA chronic failure |
| `IMM Audit Trail` | 1 | Hash chain audit (R-04) |
| `Asset Lifecycle Event` | 1 | Event `recall_initiated`, `case_closed` |
| `PM Work Order` | 1 | Bulk WO type=Recall (qua IMM-08) |
| `Asset Repair` | 1 | Bulk WO action=Replace/Repair (qua IMM-09) |
| `Asset Transfer` | 1 | Reconcile lịch sử điều chuyển khi auto-scope |

> **Quy tắc (R-01, R-06)**: KHÔNG tham chiếu DocType ERPNext. KHÔNG tự đặt prefix `AssetCore `. Field mới mở rộng IMM CAPA Record (link parent_case) dùng Custom Field qua fixtures.

---

## II. Service Layer (3-tier)

Tham chiếu CONVENTIONS §2 + skill `assetcore-be-module`. Cấu trúc chuẩn:

```
assetcore/api/imm10.py             # whitelist + validate input
assetcore/services/imm10.py        # business logic
assetcore/repositories/compliance_case_repo.py   # data access
```

### II.1 — Module skeleton

```python
# assetcore/services/imm10.py  (skeleton — Sprint Wave 3)
def open_case(payload: dict) -> str: ...
def find_scope(case: str) -> dict: ...
def lock_scope(case: str) -> None: ...
def start_disclosure_timer(case: str) -> None: ...
def send_disclosure(case: str, regulator: str, doc_no: str) -> None: ...
def bulk_create_recall_wo(case: str, wo_type: str = "PM") -> list[str]: ...
def close_case(case: str, approver: str) -> None: ...
def schedule_effectiveness_check(case: str) -> None: ...
def list_capa_tracker(filters: dict) -> list[dict]: ...
```

*(Signature chi tiết, return shape, error handling — Thiết kế trong sprint Wave 3.)*

### II.2 — Lifecycle / Audit integration (R-04, R-05)

Mọi mutation trên Compliance Case PHẢI gọi:

```python
from assetcore.utils.lifecycle import log_audit_event, create_lifecycle_event

log_audit_event(
    asset=None,                          # case-level audit, asset có thể None
    event_type="compliance.case.opened", # hoặc .scope_locked, .disclosure_sent, .closed
    actor=frappe.session.user,
    ref_doctype="IMM Compliance Case",
    ref_name=case_no,
    change_summary="...",
)

create_lifecycle_event(
    asset=affected_asset,
    event_type="recall_initiated",       # hoặc recall_completed, fsca_applied
    root_doctype="IMM Compliance Case",
    root_record=case_no,
)
```

(API duy nhất — không insert `IMM Audit Trail` thẳng.)

### II.3 — Repository pattern

```python
# assetcore/repositories/compliance_case_repo.py  (skeleton)
class ComplianceCaseRepo:
    def get(self, name: str): ...
    def list(self, filters: dict, limit: int = 50): ...
    def list_open(self): ...
    def list_breach(self): ...
    def save(self, doc): ...
```

(Mirror pattern `repair_repo.py` đã có — refer `assetcore/repositories/repair_repo.py`.)

---

## III. Workflow

### III.1 — Workflow `IMM-10 Compliance Workflow`

DocType: `IMM Compliance Case`. State naming Title Case có space (R-10).

| State | docstatus | Type | Allowed roles (transition out) |
|---|---|---|---|
| Draft | 0 | Default | IMM QA Officer |
| Scope Identification | 0 | Warning | IMM QA Officer |
| Disclosure Pending | 0 | Danger | IMM QA Officer, IMM Document Officer (Pháp chế) |
| Action Pending | 0 | Warning | IMM QA Officer, IMM Workshop Lead |
| Escalated | 0 | Danger | IMM Operations Manager (BGĐ) |
| Verifying | 0 | Primary | IMM QA Officer |
| Closed | 1 | Success | IMM Operations Manager + IMM QA Officer |
| Effectiveness Check | 1 | Warning | IMM QA Officer (read; system schedules) |

**Transitions (overview)** — chi tiết action label tiếng Việt sẽ scaffold:

| From | To | Action (VN) | Role |
|---|---|---|---|
| Draft | Scope Identification | Xác nhận tín hiệu | IMM QA Officer |
| Scope Identification | Disclosure Pending | Khóa scope (regulatory) | IMM QA Officer |
| Scope Identification | Action Pending | Khóa scope (nội bộ) | IMM QA Officer |
| Disclosure Pending | Action Pending | Đã gửi công văn | IMM Document Officer |
| Disclosure Pending | Escalated | Quá 48h | (System) |
| Action Pending | Verifying | Hoàn tất 100% asset | IMM Workshop Lead |
| Verifying | Closed | Phê duyệt đóng | IMM Operations Manager |
| Closed | Effectiveness Check | (System scheduler) | — |

*(Workflow JSON file `imm_10_compliance_workflow.json` — Thiết kế trong sprint Wave 3, refer skill `assetcore-workflow-builder`.)*

---

## IV. Hooks

Tham chiếu `assetcore/hooks.py` Wave 1/2 layout.

### IV.1 — doc_events (dự kiến)

```python
# Bổ sung vào hooks.py khi Sprint Wave 3
doc_events = {
    "IMM Compliance Case": {
        "validate": "assetcore.services.imm10.validate_case",
        "on_submit": [
            "assetcore.services.imm10.on_case_submit_audit",
            "assetcore.services.imm10.publish_lifecycle_events",
        ],
    },
    "Incident Report": {
        "after_insert": "assetcore.services.imm10.subscribe_chronic_failure_signal",
    },
    "IMM Asset Calibration": {
        "on_submit": "assetcore.services.imm10.subscribe_calibration_fail_signal",
    },
}
```

### IV.2 — scheduler_events (dự kiến)

| Tần suất | Job | Mục đích |
|---|---|---|
| hourly | `imm10.check_disclosure_breach` | BR-10-05 — escalation 48h |
| daily | `imm10.run_effectiveness_check` | Nhắc check 30/60/90 ngày |
| daily | `imm10.detect_chronic_failure_signals` | Aggregate IMM-09/12 → mở PMS Signal |
| weekly | `imm10.capa_tracker_alert` | Cảnh báo CAPA quá hạn |
| monthly | `imm10.feed_management_review` | Đẩy entry sang IMM-16 Management Review |

### IV.3 — permission_query_conditions

Compliance Case sensitive — không phải role nào cũng đọc được. Permission scope:

- `IMM QA Officer`, `IMM Operations Manager`: full đọc.
- `IMM Workshop Lead`, `IMM Biomed Technician`: chỉ đọc case có asset thuộc scope phụ trách.
- `Vendor Engineer`: chỉ đọc affected_assets liên quan tới chính vendor đó (filter qua `vendor` field).
- Khoa lâm sàng: chỉ đọc case `severity ≥ High` đã `Action Pending` trở đi.

```python
# assetcore/permissions.py  (dự kiến bổ sung)
permission_query_conditions = {
    ...,
    "IMM Compliance Case": "assetcore.permissions.compliance_case_query",
}
```

(Logic chi tiết refer skill `assetcore-security` + CONVENTIONS §5.)

### IV.4 — Fixtures (dự kiến)

```
assetcore/fixtures/
├── imm10_compliance_workflow.json     (Workflow + Workflow State + Workflow Action Master)
├── imm10_recall_action_template.json  (template công văn disclosure)
└── imm10_sla_policy.json              (SLA: 48h disclosure, 30 ngày recall completion)
```

---

## V. Dependency với IMM-16

IMM-10 KHÔNG tự định nghĩa Compliance Rule chung. Module **đăng ký** rule chuyên biệt vào engine của [IMM-16](../imm-16/README.md):

| Rule code (dự kiến) | Trigger | Hành động |
|---|---|---|
| `DISCLOSURE_BREACH_48H` | Compliance Case `disclosure_due_at` quá hạn | Tạo Compliance Finding sang IMM-16 + alert BGĐ |
| `RECALL_COMPLETION_OVERDUE` | Case mở > 30 ngày, completion < 100% | Finding warning |
| `EFFECTIVENESS_CHECK_MISSED` | Check 30/60/90 ngày không thực hiện trong 14 ngày deadline | Finding |
| `CHRONIC_FAILURE_DETECTED` | ≥3 incident cùng model trong 90 ngày | Tự mở Compliance Case PMS Signal |

(Mapping với IMM-16 Compliance Rule Engine — refer `docs/imm-16/04_Backend_Design.md`.)

---

## VI. Idempotency & Side-effect notes

- `bulk_create_recall_wo` PHẢI idempotent — re-call không tạo WO trùng (check `case_ref` field trên WO).
- Disclosure send là one-shot — `disclosure_sent_at` set rồi không gọi lại; muốn gửi bổ sung phải mở revision case.
- Effectiveness check scheduler check `last_run_at` để không tạo task trùng.

*(Test idempotency theo CONVENTIONS §6 — refer `07_Testing_QA.md` §V.)*

---

*Cập nhật: 2026-05-10. Skeleton — chi tiết DocType field + Workflow JSON sẽ scaffold trong Sprint Wave 3 sau khi IMM-16 GA.*


---

## P1-E8 — Backend: thu hồi đến từng thiết bị (G7-05) · bổ sung 14/12/2026

> Nghiệp vụ, BR, ADR và gap: [`02_Analysis_Design.md` §P1-E8](./02_Analysis_Design.md). Phần I–VI ở trên (skeleton `IMM Compliance Case`) **không áp** cho thu hồi theo ADR-IMM10-01. Trạng thái: **đã code 15/12/2026** — `services/recall.py`, `repositories/recall_repo.py`, workflow `imm_10_recall_workflow.json` (6 state, 19 transition; `status` rollup qua `update_field`), patch `v3_3/001_e8_recall_setup.py`, test `tests/imm10/test_recall_e8.py` (40 TC). Shape API: 05 §P1-E8.4.

### P1-E8.1 Thay đổi DocType

**`IMM Recall Notice` (sửa)**

| Thay đổi | Chi tiết | BR |
|---|---|---|
| Thêm trường | Toàn bộ bảng 02 §P1-E8.3a | BR-10-09 |
| `affected_models` | Bảng con mới `IMM Recall Affected Model` (`device_model` Link reqd, `udi_di` Data) *(tên bảng con đề xuất)* | BR-10-09 |
| `action_required` cũ | Giữ làm mô tả chi tiết bên cạnh `required_action` (Select); **bỏ reqd** (OQ-E8-04) | — |
| `device_model` cũ | Bỏ reqd; patch chép giá trị vào dòng đầu `affected_models`; giữ để API mobile cũ đọc tới khi chuyển xong | ADR-IMM10-03 |
| `workflow_state` | Thêm, do Workflow `IMM Recall Notice Workflow` điều khiển | ADR-IMM10-03 |
| `status` | Read Only, suy từ `workflow_state` | ADR-IMM10-03 |
| `serial_list` | Long Text, mỗi dòng một serial; nút "Nạp CSV" đọc file đính kèm và ghi vào trường (BE chuẩn hoá: trim, bỏ trùng, không phân biệt hoa thường) | BR-10-09 |
| `not_applicable_evidence` | Small Text + Attach *(đề xuất)*: bằng chứng đã kiểm tra khi đi nhánh Not Applicable | BR-10-21 |
| DocPerm | `Recall Manager` full (không delete khi đã Active); `Recall User` create/write ở Draft; `AssetCore Auditor` read; bỏ `Document Manager/User` | G-E8-04 |

**`IMM Recall Asset Action` (mới)** — ADR-IMM10-02

| Thuộc tính | Giá trị |
|---|---|
| Submittable | Không |
| Naming | `RAA-.YYYY.-.#####` *(đề xuất; tránh `RCA-` vì trùng nghĩa với RCA của IMM-12)* |
| Unique | (`recall_notice`, `asset`) — kiểm trong `validate` + index |
| Trường | Bảng 02 §P1-E8.3b, thêm `incident_report` (Link `Incident Report`) cho BR-10-22 |
| Quyền | `Recall Manager`/`Recall User`: read/write; Trưởng khoa: read/write dòng có `department` thuộc khoa mình (permission_query_conditions); `Vendor Engineer`: read/write dòng của tài sản thuộc nhà cung cấp mình (dùng lại cô lập ở `permissions.py`); Auditor: read |

**`AC Asset` (sửa)**: `open_recall` (Check, RO), `recall_block_use` (Check, RO), `lot_no` (Data), `manufacturing_date` (Date), `software_version` (Data; `Firmware Change Request` chuyển `Deployed` ghi đè — OQ-E8-08), `udi_di` (Data), `udi_pi` (Data), `internal_tag_qr` hoặc tên tương đương cho mã QR nội bộ (OQ-E8-06). `udi_code` chỉ còn chứa UDI nhà sản xuất (BR-10-27).

**`Asset Commissioning` (sửa)**: `lot_no`, `manufacturing_date`, `software_version` (+ `vendor_serial_no` đã có); bắt buộc khi `risk_class` ∈ {C, D} (BR-10-17); khi mint tài sản thì chép sang `AC Asset`. Sửa `services/imm04.py:810`: **không** ghi mã QR nội bộ vào `udi_code` nữa mà ghi vào trường QR riêng (BR-10-27).

### P1-E8.2 Workflow `IMM Recall Notice Workflow`

| Từ | Hành động | Đến | Role | Điều kiện / tác dụng phụ |
|---|---|---|---|---|
| Draft | Gửi duyệt phạm vi | Under Review | Recall User | Đã chạy `match_assets` ít nhất 1 lần (`match_run_on` có giá trị) |
| Under Review | Trả lại | Draft | Recall Manager | — |
| Under Review | Kích hoạt | Active | Recall Manager | `matched_count > 0`; khoá thiết bị (BR-10-12); gửi thông báo (BR-10-18) |
| Under Review | Không áp dụng | Not Applicable | Recall Manager | `matched_count = 0` và có bằng chứng (BR-10-21) |
| Active | Lập báo cáo | Reporting | Recall Manager | Không còn dòng mở (BR-10-16) |
| Reporting | Đóng | Closed | Recall Manager | Bắt buộc `report_file` khi `report_due_date` có giá trị (BR-10-25) |

Mọi transition có DocPerm khớp và guard test (D2).

### P1-E8.3 Service `assetcore/services/recall.py` (tên theo COO §9.4)

| Hàm | Việc | BR |
|---|---|---|
| `match_assets(notice: str) -> dict` | Lọc tài sản theo `affected_models`; trong đó khớp lần lượt serial → lô → khoảng ngày SX → phần mềm; tài sản thiếu dữ liệu ở mọi tiêu chí đã nhập → `Model (chưa đủ dữ liệu xác định)`; tài sản có dữ liệu nhưng không khớp → **không** tạo dòng. Bỏ `Decommissioned`. Upsert theo (`recall_notice`, `asset`), không đổi dòng đã ở trạng thái đóng. Trả `{matched, created, skipped}`; cập nhật `match_run_on`, `matched_count` | BR-10-09/10/11 |
| `apply_block(notice: str) -> int` | Gọi khi vào `Active`: với `required_action` khoá, đặt `recall_block_use = 1`, `open_recall = 1`, chuyển `Out of Service` lý do "Thu hồi" qua service vòng đời tài sản, ghi sự kiện `Recall Blocked` | BR-10-12, BR-10-20 |
| `block_action(action: str, reason: str) -> None` | Recall Manager khoá tay một dòng khi `required_action` không thuộc nhóm tự khoá | BR-10-24 |
| `update_action(action: str, status: str, **data) -> dict` | Đổi `action_status`; kiểm `evidence` khi đóng; tạo `Asset Repair` khi khắc phục tại chỗ; tạo `Asset Transfer` Return khi `Đã trả lại`; mở khoá nguồn "Thu hồi" khi đủ điều kiện, ghi `Recall Cleared`; cập nhật `closed_count` | BR-10-13/14/22/23 |
| `check_new_asset(asset: str) -> list[str]` | Gọi từ `AC Asset.after_insert` và nghiệm thu: tìm thông báo `Active` khớp, thêm dòng `Thêm tay`/tiêu chí khớp, trả danh sách để cảnh báo | BR-10-15 |
| `can_close(notice: str) -> None` | Chặn khi còn dòng `Chờ xử lý` / `Đã cách ly` / `Đang khắc phục`, liệt kê thiết bị | BR-10-16 |
| `daily_reminders() -> dict` | Nhắc dòng quá `action_deadline`; nhắc Recall Manager trước `report_due_date` 3 ngày | BR-10-18 |

Khớp ngày SX: `mfg_date_from <= manufacturing_date <= mfg_date_to` (một đầu trống = không giới hạn đầu đó). Khớp phần mềm: so chuỗi chuẩn hoá với từng giá trị trong `software_versions` (mỗi dòng một giá trị).

Báo cáo kết quả (`get_recall_result_report`) có mục "Serial không tìm thấy trong sổ" = các serial trong `serial_list` không khớp tài sản nào (BR-10-26).

`Firmware Change Request`: khi chuyển `Deployed` ghi `version_after` vào `AC Asset.software_version` (BR-10-27).

Mọi thao tác khoá/mở khoá trạng thái tài sản đi qua service vòng đời của IMM-00 (không ghi thẳng `lifecycle_status`), để dùng chung mô hình khoá nhiều nguồn của Đợt 0.

### P1-E8.4 Hooks và scheduler

| Loại | Đăng ký |
|---|---|
| `doc_events["IMM Recall Notice"]` | `validate` (chuẩn hoá serial, kiểm ngày), `on_update` (đổi `workflow_state` → audit, `apply_block`, thông báo) |
| `doc_events["IMM Recall Asset Action"]` | `validate` (unique, evidence, incident), `on_update` → audit + tổng hợp số đếm |
| `doc_events["AC Asset"]["after_insert"]` | thêm `recall.check_new_asset` |
| `doc_events["Asset Commissioning"]` | `validate` thêm BR-10-17; khi mint tài sản gọi `check_new_asset` |
| `scheduler_events["daily"]` | `assetcore.services.recall.daily_reminders` |
| Fixture | `IMM Compliance Rule` `RECALL-001` (category `Safety`) — sau khi sửa evaluator IMM-16 |

### P1-E8.5 Sửa API mobile hiện có

`services/imm10.py::check_asset_recall` giữ nguyên shape trả về (`{asset, has_recall, recalls[]}`), đổi nguồn: (1) dòng `IMM Recall Asset Action` mở của tài sản; (2) cộng thông báo `Active` theo model **chưa** chạy đối chiếu (giữ hành vi over-warn cũ cho trường hợp này). Theo BR-10-28 (OQ-E8-07 đã chốt).

### P1-E8.6 Audit trail

- Mọi chuyển `workflow_state` thông báo và `action_status` dòng → `log_audit_event`.
- `match_assets` có thể tạo hàng trăm dòng trong một request: cần chuỗi băm có khoá dòng (PLAN §1.3.1, Đợt 0) trước khi bật.

### P1-E8.7 Boundaries

- **Always**: thông báo lỗi chặn nêu "NĐ 98/2021 Đ33–Đ39" (COO §10.4); khoá thiết bị đi qua service vòng đời.
- **Ask first**: đổi shape API mobile `check_asset_recall`; đổi tiền tố naming.
- **Never**: xoá tài sản khỏi sổ vì đã trả theo thu hồi (BR-10-14); đóng thông báo khi còn dòng mở.
