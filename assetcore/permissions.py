# Copyright (c) 2026, AssetCore Team
"""Permission query conditions + has_permission hooks for AssetCore DocTypes.

Two-layer scope enforcement (closes AUTH-01 + AUTH-10):

1. `*_query` (list/search) — wired through `permission_query_conditions` in hooks.py.
   Frappe injects the WHERE clause when running `frappe.get_list / get_all` (list
   endpoints, dashboards, autocomplete).

2. `*_has_permission` (detail/read/write by name) — wired through `has_permission`
   in hooks.py. Frappe calls it when resolving `frappe.has_permission(doctype, ptype,
   doc=...)` which is what `frappe.get_doc()` invokes internally, AND on direct
   URL access to a specific record. This is the IDOR (AUTH-10) gate.

Scope strategy chosen (matches `docs/res/rbac/user-scope-filter-analysis.md` §3,
option closest to "scope by role assignment + record link"):

- Senior roles (Super Admin + module Managers) → unrestricted.
- Vendor Engineer (KTV NCC) → only records where they are the assigned actor
  (`assigned_to`, `responsible_technician`, or `vendor_engineer_name`). Closes
  AUTH-01 (vendor isolation at BE detail/API, not just FE).
- Domain User (PM User / Repair User) → only their assigned records.
- Auditor → unrestricted READ; writes blocked by DocPerm.

Why query + has_permission (both) — frappe.has_permission() does NOT auto-apply
permission_query_conditions. Without has_permission gate, a vendor can still hit
`/assets/<other-dept-asset>` directly even though list filter would hide it.
"""
from __future__ import annotations

import frappe

# Senior roles bypass scope (umbrella managers + Super Admin).
_SENIOR_ROLES = frozenset({
    "AssetCore Super Admin",
    "Commissioning Manager", "Compliance Manager",
    "PM Manager", "Repair Manager", "Calibration Manager",
    "Corrective Manager", "Inventory Manager", "Document Manager",
    "Procurement Manager", "Spec Manager", "Needs Manager",
    "Data Manager", "Training Manager",
    # Frappe core admin umbrella
    "System Manager", "Administrator",
})
# Auditor is read-only — unrestricted READ, blocked at DocPerm for write.
_AUDITOR_ROLE = "AssetCore Auditor"
_VENDOR_ROLE = "Vendor Engineer"
# Domain technician role names — scoped to their own assigned/reported records.
# Corrective User added 2026-05-28: was reading Incident Report unrestricted because
# missing from this set (smoke S-13 found the dead permission_query).
_TECHNICIAN_ROLES = frozenset({"PM User", "Repair User", "Calibration User", "Corrective User"})


def _user_roles(user: str | None) -> set[str]:
    return set(frappe.get_roles(user or frappe.session.user))


def _is_senior(roles: set[str]) -> bool:
    return bool(roles & _SENIOR_ROLES)


def _esc(value: str) -> str:
    """Strip the surrounding quotes that frappe.db.escape() adds — we splice
    the literal into a static SQL fragment, not a parameter slot."""
    return frappe.db.escape(value)[1:-1]


# ─── permission_query_conditions (list/search filter) ─────────────────────────

def ac_asset_query(user: str | None = None) -> str:
    """permission_query_conditions for AC Asset list/search (ADR-IMM00-LIST-SCOPE).

    Row-scope policy (USER-chốt 2026-06-08):
    - Senior (Super Admin + module Managers) + Auditor → read-all (``""``).
    - Internal technician (``_TECHNICIAN_ROLES`` = PM/Repair/Calibration/Corrective
      User = Role Profile "Kỹ thuật viên", nhân sự NỘI BỘ) → **read-all** (D1).
      They work on hospital-wide equipment (ai rảnh nhận việc nấy / trực ca /
      hỗ trợ chéo khoa) — scoping by responsible_technician liệt list. The internal
      branch is placed **BEFORE** the vendor branch so a user who is both internal
      and vendor resolves to read-all (ADR §3.3 default edge case).
    - Vendor Engineer (KTV của NCC, nhân sự NGOÀI viện) → **isolation GIỮ NGUYÊN**
      (D2 / CLAUDE.md §5/§19): chỉ thấy asset họ là ``responsible_technician``.
      ``_esc`` (frappe.db.escape) giữ nguyên → KHÔNG mở SQLi.
    """
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""                                    # senior + auditor → read-all
    if roles & _TECHNICIAN_ROLES:
        return ""                                    # D1: KTV NỘI BỘ → read-all
    if _VENDOR_ROLE in roles:                         # D2: VENDOR → GIỮ isolation
        safe = _esc(user)
        return f"(`tabAC Asset`.responsible_technician = '{safe}')"
    return ""


def incident_report_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""
    safe = _esc(user)
    if _VENDOR_ROLE in roles:
        # Vendor sees only incidents on assets they are responsible for.
        # 2026-05-28 fix: field is `asset`, not `asset_ref` (Incident Report
        # DocType has no `asset_ref` column → filter was a no-op).
        return (
            "(`tabIncident Report`.asset IN "
            f"(SELECT name FROM `tabAC Asset` WHERE responsible_technician = '{safe}'))"
        )
    if roles & _TECHNICIAN_ROLES:
        return f"(`tabIncident Report`.reported_by = '{safe}')"
    return ""


def asset_repair_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""
    safe = _esc(user)
    if _VENDOR_ROLE in roles or (roles & _TECHNICIAN_ROLES):
        return f"(`tabAsset Repair`.assigned_to = '{safe}')"
    return ""


def pm_work_order_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""
    safe = _esc(user)
    if _VENDOR_ROLE in roles or (roles & _TECHNICIAN_ROLES):
        return f"(`tabPM Work Order`.assigned_to = '{safe}')"
    return ""


def asset_commissioning_query(user: str | None = None) -> str:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""
    safe = _esc(user)
    if _VENDOR_ROLE in roles:
        # Vendor only sees commissioning records they are wired into.
        return (
            "(`tabAsset Commissioning`.vendor_engineer_name = "
            f"'{safe}' OR `tabAsset Commissioning`.owner = '{safe}')"
        )
    return ""


# ─── has_permission (detail / IDOR gate) ──────────────────────────────────────
#
# Frappe calls this on EVERY `frappe.has_permission(dt, ptype, doc=...)` —
# including the implicit call inside `frappe.get_doc()`. Returning False blocks
# direct URL access (the AUTH-10 IDOR case).
#
# Contract: return True → allow, False → deny. None / no return → defer to
# Frappe's DocPerm chain (do not return None here; explicit bool).

def _scope_check_assigned(doc, user: str, *fields: str) -> bool:
    """True if the doc has user in any of the given actor fields."""
    for f in fields:
        if doc.get(f) == user:
            return True
    return False


def ac_asset_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    """has_permission (detail/IDOR gate) for AC Asset — MUST mirror ac_asset_query.

    ADR-IMM00-LIST-SCOPE §4(a): if the list is read-all for a persona, opening one
    specific asset must also succeed (else list shows N rows but /assets/<name> 403s).

    - Senior + Auditor (read ptypes) → True (read-all).
    - Internal technician (``_TECHNICIAN_ROLES``) READ → **True** (read-all, D1).
      Placed BEFORE the vendor branch (matches ac_asset_query precedence:
      internal-kiêm-vendor → read-all). Write still deferred to DocPerm (False).
    - Vendor Engineer → isolation GIỮ NGUYÊN (D2): only assets they are
      responsible_technician for; block ANY ptype on foreign assets (IDOR).
    """
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    if roles & _TECHNICIAN_ROLES:
        if ptype == "read":
            return True                               # D1: KTV NỘI BỘ → read-all
        # technicians cannot mutate AC Asset directly — let DocPerm decide.
        return False
    if _VENDOR_ROLE in roles:
        # Vendor: only assets they are responsible for. Block ANY ptype on
        # other assets, including read (IDOR). Isolation BẤT BIẾN (D2).
        return _scope_check_assigned(doc, user, "responsible_technician")
    # Other roles → DocPerm chain decides (return True to defer, Frappe still
    # applies DocPerm role/permission rules).
    return True


def incident_report_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    if _VENDOR_ROLE in roles:
        # Vendor sees only incidents on assets they are responsible for.
        # 2026-05-28 fix: field is `asset`, not `asset_ref`.
        asset_name = doc.get("asset")
        if not asset_name:
            return False
        tech = frappe.db.get_value("AC Asset", asset_name, "responsible_technician")
        return tech == user
    if roles & _TECHNICIAN_ROLES:
        return _scope_check_assigned(doc, user, "reported_by", "assigned_to")
    return True


def asset_repair_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    if _VENDOR_ROLE in roles or (roles & _TECHNICIAN_ROLES):
        return _scope_check_assigned(doc, user, "assigned_to")
    return True


def pm_work_order_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    if _VENDOR_ROLE in roles or (roles & _TECHNICIAN_ROLES):
        return _scope_check_assigned(doc, user, "assigned_to", "supervisor")
    return True


def asset_commissioning_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    if _VENDOR_ROLE in roles:
        return _scope_check_assigned(doc, user, "vendor_engineer_name", "owner")
    return True


# ─── AC Mobile Device Token — row-level self-scope (EPIC-D / D7) ───────────────
#
# Token push FCM là DỮ LIỆU CÁ NHÂN của 1 user (device đăng ký để nhận thông báo).
# Bất kỳ user nào CHỈ được thấy / thao tác token CỦA CHÍNH MÌNH — KHÔNG đọc/sửa
# token user khác (chống enumerate device người khác, IDOR). Khác pattern vendor
# (scope theo asset-assignment): đây là self-scope thuần theo field `user`.
#
# Senior/admin (ops/support) read-all để chẩn đoán; Auditor read-all (NĐ98 trail).
# Field định danh chủ = `user` (DocType D1, ac_mobile_device_token.json).

def ac_mobile_device_token_query(user: str | None = None) -> str:
    """permission_query_conditions cho AC Mobile Device Token list/search (D7 self-scope).

    Row-scope:
    - Senior (Super Admin + module Managers + System Manager) + Auditor → read-all
      (``""``) cho ops/chẩn đoán + audit trail NĐ98.
    - Mọi user khác → CHỈ token của chính mình (``user == session.user``). ``_esc``
      (frappe.db.escape) giữ literal an toàn → KHÔNG mở SQLi.
    """
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles) or _AUDITOR_ROLE in roles:
        return ""                                       # ops/audit → read-all
    safe = _esc(user)
    return f"(`tabAC Mobile Device Token`.user = '{safe}')"


def ac_mobile_device_token_has_permission(doc, ptype: str = "read", user: str | None = None, **_kw) -> bool:
    """has_permission (detail/IDOR gate) cho AC Mobile Device Token (D7 self-scope).

    - Senior + Auditor (read ptypes) → True (ops/chẩn đoán + audit NĐ98).
    - Mọi user khác → CHỈ token của chính mình (``doc.user == session.user``);
      token user khác bị chặn MỌI ptype (kể cả read) — chống IDOR enumerate device.
    """
    user = user or frappe.session.user
    roles = _user_roles(user)
    if _is_senior(roles):
        return True
    if _AUDITOR_ROLE in roles and ptype in ("read", "print", "email", "export"):
        return True
    # Self-scope: chỉ chủ token. `doc` có thể là dict (Frappe truyền) hoặc Document.
    owner = doc.get("user") if hasattr(doc, "get") else getattr(doc, "user", None)
    return owner == user


# ─── P1-E2 — IMM Asset Inspection: trưởng khoa chỉ đọc phiếu của khoa mình (OQ-E2-06) ───

def imm_asset_inspection_query(user: str | None = None) -> str:
    """permission_query_conditions cho ``IMM Asset Inspection``.

    Inspection Manager/User, Radiation Safety Officer, Auditor, quản trị ⇒ đọc toàn bộ.
    Người khác (trưởng khoa lâm sàng — DocPerm đọc qua role của Role Profile) ⇒ chỉ phiếu
    của các khoa họ là ``AC Department.dept_head``; không là trưởng khoa nào ⇒ không thấy.
    """
    from assetcore.services.inspection import department_scope  # noqa: PLC0415

    depts = department_scope(user)
    if depts is None:
        return ""
    if not depts:
        return "1=0"
    vals = ", ".join(f"'{_esc(d)}'" for d in depts)
    return f"(`tabIMM Asset Inspection`.department in ({vals}))"


def imm_asset_inspection_has_permission(doc, ptype: str = "read", user: str | None = None,
                                        **_kw) -> bool:
    """has_permission (IDOR gate) — cùng phạm vi khoa với ``imm_asset_inspection_query``."""
    from assetcore.services.inspection import department_scope  # noqa: PLC0415

    depts = department_scope(user)
    if depts is None:
        return True
    dept = doc.get("department") if hasattr(doc, "get") else getattr(doc, "department", None)
    return bool(dept and dept in depts)


# ─── P1-E6b — IMM Placed Equipment Agreement: Vendor Engineer chỉ đọc hợp đồng NCC mình ───

def placed_agreement_query(user: str | None = None) -> str:
    """permission_query_conditions cho ``IMM Placed Equipment Agreement`` (BR-03-25)."""
    from assetcore.services.imm03_placed import vendor_supplier_scope  # noqa: PLC0415

    suppliers = vendor_supplier_scope(user)
    if suppliers is None:
        return ""
    if not suppliers:
        return "1=0"
    vals = ", ".join(f"'{_esc(s)}'" for s in suppliers)
    return f"(`tabIMM Placed Equipment Agreement`.supplier in ({vals}))"


def placed_agreement_has_permission(doc, ptype: str = "read", user: str | None = None,
                                    **_kw) -> bool:
    """has_permission (IDOR gate) — cùng phạm vi NCC với ``placed_agreement_query``."""
    from assetcore.services.imm03_placed import vendor_supplier_scope  # noqa: PLC0415

    suppliers = vendor_supplier_scope(user)
    if suppliers is None:
        return True
    supplier = doc.get("supplier") if hasattr(doc, "get") else getattr(doc, "supplier", None)
    return bool(supplier and supplier in suppliers)


# ─── P1-E8 — IMM Recall Asset Action: trưởng khoa theo khoa, vendor theo tài sản được giao ───

def imm_recall_asset_action_query(user: str | None = None) -> str:
    """permission_query_conditions cho ``IMM Recall Asset Action`` (OQ-E8-03, 04 §P1-E8.1).

    Recall Manager, Auditor, quản trị, kỹ sư (Recall User không làm trưởng khoa) ⇒ toàn bộ.
    Trưởng khoa (``AC Department.dept_head``) ⇒ chỉ dòng của khoa mình. Vendor Engineer ⇒
    chỉ dòng của tài sản được giao qua phiếu PM/CM (cô lập nhà cung cấp).
    """
    from assetcore.services.recall import action_scope  # noqa: PLC0415

    scope = action_scope(user)
    if scope is None:
        return ""
    field, values = scope
    if not values:
        return "1=0"
    vals = ", ".join(f"'{_esc(v)}'" for v in values)
    return f"(`tabIMM Recall Asset Action`.`{field}` in ({vals}))"


def imm_recall_asset_action_has_permission(doc, ptype: str = "read", user: str | None = None,
                                           **_kw) -> bool:
    """has_permission (IDOR gate) — cùng phạm vi với ``imm_recall_asset_action_query``."""
    from assetcore.services.recall import action_scope  # noqa: PLC0415

    scope = action_scope(user)
    if scope is None:
        return True
    field, values = scope
    val = doc.get(field) if hasattr(doc, "get") else getattr(doc, field, None)
    # SEC: bản ghi đã có ⇒ đọc phạm vi từ DB, không tin giá trị trên object đang sửa.
    name = doc.get("name") if hasattr(doc, "get") else getattr(doc, "name", None)
    if name and frappe.db.exists("IMM Recall Asset Action", name):
        val = frappe.db.get_value("IMM Recall Asset Action", name, field)
    return bool(val and val in values)


# ─── P1-E4 — Asset Decommission: trưởng khoa chỉ thấy hồ sơ của khoa mình (04 §G-E4-08) ───

def asset_decommission_query(user: str | None = None) -> str:
    """permission_query_conditions cho ``Asset Decommission`` (cùng cơ chế E3/E8)."""
    from assetcore.services.imm14_disposal import department_scope  # noqa: PLC0415

    depts = department_scope(user)
    if depts is None:
        return ""
    vals = ", ".join(f"'{_esc(d)}'" for d in depts)
    return f"(`tabAsset Decommission`.department in ({vals}))"


def asset_decommission_has_permission(doc, ptype: str = "read", user: str | None = None,
                                      **_kw) -> bool:
    """has_permission (IDOR gate) — cùng phạm vi khoa với ``asset_decommission_query``."""
    from assetcore.services.imm14_disposal import department_scope  # noqa: PLC0415

    depts = department_scope(user)
    if depts is None:
        return True
    dept = doc.get("department") if hasattr(doc, "get") else getattr(doc, "department", None)
    # SEC: hồ sơ đã có ⇒ đọc khoa từ DB, không tin giá trị trên object đang sửa.
    name = doc.get("name") if hasattr(doc, "get") else getattr(doc, "name", None)
    if name and frappe.db.exists("Asset Decommission", name):
        dept = frappe.db.get_value("Asset Decommission", name, "department")
    return bool(dept and dept in depts)
