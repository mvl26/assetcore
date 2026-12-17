# Đối chiếu 16 yêu cầu P1 (COO 14/12/2026) với code AssetCore

- **Ngày đối chiếu:** 16/12/2026
- **Đầu vào:** "AssetCore – Tài liệu phân tích nghiệp vụ 16 yêu cầu bắt buộc còn thiếu" (E1–E8, §10–11, Q1–Q11); `docs/PLAN_trien_khai_16_yeu_cau_P1.md` (D1–D4).
- **Code đã đọc:** `develop` @ `aa19c7f` (đã gồm Đợt 0, E1, E2, E3, E5 phần định mức, E6b, E7, E8). Hai nhánh **chưa merge**, đọc bằng `git show` / `git grep`:
  - `feat/p1-e4-disposal` @ `2b09eac`: E4, IMM-14.
  - `feat/p1-e5-cost-depreciation` @ `b99499a`: E5 phần 2 (chi phí vòng đời, hao mòn TT 141, adapter kế toán).
  - Hai nhánh này có thể còn được sửa thêm.
- **Cách đối chiếu:** kiểm tra từng mục trực tiếp trong DocType JSON, service, API, `hooks.py`, router/view FE và test. Không dựa vào ghi chú "đã xong" trong spec. **Chưa chạy `bench run-tests`.** Trạng thái "ĐÃ CÓ (test)" nghĩa là test có tồn tại, chưa xác nhận test xanh.
- **Cập nhật 17/12/2026:** mục 0 ghi tình trạng mới nhất của 31 việc, đối chiếu trên `develop` @ `797c769` (đã push). Mục 1–3 giữ nguyên ảnh chụp ngày 16/12 để tra bằng chứng gốc.
- **Ký hiệu:**
  - **ĐÃ CÓ**: có đủ.
  - **MỘT PHẦN**: có nhưng còn thiếu (ghi rõ thiếu gì).
  - **CHƯA CÓ**: chưa làm.
  - **CẦN QUYẾT**: phụ thuộc quyết định hoặc xác nhận của người.
  - **[nhánh E4] / [nhánh E5]**: chỉ có trên nhánh chưa merge.
  - Viết tắt đường dẫn: `svc/` = `assetcore/services/`, `dt/` = `assetcore/assetcore/doctype/`.

## 0. Tình trạng sau đợt hoàn thiện (17/12/2026)

- **Code:** 29/31 việc đã xong trên `develop` @ `797c769`. Còn lại:
  - #16 mới chạy trên bench dev, chưa chạy trên staging.
  - #31 cần staging có cài ERPNext.
- **Nhánh đã gộp:**
  - `feat/p1-e4-followups`: E4, E3, E7.
  - `feat/p1-e2-e8-followups`: E2, E8, E1, nền chung.
  - `feat/p1-profile-finance-followups`: hồ sơ bệnh viện, tài chính, TT 57.
  - Sau khi gộp có thêm các commit sửa lỗi tìm thấy khi thử trên trình duyệt (B1–B6, C1–C10).
- **Kiểm thử trên `develop`:**
  - FE: `vue-tsc` 0 lỗi; `vitest` 4476/4477 test qua. Test còn đỏ là `responsiveDoD`, đỏ từ trước vì bản sao trên WSL thiếu `.claude`.
  - BE: đã chạy 146 module. Mọi module đỏ do lần gộp đều đã sửa và chạy lại riêng thì xanh; chưa chạy lại trọn 146 module sau đợt sửa cuối.
  - Các test BE còn đỏ đều có từ trước hoặc do môi trường, không do lần gộp: cite OAS mobile, chuỗi audit của site, request giả trong test, footer email, `.claude`.
- **Thử như người dùng trên trình duyệt:** đã chạy hết 16 yêu cầu. Lỗi tìm thấy đã sửa xong, trừ C9 và C11 vì là lỗi môi trường.
- **Dữ liệu cần dọn trên site dev:** AC-ASSET-2026-03966, -03970, -04129, -04221 (tài sản test mồ côi) và DECOM-2026-0008.

### 0.1 Tình trạng 31 việc

| # | Việc (tóm tắt) | Tình trạng | Commit / ghi chú |
|---|---|---|---|
| 1 | Giữ 3 cổng chặn trong `imm14.py` khi gộp E4 | XONG | Đã gộp vào develop ngày 16/12 |
| 2 | Tích hợp chi phí E7 × E5 | XONG | `svc/asset_cost.py`; test `test_18_cost_entries_zero_purchase_and_split_hospital_costs` |
| 3 | Gộp Hospital Profile + `report_deadlines` | XONG | `ea263cf` |
| 4 | Chỉ giữ một bản BC-15 | XONG | Giữ `/reports/public-assets`; `/finance/public-asset-declaration` chuyển hướng sang (`ea263cf`) |
| 5 | `require_complete_profile` ở E5 phần 2 | XONG | `cost_ledger`, hao mòn |
| 6 | `major_repair` trên `Asset Repair` | XONG | `1acb0c6`, `07ada06`, `6a1fc85` |
| 7 | Màn "Hồ sơ bệnh viện" | XONG | `/settings/hospital-profile` (`ea263cf`) |
| 8 | Trạng thái kiểm định trên chi tiết tài sản; ô `inspection_regulation` trên Device Model | XONG | `d6b6da6` |
| 9 | Chu kỳ kiểm định 6 loại | CODE XONG, **CHỜ SỐ LIỆU** | Màn cấu hình + audit (`7f3685f`); giá trị Q3 chưa có |
| 10 | Bút toán ghi giảm, tiền thu thanh lý; `Asset Decommission` vào sổ chi phí | XONG | `73e0005`; dòng «Xử lý cuối đời»/«Thu từ thanh lý» |
| 11 | Tỷ lệ hao mòn TT 141 | CODE XONG, **CHỜ SỐ LIỆU** | Bảng có phiên bản + nhập Excel (`7637e36`); tỷ lệ Phụ lục 1 chưa có |
| 12 | Cột BC-15 (nguồn vốn, nguồn hình thành, mã CSDL) | XONG | Số hiệu mẫu TT 120 chờ kế toán |
| 13 | Dừng hẳn lịch PM, hiệu chuẩn khi thanh lý | XONG | `62d28a0` |
| 14 | TT 57 Đợt 2: `meets_group`, giấy phép, chặn nghiệm thu | XONG | `b61f834`; điều kiện phân biệt cặp nhóm chờ pháp chế |
| 15 | TC-16/17/18 E7; SEC-05 không còn `skipTest` | XONG | `bf55774` |
| 16 | Chạy `bench run-tests` các epic | MỘT PHẦN | Đã chạy trên bench dev (146 module); **chưa chạy trên staging** |
| 17 | Báo cáo công khai NĐ 186 Đ104–105 | XONG | `/reports/public-asset-disclosure` (`0c3ac19`); số hiệu mẫu chờ xác nhận |
| 18 | Mẫu in E4 qua `IMM Report Template`, xuất PDF | XONG | `e939ac3`; bố cục TT 120 chờ kế toán duyệt |
| 19 | Mẫu in chung: sổ kiểm định, danh sách thu hồi theo khoa, kết quả thu hồi | XONG | `34d1a87` |
| 20 | E4 FE: sổ tiền thu, widget hạn, xem trước luật, chuyển hàng loạt | XONG | `08d95b8` |
| 21 | E7 FE: báo cáo tài trợ năm, nút "Tạo đề nghị tài trợ", nhãn nguồn tài trợ | XONG | `5a911ed`, `7bd8df4` |
| 22 | Báo cáo danh mục theo loại A/B/C/D | XONG | `/reports/device-class` (`6a5346a`) |
| 23 | E8: widget thu hồi, `moduleId`, `recall_level` Select | XONG | `dca6531`, `18e8f6b` |
| 24 | Giao PM, hiệu chuẩn thiết bị đặt cho Vendor Engineer | XONG | `629c823` |
| 25 | Báo cáo TT 57 theo gói thầu; tải `grouping_doc`; `byt_device_class` trên dòng hàng | XONG | `b61f834` |
| 26 | Nguồn chi phí Lắp đặt, Đào tạo, Service Contract; so `tco_5y` | XONG | `be5359d` |
| 27 | E3: tỷ lệ định vị trên KPI, nhắc hạn ghi giảm, cập nhật tình trạng, bút toán sau kiểm kê | XONG | `60b16fa`, `fbc5c18`; KPI ở `api/dashboard.py::_stocktake_location_kpi` |
| 28 | Nhắc lập kê khai theo `report_deadlines` | CODE XONG, **CHỜ SỐ LIỆU** | `ea263cf`; hạn nộp (Q6) chưa có |
| 29 | E4: phiếu nhập kho phụ tùng, lọc theo khoa, `contract_ref` | XONG | `e34fa24`, `3376a18`, `d56dd0c` |
| 30 | Lý do ngừng sử dụng có cấu trúc; xem trước chu kỳ PM; cảnh báo EM < 12 | XONG | `f19652d`, `b15a022`, `b25b0e2`, `4615078` |
| 31 | Thử bút toán với ERPNext thật | **CHƯA** | Cần staging có cài ERPNext |

### 0.2 Còn chờ người quyết (thay bảng cuối mục 3)

| Điểm | Ai quyết | Code đã sẵn chỗ nhập |
|---|---|---|
| Chu kỳ kiểm định 6 loại và số quyết định (Q3) | HTM / pháp chế | Màn cấu hình chu kỳ kiểm định |
| Tỷ lệ hao mòn Phụ lục 1 TT 141 | Kế toán | Bảng tỷ lệ có phiên bản, nhập Excel |
| Số hiệu, cột mẫu: C53-HD, 05-TSCĐ, BC-15, 01/TSC-XLTS, 02/TSC-BBGN, mẫu công khai NĐ 186 | Kế toán | `IMM Report Template` có phiên bản |
| Hạn nộp kê khai (Q6) | Kế toán / cơ quan chủ quản | `report_deadlines` trên Hồ sơ bệnh viện |
| Điều kiện phân biệt cặp nhóm TT 57 | Pháp chế | Cổng `meets_group` |
| Ánh xạ tài khoản kế toán, gồm `surplus_offset_account`, `proceeds_receivable_account` | Kế toán | `IMM Accounting Mapping` |
| Phân cấp thẩm quyền thanh lý từng bệnh viện (Q1) | Bệnh viện khi triển khai | Hồ sơ bệnh viện |
| Kiểm định mức ngay trên `IMM Procurement Decision` hay chỉ ở Tech Spec | PO | — |
| Ma trận SLA IMM-09: chuyển Class I/II/III sang A–D không | PO | — |

## 1. Bảng tổng hợp (ảnh chụp 16/12/2026)

Cột "Số mục thiếu" = MỘT PHẦN + CHƯA CÓ + CẦN QUYẾT.

| # | Mã | Tên | Epic | Trạng thái tổng | Đã / Một phần / Chưa / Cần quyết | Số mục thiếu |
|---|---|---|---|---|---|---|
| 1 | NT-12 (+ sửa NT-05) | Phân loại A/B/C/D, điểm EM | E1 | Gần đủ | 19 / 2 / 1 / 0 | 3 |
| 2 | G5-08 | Kiểm định bắt buộc 6 loại | E2 | Gần đủ | 16 / 2 / 2 / 1 | 5 |
| 3 | G5-10 | Lộ trình kiểm định TT 24/2026 | E2 | Gần đủ | 6 / 1 / 0 / 0 | 1 |
| 4 | G4-01 | Kiểm kê định kỳ | E3 | Gần đủ | 10 / 1 / 0 / 0 | 1 |
| 5 | G4-02 | Đối chiếu chênh lệch, xử lý mất | E3 | Gần đủ | 9 / 3 / 0 / 1 | 4 |
| 6 | G8-03 | Thanh lý, tiêu hủy theo NĐ 186 | E4 | Phần lõi xong, **chưa merge** | 17 / 5 / 3 / 2 | 10 |
| 7 | G8-06 | Thiết bị bức xạ khi ngừng sử dụng | E4 | Đủ, **chưa merge** | 5 / 0 / 0 / 0 | 0 |
| 8 | G1-01 | Tiêu chuẩn định mức TT 10/2026 | E5 | Đủ | 6 / 0 / 0 / 0 | 0 |
| 9 | G1-02 | Đối chiếu đề xuất với định mức | E5 | Gần đủ | 6 / 1 / 0 / 0 | 1 |
| 10 | BC-09 | Chi phí vòng đời (TCO) | E5 | Phần lõi xong, **chưa merge** | 7 / 3 / 0 / 0 | 3 |
| 11 | BC-15 | Kê khai tài sản công | E5 | **Còn nhiều thiếu** | 3 / 4 / 2 / 3 | 9 |
| 12 | G2-03 | Phân nhóm TT 57/2025 | E6 | Mới xong hotfix (D4) | 4 / 1 / 3 / 0 | 4 |
| 13 | G2-07 | Thiết bị đặt, mượn, hợp đồng theo khối lượng | E6 | Gần đủ | 13 / 1 / 1 / 0 | 2 |
| 14 | G2-09 | Đánh giá tài trợ trước khi nhận | E7 | Gần đủ | 10 / 2 / 0 / 0 | 2 |
| 15 | G2-10 | Ghi nhận tài trợ thành tài sản công | E7 | **Còn nhiều thiếu** (phụ thuộc E5) | 2 / 4 / 4 / 0 | 8 |
| 16 | G7-05 | Thu hồi đến từng thiết bị | E8 | Gần đủ | 17 / 3 / 1 / 0 | 4 |
| — | §10.1, §11.1–11.3 | Nền dùng chung, hồ sơ bệnh viện, kế toán, mẫu báo cáo | Đợt 0 / E5 | Gần đủ, thiếu màn SPA | 15 / 6 / 4 / 0 | 10 |
| | | **Cộng 16 yêu cầu** | | | **150 / 33 / 17 / 7** (207 mục) | **57** |

**Chưa có yêu cầu nào đạt đủ 100% tiêu chí ở mức `develop`.**
- G1-01 đạt đủ.
- G8-06 đạt đủ nhưng chỉ trên nhánh E4.
- Định nghĩa hoàn thành §10.4 yêu cầu nghiệm thu trên staging, mà chưa epic nào được nghiệm thu như vậy.

## 2. Chi tiết theo yêu cầu

### 2.1 NT-12 (và NT-05 sửa): phân loại A/B/C/D, điểm EM (E1)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `byt_device_class` A–D, bắt buộc trên `IMM Device Model` | ĐÃ CÓ | `dt/imm_device_model/imm_device_model.json:170` |
| `classification_basis`, `classification_doc`, `is_ivd`, `intl_class` | ĐÃ CÓ | cùng file, dòng 180–200 |
| `AC Asset.byt_device_class` chỉ đọc, fetch từ model | ĐÃ CÓ | `ac_asset.json:311`; FE chỉ đọc ở `AssetEditView.vue:183` |
| `Asset Commissioning.risk_class` bỏ `Radiation`, fetch A–D | ĐÃ CÓ | `asset_commissioning.json:240`; `svc/imm04.py:263` |
| Migration ẩn `medical_device_class`, không tự quy đổi | ĐÃ CÓ | `patches/v3_3/001_e1_byt_device_class.py` |
| SPA không còn hiện Class I/II/III làm phân loại chính | ĐÃ CÓ | guard `frontend/src/guards/bytDeviceClassLabels.guard.test.ts` |
| DocType `IMM EM Scoring`, đủ trường | ĐÃ CÓ | `dt/imm_em_scoring` |
| `AC Asset.em_number`, `in_ipm_program` | ĐÃ CÓ | `ac_asset.json:453,461`; `em_scoring._sync_assets` |
| QT1–3: công thức, ngưỡng 12, chu kỳ 6/12/4 tháng | ĐÃ CÓ | `svc/em_scoring.py:120-132` |
| QT4: một resolver chu kỳ PM duy nhất, lấy giá trị nhỏ nhất | ĐÃ CÓ | `svc/imm08.py:2220 resolve_pm_interval_detail`, gọi từ mọi đường sinh lịch |
| QT5: cảnh báo EM < 12 | MỘT PHẦN | `low_em_warnings` (`em_scoring.py:168`) chỉ xét loại C/D, chưa xét thiết bị thuộc danh mục kiểm định E2 |
| QT6: đổi `history_factor` thì tạo bản Draft mới | ĐÃ CÓ | `suggest_history_factor` (`em_scoring.py:621`) |
| QT7: không cho xóa bản đã duyệt | ĐÃ CÓ | `guard_delete` |
| Chặn duyệt chu kỳ dài hơn đề xuất khi thiếu lý do | ĐÃ CÓ | `_check_deviation` (`em_scoring.py:417`) |
| Workflow có trạng thái Superseded tự động | ĐÃ CÓ | `workflow/imm_08_em_scoring_workflow.json`; `_supersede_others` |
| Chạy hằng tháng `suggest_history_factor`; nhắc trước 30 ngày khi hết `valid_until` | ĐÃ CÓ | `hooks.py:433` (monthly), `hooks.py:409` (daily) |
| Báo cáo "Danh mục thiết bị theo loại A/B/C/D" | **CHƯA CÓ** | Mới có bộ lọc ở `api/imm00.py:1584`; chưa có báo cáo theo loại × khoa × số lưu hành × hạn |
| Báo cáo "Chương trình IPM theo điểm EM" | ĐÃ CÓ | `api/imm08.py:380`; route `/pm/ipm-program` |
| Màn SPA và nút workflow | ĐÃ CÓ | `/pm/em-scorings*` |
| Test các tiêu chí 2.8 | ĐÃ CÓ (test) | `tests/imm08/test_em_scoring.py`, `tests/imm05/test_e1_device_class.py` |
| Xem trước chu kỳ PM đã resolve | MỘT PHẦN | Có API `get_pm_interval_preview` (`api/imm08.py:390`), chưa có view nào gọi (BE có, FE không) |

### 2.2 G5-08: kiểm định bắt buộc (E2)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Inspection Regulation` (có `cycle_source`, `effective_from/to`) + bảng con Deadline Rule | ĐÃ CÓ | `dt/imm_inspection_regulation`, `dt/imm_inspection_deadline_rule` |
| Fixture 6 loại TT05 Đ5 | ĐÃ CÓ | `fixtures/imm_inspection_regulation.json` |
| Giá trị `cycle_months` và `cycle_source` | **CẦN QUYẾT** | Cả 6 dòng đang để trống. Cần số quyết định quy trình kiểm định của Bộ Y tế (Q3) |
| `inspection_regulation` trên Device Model | MỘT PHẦN | BE có, kèm hook `on_model_update`. Màn `DeviceModel*.vue` không có ô nhập, chỉ gán được qua Desk |
| 6 trường chỉ đọc trên `AC Asset` | ĐÃ CÓ (BE) | `ac_asset.json`; `svc/inspection.py:339 refresh_asset` |
| Hiện trạng thái kiểm định trên màn chi tiết tài sản | **CHƯA CÓ** | `AssetDetailView.vue` không hiện `inspection_status` |
| `IMM Asset Inspection` submittable, đủ trường | ĐÃ CÓ | `dt/imm_asset_inspection` |
| QT1: model có regulation thì tài sản có `requires_inspection` | ĐÃ CÓ | `refresh_assets_of_model` |
| QT3a: khóa chuyển Commissioned → Active | ĐÃ CÓ | hold kiểm định + cổng `svc/imm00.py:1769`; test `test_e2_01` |
| QT3b: quá hạn thì tự chuyển Out of Service, ghi sự kiện | ĐÃ CÓ | `svc/inspection.py:251` |
| QT4: Không đạt → Out of Service + `Asset Repair` gợi ý | ĐÃ CÓ | `inspection.py:638-722`. Phiếu sửa tạo trực tiếp, code ghi chú "TẠM", chưa qua `imm09` |
| QT5: sửa chữa lớn thì tự tạo phiếu kiểm định "Sau sửa chữa" | MỘT PHẦN | Hook `on_repair_major_flag` đã có (`inspection.py:769`), nhưng **`Asset Repair` chưa có trường `major_repair`** (grep `asset_repair.json` = 0), nên hook không bao giờ chạy |
| QT7: tách khỏi hiệu chuẩn; QT8: chặn cancel khi đã có bản mới hơn | ĐÃ CÓ | `before_inspection_cancel` (`inspection.py:724`) |
| Workflow Planned → Scheduled → Performed → Verified, nhánh Rejected | ĐÃ CÓ | `workflow/imm_11_inspection_workflow.json` |
| `daily_check`; nhắc trước 60/30/7 ngày | ĐÃ CÓ | `hooks.py:539`; `_send_reminders` (`inspection.py:874`) |
| Bản in "Sổ theo dõi kiểm định" theo thiết bị | **CHƯA CÓ** | Không có print format hay template |
| `INSP-001` và sửa bộ đánh giá ratio | ĐÃ CÓ | `patches/v3_2/014_inspection_setup.py`; `svc/imm16.py:932 _evaluate_ratio_rule` |
| Màn SPA | ĐÃ CÓ | `/inspection*` |
| Test các tiêu chí 3.8 | ĐÃ CÓ (test) | `tests/imm11/test_imm11_inspection.py` (`test_e2_01` … `test_e2_05`) |

### 2.3 G5-10: lộ trình TT 24/2026 (E2)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Hạn pháp lý tính từ ngày nghiệm thu (Q2) | ĐÃ CÓ | `compute_legal_deadline` (`inspection.py:125-148`); ngày nghiệm thu đã sửa ở `svc/imm04.py:674` |
| QT6: trước mốc chỉ cảnh báo vàng, không khóa | MỘT PHẦN | BE có (`compute_status`). FE không hiện cảnh báo trên tài sản (cùng gốc với mục 2.2) |
| Đến 01/01/2028 thì khóa | ĐÃ CÓ (test) | `test_e2_02` |
| Đặt `effective_to` thì hết khóa | ĐÃ CÓ (test) | `test_e2_04` |
| Thông báo hằng tháng 07/2027 – 01/2028 | ĐÃ CÓ | `monthly_roadmap_digest` (`hooks.py:540`) |
| Báo cáo "Tiến độ lộ trình" và "Kế hoạch kiểm định năm" (có CSV) | ĐÃ CÓ | `/inspection/reports/roadmap`, `/inspection/reports/plan` |

### 2.4 G4-01: kiểm kê định kỳ (E3)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Asset Stocktake`; `Stocktake Line` là DocType riêng | ĐÃ CÓ | `dt/imm_asset_stocktake*` |
| QT1: tạo dòng và chụp giá trị sổ khi sang In Progress | ĐÃ CÓ | `svc/imm05_stocktake.py:330 _open_scan` |
| QT1: cảnh báo `Asset Transfer` trong lúc kiểm kê | ĐÃ CÓ | `warn_transfer_during_stocktake` (`hooks.py:632`) |
| QT2: quét QR `/a/:token` trong ngữ cảnh phiên, quét trùng thì cập nhật dòng cũ | ĐÃ CÓ | `QrResolveView.vue:39`; `scan_asset` (:561). Quét offline là P2, chưa làm |
| Màn quét trên điện thoại | ĐÃ CÓ | `StocktakeScanView.vue`; `/stocktakes/:id/scan` |
| Workflow Draft → Approved → In Progress → Reconciling → Closed | ĐÃ CÓ | `fixtures/imm_asset_stocktake_workflow.json` |
| Nhắc 01/11; báo tiến độ hằng ngày theo khoa | ĐÃ CÓ | `daily_stocktake_jobs` (:1332, `hooks.py:637`) |
| Màn SPA phiên kiểm kê | ĐÃ CÓ | `router/index.ts:325-361` |
| Tỷ lệ định vị trên dashboard KPI | MỘT PHẦN | Chỉ hiện ở `StocktakeListView.vue:113`, chưa có trên dashboard KPI chung |
| Test các tiêu chí 4.8 | ĐÃ CÓ (test) | `tests/imm05/test_imm05_stocktake.py` (34 test) |
| Phân quyền (role Stocktake theo D3) | ĐÃ CÓ | `fixtures/role.json` |

### 2.5 G4-02: đối chiếu chênh lệch, xử lý mất (E3)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| QT3: Sai vị trí, Sai tình trạng | ĐÃ CÓ | `compute_discrepancy` (:414) |
| QT4: chặn đóng phiên còn dòng Chưa kiểm; chuyển thành Không tìm thấy | ĐÃ CÓ | `close_blockers` (:367), `mark_unchecked_missing` (:628) |
| QT5: dòng Thiếu/Thừa phải có hướng xử lý; dòng Thừa bắt buộc ảnh | ĐÃ CÓ | `unresolved_lines`, `validate_line` (:431) |
| Xử lý "Cập nhật vị trí" sinh `Asset Transfer` | ĐÃ CÓ | tiêu chí 4.8 số 2 |
| Xử lý "Cập nhật tình trạng" | MỘT PHẦN | Chỉ ghi nhận, không đổi trạng thái `AC Asset` |
| Ghi tăng dòng Thừa với nguồn "Phát hiện thừa khi kiểm kê" | MỘT PHẦN | `_record_surplus_asset` (:738) chỉ gán `asset_origin` khi trường tồn tại, tức là sau khi merge E5 |
| `IMM Asset Loss Case` + workflow; hạn điều tra 30 ngày; chỉ ghi giảm khi có quyết định | ĐÃ CÓ | `validate_loss_case` (:1059), `_write_off_asset` (:1148) |
| Nhắc hồ sơ mất ở mốc 20/27/30 ngày | ĐÃ CÓ | `daily_stocktake_jobs` |
| Ghi giảm sổ trong 30 ngày sau quyết định | MỘT PHẦN | Có tính `writeoff_deadline`; chỉ ghi audit khi đã trễ, không nhắc trước hạn |
| QT7: kế toán duyệt từng điều chỉnh | ĐÃ CÓ | `approve_line_adjustment` (:764). Sinh bút toán: xem mục 2.17 |
| Biên bản kiểm kê chọn mẫu theo `accounting_regime` | ĐÃ CÓ | `fixtures/imm_report_template.json` (C53-HD, 05-TSCĐ); `get_minutes` (:983) |
| Số hiệu và cột mẫu C53-HD / 05-TSCĐ | **CẦN QUYẾT** | Kế toán cần xác nhận |
| Danh sách chênh lệch, xuất Excel | ĐÃ CÓ | `export_discrepancies` (:1013) |

### 2.6 G8-03: thanh lý, tiêu hủy (E4, toàn bộ trên [nhánh E4])

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Disposal Authority Rule` gắn vào Hospital Profile | ĐÃ CÓ [nhánh E4] | `dt/imm_disposal_authority_rule`; `imm_hospital_profile.json` |
| Dữ liệu phân cấp thẩm quyền thực tế | **CẦN QUYẾT** | Mỗi bệnh viện nhập theo quyết định phân cấp (Q1). Hiện chỉ nhập được qua Desk |
| Các trường mới của `Asset Decommission` (snapshot giá trị, ratio, hạn, tiền thu, khử nhiễm) | ĐÃ CÓ [nhánh E4] | `asset_decommission.json`; patch ánh xạ từ `disposal_method` |
| `recovered_parts` nhập vào kho phụ tùng | MỘT PHẦN | Có bảng con và tính `sale_method` theo Đ13. Chưa sinh phiếu nhập kho, `stock_entry_ref` luôn rỗng |
| Hạn quyết định 20 ngày làm việc; hạn thực hiện và ghi giảm 30 ngày | ĐÃ CÓ [nhánh E4] | `svc/imm14_disposal.compute_deadlines` dùng `working_days`. Ngày lễ lấy từ Hospital Profile, không dùng Holiday List của ERPNext (theo D1) |
| QT1: tỷ lệ sửa > 30% (ngưỡng trong cấu hình) | ĐÃ CÓ [nhánh E4] | `_check_grounds`; `fixtures/imm_legal_parameter.json` |
| QT2: chưa hết thời gian sử dụng → bắt ghi lý do | ĐÃ CÓ [nhánh E4] | `IMM14_USEFUL_LIFE_NOT_REACHED` |
| QT3: chọn hình thức bán theo ngưỡng 10/50/500 triệu (cấu hình) | ĐÃ CÓ [nhánh E4] | `resolve_sale_method` |
| QT4: thêm bước chờ cấp trên quyết định | ĐÃ CÓ [nhánh E4] | trạng thái `Awaiting Superior Decision` |
| QT5: quyết định bắt buộc số, ngày, file | ĐÃ CÓ [nhánh E4] | `assert_can_enter(DECIDED)` |
| QT7: xóa dữ liệu người bệnh | ĐÃ CÓ [nhánh E4] | `requires_patient_data_sanitization` |
| QT8: Completed → Decommissioned, dừng lịch, dừng hao mòn, ghi sự kiện | MỘT PHẦN | `_complete` tắt cờ lịch trên `AC Asset` và hủy kỳ khấu hao Pending. Bản ghi PM Schedule và lịch hiệu chuẩn không bị deactivate, chỉ được job bỏ qua nhờ lọc Decommissioned. Test không assert điểm này |
| QT9: bỏ Trade-in, Lưu trữ; QT10: không xóa, hủy phải có lý do | ĐÃ CÓ [nhánh E4] | `on_trash`, `cancel_decommission` |
| Workflow đầy đủ + nhánh rút gọn khi `public_asset_rules_apply = 0` | ĐÃ CÓ [nhánh E4] | `workflow/imm_14_decommission_workflow.json`; `test_internal_flow` |
| Nhắc hạn hằng ngày; gợi ý thanh lý hằng tháng | ĐÃ CÓ [nhánh E4] | `notify_disposal_deadlines`, `suggest_disposal_candidates` |
| Sự kiện `disposal_decided` | ĐÃ CÓ [nhánh E4] | — |
| In mẫu 01/TSC-XLTS, 02/TSC-BBGN, báo cáo ngừng sử dụng | MỘT PHẦN | `get_dossier_print` trả HTML viết cứng trong Python (`_PRINT_TEMPLATES`). Không đi qua `IMM Report Template`, không xuất PDF |
| Bố cục đúng mẫu TT 120/2025 | **CẦN QUYẾT** | Kế toán phải đối chiếu |
| Sổ theo dõi tiền thu | MỘT PHẦN | Có API `get_disposal_proceeds_register`, không có màn hình (BE có, FE không) |
| Widget hạn xử lý, xem trước luật khi lập hồ sơ, chuyển trạng thái hàng loạt | MỘT PHẦN | Có API (`get_disposal_deadline_widget`, `preview_disposal_rules`, `bulk_transition_decommissions`), FE chưa gọi |
| Bút toán ghi giảm và tiền thu thanh lý (§11.2) | **CHƯA CÓ** | `_complete` không gọi adapter. `erpnext_adapter.post_disposal` trên nhánh E5 không ai gọi |
| Dòng chi phí "Xử lý cuối đời" và "Thu từ thanh lý" | **CHƯA CÓ** | `Asset Decommission` không nằm trong `cost_ledger.SOURCE_SPEC` |
| Lọc hồ sơ theo khoa (permission query) | **CHƯA CÓ** | dev tự ghi nhận là lệch #5 |
| FE danh sách, chi tiết, hộp thoại hành động | ĐÃ CÓ [nhánh E4] | `/decommissions`, `/decommissions/:id` |
| Test các tiêu chí 5.8 | ĐÃ CÓ (test) [nhánh E4] | `tests/imm14/test_disposal_e4.py`, `test_disposal_rules.py` |

> **Rủi ro khi merge E4:** nhánh tách từ `d02b2eb`, trước E3 và E6b, và viết lại `svc/imm14.py` (+183/−253 dòng). Trên `develop`, `imm14.py:81-87,146` đang gọi ba cổng chặn: `is_owner_return` (E6b), `is_loss_writeoff` (E3) và `assert_disposable` (E6b, chặn thanh lý thiết bị đặt). Bản trên nhánh E4 không có ba lời gọi này. Khi giải conflict phải giữ cả ba và thêm test hồi quy. Việc chặn thu hồi E8 (`open_recall_actions`) cũng mới chạy ở chế độ phòng thủ, cần kiểm lại sau khi rebase.

### 2.7 G8-06: thiết bị bức xạ (E4, [nhánh E4])

| Mục | Trạng thái | Bằng chứng |
|---|---|---|
| Nhóm trường bức xạ (giấy phép, nguồn, hành động, bên nhận, thông báo cơ quan quản lý, `radiation_officer`) | ĐÃ CÓ | `asset_decommission.json` |
| QT6: chặn bán, phá dỡ khi chưa có văn bản thông báo cơ quan quản lý | ĐÃ CÓ | `_check_radiation_sale` |
| Trạng thái Radiation Clearance, chỉ RSO xác nhận | ĐÃ CÓ | `_check_radiation_clearance` |
| Role `Radiation Safety Officer` | ĐÃ CÓ | `fixtures/role.json` (develop) |
| Test X-quang bị chặn | ĐÃ CÓ (test) | `test_disposal_e4.py` |

### 2.8 G1-01: định mức TT 10/2026 (E5 phần 1, develop)

| Mục | Trạng thái | Bằng chứng |
|---|---|---|
| `IMM Equipment Norm`, Norm Line, lớp ánh xạ `IMM Equipment Type` (Q5) | ĐÃ CÓ | `dt/imm_equipment_norm*`, `dt/imm_equipment_type`; `svc/imm01_norm.py` |
| Workflow Issued / Published / Expired / Superseded | ĐÃ CÓ | `on_submit_equipment_norm`, `expire_norms` (`hooks.py:354`) |
| QT1: mỗi cặp chủng loại + khoa chỉ một dòng còn hiệu lực | ĐÃ CÓ | `IMM01_NORM_OVERLAP` |
| Báo cáo định mức và hiện trạng; bản xuất công khai TT10 Đ9 | ĐÃ CÓ | `norm_status_report`, `export_norm_public`; `/equipment-norms/status` |
| Nhắc trước hạn định mức | ĐÃ CÓ | `remind_norm_expiry` |
| Màn SPA | ĐÃ CÓ | `/equipment-norms*`, `/equipment-types` |

### 2.9 G1-02: đối chiếu đề xuất với định mức (E5 phần 1)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Trường định mức trên Needs Request | ĐÃ CÓ | `evaluate_norm`; FE `NeedsNormPanel.vue` |
| QT2: `current_qty` loại thiết bị đặt, tính thiết bị tài trợ | ĐÃ CÓ | `count_current` |
| QT3: `in_procurement_qty` | ĐÃ CÓ | `count_in_procurement` |
| QT4: vượt định mức thì chặn duyệt cuối nếu thiếu lý do và quyết định điều chỉnh | ĐÃ CÓ | `gate_g06_norm`. Chỉ chặn khi `norm_check_enabled`; tắt thì chỉ cảnh báo |
| QT5: chủng loại chưa có định mức thì chặn | ĐÃ CÓ | `IMM01_NORM_MISSING` |
| Đối chiếu ở khâu quyết định mua sắm | MỘT PHẦN | Đối chiếu ở Tech Spec (`imm02_norm.gate_g05_norm`), không đối chiếu trực tiếp trên `IMM Procurement Decision` |
| Test 6.8 dòng 1–2 | ĐÃ CÓ (test) | `tests/imm01/test_imm01_norm.py` |

### 2.10 BC-09: chi phí vòng đời (E5 phần 2, [nhánh E5])

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Asset Cost Entry`: tự ghi khi submit, đảo khi cancel (PM WO, Repair, Calibration, Inspection, Mua sắm khi mint) | ĐÃ CÓ [nhánh E5] | `svc/cost_ledger.py` `SOURCE_SPEC`; `asset_finance.on_asset_minted` |
| Đủ nguồn chi phí theo §6.3c | MỘT PHẦN | Thiếu Service Contract, Asset Decommission, Lắp đặt/Đào tạo (`AC Purchase` chưa phải nguồn) |
| Trường chi phí trên PM WO và Repair | ĐÃ CÓ [nhánh E5] | FE `SourceCostPanel` |
| Không sửa tay, chỉ nhập tay dòng năng lượng | ĐÃ CÓ [nhánh E5] | `validate_cost_entry`, `record_manual` |
| Bỏ qua thiết bị đặt và chi phí do nhà cung cấp chịu | ĐÃ CÓ [nhánh E5] | `record` (`is_third_party`, `cost_bearer`) |
| Báo cáo TCO có COSR; màn `/finance/lifecycle-cost` và tab trên chi tiết tài sản | ĐÃ CÓ [nhánh E5] | `get_tco_report` |
| So với `tco_5y` | MỘT PHẦN | Chỉ so ở từng thiết bị (`get_tco`), chưa có ở báo cáo theo model hoặc khoa |
| Cảnh báo hằng tháng khi chi phí sửa 12 tháng > 30% | ĐÃ CÓ [nhánh E5] | `monthly_repair_cost_alert` |
| Test 6.8 dòng 3 | ĐÃ CÓ (test) [nhánh E5] | `test_imm00_e5_cost_ledger` |
| Chặn khi Hospital Profile chưa đủ (§11.1) | MỘT PHẦN | Các đường E5 phần 2 (cost entry, BC-15, hao mòn) không gọi `require_complete_profile` |

### 2.11 BC-15: kê khai tài sản công (E5 + E3)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `AC Asset`: `asset_origin`, `is_public_asset`, `national_db_code`, `annual_wear_rate`, `funding_source` | ĐÃ CÓ [nhánh E5] | `asset_finance.apply_asset_finance_fields` |
| Hao mòn theo TT 141/2025 | MỘT PHẦN | `svc/depreciation_tt141.py`, `IMM Wear Rate Rule` [nhánh E5]. Chưa có fixture tỷ lệ Phụ lục 1, nên khi thiếu luật thì không sinh lịch (`DEP-WEAR-RULE-MISSING`) |
| Dữ liệu tỷ lệ hao mòn Phụ lục 1 | **CẦN QUYẾT** | Kế toán cung cấp hoặc duyệt fixture |
| Đóng lỗi audit L-03…L-07 | MỘT PHẦN | Có bản sửa và test trên nhánh, chưa chạy lại trên staging |
| Màn và file xuất BC-15 trên develop | MỘT PHẦN | `svc/imm05_public_asset.py`, `/reports/public-assets`, xuất xlsx, có biến động tăng/giảm. Các cột nguồn vốn, nguồn hình thành, mã CSDL quốc gia **đang trống** vì `develop` chưa có trường (đọc qua `has_field`) |
| Hai bản BC-15 song song | **CẦN QUYẾT** | Nhánh E5 có thêm `asset_finance.get_public_asset_declaration` + `/finance/public-asset-declaration` (CSV, cột cố định). Sau khi merge sẽ có 2 màn; cần chọn giữ một |
| Nguyên giá tách theo nhiều nguồn vốn | MỘT PHẦN | Mỗi tài sản chỉ có một `funding_source` |
| Số hiệu mẫu TT 120/2025 | **CẦN QUYẾT** | Fixture đang ghi `form_no: "BC-15"`, là mã nội bộ |
| Chỉ hiện với bệnh viện công lập | ĐÃ CÓ | `imm05_public_asset` |
| Loại thiết bị đặt (tiêu chí 6.8 dòng 4) | ĐÃ CÓ | `_is_public`; test `test_flag_and_declaration` [nhánh E5] |
| Báo cáo công khai NĐ186 Đ104–Đ105 | **CHƯA CÓ** | grep không thấy service hay route nào |
| Nhắc lập kê khai tháng 1; bảng `report_deadlines` trong Hospital Profile (Q6) | **CHƯA CÓ** | Không nhánh nào có |

### 2.12 G2-03: phân nhóm TT 57/2025 (E6a)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Bảng con `IMM Procurement Item` (nhóm, tiêu chuẩn, lý do, `standard_evidence_type`, `contract_model`) | ĐÃ CÓ | `dt/imm_procurement_item` |
| Fixture 9 cơ quan theo Phụ lục | ĐÃ CÓ | `fixtures/imm_tt57_reference_authority.json` |
| Bắt buộc nhập nhóm từ 01/01/2027; căn cứ chứng minh hợp lệ theo nhóm (§11.4) | ĐÃ CÓ | `svc/imm03.py:31-71`; 31 test `test_imm03_tt57.py` |
| `byt_device_class` trên dòng hàng | **CHƯA CÓ** | §7.3b |
| Tải `grouping_doc` lên từ SPA | MỘT PHẦN | API cố ý không nhận trường này (`imm03.py:473`); chỉ đính kèm được qua Desk |
| `meets_group`, `awarded_group`, giấy phép lưu hành trên `AC Purchase`, chặn nghiệm thu | **CHƯA CÓ** | Đợt 2 theo D4. Tiêu chí 7.6 số 2 chưa đạt |
| Báo cáo "Phân nhóm TT 57 theo gói thầu" | **CHƯA CÓ** | — |
| Test | ĐÃ CÓ (test) | như trên |

### 2.13 G2-07: thiết bị đặt, mượn (E6b)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Placed Equipment Agreement` + workflow | ĐÃ CÓ | `dt/imm_placed_equipment_agreement` |
| `AC Asset.ownership`, `placed_agreement` | ĐÃ CÓ | `ac_asset.json:680` |
| QT4: trần 5 năm; cảnh báo khi ký trước 01/03/2027 | ĐÃ CÓ | `_validate_service_volume_term` (:242), `term_warnings` |
| Bắt buộc `jv_approval_file` với liên doanh, liên kết | ĐÃ CÓ | `_submit_missing` (:303) |
| QT5: không tính khấu hao | ĐÃ CÓ | `svc/depreciation.py:311,422` |
| QT5: không vào báo cáo kê khai | ĐÃ CÓ | `imm05_public_asset._is_public` |
| QT5: chặn lập Decommission, chỉ cho Return | ĐÃ CÓ (develop) | `imm03_placed.assert_disposable`. Có rủi ro mất khi merge E4, xem mục 2.6 |
| QT5: vẫn đi PM, kiểm định, thu hồi | ĐÃ CÓ | đối chiếu thu hồi không lọc theo `ownership` |
| QT6: tự giao PM/hiệu chuẩn cho Vendor Engineer theo `maintenance_responsibility` | **CHƯA CÓ** | Không service IMM-08/09/11 nào đọc trường này |
| QT6: không ghi chi phí vào Cost Entry | MỘT PHẦN | Chỉ có trên nhánh E5 (`cost_bearer`). `default_cost_bearer` chưa xét thiết bị đặt |
| QT7: chuyển giao cho bệnh viện khi hết hạn | ĐÃ CÓ | `transfer_to_hospital` (:732) |
| Nhắc trước hạn 90/30 ngày; đối chiếu khối lượng hằng tháng | ĐÃ CÓ | `daily_agreement_jobs`, `monthly_volume_check` |
| Báo cáo thiết bị đặt đang sử dụng | ĐÃ CÓ | `PlacedEquipmentReportView.vue` |
| Màn SPA + 40 test | ĐÃ CÓ | — |

### 2.14 G2-09: đánh giá tài trợ (E7)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| `IMM Donation Offer`, đủ trường | ĐÃ CÓ | `dt/imm_donation_offer` |
| `IMM Donation Criterion` + Checklist Template (20 câu, 8 nhóm, 10 câu bắt buộc) | ĐÃ CÓ | `fixtures/imm_donation_checklist_template.json` |
| QT1: tiêu chí bắt buộc không đạt thì chặn "Chấp nhận" | ĐÃ CÓ | `check_conclusion` (:494) |
| QT2 + Q10: thiết bị đã qua sử dụng | ĐÃ CÓ | `check_leave_assessment`, `assert_acceptable` |
| QT3: kiểm tra định mức | ĐÃ CÓ | `evaluate_item_norms` |
| Workflow có Declined | ĐÃ CÓ | `fixtures/imm_donation_offer_workflow.json` |
| Báo hội đồng; nhắc khi đứng quá 15 ngày ở một bước | ĐÃ CÓ | `remind_stale_offers` (`hooks.py:654`) |
| Phiếu đánh giá và thư từ chối | ĐÃ CÓ | `get_donation_print`; nút in ở `DonationOfferDetailView.vue:401`. Là HTML in trong SPA, không phải Print Format |
| Nút "Tạo đề nghị tài trợ từ phiếu nhu cầu" | MỘT PHẦN | BE `prefill_from_needs_request`; form đọc `?from_needs_request=`. Màn Needs Request không có nút dẫn tới |
| Màn SPA | ĐÃ CÓ | `router/index.ts:267-283` |
| Test 8.7 số 1 | ĐÃ CÓ (test) | `tests/imm04/test_donation_e7.py` |
| SEC-05 | MỘT PHẦN | Có ở `:447` nhưng gọi `skipTest` khi site chưa có Needs Request, nên dễ không chạy thật |

### 2.15 G2-10: ghi nhận tài trợ thành tài sản (E7)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Thẩm quyền tiếp nhận theo hồ sơ bệnh viện | ĐÃ CÓ | `apply_authority`, `donation_authority_rules` |
| QT4: mỗi máy một `Asset Commissioning`, phân bổ `recognized_value` | ĐÃ CÓ | `create_commissionings` (:672), `allocate_recognized_value` |
| QT4: `asset_origin`, `is_public_asset`, nguồn vốn tài trợ | MỘT PHẦN | `apply_donation_on_mint` (:783) chỉ gán khi trường tồn tại; chưa có tác dụng cho tới khi merge E5 |
| QT5: chặn tạo tay `AC Asset` nguồn tài trợ | MỘT PHẦN | `assert_donation_origin` (:807) chặn theo `donation_offer`. Tiêu chí 8.7 số 3 (theo `asset_origin`) chỉ kiểm được sau khi merge E5 |
| QT6: kiểm định, mốc tính từ ngày tiếp nhận | MỘT PHẦN | Có gán `purchase_date = received_date`, chưa có test (TC-17) |
| QT7: Cost Entry "Mua sắm" = 0 + chi phí bệnh viện tự chi | **CHƯA CÓ (lỗi tích hợp)** | Xem chi tiết ngay dưới bảng |
| Báo cáo "Tài trợ thiết bị theo năm" | MỘT PHẦN | Có BE `get_annual_donation_report` (`api/donation.py:87`); không có route hay lời gọi FE |
| Nhãn và link nguồn gốc tài trợ trên `AssetDetailView` | **CHƯA CÓ** | `AssetDetailView.vue:672` chỉ hiện PO/nghiệm thu |
| Công khai hình thành tài sản công (NĐ186 Đ104) | **CHƯA CÓ** | cùng gốc với mục 2.11 |
| TC-16, TC-17, TC-18 | **CHƯA CÓ** | Không có trong test; `docs/imm-04/07` cũng ghi là chưa làm |

Chi tiết lỗi tích hợp ở QT7:
- `svc/donation.py:840` import `assetcore.services.asset_cost`, nhưng module này không có ở cả `develop` lẫn nhánh E5 (nhánh E5 đặt tên là `cost_ledger`).
- Hàm gọi `allow_zero=True`, nhưng `cost_ledger.record` không có tham số đó (`cost_ledger.py:120`).
- ImportError bị nuốt nên hàm âm thầm trả 0, **kể cả sau khi merge E5**.
- `on_asset_minted` trên nhánh E5 ghi "Mua sắm" bằng nguyên giá cho cả thiết bị tài trợ, trái với QT7.

### 2.16 G7-05: thu hồi đến từng thiết bị (E8)

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Mở rộng `IMM Recall Notice` (nguồn, loại, nhiều model, serial/lô/ngày sản xuất/phần mềm, hành động, hạn, báo cáo); nhập serial từ CSV | ĐÃ CÓ | `imm_recall_notice.json`; `import_recall_serials`. `recall_level` là Data, chưa phải Select |
| `IMM Recall Asset Action` | ĐÃ CÓ | `dt/imm_recall_asset_action` |
| `AC Asset.open_recall`, `recall_block_use`, lô, ngày sản xuất, phần mềm | ĐÃ CÓ | banner ở `AssetDetailView.vue:561` |
| `match_assets` (serial → lô → ngày sản xuất → phần mềm → model) | ĐÃ CÓ | `svc/recall.py:204,475` |
| Không tạo trùng; gồm cả thiết bị đặt, đang sửa, Out of Service; bỏ Decommissioned | ĐÃ CÓ | test `tc_04`, `tc_05` |
| Nút "Đối chiếu thiết bị" | ĐÃ CÓ | `RecallNoticeDetailView.vue:218` |
| QT3: khóa sử dụng + sự kiện; mở khóa cần bằng chứng | ĐÃ CÓ | `_block_row` (:372), `CLEARING_STATUSES` |
| QT4: trả lại → `Asset Transfer` Return | MỘT PHẦN | `_create_return_transfer` (:814). Chưa nối sang E4 cho tài sản công |
| QT5: tự thêm dòng khi tạo tài sản hoặc nghiệm thu thiết bị khớp | ĐÃ CÓ | `check_new_asset_hook`, `commissioning_recall_warnings` |
| QT6: chặn đóng khi còn dòng đang mở | ĐÃ CÓ | `_check_transition` (:674) |
| QT7: nghiệm thu loại C/D bắt buộc serial, lô, ngày sản xuất, phần mềm | ĐÃ CÓ | `validate_commissioning_identity` (chặn ở bước Clinical Release) |
| Workflow có nhánh Not Applicable | ĐÃ CÓ | `workflow/imm_10_recall_workflow.json` |
| Báo trưởng khoa khi chuyển Active; nhắc hằng ngày | ĐÃ CÓ | `notify_activation` (:881), `daily_reminders` |
| `RECALL-001` | ĐÃ CÓ | `patches/v3_3/001_e8_recall_setup.py` |
| Báo cáo kết quả thực hiện thu hồi | MỘT PHẦN | Mới xem được trên màn; chưa in hay xuất file để gửi Sở Y tế / Bộ Y tế |
| Bản in "Danh sách thiết bị bị ảnh hưởng theo khoa" | **CHƯA CÓ** | — |
| Widget "Thu hồi đang mở" trên dashboard HTM Manager | MỘT PHẦN | Có API `get_open_recalls_widget` và hàm FE, nhưng không view nào gọi |
| Màn SPA | ĐÃ CÓ | `/recalls*`. Route còn gắn `moduleId: 'imm16'` thay vì `imm10` |
| Test các tiêu chí 9.8 | ĐÃ CÓ (test) | `tests/imm10/test_recall_e8.py` (44 test) |

### 2.17 Nền dùng chung: §10.1, §11.1–11.3

| Mục | Trạng thái | Bằng chứng / còn thiếu |
|---|---|---|
| Một trường `lifecycle_status`; `status` là rollup chỉ đọc | ĐÃ CÓ | `ac_asset.py:174 _sync_status_rollup` |
| Sửa `commissioning_date` theo biên bản | ĐÃ CÓ | `svc/imm04.py:674,782` |
| Chuỗi audit có khóa, hash v2 | ĐÃ CÓ | `utils/lifecycle.py:119,134` |
| Role theo D3 + Role Profile persona | ĐÃ CÓ | `fixtures/role.json:556`; `setup/role_profile_catalog.py:81-123` |
| Tiện ích ngày làm việc | ĐÃ CÓ | `svc/shared/working_days.py` |
| `IMM Hospital Profile` (single) | ĐÃ CÓ | `dt/imm_hospital_profile`; `company` là Data theo D1 |
| `IMM Report Template` có phiên bản | ĐÃ CÓ | `dt/imm_report_template` |
| `out_of_service_reason` có cấu trúc | MỘT PHẦN | Thay bằng mô hình hold nhiều nguồn (`svc/asset_hold.py`). Lý do mới là Small Text, chưa có enum để báo cáo. FE chưa hiện danh sách hold |
| 8 loại sự kiện mới | MỘT PHẦN | Đủ trong options; `disposal_decided` chỉ phát trên nhánh E4 |
| Bảng cấu hình pháp lý kèm fixture | MỘT PHẦN | Disposal Authority Rule chỉ có trên nhánh E4 và không có seed |
| Các trường Hospital Profile theo §11.1 | MỘT PHẦN | `governing_level`, `autonomy_level`, `default_proceeds_handling`, `disposal_authority_rules` chỉ có trên nhánh E4. `wear_posting_frequency` chỉ có trên nhánh E5. **`report_deadlines` không có ở đâu.** Hai nhánh cùng sửa file JSON này nên sẽ conflict |
| Chặn E3/E4/E5/E7 khi hồ sơ chưa đủ | MỘT PHẦN | `require_complete_profile` đã gọi ở E3, E7, E5 định mức, E4 [nhánh]. Chưa gọi ở E5 phần 2 |
| Màn SPA "Hồ sơ bệnh viện" / setup wizard | **CHƯA CÓ** | Không có route, view hay API whitelist; chỉ sửa được qua Desk |
| Màn quản lý `IMM Report Template` | **CHƯA CÓ** | chỉ Desk |
| §11.2: `IMM Accounting Mapping`, hàng đợi `IMM Accounting Posting` | ĐÃ CÓ [nhánh E5] | FE `/finance/accounting` |
| §11.2: adapter chỉ bật khi đủ điều kiện (D1) | ĐÃ CÓ [nhánh E5] | `erpnext_installed()`, `is_enabled(profile)` |
| §11.2: JE nháp khi ghi tăng; JE hao mòn khớp tổng | ĐÃ CÓ [nhánh E5] | `_process` INCREASE / WEAR |
| §11.2: cancel chứng từ thì cancel/xóa JE; chặn kỳ mới khi còn JE nháp; đối chiếu hằng tháng; Cost Center, dimension nguồn kinh phí | ĐÃ CÓ [nhánh E5] | `on_source_cancel`, `previous_wear_draft_count`, `reconcile_all` |
| §11.2: JE ghi giảm, tiền thu thanh lý, điều chỉnh sau kiểm kê | **CHƯA CÓ** | `post_disposal`, `post_stocktake_adjustment` chưa có caller; `_process` trả "Skipped" |
| §11.2: `erpnext_supplier`, `purchase_invoice` | MỘT PHẦN | Có trường; không tạo kèm bản ghi ERPNext |
| §11.2: test với ERPNext thật | **CHƯA CÓ** | chỉ có unit test |

## 3. Việc còn lại, theo ưu tiên

Cột "Bị chặn bởi": **E4** / **E5** = chờ merge nhánh tương ứng; **Người** = chờ quyết định hoặc xác nhận.

### P0: sửa lỗi và rủi ro khi merge (làm cùng lúc merge)

| # | Việc | Cỡ | BE/FE | Bị chặn bởi |
|---|---|---|---|---|
| 1 | Giữ 3 cổng `assert_disposable`, `is_owner_return`, `is_loss_writeoff` trong `imm14.py` khi giải conflict E4; thêm test hồi quy (thiết bị đặt không thanh lý được, Loss Case ghi giảm được, trả máy đặt) | S | BE | E4 |
| 2 | Sửa tích hợp chi phí E7 × E5: đổi `asset_cost` thành `cost_ledger`; cho phép dòng "Mua sắm" = 0 cho tài trợ; `on_asset_minted` không ghi nguyên giá cho tài trợ; không nuốt ImportError | S | BE | E5 |
| 3 | Gộp `imm_hospital_profile.json` của hai nhánh E4 và E5, thêm `report_deadlines` | S | BE | E4 + E5 |
| 4 | Chọn một trong hai bản BC-15 (`/reports/public-assets` hoặc `/finance/public-asset-declaration`), bỏ bản còn lại | M | cả hai | E5 + Người |
| 5 | Gọi `require_complete_profile` ở các đường E5 phần 2 | S | BE | E5 |

### P1: chặn nghiệm thu hoặc an toàn

| # | Việc | Cỡ | BE/FE | Bị chặn bởi |
|---|---|---|---|---|
| 6 | Thêm `major_repair` vào `Asset Repair` + ô tích trên FE (hook QT5 E2 đã sẵn) | S | cả hai | — |
| 7 | Màn SPA "Hồ sơ bệnh viện" / setup wizard (phân cấp, lịch nghỉ, chế độ kế toán, thẩm quyền tài trợ, hạn báo cáo) | M | cả hai | — |
| 8 | E2 FE: trạng thái và cảnh báo kiểm định trên `AssetDetailView`; ô `inspection_regulation` trên Device Model | S | FE | — |
| 9 | Điền `cycle_months` + `cycle_source` cho 6 loại | S | dữ liệu | Người (Q3) |
| 10 | Nối E4 Completed/Written Off với adapter: hiện thực JE ghi giảm và tiền thu; thêm `Asset Decommission` vào `SOURCE_SPEC` | M | BE | E4 + E5 |
| 11 | Fixture tỷ lệ hao mòn TT 141 Phụ lục 1; chạy lại kịch bản L-03…L-07 trên staging | S | BE/QA | E5 + Người (kế toán) |
| 12 | Hoàn thiện cột BC-15 (nguồn vốn, nguồn hình thành, mã CSDL quốc gia) theo đúng mẫu TT 120 | M | cả hai | E5 + Người (số mẫu) |
| 13 | E4 QT8: deactivate hẳn PM Schedule và lịch hiệu chuẩn khi thanh lý; assert trong test | S | BE | E4 |
| 14 | E6 Đợt 2: `meets_group`, giấy phép lưu hành của hàng trúng thầu trên `AC Purchase`, chặn nghiệm thu, xác nhận của tổ thẩm định | L | cả hai | Người (điều kiện phân biệt cặp nhóm) |
| 15 | Viết TC-16/17/18 cho E7; sửa SEC-05 để tự tạo fixture thay vì `skipTest` | M | BE (test) | E5 (TC-16, TC-18) |
| 16 | Chạy thật `bench run-tests` cho E1, E2, E3, E5, E6, E7, E8 trên staging | M | QA | site staging |

### P2: báo cáo, mẫu in, FE cho API đã có

| # | Việc | Cỡ | BE/FE | Bị chặn bởi |
|---|---|---|---|---|
| 17 | Báo cáo công khai NĐ186 Đ104–Đ105 (hình thành, sử dụng, xử lý tài sản công) | M | cả hai | E5 + Người (mẫu) |
| 18 | Chuyển mẫu 01/TSC-XLTS, 02/TSC-BBGN, báo cáo ngừng sử dụng sang `IMM Report Template`, xuất PDF | M | BE | E4 + Người (kế toán) |
| 19 | Cơ chế mẫu in chung cho "Sổ theo dõi kiểm định" (E2), "Danh sách thiết bị bị ảnh hưởng theo khoa" và "Báo cáo kết quả thu hồi" (E8, in/xuất file) | M | cả hai | — |
| 20 | E4 FE: sổ tiền thu, widget hạn, xem trước luật, chuyển trạng thái hàng loạt | M | FE | E4 |
| 21 | E7 FE: màn báo cáo tài trợ theo năm; nút "Tạo đề nghị tài trợ" trên Needs Request; nhãn và link nguồn tài trợ trên `AssetDetailView` | S | FE | — |
| 22 | E1: báo cáo "Danh mục thiết bị theo loại A/B/C/D" | M | cả hai | — |
| 23 | E8: widget "Thu hồi đang mở" trên dashboard; sửa `moduleId` của route; đổi `recall_level` sang Select | S | cả hai | — |
| 24 | E6: tự giao PM, hiệu chuẩn, kiểm định thiết bị đặt cho Vendor Engineer theo trách nhiệm; `cost_bearer` mặc định là Nhà cung cấp | M | BE | E5 (phần chi phí) |
| 25 | E6: báo cáo phân nhóm TT 57 theo gói thầu; tải `grouping_doc` lên từ SPA; fetch `byt_device_class` vào dòng hàng | M | cả hai | — |
| 26 | E5: nguồn chi phí còn thiếu (Service Contract, Lắp đặt, Đào tạo); so `tco_5y` ở cấp model và khoa | M | cả hai | E5 |
| 27 | E3: tỷ lệ định vị lên dashboard KPI; nhắc trước hạn ghi giảm; "Cập nhật tình trạng" đổi trạng thái tài sản; JE điều chỉnh sau kiểm kê | M | cả hai | E5 (phần JE) |
| 28 | Nhắc lập kê khai tháng 1 theo `report_deadlines` | S | BE | Người (hạn nộp, Q6) |
| 29 | E4: phiếu nhập kho phụ tùng thu hồi; lọc hồ sơ theo khoa; `contract_ref` thành Dynamic Link | M | BE | E4 |
| 30 | Nền: enum lý do ngừng sử dụng cho hold + hiện danh sách hold trên chi tiết tài sản; đưa `get_pm_interval_preview` lên UI; cảnh báo EM < 12 cho thiết bị thuộc danh mục kiểm định | M | cả hai | — |
| 31 | Test JE với ERPNext thật; tạo kèm Supplier/Purchase Invoice ERPNext | M | BE/QA | E5 + staging có ERPNext |

### Các điểm cần người quyết (gom lại)

| Điểm | Ai quyết |
|---|---|
| Chu kỳ kiểm định 6 loại và số quyết định (Q3) | HTM / pháp chế |
| Số hiệu, cột mẫu: C53-HD, 05-TSCĐ, BC-15 (TT 120), 01/TSC-XLTS, 02/TSC-BBGN | Kế toán |
| Tỷ lệ hao mòn Phụ lục 1 TT 141 | Kế toán |
| Dữ liệu phân cấp thẩm quyền thanh lý cho từng bệnh viện (Q1) | Bệnh viện khi triển khai |
| Giữ bản BC-15 nào | PO |
| Điều kiện phân biệt cặp nhóm TT 57 khi kiểm `meets_group` | Pháp chế |
| Hạn nộp kê khai (Q6) | Kế toán / cơ quan chủ quản |
| Có kiểm định mức ngay trên `IMM Procurement Decision` không, hay chỉ ở Tech Spec như hiện nay | PO |
| Ma trận SLA IMM-09 còn dùng Class I/II/III nội bộ: có chuyển sang A–D không | PO |
