# SPEC — Nghiệp vụ mới đợt 5 (giao diện theo vai trò)

| Mục | Giá trị |
|---|---|
| Phạm vi | IMM-00, 01, 03, 06, 07, 09, 12, 13 |
| Trạng thái | Đã cài, chờ bệnh viện xác nhận các mục ở §10 |
| Cập nhật | 2026-12-29 |

Tám nghiệp vụ dưới đây có trong bản mẫu "giao diện theo vai trò" nhưng trước đó chưa có dữ liệu phía máy chủ.

## 0. Luật chung

- **Luôn**: đọc quyền từ DocPerm hoặc capability; mỗi thao tác ghi sinh một dòng `IMM Audit Trail`; phiếu có duyệt đổi trạng thái
  qua Frappe Workflow (`services/shared/records.py::move`), không gán tay.
- **Hỏi trước**: đổi ngưỡng pháp lý, thêm loại phiếu được gửi Zalo, thêm vai trò vào bước duyệt.
- **Không**: người gửi tự duyệt phiếu của mình; trả khóa Zalo ra API; cho nhà cung cấp thấy phiếu của công ty khác.

Bốn quy trình nằm trong `assetcore/fixtures/imm_ops_approval_workflow.json`, dùng chính trường `status`. `AssetCore Super Admin` và
`System Manager` đi được mọi bước. Hợp đồng được giữ bởi `tests/guards/test_ops_approval_workflow.py`.

| Phiếu | Bước | Vai trò |
|---|---|---|
| `IMM Annual Budget` | Nháp → Đã gửi | Needs Manager |
| | Đã gửi → Đã duyệt, hoặc trả lại Nháp | Asset Accountant |
| `IMM Replacement Plan` | Nháp → Đã duyệt | Needs Manager |
| `IMM Repair Cost Approval` | Chờ duyệt → Đã duyệt, hoặc Từ chối | Repair Manager, Needs Manager, Asset Accountant |
| `IMM Quotation Request` | Chờ báo giá → Đã báo giá | Vendor Engineer |
| | Chờ báo giá, Đã báo giá → Đã đóng | Procurement Manager, Procurement User |

## 1. Kiểm tra máy đầu ca (IMM-07)

- **Người dùng**: khoa ghi (`Corrective User`, `Corrective Manager`); `PM Manager` soạn bảng kiểm.
- **Dữ liệu**: `IMM Daily Check Template` (bảng kiểm theo nhóm thiết bị), `IMM Daily Check` (một máy, một ngày, một ca).
- **API**: `daily_check.{get_shift_board, list_checks, list_templates, record_check, link_incident, save_template}`. Màn `/daily-checks`.

| Mã | Quy tắc |
|---|---|
| DC-1 | Nhóm thiết bị có bảng kiểm đang dùng thì máy thuộc nhóm phải kiểm mỗi ca; mỗi nhóm chỉ một bảng đang dùng |
| DC-2 | Ca: 6–14 giờ Sáng, 14–22 giờ Chiều, còn lại Đêm |
| DC-3 | Một máy, một ngày, một ca chỉ một phiếu; không ghi cho ngày mai; giờ chạy 0–24 |
| DC-4 | Có mục không đạt thì phiếu "Không đạt", bắt buộc ghi chú mục đó, và được mời báo hỏng; báo hỏng gắn ngược vào phiếu |
| DC-5 | Người dùng thuộc khoa chỉ thấy và ghi máy của khoa mình; chưa gắn khoa thì danh sách rỗng kèm lời nhắc |

Audit: `daily_check_recorded`. Chỉ số: số máy đã kiểm / phải kiểm, số không đạt trong ca.

## 2. Báo hỏng khi mất mạng (IMM-12)

- Áp cho màn báo hỏng nhanh trên điện thoại. Báo cáo và ảnh lưu trong IndexedDB của trình duyệt, theo từng người dùng.
- Tự gửi khi có mạng lại, và thử lại mỗi 60 giây. Mã báo cáo trong máy chính là `client_request_id` nên gửi lại không sinh phiếu thứ hai.
- Máy chủ từ chối (không phải lỗi mạng) thì báo cáo ở lại hàng chờ kèm lý do; người báo tự gửi lại hoặc bỏ.
- **Giới hạn**: màn hình phải được mở từ lúc còn mạng (chưa có service worker); khi mất mạng chỉ chọn được máy vừa báo gần đây;
  xóa dữ liệu trình duyệt thì mất báo cáo chưa gửi.

## 3. Liều kế và nhân viên bức xạ (IMM-06)

- **Người dùng**: `Radiation Safety Officer` ghi; `AssetCore Auditor` đọc. Dữ liệu sức khỏe cá nhân nên không mở cho vai trò khác.
- **Dữ liệu**: `IMM Radiation Worker`, bảng con `IMM Radiation Dose` (một dòng mỗi quý).
- **API**: `radiation.{list_workers, get_worker, save_worker, record_dose}`. Màn `/radiation-safety`.

| Tham số (`IMM Legal Parameter`) | Giá trị ban đầu | Dùng để |
|---|---|---|
| `RADIATION_DOSE_LIMIT_YEAR_MSV` | 20 | Vượt thì báo đỏ |
| `RADIATION_DOSE_WARN_YEAR_MSV` | 5 | Vượt thì báo vàng |
| `RADIATION_HEALTH_CHECK_MONTHS` | 12 | Quá hạn khám thì báo đỏ |

Ba giá trị trên **[NEEDS VERIFICATION]**: pháp chế bệnh viện phải xác nhận. Chứng chỉ còn tối đa 60 ngày thì báo vàng, hết hạn báo đỏ.
Nhập lại cùng quý là sửa số cũ; nhật ký giữ cả hai số. Audit: `radiation_dose_recorded` và sự kiện lưu hồ sơ.

## 4. Kế hoạch thay máy (IMM-13)

- **Người dùng**: `Needs User`, `Needs Manager` lập; `Needs Manager` duyệt.
- **Dữ liệu**: `IMM Replacement Plan` (một năm một bản) và bảng con. **API**: `planning.*replacement*`. Màn `/replacement-plan`.

Gợi ý tính trực tiếp từ dữ liệu 24 tháng gần nhất. Không có lý do nào thì máy không vào danh sách.

| Lý do | Điểm |
|---|---|
| Quá tuổi thọ của nhóm thiết bị | 30 |
| Tiền sửa / giá mua vượt `REPAIR_COST_RATIO_ALERT_PCT` | 30 |
| Hỏng từ 6 lần trong 2 năm | 20 |
| Cộng theo tuổi / tuổi thọ (khi đã có lý do khác) | tối đa 20 |

Duyệt cần ít nhất một máy và mọi máy có chi phí dự kiến. Đã duyệt thì khóa danh sách; từng máy sinh một đề nghị mua loại `Replacement`
(IMM-01). Máy thiếu ngày sử dụng hoặc tuổi thọ được đếm riêng để bổ sung. Audit: `replacement_plan_saved`, `replacement_plan_approved`.

## 5. Ngân sách năm (IMM-01)

- **Người dùng**: `Needs Manager` lập và gửi; người có `accounting.configure` duyệt hoặc trả lại kèm lý do.
- **Dữ liệu**: `IMM Annual Budget` và bảng con. **API**: `planning.*annual_budget*`. Màn `/annual-budget`.
- Khoản mục dùng đúng `cost_type` của sổ chi phí, nên "đã chi" truy được về từng chứng từ. Mỗi khoản một dòng.
- Màn đặt cạnh nhau: dự toán, đã chi năm nay, dự toán và đã chi năm trước.

## 6. Hạn mức duyệt chi sửa chữa (IMM-09)

- **Dữ liệu**: `IMM Approval Limit` (theo vai trò, có thời gian hiệu lực), `IMM Repair Cost Approval`.
- **API**: `finance.{list_approval_limits, save_approval_limit, get_repair_cost_status, list_repair_cost_requests, request_repair_cost, decide_repair_cost}`.
  Màn `/repair-cost-approvals` và bảng "Duyệt chi" trên phiếu sửa.

| Mã | Quy tắc |
|---|---|
| RC-1 | Chưa khai hạn mức nào thì tính năng **tắt**, phiếu sửa chạy như cũ |
| RC-2 | Chỉ tính tiền bệnh viện trả: phụ tùng + nhân công + thuê ngoài. Bên khác chịu chi phí thì bằng 0 |
| RC-3 | Chi vượt hạn mức của người đóng phiếu và vượt số đã duyệt thì chặn đóng phiếu, và chặn lần nữa khi khóa phiếu |
| RC-4 | Mỗi phiếu sửa chỉ một phiếu xin đang chờ; bắt buộc lý do |
| RC-5 | Không tự duyệt phiếu mình xin; không duyệt quá hạn mức của mình; từ chối phải có lý do |

Audit: `repair_cost_requested`, `repair_cost_approved`, `repair_cost_rejected`. Có thông báo cho người đủ hạn mức và người xin.

## 7. Hỏi giá và cổng nhà cung cấp (IMM-03)

- **Người dùng**: `Procurement User`, `Procurement Manager` hỏi giá; `Vendor Engineer` báo giá.
- **Dữ liệu**: `IMM Quotation Request` và bảng con. **API**: `supplier_portal.*`. Màn `/quotations`, `/quotations/:id`, `/supplier-portal`.

| Mã | Quy tắc |
|---|---|
| QT-1 | Nhà cung cấp nhận ra qua email trong `AC Authorized Technician`; không khớp thì không thấy gì |
| QT-2 | Phạm vi áp ở cả danh sách và mở trực tiếp (`permission_query_conditions`, `has_permission`) |
| QT-3 | Vai trò nhà cung cấp chỉ có quyền đọc DocType; service kiểm phạm vi rồi mới ghi hộ báo giá |
| QT-4 | Được sửa báo giá khi phiếu chưa đóng và chưa quá hạn trả lời |

Cổng hiện việc được giao, hỏi giá đang chờ, hợp đồng và điểm đánh giá gần nhất của chính công ty đó. Chưa có ghi nhận giờ vào, giờ ra.

## 8. Kênh Zalo của thông báo (IMM-00)

- **Dữ liệu**: `IMM Zalo Settings` (một bản), người nhận, loại phiếu. **API**: `notifications.{get_zalo_settings, save_zalo_settings, send_zalo_test}`.
  Màn `/settings/zalo`, chỉ quản trị hệ thống.
- **Tắt mặc định.** Chỉ gửi cho người có trong danh sách đồng ý nhận tin, và chỉ loại phiếu được chọn.
- Gửi ở hàng đợi nền; Zalo lỗi không ảnh hưởng chuông và email. Khóa và mã không bao giờ trả ra API.
- Mẫu tin của bệnh viện phải có đúng ba biến: `noi_dung`, `ma_phieu`, `thoi_gian`.
- **[UNVERIFIED]** Địa chỉ và tham số trong `utils/zalo.py` chưa đối chiếu tài liệu chính thức và chưa gửi bằng tài khoản thật. Phải bấm
  "Gửi thử" thành công trước khi bật cho người dùng.

## 9. Triển khai

`bench migrate` tạo bảng mới, nạp quy trình và ba tham số bức xạ. Không sửa dữ liệu cũ. Sau đó, theo thứ tự: soạn bảng kiểm đầu ca, khai
hạn mức duyệt chi, gắn khoa cho người dùng khoa, gắn email kỹ thuật viên cho nhà cung cấp.

## 10. Cần bệnh viện xác nhận

1. Ba ngưỡng bức xạ ở §3.
2. Số tiền hạn mức của từng vai trò (§6).
3. Mức Khẩn cấp / Gấp / Thường của báo hỏng nhanh tương ứng Critical / High / Medium.
4. Ngưỡng 6 lần hỏng trong 2 năm và trọng số điểm ở §4.
5. Tài khoản và mẫu tin Zalo (§8).
