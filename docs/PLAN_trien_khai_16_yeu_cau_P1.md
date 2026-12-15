# PLAN — Triển khai 16 yêu cầu bắt buộc (P1) còn thiếu của AssetCore

- **Ngày lập:** 14/12/2026
- **Đầu vào:** "AssetCore – Tài liệu phân tích nghiệp vụ 16 yêu cầu bắt buộc còn thiếu" (COO Miyano, 14/12/2026), gồm 8 epic E1–E8 và mục 10–11.
- **Căn cứ code:** nhánh `origin/develop` @ `a167a4c` (v0.2.0, 111 DocType). **Chú ý:** checkout local `main` @ `1bfab8c` đang chậm hơn `develop` 293 commit. Mọi việc dưới đây làm trên nhánh tách từ `develop`.
- **Trạng thái:** Đã duyệt. D1–D4 được USER chốt theo đề xuất ngày 14/12/2026.

---

## 1. Hiện trạng đối chiếu với tài liệu nghiệp vụ

### 1.1 Chỗ tài liệu nghiệp vụ mô tả lệch so với code

| # | Tài liệu ghi | Code `develop` thực tế | Hệ quả |
|---|---|---|---|
| H1 | Frappe/ERPNext **v16** | `pyproject.toml` pin `frappe >=15,<16`. Không có `required_apps`, ERPNext **không phải phụ thuộc** (chỉ có custom field tùy chọn ở `setup/install.py:613`) | Phải xác nhận site production chạy v15 hay v16 |
| H2 | `IMM Hospital Profile` gắn theo `Company` (11.1); bút toán Journal Entry (11.2) | App không dùng `Company`, `Cost Center`, `Holiday List`, `Journal Entry`. Master là của riêng AssetCore (`AC Department`, `AC Supplier`…). Chưa có DocType single/settings nào | Q11 "có nối kế toán" thực chất là **biến ERPNext thành phụ thuộc**, ít nhất cho phần kế toán. Cần quyết định kiến trúc (D1) |
| H3 | Role mới `IMM Biomed Engineer`, `IMM HTM Manager`… | Mô hình role hiện tại: 4 role hệ thống + **26 role theo miền** (`<Domain> Manager/User`), gom theo persona bằng Role Profile (`setup/role_profile_catalog.py`). `Vendor Engineer` đã có và đã cô lập theo nhà cung cấp | Thêm 6 role persona sẽ phá quy ước hiện có (D3) |
| H4 | "Gộp trạng thái `AC Asset`" là việc mới (10.1.1) | Đã có ADR-CORE-01 ("workflow là SSoT"). Task T17 trong `docs/architecture/PLAN_core_refinement_tasks.md` làm đúng việc này nhưng đang **bị chặn** bởi T12-pre-B (61 transition không thực thi được vì thiếu DocPerm) | Phải gỡ chặn T12-pre-B (D2). Riêng `AC Asset` thì `status` đã là trường chết (không service nào ghi), nên có thể cắt riêng |

### 1.2 Ma trận gap theo epic

Ký hiệu: ✅ có thể dùng lại · 🟡 có một phần, phải sửa · ❌ chưa có

| Epic | Dùng lại được | Phải sửa | Chưa có |
|---|---|---|---|
| **E1** A/B/C/D + EM | ✅ workflow `ac_asset_lifecycle_workflow.json` bind `lifecycle_status` | 🟡 `medical_device_class` chỉ có Class I/II/III ở `AC Asset` và `IMM Device Model`; `Asset Commissioning.risk_class` là A/B/C/D/Radiation. 🟡 Chu kỳ PM lấy theo 3 đường với 3 mặc định khác nhau: 365 (`imm08.py:2224`), 180 (`:2127`), 90 (`:383`) | ❌ `byt_device_class`, `IMM EM Scoring`, `stores_patient_data` |
| **E2** Kiểm định | ✅ Khung `IMM Asset Calibration` (fail → OOS, CAPA, lookback ở `imm11.py:761`) làm mẫu để sao chép; ✅ cơ chế khóa/mở OOS theo nguồn (`imm11.py:538-609`) | 🟡 **Bug:** `mint_core_asset` gán `commissioning_date = nowdate()` thay vì ngày trên biên bản (`imm04.py:814`). Theo Q2, mọi hạn đều tính từ ngày nghiệm thu, nên phải sửa trước. 🟡 `Asset Repair` chưa có cờ `major_repair` | ❌ Toàn bộ kiểm định (regulation, deadline rule, inspection) |
| **E3** Kiểm kê | ✅ Route QR `/a/:token` → `QrResolveView.vue`, `api/imm00.py:637 resolve_qr_token`; ✅ `Asset Transfer` type Internal | — | ❌ `IMM Asset Stocktake`, `Stocktake Line`, `Asset Loss Case` (`IMM Stock Cycle Count` chỉ đếm phụ tùng) |
| **E4** Thanh lý | ✅ Cổng `assert_decommission_gate` (`imm14.py:67`), `patient_data_sanitized` | 🟡 `Asset Decommission`: `workflow_state` là Select 3 giá trị, **không có Workflow fixture**; `disposal_method` trộn các hình thức (Huỷ, Donation, Trade-in, Lưu trữ); cancel không hoàn trạng thái tài sản (`imm14.py:240`) | ❌ Bảng phân cấp thẩm quyền, tính hạn theo ngày làm việc, nhánh bức xạ, mẫu 01/TSC-XLTS, 02/TSC-BBGN |
| **E5** Định mức, TCO, kê khai | ✅ `IMM Needs Request` có `tco_5y`, `funding_source`, budget lines; ✅ `run_due_depreciation` (monthly) | 🟡 Khấu hao: không dẫn chiếu TT nào; `AC Asset Category` không có số năm sử dụng/tỷ lệ hao mòn; trường `journal_entry` có nhưng không bao giờ được ghi. Lỗi audit 06/2026 L-03…L-07 (khấu hao) vẫn còn mở. 🟡 `PM Work Order` không có trường chi phí; `Asset Repair` chỉ có `total_parts_cost` | ❌ `IMM Equipment Norm`, `IMM Equipment Type`, `IMM Asset Cost Entry`, `asset_origin`/`is_public_asset`, báo cáo kê khai |
| **E6** TT57 + thiết bị đặt | ✅ `IMM Procurement Plan.approved_date` (mốc 01/01/2027); ✅ `Asset Transfer` type Return; ✅ `Vendor Engineer` | 🟡 `Procurement Plan Line` chỉ là link tới Needs Request; `IMM Procurement Decision` không có bảng dòng hàng hóa, không có gói thầu | ❌ `IMM Procurement Item`, `tt57_group`, `IMM TT57 Reference Authority`, `IMM Placed Equipment Agreement`, `ownership` |
| **E7** Tài trợ | ✅ Quy trình nghiệm thu `Asset Commissioning` → mint `AC Asset` | — | ❌ `IMM Donation Offer`, `Criterion`, `Checklist Template` |
| **E8** Thu hồi | ✅ `IMM Recall Notice` (mức model), `imm10.check_asset_recall` | 🟡 Recall Notice không submittable, `status` chỉ có Active/Closed. Module IMM-10 vẫn ở trạng thái PLANNED | ❌ `IMM Recall Asset Action`, `match_assets`; ❌ lot, ngày sản xuất, firmware trên `AC Asset` và `Asset Commissioning` |

### 1.3 Nợ kỹ thuật nền phải xử lý trước, vì các epic mới làm nó nặng thêm

1. **Chuỗi băm audit có thể tách nhánh:** `utils/lifecycle.py:21` lấy `prev_hash` mà không khóa dòng. Khi nhiều người quét kiểm kê cùng lúc (E3) hoặc chạy đối chiếu thu hồi hàng loạt (E8), chuỗi sẽ rẽ nhánh. Thêm vào đó, hash không bao gồm `from_status`/`to_status`/`ref_doctype`. Cần sửa và kèm patch nâng phiên bản hash.
2. **Bộ đánh giá Compliance Rule yếu:** `imm16.py:917 _evaluate_single_rule` chỉ `count(doctype)`, bỏ qua filter và field. Hai rule mới `INSP-001` và `RECALL-001` sẽ cho kết quả sai nếu không sửa.
3. **Chưa có `out_of_service_reason`:** lý do hiện suy ra từ `root_doctype` của event gần nhất. Khi E2 và E8 cùng khóa một thiết bị, cách này không biết mở khóa theo nguồn nào. Cần trường có cấu trúc, hoặc bảng "hold" nhiều nguồn.
4. **Chưa có mẫu "bảng cấu hình pháp lý"** (`legal_reference`, `effective_from/to`, fixture). Có 5 DocType cần dùng: Inspection Regulation, Disposal Authority Rule, TT57 Reference Authority, Donation Checklist Template, Report Template. Nên làm một mixin/helper chung `services/shared/legal_config.py`.
5. **Chưa có tiện ích ngày làm việc:** app không dùng `Holiday List`. Cần `services/shared/working_days.py`, đọc Holiday List nếu có, nếu không thì dùng bảng ngày lễ riêng.
6. **Chưa có Print Format và thư mục report Frappe nào.** E3, E4, E5, E7, E8 cần khoảng 10 mẫu in. Đây là pattern mới, nên chốt cách làm một lần (Jinja Print Format trong app và dùng `IMM Report Template` để quản lý phiên bản).

---

## 2. Bốn quyết định (đã chốt 14/12/2026 theo cột "Đề xuất")

| # | Câu hỏi | Đề xuất |
|---|---|---|
| **D1** | Q11 nối kế toán ERPNext: site production đã cài ERPNext chưa, phiên bản v15 hay v16? Có chấp nhận ERPNext là phụ thuộc bắt buộc không? | **Adapter tùy chọn.** `IMM Hospital Profile` có `company` (Link, không bắt buộc). Toàn bộ 11.2 nằm trong `services/accounting/erpnext_adapter.py`, chỉ bật khi `"erpnext" in frappe.get_installed_apps()` và hồ sơ bệnh viện có `company` cùng ánh xạ tài khoản. Khi không bật, AssetCore vẫn chạy đủ E1–E8 |
| **D2** | T12-pre-B (61 transition chết vì thiếu DocPerm): chọn phương án 1, 2 hay 3? | **Phương án 1 (cấp DocPerm) theo từng module** cho các workflow cũ. **Mọi workflow mới của E1–E8 sinh kèm DocPerm khớp** và có guard test "transition nào cũng thực thi được" ngay từ đầu. Riêng T17 (AC Asset) cắt độc lập, không chờ T12–T16 |
| **D3** | Mô hình role: 6 role persona như tài liệu, hay giữ quy ước miền + Role Profile? | **Giữ quy ước miền.** Thêm các cặp `Inspection`, `Stocktake`, `Disposal`, `Norm`, `Donation`, `Recall` (Manager/User), cộng `Radiation Safety Officer` và `Asset Accountant`. "Biomed Engineer", "HTM Manager", "Department Head" là **Role Profile** gộp các role miền. Bảng ánh xạ ghi trong spec IMM-00 |
| **D4** | TT 57 áp dụng cho gói thầu từ **01/01/2027**, chỉ còn khoảng 2,5 tuần. Phạm vi cấp tốc? | **Hotfix tối thiểu trước 31/12:** bảng con `IMM Procurement Item` có `tt57_group`, `technical_standards`, `group_justification`, `standard_evidence_type`; bắt buộc nhập khi `approved_date >= 2027-01-01`; fixture 9 cơ quan. Phần `meets_group`, giấy phép lưu hành trúng thầu và thiết bị đặt để sang Đợt 2 |

---

## 3. Lộ trình theo đợt

Thứ tự giữ đúng tinh thần mục 10.2 của tài liệu, nhưng tách thêm **Đợt 0 (nền)**: mục 1.3 và 10.1 là điều kiện để các epic không phải làm lại.

| Đợt | Thời gian | Nội dung | Mốc pháp lý / lý do |
|---|---|---|---|
| **0 — Nền** | 15–24/12/2026 | Tách nhánh từ `develop`, dựng site staging. Sửa `commissioning_date`. Chuỗi audit có khóa và hash v2. T17 cho `AC Asset` (`status` thành rollup read-only). `out_of_service_reason` và mô hình hold đa nguồn. Thêm 8 loại event vào `Asset Lifecycle Event`. Helper `legal_config` + `working_days`. Role theo D3. `IMM Hospital Profile` bản tối thiểu (ownership_type, public_asset_rules_apply, accounting_regime, governing_body) | Mọi epic phụ thuộc |
| **1 — Cấp tốc** | 15–31/12/2026 (song song Đợt 0) | **E6a** hotfix TT 57 theo D4. **E1** đầy đủ: `byt_device_class` thay Class I–III ở cả 3 nơi, `IMM EM Scoring` + workflow, một resolver chu kỳ PM duy nhất (lấy min: approved EM, asset, category, nhà sản xuất), migration patch ẩn trường cũ | TT 57: 01/01/2027. E1 là nền cho E2, E6, E8 |
| **2** | 01–02/2027 | **E8** thu hồi (IMM-10 từ PLANNED lên LIVE): mở rộng Recall Notice, `IMM Recall Asset Action`, `match_assets`, khóa sử dụng, thêm lot/mfg date/firmware vào Commissioning và AC Asset (bắt buộc với loại C, D). **E6b** thiết bị đặt/mượn: `ownership`, `IMM Placed Equipment Agreement`, loại khỏi khấu hao, chặn Decommission | Luật Đấu thầu 60/2026: 01/03/2027. Thu hồi là rủi ro an toàn người bệnh |
| **3** | 03–05/2027 | **E2** kiểm định (DocType, fixture 6 loại + lộ trình, khóa sử dụng, `daily_check`, cờ `major_repair`, sửa evaluator compliance + `INSP-001`). **E5** định mức + `IMM Equipment Type` + `IMM Asset Cost Entry` (thêm trường chi phí vào PM WO và Repair) + sửa khấu hao theo TT 141/2025 (đóng L-03…L-07). **11.2** adapter kế toán theo D1 | E2 phải chạy thật trước 01/07/2027. Định mức cần cho kế hoạch mua sắm 2027 |
| **4** | 04–06/2027 (song song Đợt 3, đội khác) | **E4** viết lại `Asset Decommission` (workflow đầy đủ + nhánh rút gọn khi `public_asset_rules_apply = 0`, nhánh bức xạ, `IMM Disposal Authority Rule`, hạn 20 ngày làm việc, mẫu 01/02-TSC). **E7** `IMM Donation Offer` → sinh `Asset Commissioning` | Phụ thuộc Hospital Profile (Đợt 0) và Cost Entry (Đợt 3) |
| **5** | 07–09/2027 | **E3** kiểm kê: Stocktake + Line (DocType riêng, chịu tải ghi song song) + Loss Case, màn quét QR mobile, biên bản theo `accounting_regime`. **BC-15** báo cáo kê khai tài sản công + `IMM Report Template` | Phải xong trước kỳ kiểm kê 31/12/2027 |

**Đường găng:** Đợt 0 → E1 → E2 (trước 01/07/2027). Nếu thiếu người thì **E3 và E7 là hai epic dời được**. E2 và E8 thì không, vì liên quan an toàn người bệnh và có hạn pháp lý.

---

## 4. Cách làm mỗi epic (vòng factory, theo CLAUDE.md §17)

Mỗi epic đi qua đủ 6 bước sau; dùng các agent `assetcore-*` sẵn có:

1. **[BA]** (`assetcore-ba`) chuyển epic thành spec theo template v4.1 vào `docs/imm-XX/` (02 Analysis → 07 Testing). Ánh xạ module:
   E1 → IMM-05/08 · E2 → IMM-11 (phân hệ Kiểm định) · E3 → IMM-05 (registry, phân hệ Kiểm kê) · E4 → IMM-14 · E5 → IMM-01/02 + IMM-00 (tài chính) · E6 → IMM-02/03 · E7 → IMM-01/04 · E8 → IMM-10.
   Tiêu chí nghiệm thu Given/When/Then của tài liệu chép nguyên văn vào `07_Testing` để thành test case.
2. **[QA, test trước]** mỗi tiêu chí nghiệm thu thành một test service-layer ở `tests/imm-XX/test_<topic>.py` (RED).
3. **[BE]** (`assetcore-be-dev`): DocType JSON trong app (không dùng Custom Field qua UI), Workflow fixture kèm DocPerm khớp (D2), `services/imm_xx.py` + repository, `api/` whitelist + RBAC, gọi `create_lifecycle_event` và `log_audit_event`, scheduler trong `hooks.py`, patch `v3_3/NNN_*`.
4. **[FE]** (`assetcore-fe-dev`): list, detail và nút workflow trong `/assetcore/`; nhãn qua SSoT nhãn tiếng Việt đã có.
5. **[QA]** chạy `bench --site <staging> run-tests --module ...` cùng các guard (connectivity, state-axis, test-layout) cho xanh.
6. **[User persona]** chạy thử luồng trên staging, rồi cập nhật bảng đối chiếu "Chưa có → Đã có".

**Định nghĩa xong cho mỗi DocType mới:** DocPerm theo role, Workflow mà mọi transition thực thi được, ghi audit trail và lifecycle event, có màn SPA, thông báo lỗi nêu tên văn bản và điều khoản, mọi ngưỡng pháp lý nằm trong bảng cấu hình chứ không viết cứng.

---

## 5. Việc làm ngay (tuần 15–19/12/2026)

1. USER chốt D1–D4.
2. Đồng bộ checkout local lên `develop`; tạo nhánh `feature/p1-foundation` và `feature/p1-tt57-hotfix`.
3. Dựng site staging, `bench migrate` từ `develop`, nạp seed `scripts/seed`.
4. [BA] viết spec IMM-00 "Nền P1" (mục 1.3 + Hospital Profile + role) và spec hotfix TT 57.
5. [BE] bắt đầu `feature/p1-tt57-hotfix` (TDD theo tiêu chí 7.6 dòng 1) và sửa `commissioning_date`.

## 6. Rủi ro

| Rủi ro | Giảm thiểu |
|---|---|
| Hotfix TT 57 không kịp 01/01/2027 | Phạm vi tối thiểu theo D4. Trong thời gian chờ, cho nhập nhóm dạng trường bắt buộc mà không kiểm tra `meets_group` |
| Metadata chỉ có hiệu lực sau `bench migrate` do người vận hành chạy | Mỗi đợt có checklist migrate + rollback (template 08_Deployment), kiểm trước trên staging |
| Văn bản pháp lý thay đổi (dự thảo tạm dừng kiểm định, mẫu TT 120) | Mọi ngưỡng nằm trong bảng cấu hình có `effective_from/to`; test kiểm tra "đặt `effective_to` thì hết khóa" |
| Thay chuỗi hash audit làm hỏng chuỗi cũ | Hash v2 có trường `hash_version`; `verify_audit_chain` kiểm theo từng phiên bản |
| Đợt 3 quá tải (E2 + E5 + kế toán) | Tách 11.2 sang cuối Đợt 3; E5 làm phần định mức trước, TCO sau |
