app_name = "assetcore"
before_install = "assetcore.setup.install.before_install"
after_install = "assetcore.setup.install.after_install"
after_migrate = "assetcore.setup.install.after_migrate"
before_migrate = "assetcore.setup.install.before_migrate"
before_uninstall = "assetcore.setup.install.before_uninstall"
app_title = "AssetCore"
app_publisher = "miyano"
app_description = "Medical Equipment Lifecycle Management (HTM)"
app_email = ""
app_license = "MIT"
# D16 doc-base SSoT cho OpenAPI externalDocs (api/openapi.py:_doc_base). Trỏ nơi tài liệu
# THỰC SỰ web-served (published docs site HOẶC Git browse base, vd
# "https://github.com/<org>/assetcore/tree/master"). RỖNG = CHƯA cấu hình ⟹ generator OMIT
# externalDocs HẲN (link chết tệ hơn không link). Đội triển khai bệnh viện set khi go-live.
# KHÔNG dùng get_url() (= API origin → dead 404 vì docs/ chỉ tồn-tại-trong-repo).
app_docs_url = ""

# ──────────────────────────────────────────────
# Fixtures — RBAC module-based (4 System + 38 Domain + 2 Specialist = 44 role)
# ──────────────────────────────────────────────
from assetcore.services.shared.constants import Roles as _Roles

_IMM_ROLES = list(_Roles.ALL)
fixtures = [
    {"dt": "Role", "filters": [["name", "in", _IMM_ROLES]]},
    # 8 Role Profile (tên VI thuần) KHÔNG còn export/import qua fixtures.
    # Lý do: "Role Profile" là DocType core Frappe có on_update → queue_action đẩy
    # background job (update_all_users). Khi sync_fixtures import nó lúc bench migrate,
    # enqueue chạy trong ngữ cảnh migrate (phụ thuộc Redis queue) → abort cả migrate.
    # Provisioning chuyển HẲN sang setup_role_profiles.run() (catalog SSOT, idempotent)
    # ở after_install (đồng bộ) + after_migrate (guarded). Xem setup/role_profile_catalog.py.
    {"dt": "IMM SLA Policy"},
    # Cấu hình pháp lý — Phụ lục TT 57/2025/TT-BYT (9 cơ quan tham chiếu, E6a P1).
    {"dt": "IMM TT57 Reference Authority"},
    # P1-E5 (ADR-IMM00-E5-04) — tham số pháp lý chung (8 dòng E5 + E6b).
    {"dt": "IMM Legal Parameter"},
    {"dt": "Workspace", "filters": [["name", "in", ["IMM Operations"]]]},
    {"dt": "Workflow", "filters": [["name", "in", [
        "AC Asset Lifecycle",
        # Wave 2 — Planning & Procurement
        "IMM-01 Needs Workflow",
        "IMM-01 Plan Workflow",
        "IMM-02 Spec Workflow",
        "IMM-03 AVL Workflow",
        "IMM-03 Vendor Eval Workflow",
        "IMM-03 Decision Workflow",
        # Wave 1
        "IMM-04 Workflow",
        "IMM-05 Document Workflow",
        "IMM-06 Session Workflow",
        "IMM-06 Competency Workflow",
        "IMM-08 PM Workflow",
        "IMM-09 Repair Workflow",
        "IMM-11 Calibration Workflow",
        "IMM-12 Incident Workflow",
        "IMM-12 RCA Workflow",
        "IMM-15 Spare Allocation Workflow",
        "IMM-15 Cycle Count Workflow",
        "IMM-16 Compliance Finding Workflow",
        "IMM-16 CAPA Workflow",
        "IMM-16 Internal Audit Workflow",
        "IMM-16 Management Review Workflow",
        # P1-E1 — IMM-08 EM Scoring (NT-12)
        "IMM-08 EM Scoring Workflow",
    ]]]},
    {"dt": "Workflow State", "filters": [["name", "in", [
        # AC Asset Lifecycle
        "Draft", "Commissioned", "Active",
        "Under Maintenance", "Under Repair", "Calibrating",
        "Out of Service", "Decommissioned",
        # IMM-04 Asset Commissioning
        "Pending Doc Verify", "To Be Installed", "Installing", "Identification",
        "Initial Inspection", "Non Conformance", "Clinical Hold",
        "Re Inspection", "Clinical Release", "Return To Vendor",
        # IMM-05 Asset Document
        "Pending Review", "Rejected", "Archived", "Expired",
        # IMM-08 PM Work Order / IMM-09 Asset Repair / IMM-11 Calibration
        "Open", "In Progress", "Pending–Device Busy", "Overdue",
        "Halted–Major Failure", "Completed", "Cancelled",
        "Assigned", "Diagnosing", "Pending Parts", "In Repair",
        "Pending Inspection", "Cannot Repair",
        "Scheduled", "Sent to Lab", "Certificate Received",
        "Passed", "Failed", "Conditionally Passed",
        # IMM-12 Incident / RCA
        "Acknowledged", "Resolved", "RCA Required", "Closed",
        "RCA In Progress",
        # IMM-06 Training Session
        "Planned", "Confirmed", "Verified",
        # IMM-06 Competency
        "Pending Assessment", "Expiring", "Suspended", "Revoked",
        # IMM-15 Spare Allocation
        "Requested", "Approved", "Picked", "Issued", "Returned",
        # IMM-15 Cycle Count
        "Counting", "Reviewed", "Posted",
        # IMM-16 Compliance Finding
        "Under Review", "Confirmed NC", "False Positive", "Waived",
        # IMM-16 CAPA
        "Investigating", "Action Plan", "Implementation", "Verification", "Re-opened",
        # IMM-16 Internal Audit
        "Reporting",
        # IMM-16 Management Review
        "Held", "Minutes Approved",
        # IMM-01 Needs Workflow
        "Submitted", "Reviewing", "Prioritized", "Budgeted", "Pending Approval",
        # IMM-02 Spec Workflow
        "Benchmarked", "Risk Assessed", "Locked", "Withdrawn",
        # IMM-03 AVL Workflow
        "Conditional",
        # IMM-03 Vendor Eval Workflow
        "Open RFQ", "Quotation Received", "Evaluated",
        # IMM-03 Decision Workflow
        "Method Selected", "Negotiation", "Award Recommended", "Awarded",
        "Contract Signed", "PO Issued",
        # P1-E1 — IMM-08 EM Scoring (Draft/Pending Approval/Approved đã có)
        "Superseded",
    ]]]},
    {"dt": "Workflow Action Master", "filters": [["name", "in", [
        # AC Asset Lifecycle
        "Commission", "Activate",
        "Bắt đầu bảo trì", "Hoàn thành bảo trì",
        "Bắt đầu sửa chữa", "Bắt đầu hiệu chuẩn", "Đưa ra khỏi sử dụng",
        "Hoàn thành sửa chữa", "Không thể sửa chữa",
        "Hiệu chuẩn đạt", "Hiệu chuẩn không đạt",
        "Khôi phục hoạt động", "Sửa chữa lại", "Thanh lý",
        # IMM-04
        "Gửi kiểm tra tài liệu", "Xác nhận đủ tài liệu", "Yêu cầu bổ sung tài liệu",
        "Bắt đầu lắp đặt", "Báo cáo sự cố", "Lắp đặt hoàn thành", "Báo cáo DOA",
        "Bắt đầu kiểm tra", "Phê duyệt phát hành", "Giữ lâm sàng",
        "Báo cáo lỗi baseline", "Gỡ giữ lâm sàng", "Phê duyệt sau tái kiểm",
        "Khắc phục xong", "Trả lại nhà cung cấp",
        # IMM-05
        "Gửi duyệt", "Phê duyệt", "Từ chối", "Gửi lại", "Lưu trữ", "Hủy bỏ",
        # IMM-06 Training Session
        "Xác nhận", "Bắt đầu", "Hoàn thành", "Verify", "Đóng", "Hủy",
        # IMM-06 Competency
        "Sign-off", "Tạm ngưng", "Khôi phục", "Thu hồi",
        "Đánh dấu sắp hết hạn", "Hết hạn", "Tái chứng nhận",
        # IMM-08
        "Bắt đầu thực hiện", "Đánh dấu trễ hạn", "Hủy phiếu",
        "Hoàn thành PM", "Báo lỗi nghiêm trọng", "Thiết bị bận - hoãn",
        "Tiếp tục thực hiện", "Bắt đầu muộn", "Tiếp tục sau xử lý",
        # IMM-09
        "Phân công KTV", "Bắt đầu chẩn đoán", "Yêu cầu linh kiện",
        "Linh kiện đã nhận - bắt đầu sửa", "Hoàn thành sửa chữa - chờ kiểm tra",
        "Xác nhận hoàn thành", "Kiểm tra thất bại - sửa lại",
        # IMM-11
        "Gửi phòng hiệu chuẩn", "Hủy lịch", "Đạt hiệu chuẩn",
        "Không đạt hiệu chuẩn", "Đạt có điều kiện", "Hủy hiệu chuẩn",
        "Nhận chứng chỉ", "Phê duyệt đạt", "Phê duyệt không đạt",
        "Phê duyệt có điều kiện", "CAPA hoàn tất - chuyển có điều kiện",
        # IMM-12 Incident
        "Tiếp nhận sự cố", "Hủy sự cố", "Bắt đầu xử lý",
        "Đánh dấu đã giải quyết", "Yêu cầu RCA", "Đóng sự cố",
        "RCA hoàn tất - đóng sự cố", "Mở lại điều tra", "Mở lại sự cố",
        # IMM-12 RCA
        "Bắt đầu phân tích RCA", "Hủy RCA", "Hoàn thành RCA",
        # IMM-15 Spare Allocation
        "Phê duyệt", "Pick", "Issue", "Issue (Emergency)", "Trả phụ tùng", "Đóng phiếu",
        # IMM-15 Cycle Count
        "Bắt đầu đếm", "Hoàn tất đếm", "Sửa đếm lại", "Post",
        # IMM-16 Compliance Finding
        "Bắt đầu xem xét", "Xác nhận vi phạm", "Xác nhận không vi phạm",
        "Miễn trừ", "Đánh dấu đã giải quyết", "Đóng finding",
        # IMM-16 CAPA
        "Bắt đầu điều tra", "Lập kế hoạch hành động", "Bắt đầu thực thi",
        "Chuyển sang xác minh", "Đóng CAPA", "Mở lại do chưa hiệu quả",
        "Bắt đầu điều tra lại",
        # IMM-01 Needs Workflow
        "Gửi đề xuất", "Tiếp nhận rà soát", "Yêu cầu bổ sung", "Hoàn tất chấm điểm",
        "Bác đề xuất sớm", "Hoàn tất dự toán", "Trình BGĐ", "Phê duyệt", "Bác đề xuất",
        "Yêu cầu chỉnh dự toán",
        # IMM-01 Plan Workflow
        "Phê duyệt kế hoạch", "Kích hoạt", "Đóng kỳ kế hoạch",
        # IMM-02 Spec Workflow
        "Gửi rà soát", "Yêu cầu chỉnh spec", "Hoàn tất benchmark",
        "Đánh giá rủi ro xong", "Trình duyệt spec", "Phê duyệt spec", "Rút spec",
        "Yêu cầu chỉnh risk",
        # IMM-03 Vendor Eval Workflow
        "Mở RFQ", "Nhận báo giá xong", "Hoàn tất chấm điểm", "Huỷ Eval",
        # IMM-03 AVL Workflow
        "Phê duyệt AVL", "Cấp Conditional", "Hạ xuống Conditional", "Đình chỉ", "Phục hồi Approved",
        # IMM-03 Decision Workflow
        "Chọn phương án", "Bắt đầu thương thảo", "Đề xuất trúng thầu",
        "Phê duyệt trúng thầu", "Huỷ Decision", "Ký HĐ", "Phát hành PO",
        # P1-E1 — IMM-08 EM Scoring (Gửi duyệt/Phê duyệt đã có)
        "Trả lại", "Thay thế",
    ]]]},
]

# ──────────────────────────────────────────────
# Document Events — IMM-00 v3
# ──────────────────────────────────────────────
doc_events = {
    # ─── Tệp đính kèm — gắn File mồ côi vào hồ sơ vừa lưu ───────────────────
    # Màn hình "tạo mới" tải tệp lên TRƯỚC khi hồ sơ có tên ⇒ File riêng tư
    # không gắn hồ sơ ⇒ CHỈ người tải lên đọc được (Frappe File.has_permission).
    # Hook này gắn lại theo giá trị field Attach/Attach Image → quyền đọc tệp
    # thừa hưởng quyền đọc hồ sơ. No-op với doctype không có field đính kèm.
    "*": {
        "after_insert": "assetcore.utils.attachments.link_uploaded_files",
        "on_update": "assetcore.utils.attachments.link_uploaded_files",
    },
    "Asset Commissioning": {
        "on_submit": [
            "assetcore.services.imm08.create_pm_schedule_from_commissioning",
            "assetcore.services.imm11.create_calibration_schedule_from_commissioning",
            "assetcore.services.imm16.eval_imm04_realtime",
        ],
    },
    "AC Stock Movement": {
        "on_submit": [
            "assetcore.services.purchase.auto_mark_purchase_received",
        ],
        "on_cancel": [
            "assetcore.services.purchase.auto_unmark_purchase_received",
        ],
    },
    # ─── IMM-01/02/03 (Wave 2) — controllers tự gọi service ─────────────────
    # ─── IMM-03 (Wave 2) — validate AC Purchase phải link IMM-03 Decision ───
    "AC Purchase": {
        "validate": "assetcore.services.imm03.validate_ac_purchase_imm_link",
    },
    # ─── IMM-16 Compliance — CAPA hooks now handled by IMMCAPARecord controller ─
    # (removed duplicate doc_events wiring — controller delegates to service layer)
    # ─── IMM-06 Training & Competency ───────────────────────────────────────
    "User": {
        "on_update": [
            "assetcore.services.imm06.handle_user_dept_change",
            "assetcore.services.shared.role_hooks.invalidate_caps",
        ],
    },
    # ─── RBAC umbrella + capability cache invalidation ──────────────────────
    "Has Role": {
        "after_insert": [
            "assetcore.services.shared.role_hooks.sync_umbrella",
            "assetcore.services.shared.role_hooks.invalidate_caps",
        ],
        "on_trash": [
            "assetcore.services.shared.role_hooks.sync_umbrella",
            "assetcore.services.shared.role_hooks.invalidate_caps",
        ],
    },
    "Custom DocPerm": {
        "on_update": "assetcore.services.shared.role_hooks.invalidate_caps",
        "on_trash": "assetcore.services.shared.role_hooks.invalidate_caps",
    },
    # ─── IMM-15 Spare Parts Inventory ───────────────────────────────────────
    "PM Work Order": {
        "validate": "assetcore.services.imm16.gate_wo_submit",
        "before_submit": "assetcore.services.imm15.reserve_for_pm",
        "on_update": [
            # Notification Framework (Wave N1): gán KTV + chuyển state cần duyệt
            "assetcore.services.notifications.notify_assignment",
            "assetcore.services.notifications.notify_approval_pending",
            # Vòng 7 — E5: chuyển VÀO state nguy cấp (Halted–Major Failure) → báo
            # supervisor + role quản trị can thiệp (§III.1b-5).
            "assetcore.services.notifications.notify_escalation",
        ],
        "on_submit": [
            "assetcore.services.imm16.eval_imm08_09_realtime",
            "assetcore.services.notifications.notify_assignment",
        ],
    },
    "Asset Repair": {
        "validate": "assetcore.services.imm16.gate_wo_submit",
        "before_submit": "assetcore.services.imm15.reserve_for_repair",
        "on_update": [
            "assetcore.services.notifications.notify_assignment",
            "assetcore.services.notifications.notify_approval_pending",
        ],
        "on_submit": [
            "assetcore.services.imm16.eval_imm08_09_realtime",
            "assetcore.services.notifications.notify_assignment",
        ],
    },
    "AC Asset": {
        "after_insert": [
            "assetcore.services.imm08.create_pm_schedule_from_asset",
            # RC-07: auto Calibration Schedule khi tạo asset với is_calibration_required=1
            "assetcore.services.imm11.create_calibration_schedule_from_asset",
            # L-07: auto sinh lịch khấu hao khi tạo asset đã cấu hình (gated + best-effort)
            "assetcore.services.depreciation.generate_schedule_on_insert",
        ],
        # P1-E1 — em_number/in_ipm_program phản ánh bản EM Approved mới nhất của model
        "validate": "assetcore.services.em_scoring.apply_em_to_asset",
        "on_update": "assetcore.services.imm15.flag_obsolete_on_decommission",
    },
    # ─── IMM-12 NEG-11: chặn đóng Incident High/Critical chưa có RCA Completed ───
    "Incident Report": {
        "validate": "assetcore.services.imm12.validate_incident_close_gate",
        # Notification Framework (vòng 3 — E3): Incident mới tạo → báo người phụ trách.
        "after_insert": "assetcore.services.notifications.notify_incident_created",
    },
    # ─── IMM-16 Compliance real-time evaluation ───
    "Asset Document": {
        "on_update": "assetcore.services.imm16.eval_imm05_realtime",
    },
    "Calibration Record": {
        "on_submit": "assetcore.services.imm16.eval_imm11_realtime",
    },
    # ─── Notification Framework E8 (generic transition notifier) ────────────
    # Các luồng workflow governance/approval chuyển state qua apply_workflow/
    # doc.submit() nhưng TRƯỚC ĐÂY không có listener → "trình duyệt/phê duyệt xong
    # không ai nhận thông báo". E8 báo (1) người xử lý bước kế + (2) người tạo phiếu
    # (kết quả). `on_update` cũng chạy trong submit() nên KHÔNG wire on_submit song
    # song (tránh double). KHÔNG wire cho PM Work Order/Asset Repair/Incident Report
    # (đã có E1/E2/E3/E5) hay AC Asset (lifecycle vận hành, quá nhiều transition).
    "IMM Needs Request": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Procurement Plan": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Tech Spec": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Procurement Decision": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM AVL Entry": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Vendor Evaluation": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM CAPA Record": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Compliance Finding": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Internal Audit": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM Management Review": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    # P1-E1 — IMM-08 EM Scoring: báo PM Manager khi gửi duyệt + người chấm khi duyệt/trả lại
    "IMM EM Scoring": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
    "IMM RCA Record": {
        "on_update": "assetcore.services.notifications.notify_workflow_transition",
    },
}

# ──────────────────────────────────────────────
# Scheduler — IMM-00 v3 foundation jobs
# ──────────────────────────────────────────────
scheduler_events = {
    "daily": [
        # P1-E5 (IMM-01) — định mức: hết hiệu lực + nhắc trước hạn (BR-01-22)
        "assetcore.services.imm01_norm.expire_norms",
        "assetcore.services.imm01_norm.remind_norm_expiry",
        # IMM-00 foundation alerts
        "assetcore.services.imm00.check_capa_overdue",
        "assetcore.services.imm00.check_vendor_contract_expiry",
        "assetcore.services.imm00.check_registration_expiry",
        "assetcore.services.imm00.check_insurance_expiry",
        "assetcore.services.imm00.check_service_contract_expiry",
        # IMM-05 document expiry alerts
        "assetcore.services.imm05.check_document_expiry",
        # IMM-08 PM overdue flip — BR-08-11 root-cause: trước đây cron này KHÔNG
        # được đăng ký nên status Overdue không bao giờ set ở prod (KPI luôn 0).
        # PHẢI chạy TRƯỚC generate để count_overdue_pm() == drill-down (?overdue=1)
        # phản ánh đúng trong ngày (SoT is_pm_overdue/OVERDUE_SOURCE_STATES).
        "assetcore.tasks.check_pm_overdue",
        # IMM-08 PM auto work order generation
        "assetcore.services.imm08.backfill_pm_schedules_for_due_assets",
        "assetcore.services.imm08.generate_pm_work_orders_from_schedule",
        # IMM-11 Calibration auto WO + expiry check
        "assetcore.services.imm11.create_due_calibration_wos",
        "assetcore.services.imm11.check_calibration_expiry",
        # IMM-12 Incident chronic failure detection
        "assetcore.services.imm12.detect_chronic_failures",
        # IMM-00 Inventory low-stock alert
        "assetcore.services.inventory.check_low_stock",
        # IMM-01 (Wave 2) — overdue Needs Request alert
        "assetcore.services.imm01.check_pending_request_overdue",
        # IMM-02 — overdue Tech Spec drafts
        "assetcore.services.imm02.check_overdue_drafts",
        # IMM-03 — daily checks
        "assetcore.services.imm03.check_avl_expiry",
        "assetcore.services.imm03.check_audit_due",
        "assetcore.services.imm03.check_decision_overdue",
        # IMM-06 Training & Competency
        "assetcore.services.imm06.check_expiring_competencies",
        "assetcore.services.imm06.auto_expire_competencies",
        # IMM-06 recertification check
        "assetcore.services.imm06.check_recertification_due",
        # IMM-15 Spare Parts Inventory
        "assetcore.services.imm15.check_low_stock_and_alert",
        # IMM-15 spare parts schedulers
        "assetcore.services.imm15.check_critical_spare_breach",
        "assetcore.services.imm15.check_expiring_batches",
        "assetcore.services.imm15.compute_inventory_kpis",
        # IMM-04 — overdue commissioning SLA alert (BR-04-10). Email Workshop Head
        # phiếu quá hạn > OVERDUE_DAYS từ reception_date. Dùng CHUNG SoT
        # overdue_commissioning_filter() với dashboard KPI + list drill (?overdue=1)
        # → tập nhận mail == tập KPI == tập drill rows (cùng anchor reception_date).
        "assetcore.services.imm04.check_commissioning_overdue",
        # IMM-16 Compliance Monitoring
        "assetcore.services.imm16.evaluate_all_compliance_rules",
        "assetcore.services.imm16.check_capa_due",
        # IMM-16 audit milestones
        "assetcore.services.imm16.check_audit_milestones",
        # P1-E1 BR-08-33 — báo bản EM sắp hết hiệu lực (≤ 30 ngày)
        "assetcore.services.em_scoring.notify_expiring",
    ],
    "weekly": [
        # IMM-01 — envelope utilization warning
        "assetcore.services.imm01.budget_envelope_alert",
        # IMM-02 — stale benchmark warning
        "assetcore.services.imm02.benchmark_freshness_alert",
        # IMM-06 weekly gap report
        "assetcore.services.imm06.generate_weekly_gap_report",
        # IMM-16 weekly compliance eval + management review check
        "assetcore.services.imm16.run_compliance_evaluation_weekly",
        "assetcore.services.imm16.check_management_review_due",
    ],
    "monthly": [
        "assetcore.services.imm00.rollup_asset_kpi",
        # IMM-00 Asset depreciation execution
        "assetcore.services.depreciation.run_due_depreciation",
        # IMM-01 — Demand Forecast generation
        "assetcore.services.imm01.generate_demand_forecast",
        # IMM-15 spare demand forecast
        "assetcore.services.imm15.generate_spare_demand_forecast",
        # IMM-16 monthly scorecard
        "assetcore.services.imm16.update_compliance_scorecard",
        # P1-E1 BR-08-32 — gợi ý hệ số tiền sử hỏng hóc (tạo bản Draft)
        "assetcore.services.em_scoring.suggest_history_factor",
    ],
    "hourly": [
        # IMM-16 real-time stock breach evaluation
        "assetcore.services.imm16.run_compliance_evaluation_hourly",
        # E6 — Notification SLA breach/warning scan (IMM-09 Asset Repair, vòng 8)
        "assetcore.services.notifications.run_sla_breach_scan",
        # BR-12-08 — IMM-12 Incident SLA breach detection (R23)
        "assetcore.services.imm12.check_incident_sla_breach",
    ],
    # Frappe v15 không có "quarterly" → dùng cron expression
    "cron": {
        # IMM-03 — Vendor Scorecard 1/4/7/10 hàng năm 02:00
        "0 2 1 1,4,7,10 *": [
            "assetcore.services.imm03.update_vendor_scorecard",
        ],
        # IMM-15 ABC reclassification quarterly
        "0 3 1 1,4,7,10 *": [
            "assetcore.services.imm15.reclassify_abc",
        ],
    },
}

# ──────────────────────────────────────────────
# Permission Query Conditions (list/search) + has_permission (detail/IDOR gate)
# ──────────────────────────────────────────────
# AUTH-01: Vendor Engineer (KTV NCC) scope at BE detail/API.
# AUTH-10: IDOR — direct URL access to specific record enforces same scope as list.
# See `assetcore/permissions.py` docstring + `docs/res/rbac/user-scope-filter-analysis.md` §3.
permission_query_conditions = {
    "AC Asset": "assetcore.permissions.ac_asset_query",
    "Incident Report": "assetcore.permissions.incident_report_query",
    "Asset Repair": "assetcore.permissions.asset_repair_query",
    "PM Work Order": "assetcore.permissions.pm_work_order_query",
    "Asset Commissioning": "assetcore.permissions.asset_commissioning_query",
    # EPIC-D / D7 — row-level self-scope: user chỉ thấy device-token CỦA CHÍNH MÌNH.
    "AC Mobile Device Token": "assetcore.permissions.ac_mobile_device_token_query",
}
has_permission = {
    "AC Asset": "assetcore.permissions.ac_asset_has_permission",
    "Incident Report": "assetcore.permissions.incident_report_has_permission",
    "Asset Repair": "assetcore.permissions.asset_repair_has_permission",
    "PM Work Order": "assetcore.permissions.pm_work_order_has_permission",
    "Asset Commissioning": "assetcore.permissions.asset_commissioning_has_permission",
    # EPIC-D / D7 — IDOR gate: chặn đọc/sửa device-token của user khác.
    "AC Mobile Device Token": "assetcore.permissions.ac_mobile_device_token_has_permission",
}

# ─── Request hooks ──────────────────────────────────────────────────────────
# Nâng phiên mobile HẾT HẠN/không hợp lệ trên endpoint `assetcore.api.*` từ HTTP
# 403 (PermissionError của dispatcher với Guest) → 401 (Unauthenticated) để client
# mobile logout an toàn, KHÔNG lẫn với 403 "thiếu quyền/role" của user còn phiên.
# Chi tiết + ràng buộc an toàn: assetcore/api/session_guard.py
before_request = [
    "assetcore.api.session_guard.enforce_authenticated_session",
]

# Not overriding any Frappe/ERPNext DocType — AssetCore is Frappe-only (no ERPNext dep)
override_doctype_class = {}
override_whitelisted_methods = {}
website_route_rules = [
    {"from_route": "/assetcore/<path:app_path>", "to_route": "assetcore"},
    # Bề mặt HL7 FHIR R4 — docs/fhir/00_SPEC_FHIR_MIGRATION.md §6.1.
    # Controller: assetcore/www/fhir_router.py → assetcore/fhir/router.py
    {"from_route": "/fhir/<path:fhir_path>", "to_route": "fhir_router"},
]


# ──────────────────────────────────────────────
# P1-E2 — IMM-11 Kiểm định (docs/imm-11/04 §P1-E2.4). Khối riêng, CHỈ THÊM vào các
# dict/list ở trên để gộp nhánh dễ (không sửa dòng có sẵn).
# ──────────────────────────────────────────────
fixtures.extend([
    # 6 loại TTBYT phải kiểm định (TT 05/2022 Đ5) + lộ trình Đ8 sửa đổi. Lọc theo mã
    # chuẩn để không ghi đè dòng bệnh viện tự thêm.
    {"dt": "IMM Inspection Regulation", "filters": [["code", "like", "TT05-D5-%"]]},
])
for _fx in fixtures:
    if _fx.get("dt") == "Workflow":
        _fx["filters"][0][2].append("IMM-11 Inspection Workflow")
    elif _fx.get("dt") == "Workflow State":
        _fx["filters"][0][2].extend(["Performed"])
    elif _fx.get("dt") == "Workflow Action Master":
        _fx["filters"][0][2].extend([
            # "Xác nhận" đã có (IMM-06) — dùng chung.
            "Đặt lịch", "Nhập kết quả", "Trả lại", "Mở lại", "Huỷ",
        ])

# BR-11-23: khoá trước-khi-dùng ngay khi tạo tài sản (mint từ nghiệm thu / API / import).
doc_events["AC Asset"]["after_insert"].append(
    "assetcore.services.inspection.refresh_asset_hook")
# SEC-03: 6 trường kiểm định chỉ do hệ thống tính — chặn ghi đè qua save/update_asset.
_ac_validate = doc_events["AC Asset"].get("validate") or []
doc_events["AC Asset"]["validate"] = (
    [_ac_validate] if isinstance(_ac_validate, str) else list(_ac_validate)
) + ["assetcore.services.inspection.protect_computed_fields"]
# BR-11-21: đổi inspection_regulation trên model ⇒ tính lại tài sản của model.
doc_events.setdefault("IMM Device Model", {})["on_update"] = (
    "assetcore.services.inspection.on_model_update")
# BR-11-27: cờ sửa chữa lớn (no-op tới khi Asset Repair có field major_repair — E1/imm09).
_repair_on_update = doc_events["Asset Repair"]["on_update"]
_repair_on_update.append("assetcore.services.inspection.on_repair_major_flag")

# Scheduler: daily_check chạy SAU 2 job hiệu chuẩn và TRƯỚC evaluator IMM-16 (INSP-001).
_daily = scheduler_events["daily"]
_daily.insert(_daily.index("assetcore.services.imm16.evaluate_all_compliance_rules"),
              "assetcore.services.inspection.daily_check")
scheduler_events["monthly"].append("assetcore.services.inspection.monthly_roadmap_digest")

# OQ-E2-06: trưởng khoa chỉ đọc phiếu kiểm định của khoa mình.
permission_query_conditions["IMM Asset Inspection"] = (
    "assetcore.permissions.imm_asset_inspection_query")
has_permission["IMM Asset Inspection"] = (
    "assetcore.permissions.imm_asset_inspection_has_permission")


# ──────────────────────────────────────────────
# P1-E6b — IMM-03 Thiết bị đặt, mượn, thuê (docs/imm-03/04 §P1-E6b). Khối riêng, CHỈ THÊM
# vào các dict/list ở trên để gộp nhánh dễ (không sửa dòng có sẵn). Workflow
# "IMM-03 Placed Agreement Workflow" + 3 Workflow State + 5 Workflow Action Master mới nằm
# trong fixture RIÊNG fixtures/imm_placed_equipment_agreement_workflow.json (cùng cách
# P1-E5 làm với workflow định mức) — sync_fixtures nạp mọi file *.json trong fixtures/.
# ──────────────────────────────────────────────
_E6B = "assetcore.services.imm03_placed"
# OQ-E6b-04: mint từ nghiệm thu mang chủ sở hữu + hợp đồng sang AC Asset.
_ac_before_insert = doc_events["AC Asset"].get("before_insert") or []
doc_events["AC Asset"]["before_insert"] = (
    [_ac_before_insert] if isinstance(_ac_before_insert, str) else list(_ac_before_insert)
) + [f"{_E6B}.apply_commissioning_ownership"]
doc_events["AC Asset"]["after_insert"].append(f"{_E6B}.bind_minted_asset")
# 04 §P1-E6b.8 Never: ownership/placed_agreement chỉ đổi qua hợp đồng.
doc_events["AC Asset"]["validate"].append(f"{_E6B}.protect_ownership_fields")
_ac_comm_validate = doc_events["Asset Commissioning"].get("validate") or []
doc_events["Asset Commissioning"]["validate"] = (
    [_ac_comm_validate] if isinstance(_ac_comm_validate, str) else list(_ac_comm_validate)
) + [f"{_E6B}.validate_commissioning_ownership"]
# BR-03-18: phiếu Return đã nhận (sửa qua form) ⇒ trả chủ sở hữu. Đường API
# (imm00.confirm_receipt ghi db.set_value) gọi thẳng service — hàm idempotent.
_at_on_update = doc_events.setdefault("Asset Transfer", {}).get("on_update") or []
doc_events["Asset Transfer"]["on_update"] = (
    [_at_on_update] if isinstance(_at_on_update, str) else list(_at_on_update)
) + [f"{_E6B}.on_return_received"]
# BR-03-23 (nhắc hạn, Expiring/Expired) + BR-03-24 (lệch khối lượng).
scheduler_events["daily"].append(f"{_E6B}.daily_agreement_jobs")
scheduler_events["monthly"].append(f"{_E6B}.monthly_volume_check")
# BR-03-25: Vendor Engineer chỉ đọc hợp đồng của NCC mình.
permission_query_conditions["IMM Placed Equipment Agreement"] = (
    "assetcore.permissions.placed_agreement_query")
has_permission["IMM Placed Equipment Agreement"] = (
    "assetcore.permissions.placed_agreement_has_permission")

# P1-E8 — IMM-10 Thu hồi đến từng thiết bị (docs/imm-10/04 §P1-E8.4). Khối riêng,
# CHỈ THÊM vào các dict/list ở trên để gộp nhánh dễ (không sửa dòng có sẵn).
# ──────────────────────────────────────────────
for _fx in fixtures:
    if _fx.get("dt") == "Workflow":
        _fx["filters"][0][2].append("IMM-10 Recall Workflow")
    elif _fx.get("dt") == "Workflow State":
        # Draft/Under Review/Active/Reporting/Closed đã có — dùng chung.
        _fx["filters"][0][2].extend(["Not Applicable"])
    elif _fx.get("dt") == "Workflow Action Master":
        # "Gửi duyệt", "Trả lại", "Kích hoạt", "Đóng" đã có — dùng chung.
        _fx["filters"][0][2].extend(["Không áp dụng", "Lập báo cáo"])

# BR-10-15: tài sản mới khớp thông báo thu hồi đang Active ⇒ tự thêm dòng xử lý.
doc_events["AC Asset"]["after_insert"].append("assetcore.services.recall.check_new_asset_hook")
# open_recall / recall_block_use chỉ do hệ thống ghi.
_ac_validate_e8 = doc_events["AC Asset"].get("validate") or []
doc_events["AC Asset"]["validate"] = (
    [_ac_validate_e8] if isinstance(_ac_validate_e8, str) else list(_ac_validate_e8)
) + ["assetcore.services.recall.protect_recall_fields"]
# BR-10-17 (bắt buộc serial/lô/ngày SX/phần mềm loại C, D) + BR-10-15 (cảnh báo khi nghiệm thu).
_comm_validate_e8 = doc_events["Asset Commissioning"].get("validate") or []
doc_events["Asset Commissioning"]["validate"] = (
    [_comm_validate_e8] if isinstance(_comm_validate_e8, str) else list(_comm_validate_e8)
) + ["assetcore.services.recall.validate_commissioning_identity"]

# BR-10-18: nhắc dòng quá hạn / hạn báo cáo — chạy TRƯỚC evaluator IMM-16 (RECALL-001).
_daily_e8 = scheduler_events["daily"]
_daily_e8.insert(_daily_e8.index("assetcore.services.imm16.evaluate_all_compliance_rules"),
                 "assetcore.services.recall.daily_reminders")

# OQ-E8-03: trưởng khoa chỉ thấy/sửa dòng của khoa mình; Vendor Engineer chỉ dòng của
# tài sản được giao (cô lập nhà cung cấp — services/shared/scope.py).
permission_query_conditions["IMM Recall Asset Action"] = (
    "assetcore.permissions.imm_recall_asset_action_query")
has_permission["IMM Recall Asset Action"] = (
    "assetcore.permissions.imm_recall_asset_action_has_permission")

# ──────────────────────────────────────────────
# P1-E3 — IMM-05 Kiểm kê thiết bị + hồ sơ tài sản bị mất + BC-15 (docs/imm-05/04 §P1-E3).
# Khối riêng, CHỈ THÊM. Workflow "IMM-05 Stocktake Workflow" + "IMM-05 Asset Loss Case
# Workflow" + 5 Workflow State + 14 Workflow Action Master nằm trong fixture RIÊNG
# fixtures/imm_asset_stocktake_workflow.json (cùng cách E5/E6b) — sync_fixtures nạp mọi
# *.json trong fixtures/. Biểu mẫu báo cáo có phiên bản: fixtures/imm_report_template.json.
# ──────────────────────────────────────────────
_E3 = "assetcore.services.imm05_stocktake"
fixtures.append({"dt": "IMM Report Template"})
# BR-05-E3-05: điều chuyển thiết bị đang được kiểm kê ⇒ cảnh báo (không chặn).
_at_validate = doc_events.setdefault("Asset Transfer", {}).get("validate") or []
doc_events["Asset Transfer"]["validate"] = (
    [_at_validate] if isinstance(_at_validate, str) else list(_at_validate)
) + [f"{_E3}.warn_transfer_during_stocktake"]
# BR-05-E3-24: nhắc kiểm kê năm, tiến độ theo khoa, mốc hạn hồ sơ mất 20/27/30 ngày.
scheduler_events["daily"].append(f"{_E3}.daily_stocktake_jobs")

# ──────────────────────────────────────────────
# P1-E7 — IMM-04 Tiếp nhận thiết bị tài trợ (docs/imm-04/04 §P1-E7). Khối riêng, CHỈ THÊM.
# Workflow "IMM-04 Donation Offer Workflow" + Workflow State + Action Master mới nằm trong
# fixture RIÊNG fixtures/imm_donation_offer_workflow.json (sync_fixtures nạp *.json).
# Hook đề nghị tài trợ nằm trong controller (delegate 100% service donation).
# ──────────────────────────────────────────────
_E7 = "assetcore.services.donation"
# BR-04-41/42: mint từ nghiệm thu tài trợ ⇒ gắn đề nghị + nguồn gốc; nguồn gốc khoá theo đề nghị.
doc_events["AC Asset"]["before_insert"].append(f"{_E7}.apply_donation_on_mint")
doc_events["AC Asset"]["validate"].append(f"{_E7}.assert_donation_origin")
doc_events["AC Asset"]["after_insert"].append(f"{_E7}.on_donation_asset_minted")
# BR-04-40: phiếu nghiệm thu nguồn tài trợ chỉ sinh từ đề nghị; BR-04-47: đóng đề nghị khi xong hết.
doc_events["Asset Commissioning"]["validate"].append(f"{_E7}.validate_commissioning_source")
doc_events["Asset Commissioning"]["on_submit"].append(f"{_E7}.on_commissioning_finished")
# BR-04-53: nhắc bước dừng quá hạn.
scheduler_events["daily"].append(f"{_E7}.remind_stale_offers")

# ──────────────────────────────────────────────
# P1-E4 — IMM-14 Xử lý tài sản (docs/imm-14/04 §P1-E4.4). Khối riêng, CHỈ THÊM vào các
# dict/list ở trên để gộp nhánh dễ (không sửa dòng có sẵn). Hook DocType đi qua controller
# ``asset_decommission.py`` (uỷ quyền ``services/imm14``) — không lặp ở doc_events.
# ──────────────────────────────────────────────
for _fx in fixtures:
    if _fx.get("dt") == "Workflow":
        _fx["filters"][0][2].append("IMM-14 Asset Decommission Workflow")
    elif _fx.get("dt") == "Workflow State":
        _fx["filters"][0][2].extend([
            "Technical Assessment", "Committee Review", "Proposal Submitted",
            "Awaiting Superior Decision", "Decided", "Executing", "Radiation Clearance",
            "Executed", "Written Off",
        ])
    elif _fx.get("dt") == "Workflow Action Master":
        _fx["filters"][0][2].extend([
            "Gửi đánh giá kỹ thuật", "Rút đề nghị", "Trình hội đồng", "Duyệt nội bộ",
            "Trả lại đánh giá", "Không đề xuất xử lý", "Gửi hồ sơ đề nghị", "Ghi quyết định",
            "Chuyển cấp trên quyết định", "Ghi quyết định cấp trên", "Rút hồ sơ",
            "Kết thúc — không chấp thuận", "Bắt đầu thực hiện", "Chờ xác nhận bức xạ",
            "Xác nhận đã thực hiện", "Xác nhận an toàn bức xạ", "Ghi giảm tài sản",
            "Hoàn tất hồ sơ",
        ])

# BR-14-37 (daily) nhắc quá hạn 20/30/30; BR-14-38 (monthly) gợi ý lập hồ sơ.
scheduler_events["daily"].append("assetcore.services.imm14_disposal.notify_disposal_deadlines")
scheduler_events["monthly"].append(
    "assetcore.services.imm14_disposal.suggest_disposal_candidates")

# 04 §G-E4-08: trưởng khoa chỉ thấy/sửa hồ sơ xử lý tài sản của khoa mình.
permission_query_conditions["Asset Decommission"] = (
    "assetcore.permissions.asset_decommission_query")
has_permission["Asset Decommission"] = "assetcore.permissions.asset_decommission_has_permission"

# ──────────────────────────────────────────────
# P1-E5 — IMM-00 tài chính: sổ chi phí vòng đời, hao mòn TT 141/2025, adapter kế toán
# ERPNext tuỳ chọn (docs/imm-00/04 §P1-E5). Khối riêng, CHỈ THÊM để gộp nhánh dễ.
# ──────────────────────────────────────────────
_E5_COST = "assetcore.services.cost_ledger"
_E5_ACC = "assetcore.services.accounting.erpnext_adapter"


def _e5_hook_list(dt: str, event: str) -> list:
    cur = doc_events.setdefault(dt, {}).get(event) or []
    doc_events[dt][event] = [cur] if isinstance(cur, str) else list(cur)
    return doc_events[dt][event]


# BR-00-65…69: chứng từ nguồn tính tổng chi phí (validate), ghi sổ (submit), huỷ (cancel).
for _e5_dt in ("PM Work Order", "Asset Repair", "IMM Asset Calibration", "IMM Asset Inspection"):
    _e5_hook_list(_e5_dt, "validate").append(f"{_E5_COST}.compute_source_totals")
    _e5_hook_list(_e5_dt, "on_submit").append(f"{_E5_COST}.on_source_submit")
    _e5_hook_list(_e5_dt, "on_cancel").append(f"{_E5_COST}.on_source_cancel")
# P1 #26: nguồn chi phí bổ sung — nghiệm thu (lắp đặt, đào tạo) huỷ theo; hợp đồng dịch vụ
# phân bổ đều cho tài sản được bao phủ.
_e5_hook_list("Asset Commissioning", "on_cancel").append(f"{_E5_COST}.on_commissioning_cancel")
_e5_hook_list("Service Contract", "on_update").append(f"{_E5_COST}.sync_service_contract_costs")
# P1-E6 QT6 (#24): phiếu PM / hiệu chuẩn / kiểm định của thiết bị đặt do NCC chịu trách
# nhiệm ⇒ giao Vendor Engineer của NCC + cost_bearer mặc định «Nhà cung cấp».
for _e6_dt in ("PM Work Order", "IMM Asset Calibration", "IMM Asset Inspection"):
    _e5_hook_list(_e6_dt, "validate").insert(
        0, "assetcore.services.imm03_placed_maintenance.apply_vendor_defaults")
# P1-E6 #14: giấy phép lưu hành hàng trúng thầu (TT 57) trên AC Purchase + chặn nghiệm thu.
_E6_AWARD = "assetcore.services.imm03_tt57_award"
_e5_hook_list("AC Purchase", "validate").append(f"{_E6_AWARD}.apply_award_fields")
_e5_hook_list("AC Purchase", "before_update_after_submit").append(f"{_E6_AWARD}.apply_award_fields")
_e5_hook_list("Asset Commissioning", "before_submit").append(f"{_E6_AWARD}.gate_commissioning")
# BR-00-71: is_public_asset tính, chỉ đọc.
_e5_hook_list("AC Asset", "validate").append(
    "assetcore.services.asset_finance.apply_asset_finance_fields")
# BR-00-77 (cảnh báo chi phí sửa chữa) + BR-00-84 (đối chiếu) hằng tháng; đồng bộ JE ngày;
# worker hàng đợi bút toán 15 phút.
scheduler_events["monthly"].append(f"{_E5_COST}.monthly_repair_cost_alert")
scheduler_events["monthly"].append(f"{_E5_ACC}.reconcile_all")
scheduler_events["daily"].append(f"{_E5_ACC}.sync_journal_status")
scheduler_events["cron"].setdefault("*/15 * * * *", []).append(f"{_E5_ACC}.process_pending")
# OQ-E5-18: custom field liên kết ngược trên Journal Entry khi ERPNext có cài.
after_migrate = [after_migrate, f"{_E5_ACC}.ensure_erpnext_setup"]

# ── P1 §11.1 / Q6 — nhắc hạn nộp báo cáo định kỳ theo Hồ sơ bệnh viện ──────────────
# Bảng `report_deadlines` trống ⇒ job trả 0 (không có hạn mặc định trong code).
scheduler_events["daily"].append("assetcore.services.report_deadline.remind_report_deadlines")


# ── Nghiệp vụ mới đợt 5: nhà cung cấp chỉ thấy phiếu hỏi giá của công ty mình ──
# Quy trình duyệt của ngân sách năm, kế hoạch thay máy, duyệt chi sửa chữa, hỏi giá nằm trong
# fixture riêng fixtures/imm_ops_approval_workflow.json (sync_fixtures nạp *.json).
permission_query_conditions["IMM Quotation Request"] = "assetcore.services.supplier_portal.quotation_query"
has_permission["IMM Quotation Request"] = "assetcore.services.supplier_portal.quotation_has_permission"
