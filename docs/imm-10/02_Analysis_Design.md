> ⚠ **[ROADMAP — Wave 3 / Chưa scaffold]**
> Module IMM-10 (Post-Market Surveillance / Hậu kiểm) chưa có code: không có `assetcore/services/imm10.py`, không có `assetcore/api/imm10.py`.
> Nội dung file này là **dự kiến**, sẽ chốt khi sprint Wave 3 mở và phụ thuộc IMM-16 (Compliance Rule Engine) GA trước.

# IMM-10 — Analysis & Design

| Mục | Giá trị |
|---|---|
| Module | IMM-10 — Hậu kiểm và tuân thủ |
| Đợt | 3 |
| Trạng thái | In Progress (BE chưa scaffold) |
| Cập nhật | 2026-05-10 |

---

## I. Module Overview

### I.0 — Khảo sát As-Is

Tại các bệnh viện vận hành theo mô hình truyền thống (chưa có IMMIS), hậu kiểm và xử lý cảnh báo an toàn thiết bị thường gặp các vấn đề sau:

- Thông báo recall / FSCA từ vendor hoặc Bộ Y tế đến qua **email rời rạc** hoặc công văn giấy → không có hệ thống lưu vết "ai đã đọc, đã chuyển tới khoa nào, đã xử lý xong chưa".
- Phạm vi (scope) recall xác định bằng **Excel tay** — đối chiếu lot/serial/model thủ công, sót thiết bị, không truy được lịch sử điều chuyển nội viện.
- **Disclosure 48h** tới Bộ Y tế (theo NĐ98/2021 §post-market) thường lỡ hạn vì không có timer + reminder.
- CAPA mở từ nhiều nguồn (sự cố, kiểm định fail, audit nội bộ) **không có nơi tập trung theo dõi** → CAPA "rơi", quá hạn không ai biết.
- Báo cáo Management Review hàng quý phải **gom tay** từ nhiều file Excel.

*(Khảo sát cụ thể tại BV pilot — BA bổ sung trong sprint kế tiếp.)*

### I.1 — Pitch (To-Be)

IMM-10 biến hậu kiểm thành **vòng lặp khép kín có hệ thống**: mọi cảnh báo an toàn (vendor / regulator / nội bộ) được mở thành **Compliance Case**, hệ thống tự định danh phạm vi (asset / model / lot / serial), bulk-create Work Order recall, đếm ngược timer disclosure 48h, và đóng case khi 100% asset đã xử lý + báo cáo regulatory đã phát hành. CAPA xuyên module được **tracker tập trung** — Tổ QLCL nhìn 1 dashboard biết: bao nhiêu CAPA mở, quá hạn, hiệu quả ra sao.

### I.2 — Vị trí trong Lifecycle

| Lifecycle phase (WHO HTM) | Vai trò của IMM-10 |
|---|---|
| Operation | Thu nhận tín hiệu hậu kiểm liên tục từ IMM-09/11/12 |
| Maintenance | Trigger CAPA / recall WO khi cần |
| End-of-life | Cung cấp evidence khi quyết định decommission do safety (gate cho IMM-13/14) |

Khối kiến trúc: **C. KHỐI 3 — Vận hành**. Đợt: **3**.

### I.3 — Stakeholders

| Actor | Trách nhiệm chính | Ghi chú |
|---|---|---|
| Tổ HC-QLCL & Risk | Chủ trì Compliance Case, mở CAPA tracker, báo cáo Management Review | Owner module |
| PTP Khối 2 | Phê duyệt phạm vi recall trong nội viện, điều phối Workshop | |
| Pháp chế / Văn thư | Soạn + gửi công văn disclosure Bộ Y tế trong 48h | Phối hợp |
| BGĐ | Ký công văn đối ngoại; phê duyệt waive | Approver |
| Workshop / Nhóm TBYT | Thực thi action (replace / quarantine / update software) | Thực thi |
| Mạng lưới TBYT nội viện | Stand-down asset tại khoa, xác nhận hoàn tất | Field |
| Vendor / OEM | Cung cấp danh sách lot/serial, phối hợp kỹ thuật | External |
| Cơ quan QLNN | Nhận disclosure, ban hành chỉ đạo | External |

(Trích từ `Ho_so_kien_truc_IMMIS.md` line 265–272 — vai trò Tổ HC-QLCL & Risk: IMM-05, 06, **10**, 16, 17.)

### I.4 — Scope

**In scope:**
- Quản lý Compliance Case (Recall / FSCA / PMS Signal).
- Tự định danh phạm vi từ master data (`AC Asset`, `IMM Device Model`, lot/serial).
- Bulk-create Work Order type Recall và đẩy sang IMM-08 (PM) hoặc IMM-09 (Repair) tùy action.
- Disclosure timer 48h (NĐ98/2021).
- CAPA Action Tracker — view tổng hợp xuyên module.
- Compliance dashboard hậu kiểm.

**Out of scope:**
- Định nghĩa Compliance Rule chung — thuộc [IMM-16](../imm-16/README.md).
- Internal Audit cycle — thuộc IMM-16.
- Quản lý hồ sơ pháp lý cấp phép — thuộc [IMM-05](../imm-05/README.md).
- Calibration fail xử lý kỹ thuật — thuộc [IMM-11](../imm-11/README.md) (IMM-10 chỉ subscribe tín hiệu).

### I.5 — KPI

| KPI | Mô tả | Baseline | Target |
|---|---|---|---|
| Disclosure on-time rate | % case disclosure tới Bộ Y tế trong 48h | *(Cần khảo sát baseline)* | ≥ 95% |
| Recall completion time | Median ngày từ open case → 100% asset xử lý | *(Cần khảo sát baseline)* | ≤ 30 ngày |
| CAPA on-time closure | % CAPA đóng đúng deadline | *(Cần khảo sát baseline)* | ≥ 90% |
| Recall scope accuracy | Sai sót sót/dư trong affected_assets | *(Cần khảo sát baseline)* | < 2% |
| Effectiveness check pass | % CAPA pass effectiveness check 30/60/90 ngày | *(Cần khảo sát baseline)* | ≥ 85% |

### I.6 — Compliance

| Quy định | Yêu cầu áp lên module | Doc tham chiếu |
|---|---|---|
| NĐ98/2021/NĐ-CP | Báo cáo sự cố trong 48h tới Bộ Y tế; lưu trữ hồ sơ post-market ≥ 5 năm | `../gmdn/Quyết định 3107_QĐ-BYT.md` |
| QĐ 69/QĐ-BYT | Phân loại thiết bị A/B/C/D — recall ưu tiên class C/D | `../gmdn/Quyết định 69_QĐ-BYT.md` |
| QĐ 847/QĐ-BYT | Mã GMDN / nomenclature — định danh phạm vi recall theo mã | `../gmdn/Quyết định 847_QĐ-BYT.md` |
| ISO 13485 §8.2.1 | Customer feedback / complaint handling | *(Tham chiếu hệ ISO của bệnh viện)* |
| ISO 13485 §8.5.2 | Corrective action — gắn CAPA chain | `../ba/Phase_05_QMS_Governance_Design/03_CAPA_Workflow_Spec/CAPA_Workflow_Spec.md` |
| ISO 14971 | Risk management cho medical device — đánh giá residual risk khi recall | *(Tham chiếu hệ ISO của bệnh viện)* |

### I.7 — Risk

| Risk | Impact | Mitigation |
|---|---|---|
| Disclosure 48h breach | Vi phạm NĐ98 | Timer + alert tự động + escalation tới BGĐ |
| Sót affected asset trong scope | Bệnh nhân tiếp tục dùng thiết bị lỗi | Định danh đa lớp (model + lot + serial + range), reconcile với lịch sử điều chuyển IMM-13 |
| CAPA "rơi" không đóng | Lặp lại sự cố | Tracker với SLA + alert + Management Review hàng quý |
| Vendor không phản hồi danh sách lot | Không xác định scope | Workflow vendor liaison + escalation |
| Effectiveness check không thực hiện | Không biết action có hiệu quả | Scheduler tự nhắc 30/60/90 ngày sau close |

*(Các risk khác BA bổ sung trong sprint kế tiếp.)*

### I.8 — Roadmap

| Giai đoạn | Phạm vi | Điều kiện |
|---|---|---|
| Wave 3 — Sprint 1 | Compliance Case core + Disclosure timer | IMM-16 đã ship Compliance Rule Engine |
| Wave 3 — Sprint 2 | Bulk Recall Work Order + scope finder | IMM-04, IMM-08, IMM-09 stable |
| Wave 3 — Sprint 3 | CAPA Action Tracker + dashboard | IMM-12 CAPA chain ổn định |
| Wave 3 — Sprint 4 | Effectiveness check + Management Review feed | IMM-16 Management Review live |

(Tham chiếu Architecture line 278 — Đợt 3 yêu cầu data lineage + chất lượng dữ liệu + cơ chế management review.)

---

## II. BPMN

### II.1 — As-Is (truyền thống)

```
Vendor email recall → Văn thư BV → in giấy → chuyển VTTBYT
   → tra Excel master → list asset → email khoa → Excel tracker
   → Pháp chế soạn công văn (thường > 48h) → gửi BYT
   → khoa báo lại Excel khi xong → tổng hợp tay tháng/quý
```

Vấn đề: rời rạc, không có timer, dễ sót, không reproducible.

### II.2 — To-Be (IMM-10)

```
[Trigger: vendor / regulator / internal signal]
   ↓
[1] Open Compliance Case (Recall / FSCA / PMS)
       - severity, source, scope_criteria, action_required
   ↓
[2] Auto-find scope: query AC Asset by (model, lot_range, serial_range, mfg_date)
       - sinh affected_assets child table
   ↓
[3] Disclosure timer start (48h) — chỉ với recall regulatory-grade
   ↓
[4] Notify pháp chế → soạn công văn (template) → gửi BYT
       - log disclosure_log
   ↓
[5] Notify nội bộ: BGĐ, Trưởng khoa, Workshop
       - bulk stand-down (workflow_state asset → "Standby")
   ↓
[6] Bulk-create WO Recall (1 WO / asset)
       - đẩy vào IMM-08 (PM type=Recall) hoặc IMM-09 (Repair) tuỳ action
   ↓
[7] Track completion %  (tự cập nhật khi WO close)
   ↓
[8] Verify all assets resolved → đóng case
   ↓
[9] CAPA preventive (rà soát tiếp nhận, đào tạo, contract)
       → mở CAPA Record, link case
   ↓
[10] Effectiveness check 30/60/90 ngày sau close
   ↓
[11] Management Review entry tự sinh sang IMM-16
```

(Process tham chiếu `../ba/Phase_05_QMS_Governance_Design/05_Recall_FSCA_Workflow/Recall_FSCA_Workflow.md` §3 — đã được Việt hoá cho ngữ cảnh BV.)

---

## III. Use Case

### III.1 — Actor list

- **U1 — Compliance Officer (Tổ HC-QLCL):** primary actor.
- **U2 — Workshop Lead:** thực thi recall action.
- **U3 — Pháp chế:** disclosure regulator.
- **U4 — Trưởng khoa:** xác nhận stand-down tại khoa.
- **U5 — BGĐ:** phê duyệt waive / phê duyệt close.
- **U6 — Vendor (external):** cung cấp lot list, hỗ trợ kỹ thuật.
- **S1 — System scheduler:** nhắc disclosure timer, effectiveness check.
- **S2 — IMM-16 engine:** đẩy compliance finding sang IMM-10 nếu liên quan post-market.

### III.2 — UC table

| UC ID | Tên | Primary actor |
|---|---|---|
| UC-10-01 | Mở Compliance Case từ vendor recall | U1 |
| UC-10-02 | Mở Compliance Case từ FSCA regulator | U1 |
| UC-10-03 | Mở Compliance Case từ tín hiệu PMS nội bộ (chronic failure) | U1 / S2 |
| UC-10-04 | Định danh phạm vi (auto scope) | U1 |
| UC-10-05 | Disclosure tới Bộ Y tế trong 48h | U3 |
| UC-10-06 | Bulk-create Work Order Recall | U1 |
| UC-10-07 | Stand-down asset tại khoa | U4 |
| UC-10-08 | Đóng Compliance Case | U1 + U5 |
| UC-10-09 | Theo dõi CAPA tracker xuyên module | U1 |
| UC-10-10 | Effectiveness check 30/60/90 ngày | S1 + U1 |
| UC-10-11 | Sinh Management Review entry | U1 → IMM-16 |
| UC-10-12 | View Compliance dashboard | U1 / BGĐ / PTP Khối 2 |

### III.3 — UC detail (tiêu biểu)

#### UC-10-04 — Định danh phạm vi

- **Actor:** Compliance Officer
- **Pre-condition:** Compliance Case đã ở state `Scope Identification`; có ít nhất 1 trong (model, lot_range, serial_range, mfg_date_range).
- **Main flow:**
  1. Officer nhập tiêu chí scope.
  2. Service `imm10.find_scope(case)` query `AC Asset` theo tiêu chí + lịch sử điều chuyển từ `Asset Transfer`.
  3. Hệ thống trả danh sách asset → fill `affected_assets` child table.
  4. Officer review — có thể manual add/remove (audit log).
  5. Submit → state chuyển sang `Disclosure Pending` (nếu regulatory) hoặc `Action Pending`.
- **Alt flow (sót lịch sử):** asset đã decommission (IMM-14) — vẫn liệt kê với cờ `historical=true` để báo cáo.
- **Post-condition:** scope đóng băng (immutable sau submit); thay đổi phải mở case con.

*(Các UC còn lại — BA bổ sung trong sprint kế tiếp.)*

---

## IV. Functional / Business Rules

### IV.1 — User stories

- **US-10-01:** Là Compliance Officer, tôi muốn mở Compliance Case từ email vendor để hệ thống ghi vết và tự đếm 48h.
- **US-10-02:** Là Compliance Officer, tôi muốn auto-find affected assets để không phải tra Excel tay.
- **US-10-03:** Là Pháp chế, tôi muốn template công văn disclosure tự fill thông tin case.
- **US-10-04:** Là Workshop Lead, tôi muốn nhận bulk Work Order Recall với danh sách asset rõ ràng.
- **US-10-05:** Là BGĐ, tôi muốn dashboard 1 trang biết: recall đang xử lý, % hoàn thành, CAPA quá hạn.
- **US-10-06:** Là Compliance Officer, tôi muốn được nhắc effectiveness check tự động 30/60/90 ngày sau case close.

### IV.2 — Business Rules

- **BR-10-01:** Compliance Case `severity=Critical` PHẢI có disclosure_required=true và timer 48h tự kích hoạt khi state → `Disclosure Pending`.
- **BR-10-02:** Không submit case nếu `affected_assets` rỗng và `scope_criteria` non-empty (force re-run scope finder).
- **BR-10-03:** Bulk WO chỉ tạo khi case state = `Action Pending` và đã có vendor confirm scope.
- **BR-10-04:** Đóng case yêu cầu: 100% affected assets có WO state = `Closed` HOẶC được đánh dấu `waived` (cần BGĐ approval).
- **BR-10-05:** Disclosure timer breach → escalation tự động: notify BGĐ + create finding sang IMM-16 (compliance NC).
- **BR-10-06:** CAPA preventive bắt buộc cho case `severity ≥ High`; case không đóng được nếu CAPA chưa `In Progress`.
- **BR-10-07:** Effectiveness check 30/60/90 ngày — scheduler tự tạo task; không thực hiện trong 14 ngày → flag quá hạn lên dashboard.
- **BR-10-08:** Mỗi action trên Compliance Case ghi vào `IMM Audit Trail` (hash chain SHA-256).

### IV.3 — Validation Rules

- **VR-10-01:** `disclosure_due_at = recall_confirmed_at + 48h` (UTC, không tính ngày lễ — theo NĐ98).
- **VR-10-02:** `case_no` autoname format `CC-{YYYY}-{####}` *(Naming series cụ thể — Sprint Wave 3.)*
- **VR-10-03:** `severity` enum: `Low`, `Medium`, `High`, `Critical`.
- **VR-10-04:** `case_type` enum: `Recall`, `FSCA`, `PMS Signal`.
- **VR-10-05:** Source phải có ít nhất 1 ref hợp lệ: `vendor_notice_no`, `regulator_doc_no`, hoặc `internal_signal_ref` (link IMM-09/11/12).

---

## V. NFR

| Nhóm | Yêu cầu | Mục tiêu |
|---|---|---|
| Performance | Auto-scope query trên 100k asset | < 5s |
| Performance | Bulk-create 100 WO | < 30s (async job) |
| Reliability | Disclosure timer accuracy | sai số < 1 phút |
| Auditability | Mọi action ghi `IMM Audit Trail`; verify hash chain pass | 100% |
| Security | Compliance Case chỉ Tổ HC-QLCL + BGĐ + PTP Khối 2 đọc; vendor không thấy case khác | Permission gate (refer CONVENTIONS §5) |
| Usability | Officer mở case + run scope < 5 phút | UAT pass |
| Compliance | Disclosure on-time ≥ 95% | KPI monitoring |
| Data retention | Case + audit trail giữ ≥ 5 năm (NĐ98) | Backup policy |

---

*Cập nhật: 2026-05-10. Trạng thái: planning — chờ BE scaffold Sprint Wave 3.*


---

# Phần P1-E8 — Thu hồi TBYT đến từng thiết bị (G7-05) · bổ sung 14/12/2026

| Mục | Giá trị |
|---|---|
| Epic | **E8** — Thu hồi TBYT đến từng thiết bị (tài liệu COO 14/12/2026 §9) |
| Mã yêu cầu | **G7-05** |
| Đợt | **Đợt 2**, 01–02/2027 (PLAN §3). IMM-10 chuyển từ PLANNED sang LIVE cho phần thu hồi |
| Nguồn | NĐ 98/2021 Đ33–Đ39 (theo dõi sau bán hàng, sự cố, thu hồi); WHO *Medical device inventory and maintenance* (2025) §6.4 (W-IMM25); W-CMMS §3; UDI tách DI/PI (W-Inventory 2025) — theo trích dẫn COO §9.1 |
| Trạng thái | **Đã code 15/12/2026** (BE + FE; xem 04/05/06 §P1-E8). Điểm mở ở §P1-E8.11 đã chốt 15/12/2026 |
| Quan hệ với Phần I–V file này | Phần I–V (2026-05) thiết kế `IMM Compliance Case` cho cả Recall/FSCA/PMS. E8 làm thu hồi trên DocType **đã có** `IMM Recall Notice`. Cách hai thiết kế sống chung: ADR-IMM10-01 |

## P1-E8.1 Mục tiêu

- Khi có thông báo thu hồi hoặc cảnh báo an toàn (FSN) từ nhà sản xuất, chủ sở hữu số lưu hành, Bộ Y tế hay cơ quan nước ngoài, hệ thống phải **xác định được từng thiết bị bị ảnh hưởng** (theo model, số serial, lô, khoảng ngày sản xuất, phiên bản phần mềm), giao việc xử lý, theo dõi đến khi đóng và lưu bằng chứng.
- Hiện `IMM Recall Notice` chỉ dừng ở mức model (`device_model`, `scope_note` chữ tự do): chưa có danh sách thiết bị bị ảnh hưởng, chưa có việc cho từng thiết bị, chưa chặn sử dụng (COO §9.1).

## P1-E8.2 Tác nhân

Theo D3 (role theo miền, persona là Role Profile). Cặp role mới **`Recall Manager` / `Recall User`** (PLAN D3).

| Persona (COO §9.2) | Thực thi | Việc làm |
|---|---|---|
| Kỹ sư thiết bị (Biomed Engineer) | Role Profile "Kỹ sư thiết bị" → `Recall User` | Nhập thông báo, chạy đối chiếu, thực hiện hành động trên từng thiết bị |
| Trưởng phòng VT-TTBYT (HTM Manager) | Role Profile "Trưởng phòng VT-TTBYT" → `Recall Manager` | Duyệt phạm vi, quyết định ngừng sử dụng, đóng thông báo |
| Trưởng khoa | Role Profile "Trưởng khoa lâm sàng" **+ `Recall User`**, chỉ ghi dòng của khoa mình (OQ-E8-03) | Nhận thông báo, xác nhận đã cách ly hoặc đã nhận lại thiết bị |
| Nhà cung cấp | `Vendor Engineer` (đã có, cô lập theo nhà cung cấp ở `permissions.py:46,90`) | Cập nhật việc khắc phục tại chỗ (thay linh kiện, cập nhật phần mềm) |
| Hệ thống | scheduler | Nhắc quá hạn, nhắc hạn báo cáo |

## P1-E8.3 Dữ liệu

**a) Mở rộng `IMM Recall Notice`** (nguyên văn COO §9.3a)

| Fieldname | Kiểu | Ghi chú |
|---|---|---|
| `source` | Select | Thêm `Chủ sở hữu số lưu hành`, `Cơ quan quản lý nước ngoài` vào danh sách hiện có |
| `notice_type` | Select | `Thu hồi`, `Cảnh báo an toàn (FSN)`, `Khắc phục tại chỗ`, `Tạm ngừng sử dụng` |
| `recall_level` | Select | Mức độ theo văn bản thu hồi: `Cấp 1 - Nguy cơ nghiêm trọng` / `Cấp 2 - Nguy cơ trung bình` / `Cấp 3 - Nguy cơ thấp` / `Khác` (SSoT `services/shared/constants.py::RecallLevel`; #23 2026-12-16 đổi từ Data, patch `v3_3/006_e8_recall_level_select` quy giá trị cũ, văn bản không nhận ra ⇒ `Khác` + nguyên văn nối vào `scope_note`). Giữ `severity` Class I–III hiện có cho nguồn nước ngoài |
| `byt_decision_no`, `byt_decision_file` | Data / Attach | Văn bản của Bộ Y tế nếu có |
| `affected_models` | Table: `device_model`, `udi_di` | Cho phép nhiều model |
| `serial_list` | Long Text / Attach CSV | Danh sách serial bị ảnh hưởng |
| `lot_list` | Small Text |  |
| `mfg_date_from`, `mfg_date_to` | Date |  |
| `software_versions` | Small Text |  |
| `required_action` | Select | `Ngừng sử dụng và trả lại`, `Cách ly chờ khắc phục`, `Khắc phục tại chỗ`, `Tiếp tục sử dụng có lưu ý`, `Kiểm tra và báo cáo` |
| `action_deadline` | Date |  |
| `match_run_on`, `matched_count`, `closed_count` | Datetime / Int, Read Only |  |
| `report_due_date`, `report_file` | Date / Attach | Báo cáo kết quả gửi chủ sở hữu số lưu hành hoặc cơ quan quản lý |

**b) DocType mới `IMM Recall Asset Action`** — một dòng cho mỗi thiết bị bị ảnh hưởng (nguyên văn COO §9.3b)

| Fieldname | Kiểu | Ghi chú |
|---|---|---|
| `recall_notice` | Link `IMM Recall Notice` |  |
| `asset` | Link `AC Asset` |  |
| `match_basis` | Select | `Serial`, `Lô`, `Khoảng ngày sản xuất`, `Phiên bản phần mềm`, `Model (chưa đủ dữ liệu xác định)`, `Thêm tay` |
| `department`, `location` | Read Only | Lấy từ tài sản lúc đối chiếu |
| `action_status` | Select | `Chờ xử lý`, `Đã cách ly`, `Đang khắc phục`, `Đã khắc phục`, `Đã trả lại`, `Không bị ảnh hưởng (đã kiểm tra)` |
| `action_taken`, `performed_by`, `performed_on` | Small Text / Link User / Date |  |
| `evidence` | Attach | Biên bản, ảnh, phiếu dịch vụ |
| `linked_repair` | Link `Asset Repair` | Khi khắc phục tại chỗ |
| `patient_impact_reported` | Check | Nếu có, liên kết `Incident Report` |

**c) `AC Asset`:** thêm cờ Read Only `open_recall` (Check) và `recall_block_use` (Check).

**d) Dữ liệu định danh để đối chiếu** (COO §9.4 quy tắc 7): số serial, lô, ngày sản xuất, phiên bản phần mềm trên `AC Asset` và `Asset Commissioning` (chi tiết ở 04 §P1-E8.1).

## P1-E8.4 Quy tắc nghiệp vụ

| Mã | Quy tắc (giữ ý nguyên văn COO §9.4–§9.6) | Nguồn |
|---|---|---|
| **BR-10-09** | Nút **"Đối chiếu thiết bị"** chạy `assetcore.services.recall.match_assets(notice)`: lọc `AC Asset` theo model trong `affected_models`, rồi theo serial, lô, khoảng ngày sản xuất, phiên bản phần mềm nếu có nhập. Mỗi tài sản khớp tạo một dòng `IMM Recall Asset Action` với `match_basis` là tiêu chí cụ thể nhất đã khớp. | COO §9.4.1 |
| **BR-10-10** | Thiết bị chỉ khớp theo model (thiếu dữ liệu serial hay ngày sản xuất) vẫn được tạo dòng với `match_basis = Model (chưa đủ dữ liệu xác định)` để kỹ sư kiểm tra tay. | COO §9.4.1 |
| **BR-10-11** | Đối chiếu gồm cả thiết bị đặt, mượn (E6) và thiết bị đang `Under Repair`, `Out of Service`; bỏ qua `Decommissioned`. Chạy lại không tạo dòng trùng (khoá duy nhất `recall_notice` + `asset`). | COO §9.4.2 |
| **BR-10-12** | `required_action` là `Ngừng sử dụng và trả lại` hoặc `Cách ly chờ khắc phục`: khi thông báo chuyển `Active`, mọi thiết bị trong danh sách có `recall_block_use = 1`, chuyển `lifecycle_status = Out of Service` với lý do "Thu hồi" và ghi `Asset Lifecycle Event`. | COO §9.4.3; §10.1.1–2 |
| **BR-10-13** | Thiết bị bị khoá vì thu hồi chỉ được trở lại `Active` khi dòng của nó là `Đã khắc phục` hoặc `Không bị ảnh hưởng (đã kiểm tra)` **và** có `evidence`. Mở khoá chỉ gỡ lý do "Thu hồi"; nếu thiết bị còn bị khoá bởi nguồn khác (kiểm định E2, hỏng) thì vẫn `Out of Service`. | COO §9.4.3; PLAN §1.3.3 |
| **BR-10-14** | Thiết bị trả lại theo thu hồi: tạo `Asset Transfer` loại `Return`; nếu là tài sản công thì sau đó phải đi theo E4 (xử lý tài sản), **không** xoá khỏi sổ chỉ vì đã trả. | COO §9.4.4 |
| **BR-10-15** | Khi tạo `AC Asset` mới hoặc nghiệm thu (`Asset Commissioning`) một thiết bị khớp với thông báo thu hồi đang `Active`, hệ thống cảnh báo và tự thêm dòng `IMM Recall Asset Action`. | COO §9.4.5 |
| **BR-10-16** | Không cho đóng thông báo (`Closed`) khi còn dòng ở `Chờ xử lý`, `Đã cách ly` hoặc `Đang khắc phục`. | COO §9.4.6 |
| **BR-10-17** | Số serial, lô, ngày sản xuất, phiên bản phần mềm là dữ liệu **bắt buộc** khi nghiệm thu thiết bị loại C, D (BR-05-26), vì không có chúng thì không đối chiếu thu hồi chính xác được. | COO §9.4.7 |
| **BR-10-18** | Khi chuyển `Active`: gửi thông báo cho trưởng khoa có thiết bị bị ảnh hưởng, kèm danh sách và việc phải làm. Hằng ngày: nhắc dòng còn mở quá `action_deadline`; nhắc Recall Manager trước `report_due_date` 3 ngày. | COO §9.6 |
| **BR-10-19** | Thêm `IMM Compliance Rule` mã `RECALL-001` (category `Safety`): tỷ lệ dòng thu hồi được xử lý đúng hạn. | COO §9.6 |
| **BR-10-20** | Mọi chuyển trạng thái thông báo và dòng xử lý ghi `IMM Audit Trail`. Khoá và mở khoá thiết bị ghi `Asset Lifecycle Event` loại `Recall Blocked` / `Recall Cleared` (2 loại mới trong COO §10.1.4). | COO §0, §10.1.4 |
| **BR-10-21** | Nhánh `Not Applicable`: bệnh viện không có thiết bị bị ảnh hưởng; vẫn lưu bằng chứng đã kiểm tra (kết quả đối chiếu = 0 dòng, người kiểm, thời điểm). | COO §9.5 |
| **BR-10-22** | `patient_impact_reported = 1` bắt buộc có liên kết `Incident Report`. | COO §9.3b |
| **BR-10-23** | `action_status = Đang khắc phục` với `required_action = Khắc phục tại chỗ` → có `linked_repair` (tạo `Asset Repair` từ dòng). | COO §9.3b |
| **BR-10-24** | `required_action` là `Tạm ngừng sử dụng`, `Khắc phục tại chỗ`, `Tiếp tục sử dụng có lưu ý` hoặc `Kiểm tra và báo cáo`: **không** khoá tự động. Recall Manager có thể khoá tay từng dòng (cùng cơ chế BR-10-12, ghi `Recall Blocked`). | OQ-E8-09 |
| **BR-10-25** | Chuyển `Closed` bắt buộc `report_file` khi `report_due_date` có giá trị (nguồn Bộ Y tế hoặc chủ sở hữu số lưu hành có yêu cầu báo cáo). | OQ-E8-05 |
| **BR-10-26** | Serial trong `serial_list` không khớp tài sản nào trong sổ được liệt kê ở báo cáo kết quả dưới mục "Serial không tìm thấy trong sổ"; không tạo dòng `IMM Recall Asset Action`. | OQ-E8-10 |
| **BR-10-27** | `udi_code` trên `AC Asset` chỉ chứa UDI của nhà sản xuất; tách `udi_di`, `udi_pi`; mã QR nội bộ để ở trường riêng. Phiên bản phần mềm hiện hành lưu ở `AC Asset.software_version`, `Firmware Change Request` chuyển `Deployed` ghi đè giá trị này. | OQ-E8-06, OQ-E8-08 |
| **BR-10-28** | API mobile `check_asset_recall` chỉ báo `has_recall` khi tài sản có dòng xử lý **mở** của chính nó, hoặc có thông báo `Active` theo model **chưa** chạy đối chiếu. Máy đã đối chiếu mà không khớp → không cảnh báo. | OQ-E8-07 |

## P1-E8.5 Workflow `IMM Recall Notice`

Nguyên văn COO §9.5: Draft → Under Review (HTM Manager duyệt phạm vi) → Active (đã đối chiếu và gửi thông báo) → Reporting (mọi dòng đã xử lý, đang lập báo cáo) → Closed. Nhánh: Under Review → Not Applicable (bệnh viện không có thiết bị bị ảnh hưởng, vẫn lưu bằng chứng đã kiểm tra).

```mermaid
stateDiagram-v2
    [*] --> Draft: Recall User nhập thông báo
    Draft --> UnderReview: Gửi duyệt phạm vi (đã chạy đối chiếu)
    UnderReview --> Draft: Trả lại (Recall Manager)
    UnderReview --> Active: Duyệt phạm vi — khoá thiết bị BR-10-12, gửi thông báo BR-10-18
    UnderReview --> NotApplicable: 0 thiết bị bị ảnh hưởng (BR-10-21)
    Active --> Reporting: Mọi dòng đã xử lý (BR-10-16)
    Reporting --> Closed: Có report_file khi report_due_date có giá trị (BR-10-25)
    NotApplicable --> [*]
    Closed --> [*]
```

Trạng thái dòng `IMM Recall Asset Action` (`action_status`): `Chờ xử lý` → `Đã cách ly` → `Đang khắc phục` → `Đã khắc phục`; hoặc → `Đã trả lại`; hoặc → `Không bị ảnh hưởng (đã kiểm tra)`. Ba trạng thái cuối là trạng thái đóng.

## P1-E8.6 Use case bổ sung

| UC | Tên | Actor chính |
|---|---|---|
| UC-10-13 | Nhập thông báo thu hồi / FSN (nhiều model, serial CSV) | Kỹ sư thiết bị |
| UC-10-14 | Đối chiếu thiết bị (BR-10-09/10/11) | Kỹ sư thiết bị |
| UC-10-15 | Duyệt phạm vi, kích hoạt thông báo, khoá thiết bị | Trưởng phòng VT-TTBYT |
| UC-10-16 | Xác nhận cách ly / nhận lại thiết bị tại khoa | Trưởng khoa |
| UC-10-17 | Khắc phục tại chỗ, đính kèm bằng chứng | Vendor Engineer / Kỹ sư |
| UC-10-18 | Trả thiết bị theo thu hồi (`Asset Transfer` Return) | Kỹ sư thiết bị |
| UC-10-19 | Lập báo cáo kết quả, đóng thông báo | Trưởng phòng VT-TTBYT |
| UC-10-20 | Cảnh báo khi nghiệm thu / tạo tài sản khớp thu hồi đang Active (BR-10-15) | Hệ thống |

## P1-E8.7 Báo cáo và mẫu in (COO §9.7)

- "Danh sách thiết bị bị ảnh hưởng" theo thông báo, theo khoa (print format để gửi khoa).
- "Báo cáo kết quả thực hiện thu hồi": số thiết bị bị ảnh hưởng, đã cách ly, đã khắc phục, đã trả lại, thời gian xử lý; dùng gửi chủ sở hữu số lưu hành hoặc Sở Y tế, Bộ Y tế khi được yêu cầu.
- "Thông báo thu hồi đang mở" trên dashboard của Trưởng phòng VT-TTBYT.

## P1-E8.8 Phụ thuộc chéo

| Phụ thuộc | Vì sao | Trạng thái |
|---|---|---|
| Đợt 0 — `out_of_service_reason` / mô hình khoá nhiều nguồn | BR-10-12/13 mở khoá đúng nguồn | Chưa có (PLAN §1.3.3) |
| Đợt 0 — 8 loại sự kiện mới (`Recall Blocked`, `Recall Cleared`…) | BR-10-20 | Chưa có (`asset_lifecycle_event.json`: 30 loại) |
| Đợt 0 — chuỗi băm audit có khoá dòng | Đối chiếu hàng loạt ghi nhiều audit cùng lúc | Chưa có (PLAN §1.3.1) |
| Đợt 0 — T17 gộp trạng thái `AC Asset` về `lifecycle_status` | Khoá dùng chỉ đổi `lifecycle_status` (COO §10.1.1) | Chưa có |
| E1 — `byt_device_class` | BR-10-17 bắt buộc dữ liệu với loại C, D | Đợt 1 |
| E6b — `ownership` thiết bị đặt/mượn | BR-10-11 gồm thiết bị đặt, mượn | Cùng Đợt 2 |
| IMM-16 — evaluator Compliance Rule | BR-10-19 cần filter theo trường (PLAN §1.3.2: `imm16.py:917` chỉ `count(doctype)`) | Chưa sửa |
| IMM-04 — `Asset Commissioning` | BR-10-15, BR-10-17 thêm validate | Spec IMM-04 cần cập nhật (ngoài phạm vi phiên này) |

## P1-E8.9 ADR

### ADR-IMM10-01: E8 làm trên `IMM Recall Notice` sẵn có; `IMM Compliance Case` giữ ở roadmap
- **Status**: Accepted (USER chốt OQ-E8-01 ngày 15/12/2026)
- **Date**: 2026-12-14
- **Context**: Phần I–V file này (2026-05) thiết kế `IMM Compliance Case` (chưa code) gộp Recall/FSCA/PMS. Code đã có `IMM Recall Notice` và API mobile `check_asset_recall` (`api/imm10.py:47`, `services/imm10.py:55`) đọc nó. Tài liệu COO §9 và PLAN chọn mở rộng `IMM Recall Notice`.
- **Decision**: Thu hồi/FSN đi trên `IMM Recall Notice` + `IMM Recall Asset Action`. `IMM Compliance Case` thu hẹp còn tín hiệu PMS nội bộ và CAPA tracker, vẫn ở roadmap Đợt 3. BR-10-01…08 áp cho Compliance Case; BR-10-09…23 áp cho thu hồi.
- **Alternatives**: Dựng `IMM Compliance Case` cho thu hồi — loại vì phải bỏ DocType và API mobile đang chạy, và chặn trên IMM-16 chưa sẵn sàng.
- **Consequences**: `IMM Affected Asset` (bảng con dự kiến ở 04 Phần I) bị thay bằng `IMM Recall Asset Action` (DocType riêng). Khi làm Compliance Case sau này, nó liên kết tới Recall Notice thay vì sao chép phạm vi.

### ADR-IMM10-02: `IMM Recall Asset Action` là DocType riêng, không phải bảng con
- **Status**: Accepted (15/12/2026)
- **Date**: 2026-12-14
- **Context**: Mỗi dòng có trạng thái riêng, bằng chứng, người làm khác nhau (kỹ sư, trưởng khoa, vendor), quyền theo khoa và theo nhà cung cấp. Một thông báo có thể có hàng trăm thiết bị.
- **Decision**: DocType riêng có Link `recall_notice`, khoá duy nhất (`recall_notice`, `asset`).
- **Alternatives**: Bảng con — loại vì không phân quyền theo dòng được, và nhiều người sửa cùng lúc sẽ ghi đè cả tài liệu cha.
- **Consequences**: `matched_count`, `closed_count` trên thông báo là số tổng hợp, cập nhật khi dòng đổi trạng thái.

### ADR-IMM10-03: Trạng thái thông báo do Workflow điều khiển trên `workflow_state`; `status` cũ thành trường tổng hợp
- **Status**: Accepted (USER chốt OQ-E8-02 ngày 15/12/2026)
- **Date**: 2026-12-14
- **Context**: `status` hiện là Select `Active/Closed`, API mobile lọc `status = "Active"` (contract đã đóng băng theo controller `imm_recall_notice.py:6-8`). ADR-CORE-01: workflow là nguồn sự thật.
- **Decision**: Thêm `workflow_state` 6 trạng thái do Workflow điều khiển. `status` Read Only, options `Draft` / `Active` / `Closed`, suy ra: `Draft` khi `workflow_state` ∈ {Draft, Under Review}; `Active` khi ∈ {Active, Reporting}; `Closed` khi ∈ {Closed, Not Applicable}. API mobile giữ nguyên shape.
- **Alternatives**: Mở rộng thẳng Select `status` thành 6 giá trị — loại vì mobile hiểu sai `Under Review`/`Reporting`.
- **Consequences**: `check_asset_recall` phải đổi cách khớp sang dòng `IMM Recall Asset Action` của chính tài sản (G-E8-08), không đổi shape trả về.

## P1-E8.10 Gap so với code (`develop` @ a167a4c, đọc 14/12/2026)

| # | Hiện trạng | Evidence | Việc phải làm |
|---|---|---|---|
| G-E8-01 | `IMM Recall Notice` không submittable, không có Workflow, controller rỗng | `imm_recall_notice.json` (`is_submittable` 0); `imm_recall_notice.py:13-14` | Workflow 6 trạng thái + controller theo BR |
| G-E8-02 | Chỉ một `device_model` (reqd), `scope_note` chữ tự do | `imm_recall_notice.json` | Thêm `affected_models`, serial/lô/ngày SX/phần mềm |
| G-E8-03 | `source` thiếu 2 giá trị; chưa có `notice_type`, `recall_level`, `required_action` dạng Select (hiện `action_required` là Text), hạn xử lý, hạn báo cáo | `imm_recall_notice.json` | Thêm trường theo §P1-E8.3a; `action_required` cũ giữ làm mô tả chi tiết, **bỏ reqd** (OQ-E8-04) |
| G-E8-04 | DocPerm dùng role miền IMM-05 (`Document Manager/User`) | `imm_recall_notice.json` permissions | Chuyển sang `Recall Manager/User` (D3) + Auditor; quyền dòng cho trưởng khoa, vendor |
| G-E8-05 | Chưa có `IMM Recall Asset Action`, chưa có `services/recall.py` / `match_assets` | thư mục `doctype/`, `services/` | Tạo mới |
| G-E8-06 | `AC Asset` có `manufacturer_sn`, `udi_code`; **không có** lô, ngày sản xuất, phiên bản phần mềm, `open_recall`, `recall_block_use` | `ac_asset.json` | Thêm trường |
| G-E8-07 | `udi_code` khi mint lấy từ **mã QR nội bộ** (`internal_tag_qr`), không phải UDI của nhà sản xuất | `services/imm04.py:810` | Thêm `udi_di`, `udi_pi`, trường riêng cho mã QR nội bộ; `udi_code` chỉ chứa UDI nhà sản xuất; sửa mint ở `services/imm04.py:810` (BR-10-27) |
| G-E8-08 | `check_asset_recall` khớp **theo model** (cố ý "over-warn") | `services/imm10.py:55-91` | Đổi theo BR-10-28: dòng mở của chính tài sản + thông báo theo model chưa đối chiếu; giữ shape |
| G-E8-09 | `Asset Commissioning` chỉ có `vendor_serial_no`; không có lô, ngày SX, phần mềm; không validate theo loại | `asset_commissioning.json` | Thêm trường + BR-10-17 |
| G-E8-10 | Phiên bản phần mềm chỉ có ở `Firmware Change Request.version_after` | `firmware_change_request.json` | Thêm `AC Asset.software_version`; FCR `Deployed` ghi đè (BR-10-27) |
| G-E8-11 | Chưa có `out_of_service_reason`; lý do suy từ sự kiện gần nhất | PLAN §1.3.3 | Phụ thuộc Đợt 0 |
| G-E8-12 | `event_type` chưa có `Recall Blocked`, `Recall Cleared` | `asset_lifecycle_event.json` | Phụ thuộc Đợt 0 |
| G-E8-13 | Evaluator compliance chỉ đếm theo DocType | `services/imm16.py:917` | Sửa trước khi thêm `RECALL-001` |
| G-E8-14 | Không có màn SPA nào cho thu hồi; chỉ có API mobile đọc | `frontend/src/views/` (không có) | Màn danh sách, chi tiết, dòng xử lý (06 §P1-E8) |
| G-E8-15 | Chưa có print format nào trong app | PLAN §1.3.6 | 2 mẫu in §P1-E8.7 |
| G-E8-16 | `Asset Transfer.transfer_type` đã có `Return` | `asset_transfer.json` | Dùng lại (BR-10-14) |
| G-E8-17 | `Incident Report` có `asset` | `incident_report.json` | Dùng lại (BR-10-22) |

## P1-E8.11 Điểm mở — đã chốt 15/12/2026

**Quyết định đã chốt 15/12/2026** — USER trả lời "Chốt theo đề xuất" cho toàn bộ bảng dưới (chuyển qua phiên điều phối P1). Cột cuối là phương án đã chốt; mọi BR/gap/test trong module đã viết lại theo đó.

| Mã | Câu hỏi | Quyết định (chốt 15/12/2026 theo đề xuất BA) |
|---|---|---|
| OQ-E8-01 | Chấp nhận ADR-IMM10-01 (thu hồi trên Recall Notice, Compliance Case lùi roadmap)? | Chấp nhận |
| OQ-E8-02 | `status` cũ: giữ làm trường tổng hợp cho mobile (ADR-IMM10-03) hay mở rộng thành 6 giá trị? | Giữ tổng hợp |
| OQ-E8-03 | Trưởng khoa xác nhận cách ly bằng quyền gì? Role Profile "Trưởng khoa lâm sàng" hiện chỉ có `Corrective Manager/User` | Thêm `Recall User` vào profile "Trưởng khoa lâm sàng", giới hạn ghi theo khoa của người dùng. **Phụ thuộc:** role `Recall User` do gói S3 tạo — code E8 chờ S3 |
| OQ-E8-04 | Trường `action_required` (Text, reqd) hiện có: đổi thành mô tả chi tiết bên cạnh `required_action` (Select), hay bỏ? | Giữ làm mô tả chi tiết, bỏ reqd |
| OQ-E8-05 | Đóng thông báo có bắt buộc `report_file` không? Khi nào bắt buộc? | Bắt buộc khi `source` là Bộ Y tế hoặc chủ sở hữu số lưu hành có yêu cầu báo cáo (`report_due_date` có giá trị) |
| OQ-E8-06 | UDI: thêm `udi_di` + `udi_pi` (hoặc lô/serial/ngày SX như thành phần PI) và tách khỏi mã QR nội bộ? | Có. Mã QR nội bộ giữ ở trường riêng; `udi_code` chỉ chứa UDI nhà sản xuất |
| OQ-E8-07 | Mobile `check_asset_recall`: sau khi đối chiếu, máy **không** khớp serial có còn hiện cảnh báo theo model không? | Không. Chỉ hiện khi có dòng xử lý mở của chính máy, hoặc thông báo Active chưa đối chiếu |
| OQ-E8-08 | Phiên bản phần mềm hiện hành của thiết bị: thêm trường trên `AC Asset` (cập nhật khi FCR triển khai) hay suy từ FCR mới nhất? | Thêm trường `software_version` trên tài sản, FCR `Deployed` ghi đè |
| OQ-E8-09 | Thông báo `Tạm ngừng sử dụng` / `Khắc phục tại chỗ` có khoá thiết bị không? BR-10-12 chỉ nêu 2 loại hành động | Không khoá tự động; Recall Manager có thể khoá tay từng dòng |
| OQ-E8-10 | Thiết bị không có trong hệ thống nhưng có trong danh sách serial (đã thanh lý, chưa nhập) có cần ghi nhận không? | Ghi vào báo cáo kết quả dạng "serial không tìm thấy trong sổ", không tạo dòng |
