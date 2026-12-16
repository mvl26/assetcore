# Copyright (c) 2026, AssetCore Team
"""Centralized constants for AssetCore business layer.

Thay thế cho role strings / status literals rải rác trong api/*.py và services/*.py.
Mọi module nghiệp vụ import từ đây, không hardcode raw strings.
"""


class Roles:
    """RBAC module-based — 4 System + 38 Domain + 2 Specialist. Đồng bộ fixtures/role.json.

    Code KHÔNG so tên role; dùng assetcore.services.shared.rbac.{can,require}.
    Các hằng dưới chỉ phục vụ fixture/migration/catalog UI.
    """

    # System roles (cố định, toàn hệ thống)
    SUPER_ADMIN  = "AssetCore Super Admin"
    SYSTEM_USER  = "AssetCore System User"
    AUDITOR      = "AssetCore Auditor"
    VENDOR       = "Vendor Engineer"

    SYSTEM_ROLES = (SUPER_ADMIN, SYSTEM_USER, AUDITOR, VENDOR)

    # Domain words — 13 module đã build + 6 miền P1 (quyết định D3, Đợt 0).
    # Miền P1 chưa có DocType nghiệp vụ: role tồn tại để gán sẵn qua Role Profile;
    # capability chỉ khai báo ở rbac.PLANNED_DOMAIN_PRIMARY (chưa có DocPerm).
    DOMAINS = (
        "Data", "Needs", "Spec", "Procurement", "Commissioning",
        "Document", "Training", "PM", "Repair", "Calibration",
        "Corrective", "Inventory", "Compliance",
        # P1 (D3): E2 kiểm định · E3 kiểm kê · E4 thanh lý · E5 định mức ·
        # E7 tài trợ · E8 thu hồi
        "Inspection", "Stocktake", "Disposal", "Norm", "Donation", "Recall",
    )

    DOMAIN_ROLES = tuple(
        f"{d} {tier}" for d in DOMAINS for tier in ("Manager", "User")
    )

    # Role chuyên trách (D3) — không theo cặp Manager/User vì là trách nhiệm
    # pháp lý gắn với một người, gán trực tiếp (không khoá trong Role Profile).
    RADIATION_SAFETY_OFFICER = "Radiation Safety Officer"
    ASSET_ACCOUNTANT = "Asset Accountant"
    SPECIALIST_ROLES = (RADIATION_SAFETY_OFFICER, ASSET_ACCOUNTANT)

    ALL = SYSTEM_ROLES + DOMAIN_ROLES + SPECIALIST_ROLES

    # rank chỉ phục vụ UX grid (KHÔNG dùng để enforce)
    ROLE_RANK = {
        SUPER_ADMIN: 100,
        **{f"{d} Manager": 50 for d in DOMAINS},
        **{f"{d} User": 10 for d in DOMAINS},
        RADIATION_SAFETY_OFFICER: 30,
        ASSET_ACCOUNTANT: 30,
        AUDITOR: 5,
        VENDOR: 5,
        SYSTEM_USER: 0,
    }


# Map domain word -> (IMM code, nhãn tiếng Việt) cho catalog FE/BE
DOMAIN_META: dict[str, dict[str, str]] = {
    "Data":          {"imm": "IMM-00", "label": "Dữ liệu nền"},
    "Needs":         {"imm": "IMM-01", "label": "Nhu cầu & Dự toán"},
    "Spec":          {"imm": "IMM-02", "label": "Thông số kỹ thuật"},
    "Procurement":   {"imm": "IMM-03", "label": "NCC & Mua sắm"},
    "Commissioning": {"imm": "IMM-04", "label": "Lắp đặt & Nghiệm thu"},
    "Document":      {"imm": "IMM-05", "label": "Hồ sơ"},
    "Training":      {"imm": "IMM-06", "label": "Đào tạo"},
    "PM":            {"imm": "IMM-08", "label": "Bảo trì định kỳ"},
    "Repair":        {"imm": "IMM-09", "label": "Sửa chữa"},
    "Calibration":   {"imm": "IMM-11", "label": "Hiệu chuẩn"},
    "Corrective":    {"imm": "IMM-12", "label": "Bảo trì khắc phục"},
    "Inventory":     {"imm": "IMM-15", "label": "Tồn kho phụ tùng"},
    "Compliance":    {"imm": "IMM-16", "label": "Tuân thủ / QMS"},
    # P1 (D3) — mã IMM theo docs/PLAN_trien_khai_16_yeu_cau_P1.md (ánh xạ epic→module)
    "Inspection":    {"imm": "IMM-11", "label": "Kiểm định"},
    "Stocktake":     {"imm": "IMM-05", "label": "Kiểm kê tài sản"},
    "Disposal":      {"imm": "IMM-14", "label": "Thanh lý"},
    "Norm":          {"imm": "IMM-01", "label": "Định mức thiết bị"},
    "Donation":      {"imm": "IMM-04", "label": "Tiếp nhận tài trợ"},
    "Recall":        {"imm": "IMM-10", "label": "Thu hồi thiết bị"},
}

ROLE_METADATA: dict[str, dict[str, str]] = {
    Roles.SUPER_ADMIN: {"label": "Quản trị hệ thống",
        "description": "Toàn quyền + bao trùm Frappe System Manager", "group": "System"},
    Roles.SYSTEM_USER: {"label": "Người dùng hệ thống",
        "description": "Role nền: đăng nhập, dashboard, đọc shared-core", "group": "System"},
    Roles.AUDITOR: {"label": "Kiểm toán viên",
        "description": "Chỉ đọc toàn bộ + audit trail", "group": "System"},
    Roles.VENDOR: {"label": "KTV nhà cung cấp",
        "description": "Bên thứ ba, cô lập theo WO/Asset được phân công", "group": "System"},
    **{f"{d} Manager": {
        "label": f"{DOMAIN_META[d]['label']} — Quản lý",
        "description": f"{DOMAIN_META[d]['imm']}: full CRUD + duyệt/hủy workflow",
        "group": d} for d in Roles.DOMAINS},
    **{f"{d} User": {
        "label": f"{DOMAIN_META[d]['label']} — Người dùng",
        "description": f"{DOMAIN_META[d]['imm']}: read/write/create, thao tác thường",
        "group": d} for d in Roles.DOMAINS},
    Roles.RADIATION_SAFETY_OFFICER: {"label": "Người phụ trách an toàn bức xạ",
        "description": "Xác nhận an toàn bức xạ (thanh lý/kiểm định thiết bị bức xạ)",
        "group": "Specialist"},
    Roles.ASSET_ACCOUNTANT: {"label": "Kế toán tài sản",
        "description": "Đối chiếu giá trị, ghi tăng/giảm sổ tài sản",
        "group": "Specialist"},
}


class AssetStatus:
    """AC Asset.lifecycle_status — đồng bộ với Select options."""

    DRAFT = "Draft"
    COMMISSIONED = "Commissioned"
    ACTIVE = "Active"
    UNDER_MAINTENANCE = "Under Maintenance"
    UNDER_REPAIR = "Under Repair"
    CALIBRATING = "Calibrating"
    OUT_OF_SERVICE = "Out of Service"
    DECOMMISSIONED = "Decommissioned"

    OPERATIONAL = (COMMISSIONED, ACTIVE)
    BLOCKED_FOR_WO = (OUT_OF_SERVICE, DECOMMISSIONED)
    DOWNTIME = (UNDER_MAINTENANCE, UNDER_REPAIR, CALIBRATING, OUT_OF_SERVICE)


class RecallLevel:
    """Mức độ thu hồi theo văn bản (``IMM Recall Notice.recall_level``, P1-E8 #23).

    Trước #23 trường là Data tự do ⇒ ``normalize`` quy văn bản cũ ("1", "Cấp I", "Class II",
    "mức 3"…) về giá trị chuẩn; không nhận ra ⇒ ``None`` (patch ghi ``OTHER`` + giữ nguyên văn).
    """

    LEVEL_1 = "Cấp 1 - Nguy cơ nghiêm trọng"
    LEVEL_2 = "Cấp 2 - Nguy cơ trung bình"
    LEVEL_3 = "Cấp 3 - Nguy cơ thấp"
    OTHER = "Khác"
    ALL = (LEVEL_1, LEVEL_2, LEVEL_3, OTHER)
    _BY_DIGIT = {"1": LEVEL_1, "2": LEVEL_2, "3": LEVEL_3}
    _ROMAN = {"iii": "3", "ii": "2", "i": "1"}

    @classmethod
    def normalize(cls, raw: str | None) -> str | None:
        """Quy văn bản mức độ cũ về giá trị chuẩn; rỗng/không nhận ra ⇒ ``None``."""
        import re

        text = (raw or "").strip()
        if not text:
            return None
        if text in cls.ALL:
            return text
        low = text.lower()
        m = (re.fullmatch(r"(iii|ii|i|[123])", low)
             or re.search(r"(?:cấp|cap|mức|muc|class|level|loại|loai)\s*(iii|ii|i|[123])\b", low))
        if not m:
            return None
        digit = cls._ROMAN.get(m.group(1), m.group(1))
        return cls._BY_DIGIT.get(digit)


class HoldReason:
    """``AC Asset Service Hold.reason_code`` — lý do ngừng sử dụng có cấu trúc (§10.1, #30).

    Đồng bộ với Select options của DocType. Mỗi nguồn khoá có lý do mặc định
    (``BY_SOURCE``); nguồn gọi có thể truyền lý do cụ thể hơn. ``reason`` (Small Text) vẫn
    giữ diễn giải tự do — ``reason_code`` là trục để đếm và báo cáo.
    """

    BREAKDOWN = "Breakdown"
    REPAIR = "Repair"
    PREVENTIVE_MAINTENANCE = "Preventive Maintenance"
    CALIBRATION = "Calibration"
    INSPECTION = "Inspection"
    RECALL = "Recall"
    PENDING_DISPOSAL = "Pending Disposal"
    MANUAL = "Manual"
    OTHER = "Other"
    ALL = (BREAKDOWN, REPAIR, PREVENTIVE_MAINTENANCE, CALIBRATION, INSPECTION, RECALL,
           PENDING_DISPOSAL, MANUAL, OTHER)
    LABELS: dict[str, str] = {
        BREAKDOWN: "Sự cố, hỏng hóc",
        REPAIR: "Đang sửa chữa",
        PREVENTIVE_MAINTENANCE: "Bảo trì định kỳ",
        CALIBRATION: "Hiệu chuẩn không đạt",
        INSPECTION: "Kiểm định chưa đạt hoặc quá hạn",
        RECALL: "Thu hồi của nhà sản xuất",
        PENDING_DISPOSAL: "Chờ thanh lý, xử lý tài sản",
        MANUAL: "Khoá thủ công",
        OTHER: "Khác",
    }
    #: Lý do mặc định theo loại nguồn khoá (``source_doctype``).
    BY_SOURCE: dict[str, str] = {
        "Incident Report": BREAKDOWN,
        "Asset Repair": REPAIR,
        "PM Work Order": PREVENTIVE_MAINTENANCE,
        "IMM Asset Calibration": CALIBRATION,
        "IMM Asset Inspection": INSPECTION,
        "IMM Recall Asset Action": RECALL,
        "Asset Decommission": PENDING_DISPOSAL,
        "AC Asset": MANUAL,
    }


class CalibrationStatus:
    """AC Asset.calibration_status — thống kê vòng đời hiệu chuẩn."""

    ON_SCHEDULE = "On Schedule"
    DUE_SOON = "Due Soon"
    OVERDUE = "Overdue"
    FAILED = "Calibration Failed"
    NOT_REQUIRED = "Not Required"


class CalibrationResult:
    """IMM Asset Calibration.overall_result + status."""

    # overall_result values
    PASSED = "Passed"
    COND_PASSED = "Conditionally Passed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"

    # workflow status (progress)
    SCHEDULED = "Scheduled"
    SENT_TO_LAB = "Sent to Lab"
    IN_PROGRESS = "In Progress"
    CERT_RECEIVED = "Certificate Received"

    ACTIVE_STATUSES = (SCHEDULED, SENT_TO_LAB, IN_PROGRESS, CERT_RECEIVED)


# ErrorCode đã được hợp nhất về `assetcore.utils.response` (Phase 0 of notification
# framework rollout). File này chỉ re-export để mọi `from
# assetcore.services.shared.constants import ErrorCode` vẫn hoạt động.
from assetcore.utils.response import ErrorCode  # noqa: F401, E402 (re-export)


class ApprovalStatus:
    """AC User Profile.approval_status."""

    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"


class BytDeviceClass:
    """Loại TTBYT theo NĐ 98/2021/NĐ-CP Đ4–Đ7 (P1-E1, BR-05-26).

    Trục pháp lý DUY NHẤT. ``risk_classification`` (Low…Critical) — trục SLA nội bộ —
    suy từ đây qua ``RISK_BY_CLASS`` (ADR-IMM05-08). Bức xạ KHÔNG nâng mức rủi ro;
    tính chất bức xạ chỉ đọc ``is_radiation_device`` cho gate riêng (Clinical Hold, G04).
    """

    A = "A"
    B = "B"
    C = "C"
    D = "D"
    ALL = (A, B, C, D)
    #: Loại bắt buộc đính kèm kết quả phân loại (BR-05-32) và chịu Clinical Hold.
    HIGH = (C, D)
    RISK_BY_CLASS: dict[str, str] = {A: "Low", B: "Medium", C: "High", D: "Critical"}
    LEGAL_BASIS = "NĐ 98/2021/NĐ-CP Đ4–Đ7"
