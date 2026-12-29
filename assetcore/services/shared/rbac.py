# Copyright (c) 2026, AssetCore Team
"""RBAC capability layer — code hoi capability, KHONG so ten role.

Binding capability -> (DocType, ptype) o day; quyen that do DocPerm/Workflow
(data) quyet dinh qua frappe.has_permission. Doi quyen = sua DocPerm o /app,
khong deploy.
"""
from __future__ import annotations

import frappe

# Map DocType -> domain word (hoac _shared / _audit)
# Nguon: docs/res/rbac/role-redesign-module-based.md §5
_DOMAIN_DOCTYPES: dict[str, list[str]] = {
    "Data": ["AC Asset Category", "AC Department", "AC Location", "AC Supplier",
        "AC UOM", "AC UOM Conversion", "IMM Device Model", "IMM Device Spare Part",
        "AC Authorized Technician", "Service Contract", "Service Contract Asset",
        "Required Document Type", "IMM SLA Policy",
        # P1 Đợt 0 — hồ sơ bệnh viện (Single) + bảng ngày lễ (child)
        "IMM Hospital Profile", "IMM Hospital Holiday", "IMM Report Deadline",
        # P1-E5 — tham số pháp lý có hiệu lực (ADR-IMM00-E5-04)
        "IMM Legal Parameter"],
    "Needs": ["IMM Needs Request", "Needs Priority Scoring", "IMM Demand Forecast",
        "Forecast Driver", "Budget Estimate Line", "IMM Procurement Plan",
        "Procurement Plan Line"],
    "Spec": ["IMM Tech Spec", "Tech Spec Document", "Tech Spec Requirement",
        "IMM Market Benchmark", "Benchmark Candidate", "Infra Compatibility Item",
        "IMM Lock In Risk Assessment", "Lock In Risk Item"],
    "Procurement": ["IMM Vendor Evaluation", "Vendor Eval Candidate",
        "Vendor Eval Criterion", "IMM Vendor Scorecard", "IMM AVL Entry",
        "IMM Procurement Decision", "IMM Supplier Audit", "Vendor Quotation Line",
        "Vendor Cert", "AC Purchase", "AC Purchase Item", "AC Purchase Device Item",
        "IMM Procurement Item", "IMM TT57 Reference Authority"],
    "Commissioning": ["Asset Commissioning", "Commissioning Checklist",
        "Commissioning Document Record", "Asset Transfer", "Asset Decommission"],
    "Document": ["Asset Document", "Document Request", "Expiry Alert Log"],
    "Training": ["IMM Training Program", "IMM Training Session",
        "IMM Training Participant", "IMM Trainer", "IMM User Competency",
        "IMM Competency Alert Log", "IMM Competency Gap Report", "IMM Gap Detail Row"],
    "PM": ["PM Work Order", "PM Schedule", "PM Task Log", "PM Checklist Template",
        "PM Checklist Item", "PM Checklist Result",
        "IMM EM Scoring"],
    "Repair": ["Asset Repair", "Repair Checklist", "Spare Parts Used",
        "Firmware Change Request"],
    "Calibration": ["IMM Asset Calibration", "IMM Calibration Schedule",
        "IMM Calibration Measurement"],
    "Corrective": ["Incident Report", "IMM RCA Record", "IMM RCA Five Why Step",
        "IMM RCA Related Incident", "Asset QA Non Conformance"],
    "Inventory": ["AC Spare Part", "AC Spare Part Stock", "AC Stock Movement",
        "AC Stock Movement Item", "AC Warehouse", "IMM Spare Allocation",
        "IMM Spare Allocation Item", "IMM Spare Alternative", "IMM Spare Batch",
        "IMM Spare Part Forecast", "IMM Spare Forecast Item",
        "IMM Critical Spare Watchlist", "IMM Stock Cycle Count",
        "IMM Stock Cycle Count Item", "IMM Cycle Count Item"],
    "Compliance": ["IMM Compliance Finding", "IMM Compliance Rule",
        "IMM Compliance Scorecard", "IMM Scorecard Department Row",
        "IMM Scorecard Module Row", "Scorecard Kpi Row", "IMM CAPA Record",
        "IMM CAPA Action Step", "IMM Internal Audit", "IMM Audit Checklist Item",
        "Audit Finding", "IMM Management Review", "IMM MR Attendee",
        "IMM MR Output Action"],
    # P1-E5 (IMM-01) — tiêu chuẩn định mức TT 10/2026/TT-BYT
    "Norm": ["IMM Equipment Norm", "IMM Equipment Norm Line", "IMM Equipment Type"],
    "_shared": ["AC Asset", "Asset Lifecycle Event",
        "AC Asset Depreciation Schedule", "AC Asset Downtime Log"],
    "_audit": ["IMM Audit Trail"],
}

DOMAIN_DOCTYPES = _DOMAIN_DOCTYPES
DOCTYPE_DOMAIN: dict[str, str] = {
    dt: dom for dom, dts in _DOMAIN_DOCTYPES.items() for dt in dts
}

# Dai dien 1 DocType chinh cho moi domain (de resolve cap CRUD)
_DOMAIN_PRIMARY: dict[str, str] = {
    "Data": "IMM Device Model", "Needs": "IMM Needs Request",
    "Spec": "IMM Tech Spec", "Procurement": "IMM Vendor Evaluation",
    "Commissioning": "Asset Commissioning", "Document": "Asset Document",
    "Training": "IMM Training Program", "PM": "PM Work Order",
    "Repair": "Asset Repair", "Calibration": "IMM Asset Calibration",
    "Corrective": "Incident Report", "Inventory": "AC Stock Movement",
    "Compliance": "IMM CAPA Record",
    # ADR-001-asset-qr D4: AC Asset registry (IMM-00) cần capability prefix
    # `asset.*` ĐỘC LẬP để gate QR deep-link resolve (`asset.read`) + in/regenerate
    # label (`asset.write`) THEO DocPerm AC Asset, KHÔNG hardcode role-name (chống
    # RBAC dead-gate). _shared (line 55) và _DOMAIN_PRIMARY là 2 map độc lập — AC
    # Asset ở cả hai KHÔNG xung đột: _shared chỉ map DocType→domain cho audit/scope,
    # _DOMAIN_PRIMARY sinh CAPABILITY_MAP prefix. Thêm 6 cap asset.{read,write,
    # create,delete,submit,cancel} → CAP_SET_VERSION đổi → FE auto-invalidate
    # persisted-caps stale (lesson IMM-14) + after_migrate invalidate_capabilities().
    "Asset": "AC Asset",
    # ADR-IMM-03-05 (IMM-03 vòng 19): AC Purchase (Đơn mua hàng) cần capability
    # prefix `purchase.*` ĐỘC LẬP để gate 6 endpoint đổi-trạng-thái (create/write/
    # submit/cancel/delete + mark_received) THEO DocPerm AC Purchase — bịt lỗ RBAC
    # bypass (trước đây `ignore_permissions`/`db_set` cho MỌI user login tự Gửi
    # duyệt/Nhận hàng/Huỷ/Xoá). Least-privilege theo permtype DocPerm, KHÔNG
    # hardcode role-name (chống RBAC dead-gate). LƯU Ý: `AC Purchase` ĐANG ở domain
    # `Procurement` (audit/scope) — KHÔNG đổi `_DOMAIN_PRIMARY["Procurement"]`
    # (= IMM Vendor Evaluation); `_DOMAIN_PRIMARY` và `DOCTYPE_DOMAIN` độc lập
    # (đối xứng `asset.*`). Thêm 6 cap purchase.{read,write,create,delete,submit,
    # cancel} → CAP_SET_VERSION đổi (v98→v104) → FE auto-invalidate persisted-caps
    # stale (lesson IMM-14) + after_migrate invalidate_capabilities().
    "Purchase": "AC Purchase",
    # P1-E5 (IMM-01): IMM Equipment Norm đã có DocPerm thật cho Norm Manager/User ⇒
    # chuyển từ PLANNED_DOMAIN_PRIMARY sang đây (guard test_role_catalog_d3). Thêm 6
    # cap norm.{read,write,create,delete,submit,cancel} → CAP_SET_VERSION đổi
    # (v105→v111) → FE auto-invalidate persisted-caps stale.
    "Norm": "IMM Equipment Norm",
}

_PTYPES = ("read", "write", "create", "delete", "submit", "cancel")

# ── D3 (P1 Đợt 0) — miền mới CHƯA có DocType nghiệp vụ / DocPerm thật ────────────
# Capability CHỈ KHAI BÁO: DocType chính dự kiến của từng miền. KHÔNG đưa vào
# CAPABILITY_MAP vì (1) `frappe.has_permission` trên DocType chưa tồn tại sẽ lỗi,
# (2) gắn cap vào DocType chưa cấp DocPerm cho `<Domain> *` = dead-gate (luôn False),
# (3) cap-set version mobile đang đóng băng (tests/guards/test_mobile_capability_map).
# Khi epic tạo DocType + DocPerm cho `<Domain> Manager/User` ⇒ CHUYỂN dòng tương ứng
# sang `_DOMAIN_PRIMARY` (guard tests/guards/test_role_catalog_d3 tự ĐỎ để nhắc).
# Disposal: `Asset Decommission` đã có nhưng DocPerm thuộc miền Commissioning — E4
# viết lại và cấp quyền Disposal.
# Đã chuyển (promoted) sang `_DOMAIN_PRIMARY`: Norm (E5 — IMM-01).
PROMOTED_P1_DOMAINS: tuple[str, ...] = ("Norm", "Inspection", "Stocktake", "Donation", "Disposal")  # khối P1-E2/E3/E7/E4 bên dưới
PLANNED_DOMAIN_PRIMARY: dict[str, str] = {
    "Inspection": "IMM Asset Inspection",       # E2 — IMM-11 (phân hệ Kiểm định)
    "Stocktake":  "IMM Asset Stocktake",        # E3 — IMM-05 (phân hệ Kiểm kê)
    "Disposal":   "Asset Decommission",         # E4 — IMM-14
    "Donation":   "IMM Donation Offer",         # E7 — IMM-04
    "Recall":     "IMM Recall Asset Action",    # E8 — IMM-10
}


def planned_capabilities() -> dict[str, tuple[str, str]]:
    """Cap dự kiến của các miền P1 (chưa hiệu lực — ``can()`` KHÔNG tra bảng này)."""
    return {
        f"{dom.lower()}.{pt}": (dt, pt)
        for dom, dt in PLANNED_DOMAIN_PRIMARY.items()
        for pt in _PTYPES
    }

# ── P1-E2 (IMM-11 Kiểm định) — DocType + DocPerm thật đã có ⇒ cap `inspection.*` hiệu lực.
# Khối riêng (chuyển miền khỏi PLANNED) để gộp song song với các epic P1 khác dễ.
_DOMAIN_PRIMARY["Inspection"] = PLANNED_DOMAIN_PRIMARY.pop("Inspection")
_DOMAIN_DOCTYPES["Inspection"] = ["IMM Asset Inspection", "IMM Inspection Finding",
                                  "IMM Inspection Regulation", "IMM Inspection Deadline Rule"]
DOCTYPE_DOMAIN.update({dt: "Inspection" for dt in _DOMAIN_DOCTYPES["Inspection"]})

# ── P1-E8 (IMM-10 Thu hồi) — IMM Recall Asset Action + DocPerm Recall Manager/User thật
# ⇒ cap `recall.*` hiệu lực (bind DocType dòng xử lý: Vendor Engineer + trưởng khoa ghi
# được dòng trong phạm vi của họ). Khối riêng để gộp song song với các epic P1 khác dễ.
_DOMAIN_PRIMARY["Recall"] = PLANNED_DOMAIN_PRIMARY.pop("Recall")
_DOMAIN_DOCTYPES["Recall"] = ["IMM Recall Notice", "IMM Recall Asset Action",
                              "IMM Recall Affected Model"]
DOCTYPE_DOMAIN.update({dt: "Recall" for dt in _DOMAIN_DOCTYPES["Recall"]})
PROMOTED_P1_DOMAINS = PROMOTED_P1_DOMAINS + ("Recall",)

# ── P1-E3 (IMM-05 Kiểm kê) — DocType + DocPerm thật đã có ⇒ cap `stocktake.*` hiệu lực.
# Khối riêng (chuyển miền khỏi PLANNED) để gộp song song với các epic P1 khác dễ. Thêm 6 cap
# → CAP_SET_VERSION đổi → FE auto-invalidate persisted-caps stale.
_DOMAIN_PRIMARY["Stocktake"] = PLANNED_DOMAIN_PRIMARY.pop("Stocktake")
_DOMAIN_DOCTYPES["Stocktake"] = ["IMM Asset Stocktake", "IMM Asset Stocktake Line",
                                 "IMM Stocktake Department", "IMM Stocktake Category",
                                 "IMM Stocktake Member Row", "IMM Asset Loss Case",
                                 "IMM Loss Responsible Person"]
DOCTYPE_DOMAIN.update({dt: "Stocktake" for dt in _DOMAIN_DOCTYPES["Stocktake"]})
# Biểu mẫu báo cáo có phiên bản (COO §11.3) — cấu hình, miền Data như IMM Legal Parameter.
for _e3_dt in ("IMM Report Template", "IMM Report Template Column"):
    if _e3_dt not in _DOMAIN_DOCTYPES["Data"]:
        _DOMAIN_DOCTYPES["Data"].append(_e3_dt)
    DOCTYPE_DOMAIN[_e3_dt] = "Data"

# ── P1-E7 (IMM-04 Tiếp nhận tài trợ) — IMM Donation Offer + DocPerm Donation Manager/User
# thật đã có ⇒ cap `donation.*` hiệu lực (6 cap mới ⇒ CAP_SET_VERSION đổi). Khối riêng.
_DOMAIN_PRIMARY["Donation"] = PLANNED_DOMAIN_PRIMARY.pop("Donation")
_DOMAIN_DOCTYPES["Donation"] = ["IMM Donation Offer", "IMM Donation Item", "IMM Donation Criterion",
                                "IMM Donation Cost", "IMM Donation Checklist Template",
                                "IMM Donation Checklist Item", "IMM Donation Authority Rule"]
DOCTYPE_DOMAIN.update({dt: "Donation" for dt in _DOMAIN_DOCTYPES["Donation"]})

# ── P1-E4 (IMM-14 Xử lý tài sản) — Asset Decommission có DocPerm Disposal Manager/User thật
# ⇒ cap `disposal.*` hiệu lực. Khối riêng (gộp song song các epic P1). DocType rời miền
# Commissioning (DocPerm cũ đã bỏ — docs/imm-14/04 §P1-E4.1 G-E4-08).
_DOMAIN_PRIMARY["Disposal"] = PLANNED_DOMAIN_PRIMARY.pop("Disposal")
if "Asset Decommission" in _DOMAIN_DOCTYPES.get("Commissioning", []):
    _DOMAIN_DOCTYPES["Commissioning"].remove("Asset Decommission")
_DOMAIN_DOCTYPES["Disposal"] = ["Asset Decommission", "IMM Disposal Recovered Part",
                                "IMM Disposal Authority Rule"]
DOCTYPE_DOMAIN.update({dt: "Disposal" for dt in _DOMAIN_DOCTYPES["Disposal"]})

CAPABILITY_MAP: dict[str, tuple[str, str]] = {}
for _dom, _dt in _DOMAIN_PRIMARY.items():
    _prefix = _dom.lower()
    for _pt in _PTYPES:
        CAPABILITY_MAP[f"{_prefix}.{_pt}"] = (_dt, _pt)

CAPABILITY_MAP.update({
    "pm.reschedule":        ("PM Work Order", "write"),
    "incident.acknowledge": ("Incident Report", "write"),
    "incident.close":       ("Incident Report", "submit"),
    "cal.send_lab":         ("IMM Asset Calibration", "write"),
    "doc.approve":          ("Asset Document", "submit"),
    "capa.close":           ("IMM CAPA Record", "submit"),
    "data.admin":           ("IMM Device Model", "delete"),
    "audit.read":           ("IMM Audit Trail", "read"),
    # R18 FIX: auto-gen trỏ training.submit -> (IMM Training Program,"submit"),
    # nhưng Program/Session đều is_submittable=0 → "submit" permtype không bao giờ
    # resolve True → toàn bộ manager-action IMM-06 (confirm/verify/close session +
    # competency sign-off) chết trên UI cho MỌI user. Phân biệt Manager/User intended
    # nằm ở DocPerm "delete" trên IMM Training Session (Manager delete=1, User=0),
    # và "delete" resolve được trên doctype non-submittable.
    "training.submit":      ("IMM Training Session", "delete"),
    # IMM-14 Giải nhiệm thiết bị: tạo hồ sơ = create, duyệt (giải nhiệm) = submit.
    # Gate theo CAPABILITY THẬT (DocPerm trên Asset Decommission), KHÔNG hardcode
    # role-name (tránh anti-pattern RBAC dead-gate).
    "decommission.read":    ("Asset Decommission", "read"),
    "decommission.create":  ("Asset Decommission", "create"),
    "decommission.approve": ("Asset Decommission", "submit"),
    # ADR-IMM00-QR-SCAN-ACTION D6 (Accepted → EXECUTED, phương án B): TÁCH cap
    # riêng cho IN nhãn QR + ROTATE token thay vì gate `asset.write` (chỉ Super
    # Admin có write=1 trên AC Asset → KTV/QL vật tư KHÔNG in/rotate được —
    # self-correction P2). Least-privilege CHÍNH XÁC theo permtype DocPerm:
    #  - `asset.print`     → (AC Asset, "print"): in/re-print nhãn. Grounding
    #    verified (2026-06-08): AC Asset DocPerm print=1 cho ~MỌI role (KTV/QL vật
    #    tư/* User) → `asset.print` resolve TRUE NGAY, KHÔNG cần đổi DocPerm.
    #  - `asset.qr.rotate` → (AC Asset, "write"): sinh lại token = thao tác GHI
    #    (vô hiệu nhãn cũ + đổi định danh phụ) ⇒ bind permtype "write". Hiện chỉ
    #    Super Admin (write=1); QL vật tư cấp thêm write/grant qua DocPerm (config
    #    /app, KHÔNG deploy code). KHÔNG hardcode role-name (chống RBAC dead-gate).
    # Thêm 2 cap → CAP_SET_VERSION ĐỔI (v95→v97) → FE auto-invalidate persisted-
    # caps stale (lesson IMM-14) + after_migrate invalidate_capabilities() self-heal.
    "asset.print":          ("AC Asset", "print"),
    "asset.qr.rotate":      ("AC Asset", "write"),
    # IMM-09 Vòng 10 (ADR-IMM09-FCR-02): Duyệt/Hoàn tác Firmware Change Request
    # gate theo DocPerm submit của CHÍNH FCR → Repair Manager + AssetCore Super
    # Admin (submit=1) TRUE, Repair User (submit=0) FALSE. Capability-based (chống
    # RBAC dead-gate) — đổi ai được duyệt = sửa DocPerm ở /app, KHÔNG deploy code.
    # Thêm cap → CAP_SET_VERSION đổi → FE auto-invalidate persisted-caps stale +
    # after_migrate invalidate_capabilities().
    "firmware.approve":     ("Firmware Change Request", "submit"),
    # AC-CR-119 (ADR-IMM00-ASSET-OP-HISTORY §11.2 D-OPH-21): nhánh «Lịch sử bảo trì»
    # của hồ sơ thiết bị đọc **`PM Task Log`** (`api/imm08.py::get_asset_pm_history` →
    # `services/imm08.py::get_asset_history` → `PMTaskLogRepo`), KHÔNG phải
    # `PM Work Order`. Cap auto-gen `pm.read` bind `_DOMAIN_PRIMARY["PM"]` =
    # ("PM Work Order","read") ⇒ dùng `pm.read` để gate nhánh này là vị-từ **KHÔNG
    # SOUND**: hai DocType có HAI bảng DocPerm khác nhau — `Commissioning Manager`
    # CÓ read `PM Work Order` (pm_work_order.json) nhưng KHÔNG có dòng nào trên
    # `PM Task Log` (pm_task_log.json chỉ 4 role) ⇒ `can("pm.read")` True mà endpoint
    # vẫn 403 ⇒ FE mở nhánh rồi ăn 403 + nút «Thử lại» CHẾT (LL-FE-47).
    # THÊM cap, KHÔNG đổi binding `pm.read` (nó vẫn đúng cho route-guard /pm/*,
    # sidebar, list_pm_work_orders — đổi binding = vỡ 3 nơi khác).
    # SSoT nhánh→(cap, doctype): `services/shared/connection_meta.py::
    # OP_HISTORY_BRANCH_GATE` (guard parity: tests/test_asset_op_history_acl.py).
    # Thêm cap ⇒ CAP_SET_VERSION ĐỔI (104→105) → FE auto-invalidate persisted-caps
    # stale (lesson IMM-14) + after_migrate invalidate_capabilities(); CẦN
    # `bench restart` + `clear-cache` để cap xuất hiện trong caps (KHÔNG cần migrate).
    "pm.read_history":      ("PM Task Log", "read"),
})


# ── Cap-set version stamp (AC4) ────────────────────────────────────────────────
# Hash on dinh theo NOI DUNG sorted(CAPABILITY_MAP keys). Khi them/bo cap (vd
# decommission.*) → version DOI → FE phat hien persisted-caps cu da stale va
# invalidate truoc khi render gate-button (KHONG can xoa localStorage tay).
# Backward-compat: them vao caps dict duoi khoa rieng CAP_VERSION_KEY (gia tri
# str, KHONG phai bool) → consumer cu doc caps[x] is True KHONG bi anh huong.
# BE-FE naming contract: FE store (auth.ts splitCapVersion) tach key NAY ra khoi
# cap-map boolean → DUNG `__cap_version` (KHONG `__version__`, tranh va app version).
CAP_VERSION_KEY = "__cap_version"


def _compute_cap_set_version() -> str:
    import hashlib

    keys = ",".join(sorted(CAPABILITY_MAP))
    digest = hashlib.sha256(keys.encode("utf-8")).hexdigest()[:12]
    # Prefix so cap de doc nhanh khi debug; hash dam bao doi-ten-cap cung doi version.
    return f"v{len(CAPABILITY_MAP)}.{digest}"


CAP_SET_VERSION: str = _compute_cap_set_version()


def can(cap: str, doc=None) -> bool:
    """True neu user hien tai co quyen tuong ung capability.

    Stale-safe (USER REWORK IMM-14, 2026-06-04): cap KHONG co trong
    CAPABILITY_MAP → DENY (return False), KHONG raise KeyError. Worker
    gunicorn cu (chua co cap moi trong RAM) phai degrade thanh "nut an / 403",
    KHONG "loi server 500". require() ke thua → PermissionError thay vi KeyError.
    """
    binding = CAPABILITY_MAP.get(cap)
    if binding is None:
        return False
    dt, ptype = binding
    return bool(frappe.has_permission(dt, ptype, doc=doc))


def require(cap: str, doc=None) -> None:
    """Chan cung o BE — goi dau moi whitelisted method nhay cam."""
    if not can(cap, doc):
        frappe.throw(
            frappe._("Khong du quyen: {0}").format(cap),
            frappe.PermissionError,
        )


def _cache_key(user: str) -> str:
    return f"ac_caps::{user}"


def get_capabilities(user: str | None = None) -> dict[str, bool]:
    """Resolve toan bo capability cho user — cache 1h theo user."""
    user = user or frappe.session.user
    key = _cache_key(user)
    cached = frappe.cache().get_value(key)
    if cached is not None:
        # AC4 self-heal: cache cu (truoc khi co version stamp) duoc bo sung
        # version stamp hien tai → consumer luon nhan duoc field phu.
        if isinstance(cached, dict):
            cached.setdefault(CAP_VERSION_KEY, CAP_SET_VERSION)
        return cached
    caps = {c: can(c) for c in CAPABILITY_MAP}
    # Version stamp (AC4) — khoa rieng, gia tri str (KHONG bool) → can() bo qua.
    caps[CAP_VERSION_KEY] = CAP_SET_VERSION
    frappe.cache().set_value(key, caps, expires_in_sec=3600)
    return caps


def invalidate_capabilities(user: str | None = None) -> None:
    if user:
        frappe.cache().delete_value(_cache_key(user))
    else:
        frappe.cache().delete_keys("ac_caps::*")


# ── P1-E6b (ADR-IMM03-E6b-02) — hợp đồng đặt, mượn thuộc miền Procurement ─────────────
# Chỉ map DocType → miền (audit/scope). KHÔNG đổi `_DOMAIN_PRIMARY` ⇒ CAPABILITY_MAP và
# CAP_SET_VERSION giữ nguyên (cap `procurement.*` sẵn có). Khối CHỈ THÊM để gộp nhánh dễ.
for _e6b_dt in ("IMM Placed Equipment Agreement", "IMM Placed Agreement Asset",
                "IMM Placed Agreement Consumable", "IMM Placed Agreement Volume Log"):
    if _e6b_dt not in _DOMAIN_DOCTYPES["Procurement"]:
        _DOMAIN_DOCTYPES["Procurement"].append(_e6b_dt)
    DOCTYPE_DOMAIN[_e6b_dt] = "Procurement"


# ── P1-E5 (IMM-00 tài chính) — sổ chi phí vòng đời + adapter kế toán ERPNext ─────────────
# Miền "Finance" chỉ map DocType → miền (audit/scope); cap riêng bind DocPerm thật
# (04 §P1-E5.7). Thêm 4 cap ⇒ CAP_SET_VERSION ĐỔI → FE auto-invalidate persisted-caps.
_DOMAIN_DOCTYPES["Finance"] = ["IMM Asset Cost Entry", "IMM Wear Rate Rule",
                               "IMM Accounting Mapping", "IMM Accounting Posting"]
DOCTYPE_DOMAIN.update({dt: "Finance" for dt in _DOMAIN_DOCTYPES["Finance"]})
CAPABILITY_MAP.update({
    "cost.read":            ("IMM Asset Cost Entry", "read"),
    "cost.create_manual":   ("IMM Asset Cost Entry", "create"),
    "accounting.read":      ("IMM Accounting Posting", "read"),
    "accounting.configure": ("IMM Accounting Mapping", "write"),
})
CAP_SET_VERSION = _compute_cap_set_version()


# ── P1 §11.1 — màn SPA «Hồ sơ bệnh viện» (việc #7). Bind DocPerm thật của Single
# ``IMM Hospital Profile`` (đọc: mọi user AssetCore; ghi: Data Manager, Super Admin,
# System Manager). Thêm 2 cap ⇒ CAP_SET_VERSION ĐỔI → FE auto-invalidate persisted-caps.
CAPABILITY_MAP.update({
    "hospital_profile.read":  ("IMM Hospital Profile", "read"),
    "hospital_profile.write": ("IMM Hospital Profile", "write"),
})
CAP_SET_VERSION = _compute_cap_set_version()


# ── Giao diện theo vai trò, đợt 5 — nghiệp vụ mới (docs/architecture/SPEC_nghiep_vu_moi_dot_5.md).
# Mỗi cap bind DocPerm thật. Thêm 12 cap ⇒ CAP_SET_VERSION ĐỔI → FE auto-invalidate persisted-caps.
for _p5_dom, _p5_dts in {
    "Corrective": ("IMM Daily Check", "IMM Daily Check Item"),
    "PM": ("IMM Daily Check Template",),
    "Training": ("IMM Radiation Worker", "IMM Radiation Dose"),
    "Needs": ("IMM Replacement Plan", "IMM Replacement Plan Item", "IMM Annual Budget", "IMM Annual Budget Line"),
    "Repair": ("IMM Repair Cost Approval",),
    "Finance": ("IMM Approval Limit",),
    "Procurement": ("IMM Quotation Request", "IMM Quotation Request Item"),
    "Data": ("IMM Zalo Settings", "IMM Zalo Recipient", "IMM Zalo Event"),
}.items():
    for _p5_dt in _p5_dts:
        if _p5_dt not in _DOMAIN_DOCTYPES[_p5_dom]:
            _DOMAIN_DOCTYPES[_p5_dom].append(_p5_dt)
        DOCTYPE_DOMAIN[_p5_dt] = _p5_dom
CAPABILITY_MAP.update({
    "daily_check.read":     ("IMM Daily Check", "read"),
    "daily_check.create":   ("IMM Daily Check", "create"),
    "daily_check.template": ("IMM Daily Check Template", "write"),
    "radiation.read":       ("IMM Radiation Worker", "read"),
    "radiation.write":      ("IMM Radiation Worker", "write"),
    "budget.read":          ("IMM Annual Budget", "read"),
    "budget.write":         ("IMM Annual Budget", "create"),
    "repair_cost.read":     ("IMM Repair Cost Approval", "read"),
    "approval_limit.write": ("IMM Approval Limit", "write"),
    "quotation.read":       ("IMM Quotation Request", "read"),
    "quotation.create":     ("IMM Quotation Request", "create"),
    "zalo.configure":       ("IMM Zalo Settings", "write"),
})
CAP_SET_VERSION = _compute_cap_set_version()
