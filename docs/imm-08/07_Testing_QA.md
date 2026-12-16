# 07 — Kiểm thử & An ninh (Testing & QA & Security)

| Mục | Giá trị |
|---|---|
| Module | IMM-08 — Bảo trì Định kỳ (Preventive Maintenance) |
| Phạm vi | Per-module |
| Owner | QA Lead + Security Officer |
| Liên kết | 02 Analysis (US, BR, Activity, BPMN) · 03 Diagrams · 04 Backend · 05 API · 06 Frontend |

> **Mục đích**: Suy ra test case **có hệ thống** từ phân tích (file 02) bằng kỹ thuật black-box + white-box, không liệt kê tự phát. Bao gồm: phân tích đối tượng test → chọn kỹ thuật → viết test → traceability → UAT → security → code quality. Phần VI là gate go-live.

---

# Phần I — Test Analysis (Phân tích đối tượng test)

> Mục tiêu Phần I: trả lời 4 câu hỏi trước khi viết test case: **(1) test cái gì** (component inventory) **(2) suy ra từ đâu** (US/BR/Activity) **(3) ưu tiên cái nào** (risk) **(4) loại trừ cái nào** (out-of-scope).

## I.1. Component Inventory — Liệt kê phần mềm cần test

Toàn bộ artefact test được của module IMM-08. Mỗi dòng → ≥ 1 test class ở Phần III (→ 04 Backend §DocType/§Service · 05 API §Catalog · 06 Frontend §Components).

| # | Component | Loại | File / Tên | Test layer áp dụng |
|---|---|---|---|---|
| 1 | PM Work Order | DocType | `pm_work_order/pm_work_order.json` | Integration (lifecycle) |
| 2 | PM Schedule | DocType | `pm_schedule/pm_schedule.json` | Integration (lifecycle) |
| 3 | PM Checklist Template | DocType | `pm_checklist_template/pm_checklist_template.json` | Integration (versioning) |
| 4 | PM Task Log | DocType | `pm_task_log/pm_task_log.json` (`in_create=1`) | Integration (immutability) |
| 5 | PM Checklist Item / Result | Child DocType | `pm_checklist_item` · `pm_checklist_result` | Integration (clone từ template) |
| 6 | Workflow PM Work Order | Workflow | `workflow/imm_08_pm_workflow.json` (7 states, 13 transitions) | Integration (state transition) |
| 7 | Completion gate | Validator (controller) | `doctype/pm_work_order/pm_work_order.py::validate` → `services/imm08.py::validate_work_order` | Unit (Decision Table) |
| 8 | `validate_work_order` | Service validator | `services/imm08.py::validate_work_order` (BR-08-08/09/10/06/02) | Unit (BVA/EP/Decision Table) |
| 9 | `handle_work_order_submit` | Service function | `services/imm08.py::handle_work_order_submit` | Unit + Integration |
| 10 | `_create_cm_wo_from_failure` | Service function | `services/imm08.py::_create_cm_wo_from_failure` (BR-08-09) | Unit (cross-module → IMM-09) |
| 11 | `generate_pm_work_orders_from_schedule` | Scheduler job | `services/imm08.py::generate_pm_work_orders_from_schedule` | Unit + Cron simulation |
| 12 | `backfill_pm_schedules_for_due_assets` | Scheduler job | `services/imm08.py::backfill_pm_schedules_for_due_assets` | Unit + Cron simulation |
| 13 | `count_overdue_pm` | Service function | `services/imm08.py::count_overdue_pm` | Unit |
| 13a | `is_pm_overdue` (overdue SoT, BR-08-11) | Pure predicate | `services/imm08.py::is_pm_overdue` | Unit (BVA boundary) |
| 13b | `due_soon_filter` (due-soon window SoT, BR-08-12) | Pure filter builder | `services/imm08.py::due_soon_filter` | Unit + convergence (KPI==drill) |
| 14 | `update_pm_schedule_after_completion` | Service function | `services/imm08.py::update_pm_schedule_after_completion` (BR-08-03) | Unit (BVA date) |
| 15 | `assign_technician` / `submit_result` / `report_major_failure` / `reschedule` | Service function | `services/imm08.py` | API integration |
| 16 | `create_schedule` / `update_schedule` / `set_schedule_status` / `delete_schedule` | Service (CRUD) | `services/imm08.py` | API integration |
| 17 | `create_template` / `approve_template` / `version_template` / `apply_template_to_category_assets` | Service (template) | `services/imm08.py` | API integration |
| 18 | `create_pm_schedule_from_commissioning` | Lifecycle hook | `services/imm08.py::create_pm_schedule_from_commissioning` (IMM-04 → IMM-08) | Integration (audit chain) |
| 19 | API endpoints (23) | API endpoint | `api/imm08.py::*` | API integration |
| 20 | IMM Audit Trail | Lifecycle event | `hooks → lifecycle.log_audit_event` | Integration (audit chain) |
| 21 | PMDashboardView / PMCalendarView | FE view | `frontend/src/views/...` *(Cần khảo sát đường dẫn)* | E2E (Playwright) |

## I.2. Trace nguồn test — User Stories, Activity Flows, Business Rules

3 bảng dẫn từ artefact phân tích (file 02) sang test layer (→ 02 §Functional Specs · 02 §Business Rules · 02 §Activity Diagram per UC).

### I.2.a. Từ User Story
| US ID | Tiêu đề ngắn | Acceptance Criteria # | Test layer dự kiến |
|---|---|---|---|
| US-08-01 | Scheduler tự động tạo PM WO | AC1 (happy due), AC2 (idempotent) | Unit + Cron + UAT |
| US-08-02 | Submit PM Result (happy) | AC1, AC2 | Unit + API + UAT |
| US-08-03 | Major Failure → Asset Out of Service | AC1 (happy), AC2 (email khẩn) | Unit + API + UAT |
| US-08-04 | Check Overdue + escalation email | AC1 | Cron + UAT |
| US-08-06 | Phân công KTV + reschedule | AC1 | API + UAT |

### I.2.b. Từ Business Rule
| BR ID | Phát biểu | Component liên quan (I.1) | Kỹ thuật test phù hợp |
|---|---|---|---|
| BR-08-01 | Phải có Checklist Template trước khi tạo PM WO | `generate_pm_work_orders_from_schedule` (skip + email) | Decision Table / EP |
| BR-08-02 | CM WO phải có `source_pm_wo` | `validate_work_order` | Decision Table |
| BR-08-03 | `next_pm_date = completion_date + interval` (KHÔNG dùng due_date) | `update_pm_schedule_after_completion` | BVA (date) |
| BR-08-04 | Asset Out of Service → block tạo PM WO | scheduler skip | EP (status partition) |
| BR-08-05 | `is_late = completion_date > due_date` | `handle_work_order_submit` | BVA (date boundary) |
| BR-08-06 | Class III/C/D bắt buộc ảnh trước/sau PM | `validate_work_order` | Decision Table / EP |
| BR-08-07 | Mỗi pm_type là 1 PM Schedule riêng (naming `PMS-{asset}-{pm_type}`) | `create_schedule` | EP |
| BR-08-08 | Checklist 100% có result trước Submit (≥1 dòng thiếu → `IMM08-CHECKLIST-INCOMPLETE`) | `validate_work_order` | BVA (coverage 99% vs 100%) |
| BR-08-19 | **Bảng kiểm RỖNG (0 dòng) → block Submit `IMM08-CHECKLIST-EMPTY`** (bịt lỗ vacuous-pass, chống nghiệm-thu-giả) | `validate_work_order` (guard rỗng TRƯỚC vòng lặp) | BVA (0 vs ≥1 dòng) + persist-thật |
| BR-08-20 | **Idx payload lệch → block `IMM08-CHECKLIST-IDX-UNKNOWN`** (OPTIONAL BE-2, chống drop câm) | `submit_result` (idx-drift guard) | Invariant (applied==khớp-thực) |
| BR-08-09 | Fail-Minor → CM Medium; Fail-Major → CM Critical + Out of Service | `_create_cm_wo_from_failure` | Decision Table |
| BR-08-10 | PM Task Log immutable (`in_create=1`, no write/delete perm) | PM Task Log DocPerm | EP + Error guessing |

### I.2.c. Từ Activity Flow / BPMN
| Activity ID | Use Case | Branch chính | Branch ngoại lệ |
|---|---|---|---|
| UC-09 | Auto-create PM WO | Tạo WO khi đến hạn | Skip + email Admin (BR-08-01) · Skip Out of Service (BR-08-04) |
| UC-03 | Submit PM Result | All Pass → Completed | Block checklist <100% (BR-08-08) · Block Class III no photo (BR-08-06) |
| UC-04 | Report Major Failure | Halted + CM Critical + Out of Service | Email khẩn (US-08-03 AC2) |
| UC-10 | Check Overdue | Đánh dấu Overdue + escalation email | < 7d / 8-30d / > 30d tier khác nhau (BR-08-05) |
| UC-02 | Phân công KTV / Reschedule | Open → In Progress | Reschedule reason < 5 ký tự → block (VR-08-09) |

## I.3. Risk-based Priority

| Component (I.1) | Likelihood (1-5) | Impact (1-5) | Risk = L×I | Priority |
|---|---|---|---|---|
| Workflow PM Work Order (13 transitions) | 4 | 5 | 20 | **Critical** |
| Completion gate `validate_work_order` (BR-08-08/06/09/10) | 4 | 5 | 20 | **Critical** |
| `_create_cm_wo_from_failure` (Major → Out of Service, cross-module) | 3 | 5 | 15 | **Critical** |
| PM Task Log immutability (audit trail) | 2 | 5 | 10 | High |
| `generate_pm_work_orders_from_schedule` (idempotent) | 4 | 4 | 16 | **Critical** |
| `update_pm_schedule_after_completion` (BR-08-03) | 3 | 4 | 12 | High |
| `create_pm_schedule_from_commissioning` (IMM-04 hook) | 3 | 3 | 9 | Medium |
| Template versioning / approve | 2 | 3 | 6 | Medium |
| `get_dashboard_stats` / `get_calendar` (read-only) | 2 | 2 | 4 | Low |

**Quy ước priority**:
- **Critical** (R ≥ 15): test trước, fail = block release
- **High** (10 ≤ R < 15): bắt buộc trước go-live
- **Medium** (5 ≤ R < 10): trong sprint khi có thời gian
- **Low** (R < 5): chỉ test khi báo cáo bug

## I.4. Scope

- **In-scope**: completion gate (BR-08-08/06/09/10), workflow 13 transitions, scheduler idempotency (BR-08-01/04/07), PM Schedule advance (BR-08-03), Major Failure cross-module → IMM-09, PM Task Log immutability.
- **Out-of-scope**: Performance test (giao Phần III.8); Calibration WO (IMM-11); mobile offline sync; holiday-list integration; cross-module IMM-15 reporting (chỉ smoke ở Phần III.6).
- **Assumptions**: master data (Asset Category, AC Asset, Vendor) đã seed; tester accounts (PM Manager, PM User, AssetCore Auditor) đã tạo; Chrome/Edge ≥ 120.

---

# Phần II — Test Design Techniques (Kỹ thuật thiết kế test case)

> Mỗi test phải truy được về 1 kỹ thuật ở dưới.

## II.1. Black-box techniques

| Kỹ thuật | Khi nào dùng | Áp dụng vào IMM-08 | Số test sinh ra (rule of thumb) |
|---|---|---|---|
| **Equivalence Partitioning (EP)** | Input có miền giá trị chia nhóm tương đương | `status` (7 giá trị), `wo_type` (Preventive/Corrective), `overall_result`, Asset risk class (I/II/III) | 1 test/partition |
| **Boundary Value Analysis (BVA)** | Numeric / date / length field có biên | `reason` reschedule (≥ 5 ký tự), `duration_minutes` (> 0), `next_pm_date = completion + interval`, `is_late` boundary (completion == due) | 2-3 test/biên |
| **Decision Table** | Multi-condition gate, business rule kết hợp | Completion gate `validate_work_order` (checklist × photo × sticker × duration), Fail-Minor/Major routing (BR-08-09) | 2^N rút gọn theo equivalence |
| **State Transition Testing** | Workflow finite state machine | `imm_08_pm_workflow.json` (7 states, 13 transitions) | Mỗi transition + invalid transition |
| **Use Case Testing** | End-to-end actor flow | UAT scenarios, API integration test | 1/main + 1/alt + 1/exception |
| **Pairwise / Combinatorial** | Nhiều field optional kết hợp | Filter `list_pm_work_orders` (status × asset_ref × page) | Min set cover all pairs |
| **Error Guessing** | Lỗi từ kinh nghiệm: null, empty, race | Tất cả endpoint nhận user input; PM Task Log tamper | Bổ sung — không thay thế |

## II.2. White-box techniques

| Kỹ thuật | Áp dụng vào | Tiêu chí đạt | Công cụ |
|---|---|---|---|
| **Statement coverage** | Service functions ở I.1 (`services/imm08.py`) | ≥ 85% line | `coverage report` |
| **Branch / Decision coverage** | Functions có if/else, try/except (`submit_result`, `handle_work_order_submit`, scheduler) | ≥ 80% branch | `coverage --branch` |
| **Condition / MC/DC** | Completion gate `validate_work_order` (multi-AND BR-08-08/09/10) | Mỗi sub-condition kiểm soát outcome độc lập | Manual test design + coverage |
| **Path coverage** | `_create_cm_wo_from_failure` (Minor/Major path) | Toàn bộ path khả dĩ | Manual |

## II.3. Mapping Component → Kỹ thuật

| Loại component | Kỹ thuật chính | Kỹ thuật phụ |
|---|---|---|
| Completion gate (`validate_work_order`) | Decision Table | MC/DC |
| Workflow transition | State Transition | Use Case |
| Scheduler (`generate_*`, `backfill_*`) | Use Case (setup → run → assert) | Error guessing (idempotent, partial fail) |
| Service function CRUD | EP + Branch coverage | BVA |
| API endpoint | Use Case + EP | Pairwise (filter input) |
| PM Task Log immutability | EP (perm partition) | Error guessing (direct db.set_value) |
| FE view (Playwright) | Use Case end-to-end | Error guessing (network 4xx/5xx, role gate) |

---

# Phần III — Test Plan (Kế hoạch thực thi)

## III.1. Test Pyramid

```
                  ┌────────────┐
                  │  E2E / UAT │   ~5%  (Playwright; 1 Golden Scenario PM full lifecycle)
                 ─┴────────────┴─
              ┌──────────────────────┐
              │   API Integration    │   ~15% (23 endpoints, Frappe whitelist)
             ─┴──────────────────────┴─
          ┌────────────────────────────────┐
          │  Workflow + DocType lifecycle  │   ~25% (PM WO 13 transitions)
         ─┴────────────────────────────────┴─
      ┌────────────────────────────────────────────┐
      │         Unit — Service Layer               │   ~55% (controller + scheduler + gate)
     ─┴────────────────────────────────────────────┴─
```

TDD bắt buộc (→ CLAUDE.md §17). Mỗi BR-08-01..10 có ≥ 1 happy + 1 negative test.

> **Trạng thái thực tế (2026-05-29):** test code hợp nhất trong **một file** `assetcore/tests/imm08/test_imm08.py` (444 dòng). Các class **đã viết (✅ Live)**: `TestPMChecklistTemplate`, `TestPMSchedule`, `TestPMWorkOrder`, `TestPMBackfillAndSupervisor`, `TestPMCompletionGate`. Các class còn lại = **⬜ Planned** (Wave 2). Split sang nhiều file là mục tiêu refactor.

## III.2. Unit test — Service Layer

**File:** `assetcore/tests/imm08/test_imm08.py`

| Test class | Function cover | Kỹ thuật | Cases | Trạng thái |
|---|---|---|---|---|
| `TestPMChecklistTemplate` | `create_template`, naming series | EP | 3 (missing required, create ok, naming) | ✅ Live |
| `TestPMSchedule` | `create_schedule`, `set_schedule_status` | EP + BVA | 4 (missing, create, paused, invalid status) | ✅ Live |
| `TestPMWorkOrder` | WO create + schedule binding | EP + Error guessing | 5 (missing, not-found schedule, asset mismatch, create ok, paused schedule block) | ✅ Live |
| `TestPMBackfillAndSupervisor` | `backfill_pm_schedules_for_due_assets`, `list_work_orders`, `get_work_order` | EP + idempotent | 3 (create for due, skip active schedule, expose supervisor) | ✅ Live |
| `TestPMCompletionGate` | `validate_work_order` (BR-08-08/09/10) | Decision Table / MC/DC | 4 (checklist unrated, labor zero, sticker missing, all satisfied) | ✅ Live |
| `TestGeneratePMWorkOrders` | `generate_pm_work_orders_from_schedule` | Use Case + idempotent | happy(due), skip(Out of Service BR-08-04), skip(no template BR-08-01), idempotent | ⬜ Planned |
| `TestHandleFailures` | `_create_cm_wo_from_failure` | Decision Table | Fail-Minor → CM Medium + Active; Fail-Major → CM Critical + Out of Service (BR-08-09) | ⬜ Planned |
| `TestUpdatePMSchedule` | `update_pm_schedule_after_completion` | BVA (date) | next_due = completion + interval (BR-08-03), KHÔNG từ due_date | ⬜ Planned |
| `TestNextPMDateSoT` | `compute_next_pm_date` + 3 write-site (BR-08-03) | Invariant / BVA | **TC-PM-NEXT-01** pure helper: `compute_next_pm_date('2026-04-17', 90)=='2026-07-16'`; interval 0/None/<0 → +90 (PM_DEFAULT_INTERVAL_DAYS). **TC-PM-NEXT-02** anchor-invariant (RED-proof): submit WO với `completion_date` BACKDATED (≠ today, vd today-10) → `submit_result.next_pm_date == PM Schedule.next_due_date == AC Asset.next_pm_date == PM Task Log.next_pm_date` (byte-for-byte). Revert submit_result về `add_days(nowdate(),…)` → FAIL. **TC-PM-NEXT-03** default-invariant (RED-proof): `pm_interval_days` rỗng/0 → cả schedule + asset + API CÙNG +90; asset KHÔNG bị backfill scheduler coi PM-overdue. Revert `or 90`→`or 0` → FAIL. **Grep-guard**: 0 `add_days(nowdate(),…)` next_pm; 0 inline add_days completion ngoài helper; 0 literal 90 ngoài hằng. | 🔴 Viết mới (RED-first) |
| `TestIsLate` | `handle_work_order_submit` | BVA boundary | completion ≤ due → is_late=False; completion > due → is_late=True (BR-08-05) | ⬜ Planned |
| `TestReschedule` | `reschedule` | BVA + EP | happy(reason ≥ 5), fail(reason < 5 VR-08-09), fail(wrong state BAD_STATE) | ⬜ Planned |

## III.3. Integration — DocType lifecycle

**File:** `assetcore/tests/imm08/test_imm08.py` (hợp nhất — xem ghi chú §III.1)

| Test | Setup | Action | Assert | Trạng thái |
|---|---|---|---|---|
| `test_create_pm_work_order_succeeds` | Asset Active + PM Schedule + template | WO create | WO Open, checklist clone | ✅ Live |
| `test_paused_schedule_blocks_wo_creation` | PM Schedule Paused | WO create | block | ✅ Live |
| `test_complete_succeeds_when_all_satisfied` | WO In Progress, checklist filled + sticker + labor | submit | Completed | ✅ Live |
| `test_on_submit_updates_pm_schedule` | WO Completed | `doc.submit()` | `next_due_date = completion + interval` (BR-08-03) | ⬜ Planned |
| `test_on_submit_creates_task_log` | WO valid all pass | `doc.submit()` | PM Task Log created | ⬜ Planned |
| `test_on_submit_fail_major_out_of_service` | WO Class III Fail-Major | `report_major_failure` | Asset Out of Service, CM WO Critical (BR-08-09) | ⬜ Planned |
| `test_audit_trail_immutable` | PM Task Log inserted | `frappe.db.set_value("PM Task Log", …)` | block (`in_create=1` + DocPerm no write) | ⬜ Planned |

## III.4. Integration — Workflow transitions

**File:** `assetcore/tests/test_imm08_workflow.py` *(⬜ Planned — hiện gộp trong `test_imm08.py`)*

Workflow `imm_08_pm_workflow.json`: **7 states, 13 transitions** (đếm: `python3 -c "import json; print(len(json.load(open('assetcore/assetcore/workflow/imm_08_pm_workflow.json'))['transitions']))"` → 13). **Bắt buộc** cover 100%.

States: Open, In Progress, Pending–Device Busy, Overdue, Halted–Major Failure, Completed (docstatus=1), Cancelled.

| # | Action | From → To | Role required | Test pass | Test fail (wrong role / gate) |
|---|---|---|---|---|---|
| 1 | Bắt đầu thực hiện | Open → In Progress | PM User | ⬜ | ⬜ |
| 2 | Đánh dấu trễ hạn | Open → Overdue | System Manager | ⬜ | ⬜ |
| 3 | Hủy phiếu | Open → Cancelled | System Manager | ⬜ | ⬜ |
| 4 | Hoàn thành PM | In Progress → Completed | PM User | ⬜ | ⬜ (gate BR-08-08/06) |
| 5 | Báo lỗi nghiêm trọng | In Progress → Halted–Major Failure | PM User | ⬜ | ⬜ |
| 6 | Thiết bị bận - hoãn | In Progress → Pending–Device Busy | PM User | ⬜ | ⬜ (reason < 5 VR-08-09) |
| 7 | Tiếp tục thực hiện | Pending–Device Busy → In Progress | PM User | ⬜ | ⬜ |
| 8 | Bắt đầu muộn | Overdue → In Progress | PM User | ⬜ | ⬜ |
| 9 | Tiếp tục sau xử lý | Halted–Major Failure → In Progress | System Manager | ⬜ | ⬜ |
| 10 | Hủy phiếu | In Progress → Cancelled | System Manager | ⬜ | ⬜ |
| 11 | Hủy phiếu | Pending–Device Busy → Cancelled | System Manager | ⬜ | ⬜ |
| 12 | Hủy phiếu | Overdue → Cancelled | System Manager | ⬜ | ⬜ |
| 13 | Hủy phiếu | Halted–Major Failure → Cancelled | System Manager | ⬜ | ⬜ |

**Kỹ thuật**: State Transition Testing — mỗi edge = 1 test pass + 1 test fail (wrong role / gate fail).

## III.5. Integration — Audit chain integrity

2 test chính:
- (a) Sau N mutation (create schedule → generate WO → assign → submit Completed), chain hash SHA-256 hợp lệ end-to-end: `verify_audit_chain(asset) == True`.
- (b) Khi 1 entry bị tamper (sửa `hash_sha256` / `change_summary`), verify endpoint trả `chain_broken=true`.

Bổ sung: PM Task Log immutable — `frappe.db.set_value("PM Task Log", name, ...)` sau create → raise (`in_create=1` + DocPerm no write). Trace → 04 Backend §Audit Trail · `IMM Audit Trail` DocType. Trạng thái: ⬜ Planned.

## III.6. API test

**File:** `assetcore/tests/test_imm08_api.py` *(⬜ Planned — một phần gộp trong `test_imm08.py`)*

| Test | Endpoint | Verify | Kỹ thuật |
|---|---|---|---|
| `test_list_pm_work_orders_pagination` | `api/imm08.list_pm_work_orders` | page=1, page_size=20, total ≥ 0 | Pairwise |
| `test_list_filter_status_open` | `list_pm_work_orders?filters={"status":"Open"}` | mọi row status == Open | EP |
| **TC-PM-SEARCH-01** `test_search_matches_name_asset_code_name` | `list_pm_work_orders?search=X` | mọi row có `name` HOẶC `asset_code` HOẶC `asset_name` chứa "X" (case-insensitive); phiếu KHÔNG khớp bị loại | EP |
| **TC-PM-SEARCH-02** `test_search_count_equals_rows_paginated` | `list_pm_work_orders?search=X&page_size=2` (dataset > 2 khớp) | `pagination.total` == tổng phiếu khớp toàn tập; lặp mọi trang → `len(gộp) == total`; count==rows | Invariant + BVA |
| **TC-PM-SEARCH-03** `test_search_empty_byte_identical_baseline` | `search=""` vs absent vs baseline | data + pagination BYTE-IDENTICAL list không-search (regression=0) | Invariant |
| **TC-PM-SEARCH-04** `test_search_wildcard_escaped_literal` | `search='%'` / `'_'` / `'%%%%%'` | KHÔNG match toàn bảng (khớp literal `%`/`_`); no-throw, no-DoS | Security (escape) |
| **TC-PM-SEARCH-05** `test_search_and_vendor_mine_no_leak` | Vendor + `mine=1` KTV, `search` khớp phiếu ngoài scope | phiếu ngoài scope KHÔNG trả dù khớp (AND vendor/`assigned_to`); count==rows | Security (scope) |
| **TC-PM-SEARCH-06** `test_search_and_status_filter` | `search=X&filters={"status":"Open"}` | chỉ phiếu Open ∧ khớp search (AND-combine) | EP |
| `test_get_existing_wo` | `get_pm_work_order` | `success=true`, checklist present | Use Case |
| `test_get_not_found` | `get_pm_work_order?name=FAKE` | `code=NOT_FOUND` | EP |
| `test_assign_technician_happy` | `assign_technician` | status==In Progress, assigned_to set | Use Case |
| `test_assign_technician_wrong_state` | `assign_technician` (Completed WO) | `code=BAD_STATE` | EP |
| `test_submit_pm_result_happy` | `submit_pm_result` (all Pass, Class II) | `success=true`, new_status=Completed | Use Case |
| **TC-PM-EMPTY-01** `test_complete_blocked_when_checklist_empty` | `submit_result` trên WO **0 dòng** checklist (tạo template-less, KHÔNG pre-seed) | `raise ServiceError(VALIDATION)` message_code `IMM08-CHECKLIST-EMPTY` + message VI "bảng kiểm chưa có mục nào…"; đọc DB: `status != Completed`, `docstatus == 0` (BR-08-19, AC1) | BVA (0 vs ≥1 dòng) |
| **TC-PM-EMPTY-02** `test_empty_checklist_no_side_effects` | sau TC-PM-EMPTY-01 — verify persist THẬT (đọc DB, KHÔNG tin return) | KHÔNG PM Task Log mới; `AC Asset.next_pm_date`/`last_pm_date` bất biến; PM Schedule KHÔNG advance (BR-08-19, AC2) | Invariant (persist-thật) |
| **TC-PM-EMPTY-03** `test_incomplete_still_fires_with_rows` | `submit_result` WO ≥1 dòng, để 1 dòng trống result | `IMM08-CHECKLIST-INCOMPLETE` (KHÔNG bị guard rỗng nuốt — precedence đúng) (BR-08-08, AC4) | Decision Table |
| **TC-PM-IDX-01** `test_unknown_idx_not_silent_success` *(OPTIONAL — chỉ khi làm BE-2)* | `submit_result` WO ≥1 dòng, payload mang `idx` KHÔNG tồn tại trong `wo.checklist_results` | `IMM08-CHECKLIST-IDX-UNKNOWN` (KHÔNG success câm); `applied` == số idx khớp thực; RED bắt drift (BR-08-20, AC5) | Invariant (anti-drop) |
| `test_submit_pm_result_incomplete_checklist` | `submit_pm_result` (1 empty) | `code=VALIDATION` BR-08-08 | BVA |
| `test_submit_pm_result_class3_no_photo` | `submit_pm_result` (Class III no photo) | `code=VALIDATION` BR-08-06 | Decision Table |
| `test_report_major_failure` | `report_major_failure` | WO Halted, Asset Out of Service, CM WO created | Use Case |
| `test_reschedule_pm_short_reason` | `reschedule_pm` (reason="OK") | `code=VALIDATION` VR-08-09 | BVA |
| `test_get_dashboard_stats` | `get_pm_dashboard_stats?year=2026&month=4` | `kpis` có CẢ `total_scheduled`/`completed_on_time`/`overdue_in_month`/`pending_in_month`/`compliance_rate_pct`/`avg_days_late` (khối tháng) lẫn `overdue` (global); `trend_6months` present (BR-08-13) | Use Case |
| `test_no_permission_low_role` | `assign_technician` (AssetCore System User) | `code=FORBIDDEN` (HTTP 403) | EP (permission partition) |
| `test_idempotent_submit` | `submit_pm_result` 2 lần | 2nd → `code=CONFLICT` "đã được Submit" | Error guessing |

Cover: happy + envelope `success=true`; invalid params → `INVALID_PARAMS`; no permission → `FORBIDDEN`; pagination boundaries; idempotent retry.

## III.7. E2E browser (Playwright)

Dùng cho flow UI khó cover bằng API: checklist mobile (one-item-per-screen), modal confirm Major Failure, workflow button visibility theo role, calendar event color, dashboard KPI render. Trace → `assetcore-test` skill Phần 2 (Playwright MCP recipes + R-1..R-9 data rules). Trạng thái: ⬜ Planned (`tests/e2e/test_imm08_golden.py`).

**Golden scenario:** Commissioning submit → PM Schedule tạo → scheduler `generate_pm_work_orders_from_schedule` → WO Open → PM Manager phân công PM User → PM User điền checklist (all Pass, attach photo nếu Class III) → submit → Completed → verify PM Schedule.next_due_date = completion + interval → PM Task Log immutable → Dashboard KPI cập nhật.

## III.8. Performance test

| Metric | Target | Method |
|---|---|---|
| `list_pm_work_orders` p95 (50k WO, page=20) | ≤ 300 ms (NFR-08-02) | k6 ramping 20 VU |
| `submit_pm_result` p95 | ≤ 1.5 s | k6 |
| `get_pm_dashboard_stats` p95 | ≤ 800 ms (NFR-08-03) | k6 |
| `report_major_failure` p95 | ≤ 2 s | k6 |
| `generate_pm_work_orders_from_schedule` (500 schedules) | ≤ 60 s | `time bench execute …` |
| Calendar view FE render (30 days, 50 events) | ≤ 1 s DOMContentLoaded | Lighthouse / Playwright |

## III.9. Test data & Fixtures

| Loại | Cách seed | File |
|---|---|---|
| Master data (Asset Category, AC Asset, Vendor) | `fixtures/*.json` (cài qua `bench migrate`) | `assetcore/fixtures/` |
| AC Asset (test) | `tests/fixtures/test_assets_pm.json` (4 assets: Class I, II, III, Out of Service) | `assetcore/tests/fixtures/` |
| PM Schedule | `tests/fixtures/test_pm_schedules.json` (4, gắn assets trên) | idem |
| PM Checklist Template | `tests/fixtures/test_pm_templates.json` (Class II + Class III) | idem |
| PM Work Order | `tests/fixtures/test_pm_work_orders.json` (Open, In Progress, Overdue, Completed, Halted) | idem |
| UAT seed | Python script `scripts/uat/uat_imm08.py` | `assetcore/scripts/uat/` |

UAT data dùng tên/mã thực tế VN. Backend test fixture mới dùng prefix `_Test` (→ `assetcore-test` R-0/R-1).

## III.10. Run commands & Coverage gate

```bash
# Module test (tất cả trong một file)
bench --site assetcore.local run-tests --app assetcore --module assetcore.tests.imm08.test_imm08
# Coverage
coverage run -m unittest assetcore.tests.imm08.test_imm08 && coverage report
# Full suite (CI)
bench --site assetcore.local run-tests --app assetcore --coverage
```

| Layer | Target coverage | Đo |
|---|---|---|
| Service (`services/imm08.py`) | ≥ 85% line + ≥ 80% branch | `coverage --branch` |
| DocType lifecycle | ≥ 70% | `coverage report` |
| API (`api/imm08.py`) | ≥ 60% | `coverage report` |
| Frontend (vue-tsc) | 0 error | `npm run build` |

Coverage % thực tế: *(Cần khảo sát — chạy `coverage report`)*. CI fail nếu test fail hoặc coverage < target.

---

# Phần IV — Traceability Matrices

> Mọi test ở Phần III phải xuất hiện ở **cả 3** bảng.

## IV.1. US → Test mapping

| US ID | AC | Test ID (III.x) | Layer | Status |
|---|---|---|---|---|
| US-08-01 | AC1 (happy due) | `TestGeneratePMWorkOrders::test_creates_wo_when_due` | Unit/Cron | ⬜ Planned |
| US-08-01 | AC2 (idempotent) | `TestGeneratePMWorkOrders::test_idempotent_no_duplicate` · `TestPMBackfillAndSupervisor::test_backfill_skips_asset_with_active_schedule` | Unit | ✅ Live (backfill) / ⬜ Planned (generate) |
| US-08-02 | AC1, AC2 | `TestPMCompletionGate::test_complete_succeeds_when_all_satisfied` · `test_submit_pm_result_happy` | Unit + API | ✅ Live (gate) / ⬜ Planned (API) |
| US-08-03 | AC1 | `TestHandleFailures` · `test_report_major_failure` | Unit + API | ⬜ Planned |
| US-08-04 | AC1 | `count_overdue_pm` + escalation test | Cron | ⬜ Planned |
| US-08-06 | AC1 | `TestReschedule` · `test_assign_technician_happy` | Unit + API | ⬜ Planned |

## IV.2. BR → Test mapping

| BR ID | Phát biểu (rút gọn) | Test ID | Kỹ thuật | Happy / Negative |
|---|---|---|---|---|
| BR-08-01 | Có template trước khi tạo WO | `TestGeneratePMWorkOrders` (skip + email) | Decision Table | 1 / 1 — ⬜ Planned |
| BR-08-02 | CM WO có `source_pm_wo` | `validate_work_order` test | Decision Table | 1 / 1 — ⬜ Planned |
| BR-08-03 | next_pm_date = SoT `compute_next_pm_date(completion_date, interval)`; anchor completion_date (≠ nowdate); default 90; 3+ write-site byte-for-byte | `TestNextPMDateSoT` (TC-PM-NEXT-01/02/03) + `TestUpdatePMSchedule` | Invariant / BVA | 3 / 0 — 🔴 RED-first (2 revert-proof) |
| BR-08-04 | Out of Service → skip WO | `test_skip_when_out_of_service` | EP | 1 / 1 — ⬜ Planned |
| BR-08-05 | is_late = completion > due | `TestIsLate` | BVA | 1 / 2 — ⬜ Planned |
| BR-08-06 | Class III bắt buộc ảnh | `test_submit_pm_result_class3_no_photo` | Decision Table | 1 / 1 — ⬜ Planned |
| BR-08-07 | Mỗi pm_type 1 schedule | `TestPMSchedule::test_create_schedule_succeeds` | EP | 1 / 1 — ✅ Live (create) |
| BR-08-08 | Checklist 100% trước Submit | `TestPMCompletionGate::test_complete_blocked_when_checklist_unrated` | BVA | 1 / 1 — ✅ Live |
| BR-08-09 | Fail-Minor/Major routing | `TestHandleFailures` | Decision Table | 1 / 1 — ⬜ Planned |
| BR-08-10 | PM Task Log immutable | `test_audit_trail_immutable` | EP + Error guessing | 1 / 1 — ⬜ Planned |
| BR-08-11 | Overdue SoT predicate `is_pm_overdue` (`due_date<today` + status∈source) | `TestPMOverdueSoT` (BVA boundary today-1/today) + `test_d_be_18` (drill route) | BVA | 1 / 2 — ✅ Live (predicate) |
| BR-08-12 | **Due-soon window SoT `due_soon_filter`** — KPI count == drill rows, disjoint với overdue | `TestPMDueSoonConvergence` + `test_d_be_18b` (convergence, KHÔNG còn superset comment) | BVA + Decision Table | 1 / 3 — 🔴 Vòng 23 |
| BR-08-13 | **KPI dashboard đồng nhất phạm vi** — strip tháng đối-soát số học; `overdue` global giữ RC-10; compliance null-safe | `TestPMDashboardKPIScope` (`test_imm08.py`/`test_dashboard.py`) — TC-PM-KPI-1..6 | Invariant + Decision Table | 0 / 6 — 🔴 Vòng 10 |
| BR-08-14 | **Loại WO Cancelled khỏi MẪU tuân thủ + bucket pending** (INV-PM-KPI-6) — `total_scheduled`/compliance/pending bỏ Cancelled; tháng chỉ-Cancelled → `compliance_rate_pct==None`; trend dùng cùng predicate; no-regression Cancelled-free path | `TestPMDashboardKPIScope` (`test_imm08.py`) — TC-PM-KPI-06..09 | Invariant + Decision Table | 0 / 4 — 🔴 Vòng 25 |
| BR-08-15 | **Đính ảnh mục checklist — permission + validation + reject-order** (mobile CR-14/G6) — mọi nhánh reject TRƯỚC File.insert; 2 loại 403 | `TestAttachPmChecklistPhoto` (`test_imm08.py`) — TC-PM-PHOTO-01..08 | Decision Table + EP + BVA (size/max-count boundary) | 0 / 8 — 🔴 Vòng 2 (RED-first) |
| BR-08-16 | **Bằng chứng NĐ98 — lifecycle event hard-req + read-back parity + count==rows** | `TestAttachPmChecklistPhoto` — TC-PM-PHOTO-EVIDENCE-01..03 | Invariant (rollback-on-throw, count==rows) | 0 / 3 — 🔴 Vòng 2 (RED-first) |

Bổ sung gate đã Live: `test_complete_blocked_when_labor_zero` (BR-08-09 duration > 0), `test_complete_blocked_when_sticker_missing` (BR-08-10 sticker).

### IV.2.b Test mới vòng 10 — KPI dashboard scope consistency (BR-08-13)

> Acceptance INV-PM-KPI-1..6. Dataset chuẩn cho phản ví dụ (INV-PM-KPI-4): tháng xem = M. Seed **0 WO due trong M** + **5 WO status==Overdue với due_date ∈ tháng (M-1)** → `count_overdue_pm()==5`.
>
> **Vòng 25:** INV-PM-KPI-6 = **loại Cancelled khỏi mẫu** (BR-08-14). `total_scheduled`/compliance/pending tính trên `scheduled` (WO không-Cancelled). No-regression (trend/avg_days_late bất biến khi Cancelled-free) là HỆ QUẢ của cùng invariant — gộp vào INV-PM-KPI-6. Test TC-PM-KPI-06..09 bên dưới.

| Test ID | File | Assert | Trạng thái |
|---|---|---|---|
| `test_pm_kpi_month_arithmetic` (INV-PM-KPI-1) | `test_imm08.py` | Trên payload `get_dashboard_stats(year,month)` bất kỳ: `total_scheduled >= completed_on_time + overdue_in_month + pending_in_month` (đẳng thức khi KHÔNG có Completed-late; Completed-late là phần dôi qua `completed_in_month`); `overdue_in_month <= total_scheduled`. Dataset trộn mọi status (Open/In Progress/Completed-on-time/Completed-late/Overdue/Pending-Busy) due trong tháng. | 🔴 Viết mới |
| `test_pm_kpi_overdue_global_unchanged` (INV-PM-KPI-2) | `test_imm08.py` | `kpis["overdue"] == count_overdue_pm()` (cùng giá trị/ngữ nghĩa, RC-10). Field `overdue_in_month` MỚI tồn tại, độc lập. Drill `?overdue=1` (`_normalize_filters(overdue=1)`) trả đúng `count_overdue_pm()` rows. | 🔴 Viết mới |
| `test_pm_kpi_compliance_population` (INV-PM-KPI-3) | `test_imm08.py` | `compliance_rate_pct == round(completed_on_time/total_scheduled*100,1)` (tử+mẫu cùng tháng); `total_scheduled==0 → compliance_rate_pct is None` (KHÔNG 0.0). | 🔴 Viết mới |
| `test_pm_kpi_counterexample` (INV-PM-KPI-4) | `test_imm08.py` | Dataset phản ví dụ (0 due in month, 5 Overdue from M-1): `total_scheduled==0 ∧ overdue_in_month==0 ∧ overdue==5 ∧ compliance_rate_pct is None`. | 🔴 Viết mới |
| `test_pm_dashboard_kpi_labels` (INV-PM-KPI-5) | `PMDashboardView.test.ts` (vitest) | Render 2 nhãn khác nhau: "Quá hạn trong tháng" (bind `overdue_in_month`) + "Quá hạn (toàn hệ thống)" (bind `overdue`, drill `?overdue=1`). Mỗi tile tháng có sub-label "Phạm vi: tháng M/Y". `compliance==null → '—'`. Không leak EN/raw status. | 🔴 Viết mới |
| `test_pm_kpi_no_regression` (INV-PM-KPI-6) | `test_imm08.py` + `test_dashboard.py` | `trend_6months` & `avg_days_late` KHÔNG đổi giá trị so baseline; drill tile global ra đúng `count_overdue_pm()`; `test_imm08`/`test_workflows`/`test_dashboard` GREEN; vue-tsc 0; vitest pm suite GREEN. | 🔴 Viết mới |

**Test mới vòng 25 — loại Cancelled khỏi mẫu (BR-08-14 / INV-PM-KPI-6):**

| Test ID | File | Assert | Trạng thái |
|---|---|---|---|
| `test_pm_kpi_cancelled_excluded_from_sample` (TC-PM-KPI-06) | `test_imm08.py` | Dataset tháng `{1 Completed on-time, 1 Completed late, 1 Overdue, 1 Cancelled}`: `total_scheduled==3` (KHÔNG 4); `compliance_rate_pct==33.3` (= `round(1/3*100,1)`, KHÔNG 25.0); `completed_on_time==1`; `overdue_in_month==1`; `pending_in_month==0`. KHÔNG còn Cancelled trong bất kỳ bucket nào. | 🔴 Viết mới |
| `test_pm_kpi_only_cancelled_month` (TC-PM-KPI-07) | `test_imm08.py` | Dataset tháng chỉ `{2 Cancelled}` (0 khác): `total_scheduled==0`; `compliance_rate_pct is None` (KHÔNG 0.0); `pending_in_month==0`; `overdue_in_month==0`. | 🔴 Viết mới |
| `test_pm_kpi_no_cancelled_path_invariant` (TC-PM-KPI-08) | `test_imm08.py` | No-regression đối chứng: tháng KHÔNG có Cancelled → `total_scheduled`/`compliance_rate_pct`/`pending_in_month`/`overdue_in_month` GIỮ NGUYÊN giá trị như tính-toán cũ (path `scheduled == wos`). So sánh trực tiếp với dataset không-Cancelled. | 🔴 Viết mới |
| `test_pm_kpi_trend_same_predicate` (TC-PM-KPI-09) | `test_imm08.py` | `trend_6months[*].total` & `.rate` dùng CÙNG predicate loại-Cancelled: tháng có Cancelled → phần tử trend tương ứng có `total` = số WO không-Cancelled, `rate` khớp tile compliance tháng đó (1 SoT). INV-PM-KPI-1 (`≥`) vẫn giữ sau khi đổi mẫu. | 🔴 Viết mới |

> **Grep guard QA:** `grep -n "compliance_rate_pct.*0.0 if\|else 0.0" assetcore/services/imm08.py` cho `get_dashboard_stats` == 0 (đã đổi sang `else None`). `kpis` dict phải có CẢ `overdue` lẫn `overdue_in_month` (2 field tách bạch). **Vòng 25:** `grep -n "PMStatus.CANCELLED" assetcore/services/imm08.py` phải thấy filter trong `get_dashboard_stats` (population `scheduled`) VÀ trong vòng lặp `trend` (month population) — 2 chỗ cùng predicate. KHÔNG còn `total = len(wos)` thô trong hàm.

### IV.2.a Test mới vòng 23 — Due-soon convergence (BR-08-12)

> **Lưu ý AC reference.** Đề mục vòng 23 trỏ `test_dashboard.py::test_d_be_20 (dòng 551)` là chỗ "hợp-thức-hoá divergence" cho IMM-08 — **đính chính:** `test_d_be_20` (line 542-552) thực ra là phiên bản **IMM-11 calibration** (`list_schedules`, `next_due_date`, assert `>= kpi_due` superset). Phiên bản PM hiện tại là `test_d_be_18` (line 501-510), **chỉ assert drill *route* `?due_before=today+7`**, KHÔNG assert convergence → đây mới là chỗ ngầm hợp-thức-hoá. Test cần viết/sửa cho PM:

| Test ID | File | Assert | Trạng thái |
|---|---|---|---|
| `test_d_be_18b_pm_due_7d_kpi_equals_drill` | `test_dashboard.py` | `kpi.pm_due_7d == list_pm_work_orders({"due_before": today+7}).pagination.total` (card == drill byte-for-byte). Dataset gồm: 1 WO due hôm nay, 1 WO due today+7, 1 WO due today+8 (loại), 1 WO **quá hạn** today-1 (KHÔNG vào due-soon), 1 WO Completed due today (loại). | 🔴 Viết mới |
| `test_pm_due_soon_overdue_disjoint` | `test_imm08.py` | `_normalize_filters({"due_before": X})` sinh `due_date BETWEEN [today, X]` (KHÔNG `<=`); WO today-1 KHÔNG xuất hiện trong drill due-soon mà thuộc `count_overdue_pm`. Hai tập ∩ = ∅. | 🔴 Viết mới |
| `test_pm_due_soon_boundary` | `test_imm08.py` | BVA: due==today **IN**, due==today+7 **IN**, due==today+8 **OUT**, due==today-1 **OUT (overdue)**, Completed/Cancelled **OUT** bất kể due_date. | 🔴 Viết mới |

> Sửa `test_d_be_18` (hoặc giữ + thêm `test_d_be_18b`): KHÔNG còn comment/assert hợp-thức-hoá superset cho PM due-soon. Grep guard QA: `grep -n "due_date.*<=.*due_before\|between.*today_str.*next7" assetcore/services/imm08.py assetcore/api/dashboard.py` == 0 inline (chỉ qua `due_soon_filter`).

### IV.2.c Test mới vòng 2 — Đính ảnh bằng chứng mục checklist PM (BR-08-15/16)

> Đối xứng `test_imm12.py::TestAttachIncidentPhoto` (Vòng 1). Class `TestAttachPmChecklistPhoto` trong `test_imm08.py`. Gọi thẳng service `attach_pm_checklist_photo(...)` (truyền `filedata`/`filename`/`content_type` như API tier đã parse) + assert envelope Decision-B qua `handle`. **RED-first**: mỗi TC có bản chứng-đỏ khi thiếu logic. Test seed event bằng helper `create_lifecycle_event` (KHÔNG phụ thuộc `reload-doctype` live — enum add là deploy concern).

| Test ID | Assert | Trạng thái |
|---|---|---|
| TC-PM-PHOTO-01 (happy) | WO có checklist, KTV = `assigned_to`, file jpg hợp lệ → `success:true`, `data=={file_url, file_name, checklist_item_idx}`; **đúng 1** File `is_private=1`, `attached_to_doctype=="PM Work Order"`, `attached_to_name==WO`. | 🔴 Viết mới |
| TC-PM-PHOTO-02 (WO không tồn tại) | `work_order_name` không có → `NOT_FOUND`; **0 File tạo**. | 🔴 Viết mới |
| TC-PM-PHOTO-03 (FORBIDDEN in-handler) | User KHÔNG phải `assigned_to` và KHÔNG `pm.write` (vd KTV khác) → `FORBIDDEN` HTTP-200 Decision-B; **0 File**; KHÔNG leak cap. | 🔴 Viết mới |
| TC-PM-PHOTO-04 (idx không tồn tại) | `checklist_item_idx` không khớp mục nào (vd 999) / thiếu / không parse int → `VALIDATION` `fields.checklist_item_idx`; **0 File**. | 🔴 Viết mới |
| TC-PM-PHOTO-05 (no-file) | `filedata=None` → `VALIDATION` `fields.file=="Thiếu tệp ảnh"`; **0 File**. | 🔴 Viết mới |
| TC-PM-PHOTO-06 (non-image) | content-type `application/pdf` → `VALIDATION` `fields.file` "JPG hoặc PNG"; **0 File**. | 🔴 Viết mới |
| TC-PM-PHOTO-07 (oversize, BVA) | `len(filedata) > MAX_PM_CHECKLIST_PHOTO_BYTES` → `VALIDATION` "tối đa 10 MB"; biên `==cap` PASS, `cap+1` FAIL; **0 File**. | 🔴 Viết mới |
| TC-PM-PHOTO-08 (max-count, BVA) | Đính 5 ảnh cùng mục OK; ảnh **thứ 6** cùng mục → `VALIDATION` "Tối đa 5 ảnh mỗi mục"; **0 File thứ 6**. Ảnh cho **mục khác** vẫn OK (discriminator per-mục độc lập). | 🔴 Viết mới |
| TC-PM-PHOTO-EVIDENCE-01 (event) | Success → **đúng 1** `Asset Lifecycle Event` `event_type=="pm_checklist_photo_attached"` (`asset==wo.asset_ref`, `root_doctype=="PM Work Order"`, `root_record==WO`). | 🔴 Viết mới |
| TC-PM-PHOTO-EVIDENCE-02 (rollback-on-throw) | Monkeypatch `create_lifecycle_event` raise → toàn giao dịch rollback: **0 File orphan** + `row.photo` KHÔNG đổi + KHÔNG commit (mirror imm12 rollback). | 🔴 Viết mới |
| TC-PM-PHOTO-EVIDENCE-03 (read-back parity + count==rows) | Sau success: `get_work_order(WO).checklist_results[idx].photo == file_url` vừa trả; `len(_pm_checklist_photos(WO, idx))` == số File chặn max (count==rows); mục chưa đính → `photo` rỗng, helper == `[]`. | 🔴 Viết mới |

**Boundaries test (chống false-green):** assert **0 File** ở MỌI nhánh reject (query `frappe.get_all("File", filters={attached_to_name: WO})` count trước/sau == nhau); KHÔNG assert chỉ envelope. Grep guard: 0 `wo.save()` trong `attach_pm_checklist_photo` (phải `db.set_value`); 0 `frappe.throw`/`raise` HTTP-4xx cho lỗi nghiệp vụ (phải Decision-B). `bench --site miyano run-tests --module assetcore.tests.imm08.test_imm08` → `Ran N OK` (N tăng + KHÔNG regression). Live curl hoãn tới USER reload `--preload` (417/404 khi chưa reload = stale-worker, ĐỪNG re-fix — LL-DEPLOY-07).

### IV.2.d Test mới CR-28b — `getDuePmSchedules` màn "Nhắc việc" nửa-PM (F8)

> Spec đầy đủ §05 §0.1.5 + ADR-IMM08-DUEPM + [`ADR-MOBILE-054`](../mobile/ADR-MOBILE-054.md). 2 lớp test: **BE-unit** (`test_imm08.py::TestGetDuePmSchedules`, gọi thẳng service) + **contract** (`test_mobile_oas.py::TestMobileDuePmSchedulesContract a..g`, ĐỐI XỨNG `TestMobileDueCalibrationsContract`). RED-first: BE-unit đỏ do handler/service ∄ trước Bước-4.

**BE-unit (`test_imm08.py::TestGetDuePmSchedules`):**

| Test ID | Assert | Trạng thái |
|---|---|---|
| TC-DUEPM-01 (happy) | Seed 2 lịch Active `next_due_date` ≤ today+30 → `success:true`, `data=={items, threshold_days}`; `threshold_days==30`; mỗi item EXACT 9-field {name,asset_ref,asset_name,pm_type,status,next_due_date,last_pm_date,responsible_technician,days_left}; sort `next_due_date asc`. | 🔴 Viết mới |
| TC-DUEPM-02 (NULL-coerce guard) | Lịch Active `next_due_date=NULL` (chưa set) **KHÔNG lọt** items (mirror bẫy `ifnull '0001-01-01'` của calib); KHÔNG lấp `limit` đẩy lịch overdue thật ra ngoài. | 🔴 Viết mới |
| TC-DUEPM-03 (status filter) | Lịch `Paused`/`Suspended` (dù due) **KHÔNG lọt**; chỉ `Active`. | 🔴 Viết mới |
| TC-DUEPM-04 (`days_left` signed) | Lịch `next_due_date < today` → `days_left` **âm** (quá hạn); `==today` → `0`; future → dương. Server-derived — KHÔNG re-derive client. | 🔴 Viết mới |
| TC-DUEPM-05 (window + limit) | `days=0` → chỉ lịch `next_due_date <= today`; `limit` cắt số dòng trang-đầu (KHÔNG pagination meta). | 🔴 Viết mới |
| TC-DUEPM-06 (`last_pm_date` nullable) | Lịch chưa từng chạy PM (`last_pm_date=NULL`) VẪN trả (item `last_pm_date=None`) — KHÔNG bị loại (KHÁC `next_due_date` filter is-set). | 🔴 Viết mới |

**Contract (`test_mobile_oas.py::TestMobileDuePmSchedulesContract`, +7 TC):** a=path+opId `getDuePmSchedules`+GET+tag `pm`; b=2 typed param days/limit integer-default-required:false; c=Item 9-field CLOSED-VERBATIM 0-extra; d=`days_left`/`next_due_date` NON-nullable ∧ `last_pm_date`/`responsible_technician` nullable; e=`DuePmScheduleListPage` EXACT 2-key NO-pagination; f=200 oneOf[Env,Error] 0-discr + Envelope CLOSED; g=naming-guard + live-signature parity `{days,limit}`.

**Đếm đồng bộ (grep-verify @source TRƯỚC bump — đa-phiên race):** `_EXPECTED_TEST_COUNT` 767→774 · path/opId 84→85 · `c5`/`_PARITY_BUSINESS_PATHS` 73→74 · `_MVP_LIST_ENVELOPE` 12→13 (+`_DUE_PM_SCHEDULES_PATH`) · `test_mobile_docset` `_GUARD_SUITE_EXPECTED["test_mobile_oas.py"]` 767→774 + `_GUARD_SUITE_SUM` 910→917 + `_MOBILE_OAS_TOTAL` 936→943. `bench --site miyano run-tests` → **'Ran N OK' THẬT** (KHÔNG false-green); 0 `bench migrate`; NEW `.py` → worker reload PENDING USER (KHÔNG curl-verify LIVE — LL-DEPLOY-07).

## IV.3. Component → Test mapping

| Component (I.1) | Test ID | Test layer | Coverage % | Risk priority (I.3) |
|---|---|---|---|---|
| `validate_work_order` (gate) | `TestPMCompletionGate` (4 cases) | Unit | *(Cần khảo sát)* | Critical |
| `create_schedule` | `TestPMSchedule` (4 cases) | Unit/Integration | *(Cần khảo sát)* | Medium |
| WO lifecycle | `TestPMWorkOrder` (5 cases) | Integration | *(Cần khảo sát)* | Critical |
| `backfill_pm_schedules_for_due_assets` | `TestPMBackfillAndSupervisor` (3 cases) | Unit/Cron | *(Cần khảo sát)* | Critical |
| `generate_pm_work_orders_from_schedule` | `TestGeneratePMWorkOrders` | Unit/Cron | ⬜ Planned | Critical |
| `_create_cm_wo_from_failure` | `TestHandleFailures` | Unit | ⬜ Planned | Critical |
| Workflow 13 transitions | `test_imm08_workflow.py` | Integration | ⬜ Planned | Critical |
| API endpoints (23) | `test_imm08_api.py` | API | ⬜ Planned | High |
| PM Task Log immutability | `test_audit_trail_immutable` | Integration | ⬜ Planned | High |

---

# Phần V — UAT Script

## V.1. Phạm vi UAT

- **In-scope**: auto-create PM WO + idempotency (BR-08-01/04); happy submit + lifecycle update (BR-08-03/05/08); Overdue + escalation email (BR-08-05); Fail-Minor → CM Medium (BR-08-09); Fail-Major → CM Critical + Out of Service (BR-08-04/09); Class III ảnh bắt buộc (BR-08-06); reschedule (VR-08-09); PM Task Log immutable (BR-08-10); hook IMM-04 → IMM-08; Calendar + Dashboard; mobile checklist UX.
- **Out-of-scope**: load testing (Phần III.8), security (Phần VI), mobile offline sync, calibration WO (IMM-11), holiday list integration.
- **Pre-condition**: UAT site `uat.assetcore.vn` deploy bản mới nhất; seed `bench --site uat.assetcore.local execute assetcore.scripts.uat.uat_imm08.setup_seed`; tester accounts active (V.2); Chrome/Edge ≥ 120.

## V.2. Tester accounts

| Username | Role (thực tế trong fixtures) | Vai trò UAT |
|---|---|---|
| `pmmgr.test@hospital.vn` | PM Manager | Phân công, reschedule, hủy, Calendar, Dashboard |
| `pmuser.test@hospital.vn` | PM User | Điền checklist, upload ảnh, submit, báo Major |
| `auditor.test@hospital.vn` | AssetCore Auditor | Xem Dashboard KPI (read-only), verify audit trail |
| `sysuser.test@hospital.vn` | AssetCore System User | Cover FORBIDDEN case (read-only, không mutate) |

Mật khẩu UAT: `Assetcore@2026` (reset sau UAT). Phải có account role thấp (`AssetCore System User`) để cover FORBIDDEN.

## V.3. Test data đã seed

| DocType | Số lượng | Ghi chú |
|---|---|---|
| AC Asset | 4 | SEED-PM-01 (Class II Quarterly), SEED-PM-02 (Class II Annual, overdue), SEED-PM-03 (Class III Quarterly), SEED-PM-04 (Class II, Out of Service) |
| PM Schedule | 4 | gắn với 4 assets trên |
| PM Checklist Template | 1 | ≥ 5 items (≥ 1 critical), Class II + Class III variant |
| Users | 4 | 4 tester accounts (V.2) |

Reset script: `bench --site uat.assetcore.local execute assetcore.scripts.uat.uat_imm08.setup_seed`.

## V.4. UAT Scenarios — Suy ra từ US + Activity

Mỗi scenario theo template §Phụ lục A. ID `UAT-IMM-08-NN`.

### UAT-IMM-08-01 — Tự động tạo PM Work Order + Idempotency

**Liên kết**: US-08-01, BR-08-01, BR-08-04
**Role tester**: Scheduler (chạy thủ công)
**Kỹ thuật**: Use Case happy + idempotent
**Mục tiêu**: Scheduler tạo PM WO đúng khi đến hạn; không tạo bản sao.

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | `bench execute assetcore.services.imm08.generate_pm_work_orders_from_schedule` | Không lỗi, log `N WOs created` | ☐ |
| 2 | Truy cập `/pm/work-orders?asset_ref=SEED-PM-01` | 1 PM WO status=Open, due hôm nay | ☐ |
| 3 | Email PM Manager | Email `[AssetCore] N PM Work Order mới hôm nay` | ☐ |
| 4 | Mở `/pm/calendar` | SEED-PM-01 đúng ngày, màu Open | ☐ |
| 5 | Chạy lại scheduler | KHÔNG tạo WO thứ 2 (idempotent AC-2) | ☐ |
| 6 | SEED-PM-04 `status=Out of Service`, chạy scheduler | KHÔNG tạo WO (BR-08-04) | ☐ |

**Post-condition**: 1 WO cho SEED-PM-01; audit trail có entry tương ứng. **Acceptance**: 6/6 step Pass.

### UAT-IMM-08-02 — Happy path: Phân công + Submit đúng hạn

**Liên kết**: US-08-02, BR-08-03, BR-08-05, BR-08-08, BR-08-10
**Role tester**: PM Manager → PM User
**Kỹ thuật**: Use Case happy + State Transition

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | `pmmgr` mở SEED-PM-01, "Phân công" → `pmuser` | status=In Progress, assigned_to set | ☐ |
| 2 | `pmuser` mở WO | checklist clone từ template hiển thị | ☐ |
| 3 | Submit khi 1 item chưa điền result | block BR-08-08 "Tất cả mục checklist phải có kết quả…" | ☐ |
| 4 | Điền tất cả = Pass, tick sticker, duration=45 | nút Hoàn thành enable | ☐ |
| 5 | Click "Hoàn thành PM" | status=Completed, `is_late=false` | ☐ |
| 6 | Kiểm tra PM Schedule | `next_due_date = completion + interval` (BR-08-03) | ☐ |
| 7 | Kiểm tra PM Task Log | 1 entry, immutable | ☐ |
| 8 | Thử update PM Task Log qua UI | block (BR-08-10) | ☐ |

**Post-condition**: PM Schedule advance, Task Log tạo. **Acceptance**: 8/8 step Pass.

### UAT-IMM-08-03 — Overdue + Escalation email

**Liên kết**: US-08-04, BR-08-05
**Role tester**: Scheduler → PM Manager
**Kỹ thuật**: Use Case alt + State Transition

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | SEED-PM-02 due = today-10, status=Open | setup đúng | ☐ |
| 2 | Chạy job đánh dấu Overdue | log `N WOs marked Overdue` | ☐ |
| 3 | Kiểm tra WO | status = Overdue | ☐ |
| 4 | Dashboard `/pm/dashboard` | WO trong bảng "Quá hạn", màu đỏ | ☐ |
| 5 | Email PM Manager (8 ≤ 10 ≤ 30 ngày tier) | escalation email | ☐ |
| 6 | `pmuser` submit Pass | `is_late=true`, `days_late=10` | ☐ |

**Acceptance**: 6/6 step Pass.

### UAT-IMM-08-04 — Fail-Minor → CM WO tự sinh

**Liên kết**: US-08-02 (variant), BR-08-09, BR-08-02
**Role tester**: PM User
**Kỹ thuật**: Decision Table

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | `pmuser` điền 9/10 = Pass | — | ☐ |
| 2 | Item #4 (không Critical) = Fail-Minor + notes | notes bắt buộc khi Fail | ☐ |
| 3 | Item #10 = Pass, submit | Completed, overall_result="Pass with Minor Issues" | ☐ |
| 4 | Kiểm tra CM WO mới | `wo_type=Corrective`, `source_pm_wo` trỏ về WO, priority=Medium | ☐ |
| 5 | Asset.status | vẫn Active (BR-08-09 Minor) | ☐ |

**Acceptance**: 5/5 step Pass.

### UAT-IMM-08-05 — Major Failure → Asset Out of Service

**Liên kết**: US-08-03, BR-08-04, BR-08-06, BR-08-09
**Role tester**: PM User → PM Manager
**Kỹ thuật**: Use Case exception + State Transition

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | `pmuser` mở SEED-PM-03 (Class III) | banner "Class III ⚠ Cần ảnh" | ☐ |
| 2 | Submit không upload ảnh | block BR-08-06 "Class III bắt buộc ảnh" | ☐ |
| 3 | 1 item Critical = Fail-Major | nút "Báo lỗi nghiêm trọng" highlight | ☐ |
| 4 | Click + description ≥ 10 ký tự + confirm | WO status = Halted–Major Failure | ☐ |
| 5 | Asset status | Out of Service (BR-08-04) | ☐ |
| 6 | CM WO mới | priority=Critical, `source_pm_wo` đúng, notes `[MAJOR FAILURE]` | ☐ |
| 7 | Email khẩn PM Manager | HTML email trong 5 phút (US-08-03 AC2) | ☐ |
| 8 | Chạy lại scheduler | KHÔNG tạo PM WO mới cho SEED-PM-03 (BR-08-04) | ☐ |

**Acceptance**: 8/8 step Pass.

### UAT-IMM-08-06 — Reschedule PM (VR-08-09)

**Liên kết**: US-08-06, VR-08-09
**Role tester**: PM Manager
**Kỹ thuật**: BVA (reason length boundary)

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | `pmmgr` mở WO In Progress, "Thiết bị bận - hoãn" | dialog hiện | ☐ |
| 2 | reason = "Bận" (4 ký tự) | block VR-08-09 "Lý do hoãn tối thiểu 5 ký tự" | ☐ |
| 3 | reason ≥ 5 ký tự + new_date | WO status = Pending–Device Busy | ☐ |
| 4 | Mở `/pm/calendar` | WO ngày mới, màu Pending | ☐ |

**Acceptance**: 4/4 step Pass.

### UAT-IMM-08-07 — Hook IMM-04 → IMM-08 auto-tạo PM Schedule

**Liên kết**: US-08-07, BR-08-07
**Role tester**: PM User (commissioning)
**Kỹ thuật**: Use Case + cross-module

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | Submit Asset Commissioning (asset_category có template) | submit thành công | ☐ |
| 2 | Kiểm tra PM Schedule | 1 record mới, naming `PMS-{asset}-{pm_type}` | ☐ |
| 3 | `next_due_date` | = commissioning_date + interval | ☐ |
| 4 | Chạy scheduler ngay | KHÔNG tạo WO (next_due > today + alert_days_before) | ☐ |

**Acceptance**: 4/4 step Pass.

### UAT-IMM-08-08 — Permission verify (FORBIDDEN)

**Liên kết**: 02 §Business Rules, VI.1 DocPerm
**Role tester**: tất cả roles
**Kỹ thuật**: EP (permission partition)

| Role | Action | Expected | Pass/Fail |
|---|---|---|---|
| PM User | Điền checklist + submit | ✅ Allow | ☐ |
| PM User | Hủy phiếu (Cancel) | ❌ FORBIDDEN | ☐ |
| PM User | Delete PM WO | ❌ FORBIDDEN | ☐ |
| PM Manager | Phân công + reschedule + cancel | ✅ Allow | ☐ |
| AssetCore Auditor | Xem Dashboard | ✅ Allow | ☐ |
| AssetCore Auditor | Submit PM result | ❌ FORBIDDEN | ☐ |
| AssetCore System User | assign_technician | ❌ FORBIDDEN (403) | ☐ |
| AssetCore Super Admin | Delete PM WO | ✅ Allow | ☐ |

**Acceptance**: 8/8 row Pass.

## V.5. Tổng hợp kết quả & Bug found

| Scenario | Status | Tester | Ngày | Ghi chú |
|---|---|---|---|---|
| UAT-IMM-08-01 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-02 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-03 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-04 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-05 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-06 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-07 | ☐ Pass / ☐ Fail / ☐ Block | | | |
| UAT-IMM-08-08 | ☐ Pass / ☐ Fail / ☐ Block | | | |

**Bug list**:

| Issue ID | Severity (Blocker/Major/Minor/Trivial) | Mô tả | Fix status |
|---|---|---|---|
| (điền khi phát sinh) | | | |

**Acceptance**: ≥ 95% PASS; UAT-IMM-08-01/02/03/05 **bắt buộc** Pass; Blocker = 0, Major ≤ 2 (có workaround documented).

**Sign-off**:

| Vai trò | Người | Ngày | Chữ ký |
|---|---|---|---|
| BA Lead | | | |
| QA Lead | | | |
| Module Owner (PTP Khối 2 / Workshop) | | | |
| Đại diện end-user (PM Manager) | | | |

---

# Phần VI — Security Review (gate)

## VI.1. RBAC

**Role definitions** (`fixtures/role.json` + `role_profile.json`). Role liên quan IMM-08: AssetCore Super Admin, PM Manager, PM User, AssetCore Auditor, AssetCore System User.

**DocPerm matrix — `PM Work Order`** (ground truth `pm_work_order.json`):

| Role | Read | Write | Create | Submit | Cancel | Delete |
|---|---|---|---|---|---|---|
| AssetCore Super Admin | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PM Manager | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| PM User | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| AssetCore Auditor | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| AssetCore System User | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |

**DocPerm matrix — `PM Task Log`** (`in_create=1` — immutable sau khi tạo):

| Role | Read | Create | Write | Delete |
|---|---|---|---|---|
| AssetCore Super Admin | ✅ | ✅ | ✅ | ✅ |
| PM Manager | ✅ | ✅ | ✅ | ✅ |
| PM User | ✅ | ✅ | ✅ | ❌ |
| AssetCore Auditor | ✅ | ❌ | ❌ | ❌ |
| AssetCore System User | ✅ | ❌ | ❌ | ❌ |

> **Anti-FP / cảnh báo bảo mật**: `PM Task Log` hiện cho PM Manager + Super Admin **Write=1** và PM User Write=1, trái với mục tiêu immutable của BR-08-10 (immutability chỉ dựa vào `in_create=1`). **Cần khảo sát / siết DocPerm Write=0** cho mọi role để đảm bảo ISO 13485:7.5.9. → để ngỏ ở DoD.

**Field-level permission (permlevel)**: hiện tại `is_late` / `days_late` là KPI nhạy cảm nhưng `days_late` *(Cần khảo sát — field không thấy trong pm_work_order.json; chỉ có `duration_minutes` Int)*. Đề xuất permlevel 1 cho field lateness KPI.

**User Permission (row-level)**: PM User chỉ thấy/sửa WO `assigned_to = session.user`; PM Manager / Auditor read-all. Thực thi qua `permission_query_conditions`. Decision Table: mỗi (role × action × state) là 1 row → Allow/Deny (xem VI.1 matrix).

## VI.2. API security

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| Whitelist hygiene | ✅ | 23 `@frappe.whitelist`; mutating endpoint dùng `methods=["POST"]` (reschedule_pm, create/update/delete schedule & template) |
| CSRF | ✅ | Frappe default `X-Frappe-CSRF-Token` |
| Input validation | ✅ | `name` validate qua `frappe.get_value` / service raise `NOT_FOUND`; JSON parse → `INVALID_PARAMS` |
| SQL injection | ✅ | Frappe ORM parameterized; không raw f-string SQL trong `imm08.py` |
| Rate limit | ⚠️ Roadmap | Cần cấu hình cho `report_major_failure` + `submit_pm_result` |

## VI.3. Audit trail integrity

Mỗi PM WO Completed sinh `PM Task Log` (`in_create=1`). Mọi state change (Completed, Halted–Major Failure, Overdue, Cancelled) sinh `IMM Audit Trail` qua `lifecycle.log_audit_event()`. Hash chain SHA-256: `hash = SHA256(prev_hash + canonical_json(event))`. Verify: `verify_audit_chain(asset) → bool`. Test tamper → III.5. Retention ≥ 5 năm (NĐ98/2021/NĐ-CP Điều 15). → Trace III.5.

## VI.4. Authentication & session

| Hạng mục | Config |
|---|---|
| Login | Frappe default — username + password |
| Session timeout | 8 giờ |
| Lockout | 3 lần fail → lock 15 phút |
| Password policy | ≥ 8 ký tự, 1 hoa, 1 số |
| API key | per-user, rotate 90 ngày |
| 2FA | Roadmap Phase 2 |

## VI.5. Data sensitivity

| Loại | Trường | Sensitivity | Bảo vệ |
|---|---|---|---|
| Kết quả checklist | `pm_checklist_result.result` | Internal | Role permission |
| KPI lateness | `is_late` (+ days_late nếu có) | Confidential | đề xuất permlevel 1 |
| Ghi chú kỹ thuật | `technician_notes` | Internal | Role permission |
| Ảnh thiết bị | Photo attachments | Internal | Role permission |
| Dữ liệu bệnh nhân | KHÔNG lưu | N/A | IMM-08 KHÔNG lưu patient data |

## VI.6. Vendor isolation

Vendor External KHÔNG có quyền trên `PM Work Order` trong DocPerm mặc định (không nằm trong 5 role được cấp quyền). Vendor technician hoạt động qua `AC Authorized Technician` (IMM-03), tách biệt PM internal flow. Nếu mở rộng: chỉ thấy WO `vendor_assigned = session.user`; KHÔNG thấy chi phí / lateness KPI / audit trail vendor khác; KHÔNG export bulk. → Test ở III.6 (low-role API call).

## VI.7. Secrets management

`site_config.json` không commit git. Email alert token lưu `frappe.conf`, không hardcode. Backup encrypt at-rest off-site (S3) theo `08_Deployment.md`. Secret scan CI: `detect-secrets` pre-commit hook.

## VI.8. Logging & monitoring

| Sự kiện | Log level | Where | Alert? |
|---|---|---|---|
| Major Failure phát hiện | CRITICAL | `frappe.log_error` + Audit Trail + email | ✅ PM Manager |
| PM WO Overdue > 30 ngày | ERROR | scheduler log | ✅ BGĐ |
| Scheduler `generate_pm_work_orders_from_schedule` không chạy | WARNING | Frappe scheduler log | ✅ Admin |
| PM Task Log tamper attempt | ERROR | `frappe.log_error` | ✅ Admin |
| Audit chain verify fail | ERROR | `frappe.log_error` | ✅ Admin |
| API 4xx (submit fail) | INFO | Frappe access log | ❌ |

PII / token KHÔNG vào log.

## VI.9. Threat model (STRIDE-lite)

| Threat | Vector | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| **Spoofing** — PM User | Giả mạo session PM User | Low | High | Session HttpOnly + SameSite; row-level permission |
| **Tampering** — PM Task Log | Sửa DB trực tiếp | Low | Critical | `in_create=1`; test immutability; **cần siết Write=0 DocPerm** |
| **Tampering** — next_pm_date | Sửa tắt để skip PM | Low | High | `update_pm_schedule_after_completion` enforce BR-08-03; audit trail |
| **Repudiation** — Completion | PM User phủ nhận đã submit | Low | High | PM Task Log + IMM Audit Trail hash chain + actor field |
| **Info Disclosure** — KPI | low-role xem lateness KPI | Low | Medium | đề xuất permlevel 1; Auditor/System User read-only |
| **Denial of Service** — Scheduler | overload 10k+ WO/ngày | Medium | Medium | batch theo run; index `status + next_due_date`; skip Out of Service |
| **Elevation of Privilege** — Cancel/assign | low-role gọi `assign_technician`/cancel | Low | High | DocPerm (PM User Cancel=0); FORBIDDEN; row-level permission |

## VI.10. Penetration test

Trước release đầu tiên (go-live bệnh viện): Burp/OWASP ZAP scan `uat.assetcore.vn` (0 High/Critical open); sqlmap mode safe trên `submit_pm_result` + `report_major_failure`; CSRF test (curl không token); role escalation (`assign_technician` với AssetCore System User → 403). Report lưu `docs/security/pentest_imm08_v1.md`.

## VI.11. Sign-off

| Vai trò | Người | Ngày | Quyết định |
|---|---|---|---|
| QA Lead | | | ☐ Pass / ☐ Pass with conditions / ☐ Fail |
| Security Officer | | | ☐ Pass / ☐ Pass with conditions / ☐ Fail |
| Tech Lead | | | ☐ Pass / ☐ Pass with conditions / ☐ Fail |
| Module Owner (Workshop) | | | ☐ Pass / ☐ Pass with conditions / ☐ Fail |

**Điều kiện go-live**: tất cả Sign-off Pass hoặc Pass with conditions (workaround documented).

---

# Phần VII — Code Quality

## VII.1. Tool matrix

| Tool | Mục tiêu | Target | Cadence |
|---|---|---|---|
| **SonarQube** (BE Python) | Bug 0 Critical, code smell ≤ 5, duplication ≤ 3%, coverage ≥ 70%, security hotspot review 100% | Quality Gate pass | Mỗi PR (CI gate) |
| **Lighthouse** (FE — PMDashboardView) | Performance ≥ 90, Accessibility ≥ 95, Best Practices ≥ 90, SEO ≥ 80 | ≥ target | Mỗi release + monthly |
| **ESLint + vue-tsc** (FE) | 0 error, 0 warning prod build | pass | Mỗi PR FE (CI gate) |
| **ruff / black** (BE Python) | 0 error, format PEP8 | pass | Mỗi PR (CI gate) |
| **Bundle size** (FE chunk imm08) | main ≤ 250 KB gzip, async ≤ 80 KB gzip | ≤ budget | Mỗi PR FE (CI report) |

## VII.2. Cadence

- SonarQube: mỗi PR (CI gate, fail nếu Quality Gate fail).
- Lighthouse: mỗi release lớn + monthly audit.
- ESLint / ruff: mỗi PR (CI gate).
- Bundle size: mỗi PR FE (CI report, fail nếu vượt budget).

Screenshot SonarQube + Lighthouse gắn vào `09_Release.md` §Release Notes khi báo cáo final.

---

# Phụ lục A — Template per UAT scenario

```markdown
### UAT-IMM-08-<NN> — <Tên>

**Liên kết**: US-<NN>, AC<N>, BR-<NN>, ACT-<NN>
**Role tester**: <…>
**Kỹ thuật áp dụng**: Use Case happy / Use Case alt / EP permission / State Transition
**Mục tiêu**: <1 câu>
**Pre-condition**: <data state cần có>

| Step | Hành động | Kết quả mong đợi | Pass/Fail |
|---|---|---|---|
| 1 | <…> | <…> | ☐ |
| 2 | <…> | <…> | ☐ |

**Post-condition**: <data state sau khi pass>
**Acceptance**: Tất cả step Pass + audit trail có entry tương ứng.
```

# Phụ lục B — Template per Test Case (unit/integration/API)

```markdown
### TC-IMM-08-<LAYER>-<NN> — <Tên>

**Component (I.1)**: <…>
**Liên kết**: US-<NN> | BR-<NN> | ACT-<NN>
**Kỹ thuật (II.1/II.2)**: BVA boundary `reason length = 4`
**Priority (I.3)**: Critical / High / Medium / Low
**Test type**: Unit / Integration / API / E2E
**Pre-condition**: <fixture / state setup>

**Input**:
- <field>: <value>

**Steps**:
1. <…>
2. <…>

**Expected**:
- ServiceError(code=VALIDATION, message contains "BR-08-08")
- doc.workflow_state unchanged

**Post-condition**: <DB rollback / fixture cleanup>
```

# Phụ lục C — Workflow State Transition Test template

```markdown
### TC-IMM-08-WF-<NN> — <action>: <from> → <to>

**Workflow JSON**: `assetcore/assetcore/workflow/imm_08_pm_workflow.json`
**Role required**: <…>
**Pre-condition**: doc.workflow_state = <from>, gate <Gx> đã pass
**Action**: apply_workflow(doc, "<action>")
**Expected (happy)**: doc.workflow_state = <to>, docstatus = <…>, audit entry created
**Expected (negative role)**: PermissionError / FORBIDDEN
**Expected (gate fail)**: ServiceError(code=VALIDATION, message contains "<BR-08-xx>")
```

---

# DoD — File 07 hoàn chỉnh

## I. Test Analysis
- [x] I.1 Component Inventory liệt kê đủ artefact (21 component, so 04/05/06)
- [x] I.2 mỗi US / BR / Activity có ≥ 1 dòng map
- [x] I.3 Risk priority gán cho mọi component (không trống)
- [x] I.4 Scope ghi rõ out-of-scope kèm lý do

## II. Test Design Techniques
- [x] II.1 chọn ≥ 4 black-box techniques (EP + BVA + Decision Table + State Transition)
- [x] II.2 white-box criteria (statement + branch + MC/DC gate)
- [x] II.3 mapping component → kỹ thuật đầy đủ

## III. Test Plan
- [x] Test class structure cho service public function (I.1)
- [x] ≥ 1 happy + 1 negative test mỗi function (đã có 5 class Live; còn 5 class Planned)
- [x] Workflow transitions liệt kê 100% (13 transition = JSON)
- [ ] Workflow transition test viết đủ (hiện ⬜ Planned — chưa có `test_imm08_workflow.py`)
- [ ] Audit chain test (intact + tampered) — ⬜ Planned, chưa implement
- [ ] API test ≥ 60% coverage + permission matrix — ⬜ Planned (`test_imm08_api.py` chưa có)
- [x] Performance target xác định
- [x] CI command xác định (`bench run-tests --module …`)
- [ ] **SonarQube Quality Gate pass** + **Lighthouse ≥ target** — chưa chạy/đo, target xác định

## IV. Traceability
- [x] IV.1 US → Test: mọi US có ≥ 1 Test ID
- [x] IV.2 BR → Test: mọi BR có happy + negative (nhiều ⬜ Planned)
- [ ] IV.3 Component → Test: Critical/High đạt coverage target III.10 — coverage % *(Cần khảo sát)*, chưa đo

## V. UAT
- [x] Mỗi US có ≥ 1 UAT scenario
- [x] ≥ 1 negative + permission + audit verify scenario
- [ ] Test data seed script chạy được — `uat_imm08.py` *(Cần khảo sát tồn tại)*
- [x] Tester accounts đủ role (gồm AssetCore System User cho FORBIDDEN)
- [x] Sign-off section sẵn sàng

## VI. Security
- [x] DocPerm matrix đầy đủ (Decision Table) — ground truth từ JSON
- [ ] Mọi field nhạy cảm có permlevel ≠ 0 — lateness KPI chưa set permlevel; cần siết
- [ ] SQL injection + CSRF test pass — chưa chạy pentest (target xác định)
- [ ] Audit chain test pass (intact + tampered) — ⬜ Planned
- [ ] Vendor isolation test pass (low-role API call) — ⬜ Planned
- [x] Threat model đủ 6 STRIDE với mitigation
- [x] Sign-off section sẵn sàng

## VII. Code Quality
- [ ] SonarQube Quality Gate pass — chưa chạy
- [ ] Lighthouse ≥ target — chưa chạy
- [ ] Bundle size ≤ budget — chưa đo
- [x] Screenshot báo cáo gắn vào file 09 — quy trình documented

## VIII. CR-74 — Read-gate CHI TIẾT (getPmWorkOrder) · bộ TC bắt buộc (2026-07-25)

> Spec: [`05_API_Specification.md` §12](./05_API_Specification.md) · SSoT: [ADR-IMM00-LIST-SCOPE §9](../imm-00/ADR-IMM00-LIST-SCOPE.md).
> **Suite:** `bench --site miyano run-tests --app assetcore --module assetcore.tests.imm08.test_imm08` (+ `test_rowscope_docperm_gate` · `test_rowscope_invariant` · `test_rowscope_scope_guard`). **DoD = suite XANH, KHÔNG curl** (`.py` prod dirty dưới gunicorn `--preload` ⇒ BLOCKED-RELOAD).

### VIII.1 Fixture tối thiểu (dựng 1 lần, dùng chung 6 TC)

| Ký hiệu | Là gì | Ràng buộc |
|---|---|---|
| `USER_NOPERM` | user **đăng nhập được** nhưng **0 DocPerm read** trên `PM Work Order` | vd persona `Calibration User` / `Corrective User` (0 DocPerm read trên `PM Work Order` — bảng ADR §8.5). **KHÔNG** dùng Guest (Guest → dispatcher-403/401, sai loại lỗi) |
| `USER_OWNER` | persona `PM User` — `assigned_to` == chính mình | phải có DocPerm read |
| `USER_OTHER` | persona `PM User` khác — **không** được giao phiếu đang test | phải có DocPerm read (để phân biệt trục ROW với trục ROLE) |
| `USER_SENIOR` | `PM Manager` hoặc `AssetCore Auditor` | chứng minh 0 regress |
| `REC_OWNED` | 1 bản ghi `PM Work Order` có `assigned_to` = `USER_OWNER` | |
| `REC_FOREIGN` | 1 bản ghi `PM Work Order` có `assigned_to` = `USER_OWNER`, dùng khi đăng nhập `USER_OTHER` | |
| `NAME_GHOST` | chuỗi PK **không tồn tại** (vd `"PMWO-9999-99999"`) | dùng cho cặp TC existence-oracle |

> 🔴 **BẮT BUỘC `frappe.set_user(...)` cho MỌI TC** + `frappe.set_user("Administrator")` trong `tearDown`. `frappe/permissions.py:107-109` trả `True` ngay cho Administrator ⇒ chạy bằng Administrator = **xanh giả** (đúng bài học INV-ROWSCOPE-4/6).

### VIII.2 Bộ TC

| TC | User | Input | Kỳ vọng (assert) | INV |
|---|---|---|---|---|
| `TC-PM-DETAILGATE-01` | `USER_NOPERM` | `REC_OWNED` | `env["success"] is False` · `env["code"] == "FORBIDDEN"` · `env["http_status"] == 403` · **KHÔNG raise** · `set(env) & {"asset_ref", "overall_result", "technician_notes", "checklist_results"} == set()` | INV-DETAIL-1 |
| `TC-PM-DETAILGATE-02` | `USER_OTHER` | `REC_FOREIGN` | `code == "FORBIDDEN"` · `http_status == 403` (hook `pm_work_order_has_permission` — `assigned_to` **và** `supervisor` đều KHÁC `USER_OTHER`) | INV-DETAIL-2 |
| `TC-PM-DETAILGATE-03` | `USER_SENIOR` | `REC_OWNED` | `env["success"] is True` · payload **byte-identical** snapshot baseline (so khoá + giá trị) | INV-DETAIL-4 |
| `TC-PM-DETAILGATE-04` | `USER_NOPERM` | `NAME_GHOST` | envelope **giống hệt** `TC-PM-DETAILGATE-01` (cùng `code` + `http_status`) ⇒ 0 existence-oracle | INV-DETAIL-5 |
| `TC-PM-DETAILGATE-05` | `USER_OWNER` | `NAME_GHOST` | `code == "NOT_FOUND"` · `http_status == 404` — **GIỮ NGUYÊN** | INV-DETAIL-6 |
| `TC-PM-DETAILGATE-06` | `Vendor Engineer` ngoài scope | `REC_OWNED` | `code == "FORBIDDEN"` · **KHÔNG** 500 · **KHÔNG** traceback ⇒ chứng minh lớp `assert_vendor_can_access` vẫn sống | INV-DETAIL-7 |

### VIII.3 Chống vacuous (BẮT BUỘC ghi bằng chứng vào báo cáo vòng)

1. **Mutation gate:** gỡ `assert_doctype_read_permission` khỏi `services/imm08.py::get_work_order` ⇒ `TC-PM-DETAILGATE-01` và `TC-PM-DETAILGATE-04` PHẢI **ĐỎ**. Hoàn nguyên ⇒ xanh.
2. **Mutation guard tĩnh:** cùng thao tác trên ⇒ `test_rowscope_scope_guard::TestRowScopeStaticGuard` **G5** PHẢI **ĐỎ**.
3. **Anti-false-green:** TC-01 phải assert **cả 3** (`success`/`code`/`http_status`) — chỉ assert `success is False` sẽ **không** phân biệt 403 với 404/422.
4. **Anti-leak:** TC-01/02 assert **tập khoá** của envelope, KHÔNG chỉ `"asset_ref" not in env` (khoá lồng trong `data` vẫn rò nếu quên).

---

## IX. AC-CR-77 — `available_actions[]` server-driven 4 CTA · bộ TC bắt buộc (2026-07-26)

> Hợp đồng: [`05 §13`](./05_API_Specification.md) · code-shape: [`04 §4.3`](./04_Backend_Design.md) · FE: [`06 §3.4.a`](./06_Frontend_Design.md).
> **Lệnh chấm (DoD):** `bench --site miyano run-tests --module assetcore.tests.imm08.test_imm08` · `...test_mobile_oas` · `...test_mobile_docset` — **timeout tool ≥ 600000 ms**, module-isolated. **KHÔNG curl** (BLOCKED-RELOAD gunicorn `--preload` — worker chưa nạp `.py` mới; 417/403 lúc curl là **stale worker**, KHÔNG phải bug). **KHÔNG `bench migrate`**, **KHÔNG `npm run build`**.

### IX.1 Fixture tối thiểu (dựng 1 lần, dùng chung)

| Fixture | Nội dung |
|---|---|
| `WO_BY_STATUS[s]` | 1 PM Work Order cho **mỗi** trong 7 status (`Open`, `In Progress`, `Pending–Device Busy`, `Overdue`, `Completed`, `Halted–Major Failure`, `Cancelled`) — `assigned_to` **set**, bảng kiểm **≥1 mục** (để cô lập tầng `transition`) |
| `WO_NO_TECH` | `Open`, `assigned_to` **rỗng** |
| `WO_EMPTY_CHECKLIST` | `In Progress`, **0** dòng `checklist_results` |
| `WO_BOGUS_STATUS` | dict/doc giả với `status = ""` và `status = "BOGUS"` (không cần persist nếu builder nhận doc-like) |
| Personas | `USER_FULL` (đủ `pm.write` + `pm.submit` + `pm.reschedule`) · `USER_NOCAP` (0 cap PM nhưng **có** DocPerm read) — **BẮT BUỘC `frappe.set_user(...)`**, chạy bằng Administrator = **xanh giả** |

> ♻️ **Dọn dẹp:** mọi fixture phải xoá ở `tearDownClass` (bài học: tool-timeout kill giữa chừng ⇒ rác DB ⇒ suite ĐỎ giả). Đặt timeout ≥600000ms.

### IX.2 Bộ TC — `assetcore/tests/imm08/test_imm08.py::TestPmAvailableActions`

| TC | Điều kiện | Kỳ vọng | INV |
|---|---|---|---|
| `TC-PMCTA-01` | `USER_FULL`, mọi WO | `len(available_actions) == 4` · `keys == [start_work, submit_result, reschedule, report_major_failure]` (đúng thứ tự) · mỗi phần tử **đúng 5 khoá** `{key,label,route,enabled,reason}` · `route == ""` | INV-PMCTA-3 |
| `TC-PMCTA-02` | `USER_FULL`, **7 status + `""` + `"BOGUS"`** | bảng chân trị `05 §13.5` khớp **9/9 hàng × 4 cột** | INV-PMCTA-7 |
| `TC-PMCTA-03` | như trên | `enabled is False` ⟹ `reason != ""`; `enabled is True` ⟹ `reason == ""` — **mọi** ô | INV-PMCTA-1 |
| `TC-PMCTA-04` | như trên | mọi `reason` ∈ 4 hằng VI (`05 §13.4`); **0** ký tự EN rò (assert `reason` không chứa mã status thô: `"In Progress"`, `"Halted"`, `"Pending"`, `"Completed"`, `"Cancelled"`, `"Overdue"`, `"Open"`) | INV-PMCTA-2 |
| `TC-PMCTA-05` | resolve động | với mỗi spec: `fn = getattr(assetcore.api.imm08, spec["endpoint"])` **tồn tại** ∧ `fn in frappe.whitelisted`; **`"cancel"` ∉ keys** ∧ `"Cancelled" ∉ {s["target"] for s in _PM_ACTION_SPECS}` | INV-PMCTA-4 |
| `TC-PMCTA-06` | AST `assetcore/api/imm08.py` | với 4 endpoint: literal trong `rbac.require("…")` == `spec["cap"]` (parse AST, **KHÔNG** chép tay) ⇒ `pm.write`/`pm.submit`/`pm.reschedule`/`pm.write` | INV-PMCTA-5 |
| `TC-PMCTA-07` | `USER_NOCAP`, WO `Open` | `start_work.enabled is False` · `reason == _PM_ACTION_REASON_CAPABILITY` (**không** phải reason transition — chứng minh đúng bậc ưu tiên) | INV-PMCTA-1/2 |
| `TC-PMCTA-08` **(A5)** | `USER_FULL`, `WO_EMPTY_CHECKLIST` | `submit_result.enabled is False` · `reason == _PM_ACTION_REASON_CHECKLIST_EMPTY`; **thêm 1 mục** ⇒ `enabled is True` · `reason == ""` | INV-PMCTA-6 |
| `TC-PMCTA-09` **(A5 parity)** | cùng WO 0-mục | ép `status='Completed'` + `save()` ⇒ raise `IMM08_CHECKLIST_EMPTY` **⟺** `submit_result.enabled is False` (advertise == enforce, **cùng điều kiện**) | INV-PMCTA-6 |
| `TC-PMCTA-10` | `USER_FULL`, `WO_NO_TECH` | `start_work.enabled is False` · `reason == _PM_ACTION_REASON_NO_TECHNICIAN`; gán `assigned_to` ⇒ `enabled is True` | INV-PMCTA-1 |
| `TC-PMCTA-11` | `USER_FULL`, 7 status | `reschedule.enabled` ⟺ `reschedule(name, new_date, reason)` **không** raise guard terminal — **7/7 khớp** | INV-PMCTA-8 |
| `TC-PMCTA-12` | hằng | `RESCHEDULE_CTA_STATES ⊆ RESCHEDULE_ACTION_STATES` ∧ `RESCHEDULE_ACTION_STATES == set(_PM_VALID_TRANSITIONS) - {Completed, Cancelled}` | ADR-IMM08-CTA-02 |
| `TC-PMCTA-13` **(A6)** | 7 status | `allowed_transitions` **byte-identical** baseline (giá trị **+ thứ tự**, gồm overlay `+Pending–Device Busy` ở Open/Overdue) · key-set cũ của payload bất biến, **chỉ thêm** `available_actions` | INV-PMCTA-9 |
| `TC-PMCTA-14` | gọi `get_work_order` ×3 | `count(IMM Audit Trail)` và `count(Asset Lifecycle Event)` **before == after**; `modified` của WO không đổi | INV-PMCTA-10 |

### IX.3 Guard hợp đồng OAS — `test_mobile_oas.py::TestMobilePmAvailableActionsParity` (9 TC `cr77_a..i`)

Danh sách TC + 4 counter cần cộng **delta +9**: xem `05 §13.9`. **Đọc số tại chỗ trước khi sửa** (số tuyệt đối trong doc có thể stale nếu CR khác landed xen giữa) — chấm theo **delta**, không theo số tuyệt đối.

### IX.4 FE (vitest) — `frontend/src/views/pm/pmWorkOrderServerDrivenCta.test.ts`

`FE-PMCTA-1..5` (`06 §3.4.a`) + `vue-tsc --noEmit` **0 lỗi**. Test phải đọc **DOM** (nút/disabled/tooltip), KHÔNG chỉ đọc store — state không được render = state chết.

### IX.5 Chống vacuous (BẮT BUỘC ghi bằng chứng vào báo cáo vòng)

1. **RED-before bắt buộc ≥2 TC:** `TC-PMCTA-05` (trước khi có `_PM_ACTION_SPECS` → ĐỎ vì thiếu khoá) và `TC-PMCTA-08` (trước khi có business_gate → `enabled` True dù bảng kiểm rỗng).
2. **Mutation gate cap:** đổi `_CAP_PM_SUBMIT` thành `"pm.write"` ⇒ `TC-PMCTA-06` PHẢI **ĐỎ**. Hoàn nguyên ⇒ xanh.
3. **Mutation gate cite:** rot 1 chữ số trong cite `services/imm08.py:<dòng> _build_pm_available_actions` (OAS) ⇒ `cr77_h` PHẢI **ĐỎ**.
4. **Mutation gate A6:** thêm 1 phần tử vào `allowed_transitions` ⇒ `TC-PMCTA-13` PHẢI **ĐỎ**.
5. **Anti-false-green:** `TC-PMCTA-02` phải so **cả `enabled` lẫn `reason`** — chỉ so `enabled` sẽ không bắt được reason rỗng/EN.
6. **KHÔNG chạy bằng Administrator** (`frappe/permissions.py:107-109` `return True` sớm ⇒ `rbac.can` luôn True ⇒ tầng capability **vacuous**).


---

## X. AC-CR-79 — Whitelist khoá `filters` (`list_pm_work_orders`) · bộ TC bắt buộc (2026-07-27) 🔴 SPEC

> Hợp đồng: [`05_API_Specification.md §14`](./05_API_Specification.md) · code-shape: [`04 §4.4`](./04_Backend_Design.md).
> IMM-09 có bộ TC **đối xứng** ở [`../imm-09/07 §X`](../imm-09/07_Testing_QA.md).

### X.1 Fixture tối thiểu (dựng 1 lần, dùng chung)

1. 1 `AC Asset` + 1 `PM Work Order` `status="Open"`, `due_date` = hôm nay + 7, `assigned_to` = KTV test.
2. 1 persona **KTV nội bộ** (có DocPerm read `PM Work Order`) — **KHÔNG chạy bằng `Administrator`**
   (`frappe/permissions.py:107-109` `return True` sớm ⇒ mọi tầng quyền **vacuous**).
3. Teardown dùng `tests/_asset_cleanup.py` (fixture-leak đã từng làm suite ĐỎ giả).

### X.2 Bộ TC BE — `test_imm08.py::TestPmFilterKeyWhitelist`

| TC | Kịch bản | Assert |
|---|---|---|
| **TC-PMFK-01** | `list_pm_work_orders(filters='{"khong_ton_tai_abc":"x"}')` **qua API tier** (`assetcore.api.imm08`) | `resp["success"] is False` · `resp["error"]["code"] == "INVALID_PARAMS"` · `error["http_status"] == 400` · `error["message_code"] == "VAL-INVALID-FILTER-KEY"` · **KHÔNG raise** |
| **TC-PMFK-02** | như trên | message chứa **`khong_ton_tai_abc`** *và* chứa ≥3 khoá hợp lệ (vd `asset_ref`, `status`, `search`) |
| **TC-PMFK-03** | như trên — **assert phủ định (AC1)** | `json.dumps(resp, ensure_ascii=False)` **KHÔNG** chứa bất kỳ chuỗi nào trong `("Unknown column", "tabPM Work Order", "tabAsset Repair", "OperationalError", "SELECT")` |
| **TC-PMFK-04** | **AC2(a) — parity honor**, lặp qua **TỪNG** khoá của `_ALLOWED_FILTER_KEYS` **import THẲNG từ `services.imm08`** | mỗi khoá ⇒ `success is True` (**không** 400). Bảng giá trị probe `_PROBE_VALUES` phải thoả `set(_PROBE_VALUES) == _ALLOWED_FILTER_KEYS` (thêm khoá BE mà quên probe ⇒ **ĐỎ**, không im lặng bỏ qua) |
| **TC-PMFK-05** | **AC4 — vendor**: `assertIn(_VENDOR_SCOPE_FIELD_MAP["PM Work Order"], _ALLOWED_FILTER_KEYS)`, **đọc map từ `services.shared.scope`** | xanh; **KHÔNG hardcode** `"asset_ref"` trong test |
| **TC-PMFK-06** | `filters='{}'` và `filters` absent (INV-FKEY-4) | `success is True`, rows == baseline |
| **TC-PMFK-07** | `filters='{khong-phai-json'` (INV-FKEY-5) | `message_code == "VAL-INVALID-PARAMS"` (đường `parse_json` cũ), **không** bị AC-CR-79 nuốt |
| **TC-PMFK-08** | **AC3 — 0 regression**: 8 khoá `status`/`asset_ref`/`assigned_to`(qua `mine=1`)/`due_date`/`due_before`/`overdue`/`overdue_live`/`search` | rows + `pagination` **y hệt** snapshot chụp TRƯỚC khi thêm validate |
| **TC-PMFK-09** | **INV-ROWSCOPE** với persona KTV + filter hợp lệ | `pagination.total == len(data["data"])` |
| **TC-PMFK-10** | khoảng ngày kiểu mới `{"due_date": ["between", ["<hôm nay>", "<+30d>"]]}` (ADR-…-03) | `success is True` · phiếu fixture **có** trong kết quả |
| **TC-PMFK-11** | khoá cũ FE bịa `{"due_date_from": "2026-01-01"}` | `success is False` + `VAL-INVALID-FILTER-KEY` (**KHÔNG** còn `OperationalError`) — chốt Self-Correction |
| **TC-PMFK-12** | 3 khoá lạ cùng lúc + 1 khoá lạ ký tự bẩn (`"a b'; DROP--"`) | message liệt kê **sorted**, khoá bẩn hiện `<khoá không hợp lệ>`; assert phủ định X.2/TC-03 vẫn đúng |
| **TC-PMFK-13** *(QA bổ sung)* | mọi khoá `PMWorkOrderListView.buildFilters()` (đọc **từ hiện vật** `.vue`) | tất cả ∈ `_ALLOWED_FILTER_KEYS` + gửi **cùng lúc** ⇒ `success is True` — đối xứng `TC-CMFK-11`; mutation-verified (đổi lại `f.due_date_from` ⇒ ĐỎ) |
| **TC-PMFK-14** *(QA bổ sung)* | `filters` KHÔNG phải object: `'[["asset_ref","=","X"]]'` (dạng canonical Frappe), `'123'`, `'"abc"'` | envelope `success is False` + `http_status 400` + `code INVALID_PARAMS`, **KHÔNG raise** (trước fix: `TypeError` → HTTP-500 mất `body.success`) |

### X.3 Guard hợp đồng OAS — `test_mobile_oas.py::TestMobileWorkOrderFilterKeysContract` (**8 TC** `cr79_a..h`)

| TC | Assert |
|---|---|
| `cr79_a` | tồn tại `components.parameters.PmWorkOrderFilters` + `RepairWorkOrderFilters`; shape `name=filters`, `in=query`, `required=false`, `schema.type=string`, `schema.default='{}'` |
| `cr79_b` | `listPmWorkOrders` $ref `PmWorkOrderFilters` · `listRepairWorkOrders` $ref `RepairWorkOrderFilters` · **cả hai KHÔNG còn** $ref `WorkOrderFilters` |
| `cr79_c` | `listCalibrations` **VẪN** $ref `WorkOrderFilters` (KHÔNG kéo IMM-11 vào) và description của nó chứa cảnh báo "CHƯA whitelist" |
| **`cr79_d`** | **AC2(b) parity PM**: parse marker `KHOÁ HỢP LỆ listPmWorkOrders (N): …` ⇒ tập parse == `services.imm08._ALLOWED_FILTER_KEYS` (**import THẬT**) và `N == len(tập)` |
| **`cr79_e`** | **AC2(b) parity CM**: tương tự với `services.imm09._ALLOWED_FILTER_KEYS` |
| `cr79_f` | description của **cả 2** component chứa câu hành vi: `400 IN-ENVELOPE` + `HTTP-200` + `INVALID_PARAMS` + `VAL-INVALID-FILTER-KEY` + `KHÔNG HTTP-500` |
| `cr79_g` | **cite-parity AST** (khuôn `cr73a_e`/`cr74_g`/`cr76_h`/`cr78_e`): cite `services/imm08.py:<dòng> _ALLOWED_FILTER_KEYS` / `services/imm09.py:…` nằm **trong `description`** (KHÔNG comment YAML) và dòng thuộc vùng AST của symbol |
| `cr79_h` | bất biến tổng: `paths == 107` · `components.schemas == 281` (param ≠ schema) |

**Mutation-verified (BẮT BUỘC ghi bằng chứng vào báo cáo vòng):**

1. Thêm 1 khoá vào `services/imm08._ALLOWED_FILTER_KEYS` mà **quên** OAS ⇒ `cr79_d` **ĐỎ**. Hoàn nguyên ⇒ xanh.
2. Đổi tên 1 khoá (vd `overdue_live` → `overdue_livee`) ⇒ `cr79_d` **ĐỎ** *và* `TC-PMFK-04` **ĐỎ**.
3. Đổi `_VENDOR_SCOPE_FIELD_MAP["PM Work Order"]` `"asset_ref"` → `"asset"` ⇒ `TC-PMFK-05` **ĐỎ**.
4. Rot 1 chữ số trong cite ⇒ `cr79_g` **ĐỎ**.

### X.4 Chống vacuous

1. **RED-before bắt buộc ≥2 TC**: `TC-PMFK-01` (hiện **raise `OperationalError`**, không trả envelope) và
   `TC-PMFK-11` (hiện raise 1054 `due_date_from`). Ghi log RED vào báo cáo vòng.
2. `TC-PMFK-04` **không được** dùng danh sách khoá chép tay — phải `import` hằng; nếu ai đó xoá cả whitelist
   thì TC-04 sẽ **vacuous-pass** (0 vòng lặp) ⇒ thêm `self.assertGreaterEqual(len(_ALLOWED_FILTER_KEYS), 16)`.
3. `TC-PMFK-08` phải so **snapshot THẬT** (chụp trước/sau trong cùng lần chạy), không so "có > 0 dòng".
4. **KHÔNG chạy bằng `Administrator`** cho TC-09.

### X.5 DoD vòng

| Suite | Trước (đọc lại trên đĩa!) | Sau |
|---|---|---|
| `bench --site miyano run-tests --module assetcore.tests.imm08.test_imm08` | **182 `def test`** | ✅ **194 OK** (12 TC mới, đo 2026-07-27) |
| `… --module assetcore.tests.imm09.test_imm09` | **230** | ✅ **242 OK** |
| `… --module assetcore.tests.guards.test_mobile_oas` | **959 OK** | ✅ **967 OK** |
| `… --module assetcore.tests.guards.test_mobile_docset` | **9 OK** | ✅ **9 OK** (không đổi số TC) |
| `… --module assetcore.tests.integration.test_rowscope_invariant` | xanh | ✅ **21 OK** (0 regress) |
| FE `vue-tsc --noEmit` · `vitest run` | xanh | **xanh** (+2 file test mới) |

> 🔴 **Mọi `run-tests` đặt `timeout` tool ≥ 600000ms** — kill giữa chừng = nhiễm DB, **không phải** bug sản phẩm.
> 🔴 **KHÔNG curl** để chấm DoD (gunicorn `--preload` stale · phantom 417 — LL-DEPLOY-07) · **KHÔNG `bench migrate`** · **KHÔNG `npm run build`**.
> 🔴 Con số "Trước" **có thể stale** (phiên khác land giữa spec↔exec) ⇒ **chấm theo DELTA**, không theo số tuyệt đối.


---

# Phần P1-E1 — Kiểm thử điểm EM và resolver chu kỳ PM (NT-12) · bổ sung 14/12/2026

> BR ở [`02_Analysis_Design.md` §P1-E1](./02_Analysis_Design.md). Test viết **trước** code (TDD): mỗi tiêu chí là một test service-layer RED. Phần loại A–D ở [`../imm-05/07_Testing_QA.md` §P1-E1](../imm-05/07_Testing_QA.md).

### §P1-E1.A Tiêu chí nghiệm thu E1 — chép nguyên văn tài liệu COO §2.8

> Nguồn: "AssetCore – Tài liệu phân tích nghiệp vụ 16 yêu cầu bắt buộc còn thiếu" (COO Miyano, 14/12/2026) §2.8. Chép **nguyên văn**, không sửa câu chữ. Epic E1 chỉ được coi là xong khi đạt **toàn bộ** 6 tiêu chí (COO §0). Cột "Module chủ" cho biết file 07 nào sở hữu test; module còn lại chỉ dẫn chiếu.

| Mã AC | Tiêu chí (nguyên văn) | BR | Module chủ |
|---|---|---|---|
| AC-E1-01 | **Cho trước** model có function 9, risk 4, maintenance 4, history 0. **Khi** lưu chấm điểm. **Thì** `em_number = 17`, `in_ipm_program = 1`, `suggested_ipm_months = 6`. | BR-08-21, BR-08-22, BR-08-23 | IMM-08 |
| AC-E1-02 | **Cho trước** model có function 10, risk 5, maintenance 4, history 0 (EM 19). **Thì** `suggested_ipm_months = 4`. | BR-08-23 | IMM-08 |
| AC-E1-03 | **Cho trước** model có function 2, risk 1, maintenance 1, history −2 (EM 2). **Thì** `in_ipm_program = 0` và không sinh `PM Schedule`. | BR-08-22, BR-08-30 | IMM-08 |
| AC-E1-04 | **Cho trước** người duyệt nhập `approved_ipm_months = 12` khi đề xuất là 6. **Khi** không nhập `deviation_reason`. **Thì** hệ thống chặn lưu. | BR-08-24 | IMM-08 |
| AC-E1-05 | **Cho trước** `AC Asset` tạo mới từ model có `byt_device_class = C`. **Thì** trường loại trên tài sản hiển thị C, không sửa được tay. | BR-05-26, BR-05-27 | IMM-05 |
| AC-E1-06 | Không còn nơi nào trong giao diện SPA hiển thị `Class I/II/III` như phân loại chính. | BR-05-31 | IMM-05 |


### §P1-E1.B Test case (IMM-08 sở hữu)

File đề xuất: `assetcore/tests/imm08/test_em_scoring.py` (tên chốt theo skill `assetcore-structure`).

| Mã TC | Tầng | Kịch bản | AC / BR |
|---|---|---|---|
| TC-IMM08-E1-01 | Unit (`compute_em`) | 9/4/4/0 → `em_number = 17`, `in_ipm_program = 1`, `suggested_ipm_months = 6` | AC-E1-01 |
| TC-IMM08-E1-02 | Unit | 10/5/4/0 → `em_number = 19`, `suggested_ipm_months = 4` | AC-E1-02 |
| TC-IMM08-E1-03 | Integration | 2/1/1/−2 → `em_number = 2`, `in_ipm_program = 0`; duyệt bản; tạo tài sản `is_pm_required = 1` của model → **không** có `PM Schedule` (cả 3 đường: tạo tài sản, nghiệm thu, áp template danh mục) | AC-E1-03, BR-08-30 |
| TC-IMM08-E1-04 | Integration | Đề xuất 6, nhập `approved_ipm_months = 12`, bỏ trống `deviation_reason` → chặn lưu; có lý do → lưu được | AC-E1-04, BR-08-24 |
| TC-IMM08-E1-05 | Unit (bảng biên) | Biên BR-08-22/23: EM 11 / 12 / 14 / 15 / 18 / 19; maintenance 3 / 4 | BR-08-22, BR-08-23 |
| TC-IMM08-E1-06 | Integration | Duyệt bản mới cùng model → bản cũ `Superseded`, `superseded_by` đúng; chỉ 1 bản `Approved` | BR-08-29 |
| TC-IMM08-E1-07 | Integration | Xoá bản `Approved` hoặc `Superseded` → bị chặn (mọi role) | BR-08-28 |
| TC-IMM08-E1-08 | Integration | Duyệt EM → `AC Asset.em_number`, `in_ipm_program` của mọi tài sản model cập nhật | BR-08-31 |
| TC-IMM08-E1-09 | Unit (resolver) | Ứng viên EM 6 th (183 ngày), category 180, model 365 → 180; chỉ có EM → 183; không ứng viên → `suggested` | BR-08-25 |
| TC-IMM08-E1-10 | Integration | Duyệt EM < 12 cho model loại D → duyệt thành công, response có `warnings` | BR-08-26 |
| TC-IMM08-E1-10b | Unit + Integration | Model loại B thuộc danh mục phải kiểm định còn hiệu lực, EM < 12 → `IMM08-EM-LOW-FOR-INSPECTION`; EM 12 / không thuộc danh mục / regulation hết hiệu lực → không cảnh báo; loại D thuộc danh mục → đủ 2 cảnh báo; duyệt không bị chặn (`TestLowEmInspectionWarning`) | BR-08-26 |
| TC-IMM08-E1-11 | Integration (scheduler) | Model có 3 tài sản, 6 `Asset Repair` trong 30 tháng → gợi ý khác bản đang dùng → sinh 1 bản `Draft`, bản cũ giữ nguyên; chạy lại không sinh trùng | BR-08-27, BR-08-32 |
| TC-IMM08-E1-12 | Integration (scheduler) | Bản có `valid_until` sau 30 ngày → có thông báo; sau 31 ngày → không | BR-08-33 |
| TC-IMM08-E1-13 | Workflow | Mọi transition của `IMM EM Scoring Workflow` thực thi được bằng đúng role (guard D2) | BR-08-29 |
| TC-IMM08-E1-14 | Audit | Mỗi transition sinh 1 dòng `IMM Audit Trail`, chuỗi băm verify pass | BR-08-34 |
| TC-IMM08-E1-15 | Regression | Ba đường tạo `PM Schedule` không còn mặc định cứng 180/365 (AST guard trên `services/imm08.py`) | BR-08-25 |
| TC-IMM08-E1-16 | Integration | Model chưa có bản EM duyệt, `is_pm_required = 1` → vẫn tạo `PM Schedule` theo resolver, response/tài sản có cảnh báo "Chưa chấm điểm EM" | BR-08-31 |
| TC-IMM08-E1-17 | Unit | Chu kỳ 4 tháng (EM ≥ 19) → 122 ngày, `pm_type = Tri-Annual` | BR-08-23, BR-08-25 |
| TC-IMM08-E1-18 | Integration | `manufacturer_pm_interval_days = 90` thắng EM 183 ngày; đổi `pm_interval_days` trên model **không** đổi giá trị trên tài sản đã có | BR-08-25 |

### §P1-E1.C BR → Test

| BR | Test |
|---|---|
| BR-08-21 | TC-IMM08-E1-01, -02, -05 |
| BR-08-22 | TC-IMM08-E1-01, -03, -05 |
| BR-08-23 | TC-IMM08-E1-01, -02, -05 |
| BR-08-24 | TC-IMM08-E1-04 |
| BR-08-25 | TC-IMM08-E1-09, -15, -17, -18 |
| BR-08-26 | TC-IMM08-E1-10, TC-IMM08-E1-10b |
| BR-08-27 | TC-IMM08-E1-11 |
| BR-08-28 | TC-IMM08-E1-07 |
| BR-08-29 | TC-IMM08-E1-06, -13 |
| BR-08-30 | TC-IMM08-E1-03 |
| BR-08-31 | TC-IMM08-E1-08, -16 |
| BR-08-32 | TC-IMM08-E1-11 |
| BR-08-33 | TC-IMM08-E1-12 |
| BR-08-34 | TC-IMM08-E1-14 |

### §P1-E1.D UAT

| Mã | Kịch bản | Tài khoản |
|---|---|---|
| UAT-IMM08-E1-01 | Kỹ sư chấm điểm máy thở (9/4/4/0), thấy EM 17, chu kỳ đề xuất 6 tháng, gửi duyệt; Trưởng phòng duyệt; lịch PM của các máy thở đổi sang 183 ngày | "Kỹ sư thiết bị", "Trưởng phòng VT-TTBYT" |
| UAT-IMM08-E1-02 | Trưởng phòng thử duyệt chu kỳ 12 tháng không ghi lý do → bị chặn; ghi lý do → được | "Trưởng phòng VT-TTBYT" |
| UAT-IMM08-E1-03 | Mở báo cáo "Chương trình IPM theo điểm EM", kiểm cột độ lệch | "Trưởng phòng VT-TTBYT" |

### §P1-E1.E Điểm còn mở ảnh hưởng test

Các điểm dưới **đã chốt 15/12/2026** (02 §P1-E1.10); test viết theo phương án đã chốt:
- OQ-E1-06: model chưa chấm EM vẫn sinh PM theo resolver, có cảnh báo → TC-IMM08-E1-16.
- OQ-E1-10: chỉ đếm phiếu hỏng thật, loại phiếu từ thu hồi → dữ liệu mẫu TC-IMM08-E1-11 gồm 1 phiếu `linked_repair` của thu hồi không được đếm.
- OQ-E1-11: chu kỳ 122 ngày → `pm_type = Tri-Annual` → TC-IMM08-E1-17.
- OQ-E1-12: `manufacturer_pm_interval_days` là ứng viên; `AC Asset.pm_interval_days` không còn fetch → TC-IMM08-E1-18.
