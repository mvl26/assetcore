# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test phân hệ Kiểm định (IMM-11, P1-E2).

Tạo regulation/model/khoa/nhà cung cấp/tài sản/user TẠM có tiền tố ``_TST-E2`` và dọn
sạch bằng ``purge_e2``. Không phụ thuộc fixture ``TT05-D5-*`` (test đặt ``effective_to``
cho regulation của chính mình, không đụng dữ liệu cấu hình thật).
"""
from __future__ import annotations

import time
import uuid

import frappe

from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.tests._helpers.device_model import classification_fields

PREFIX = "_TST-E2"
RULE_REF = "TT 05/2022/TT-BYT Đ8 sửa đổi bởi TT 24/2026/TT-BYT"
REG_REF = "TT 05/2022/TT-BYT Đ5, sửa bởi TT 24/2026/TT-BYT"
DT_INSP = "IMM Asset Inspection"
DT_REG = "IMM Inspection Regulation"
BASE_ROLE = "AssetCore System User"


def uid() -> str:
    return uuid.uuid4().hex[:8]


def ensure_fields() -> None:
    """Trường kiểm định là field chuẩn (ac_asset.json) — chỉ xác nhận site đã migrate."""
    assert frappe.get_meta("AC Asset").has_field("inspection_status"), "chưa bench migrate"
    assert frappe.get_meta("IMM Device Model").has_field("inspection_regulation"), "chưa migrate"


def make_regulation(tag: str, *, regime: str = "TTBYT (TT05)", cycle_months: int | None = None,
                    required_after_major_repair: int = 1, rules: list[dict] | None = None,
                    effective_from: str = "2026-07-01") -> str:
    code = f"{PREFIX}-{tag}-{uid()}"
    doc = frappe.get_doc({
        "doctype": DT_REG, "code": code, "device_type_name": f"Máy thở test {code}",
        "regime": regime, "legal_reference": REG_REF, "effective_from": effective_from,
        "cycle_months": cycle_months, "cycle_source": "QĐ test" if cycle_months else None,
        "required_after_major_repair": required_after_major_repair,
        "deadline_rule": rules if rules is not None else [
            {"purchased_from": "2027-07-01", "deadline_type": "Trước khi đưa vào sử dụng",
             "legal_reference": RULE_REF},
            {"purchased_to": "2027-06-30", "deadline_type": "Trước ngày cố định",
             "fixed_deadline": "2028-01-01", "legal_reference": RULE_REF},
        ],
    })
    doc.insert(ignore_permissions=True)
    return doc.name


def _category() -> str:
    cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatE2"}, "name")
    if cat:
        return cat
    return frappe.get_doc({"doctype": "AC Asset Category",
                           "category_name": "_TestCatE2"}).insert(ignore_permissions=True).name


def make_model(regulation: str | None) -> str:
    doc = frappe.get_doc({
        "doctype": "IMM Device Model", "naming_series": "IMM-MDL-.YYYY.-.####",
        "model_name": f"{PREFIX} Model {uid()}", "manufacturer": "Mfr E2",
        "asset_category": _category(), **classification_fields("C"),
    })
    if regulation:
        doc.inspection_regulation = regulation
    doc.insert(ignore_permissions=True)
    return doc.name


def make_department(head: str | None = None) -> str:
    code = f"{PREFIX}-D{uid()}"
    return frappe.get_doc({
        "doctype": "AC Department", "department_name": f"Khoa test {code}",
        "department_code": code, "is_active": 1, "dept_head": head,
    }).insert(ignore_permissions=True).name


def make_supplier() -> str:
    return frappe.get_doc({
        "doctype": "AC Supplier", "naming_series": "AC-SUP-.YYYY.-.####",
        "supplier_name": f"{PREFIX} Tổ chức kiểm định {uid()}",
        "supplier_group": "Service Provider", "vendor_type": "Service",
    }).insert(ignore_permissions=True).name


def make_asset(model: str | None, *, commissioning_date: str | None,
               lifecycle_status: str = "Active", department: str | None = None) -> str:
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        return frappe.get_doc({
            "doctype": "AC Asset", "asset_name": f"{PREFIX} Máy thở {uid()}",
            "asset_category": _category(), "device_model": model,
            "manufacturer_sn": f"SN-E2-{int(time.time() * 1000) % 10_000_000}-{uid()}",
            "lifecycle_status": lifecycle_status, "commissioning_date": commissioning_date,
            "department": department,
        }).insert(ignore_permissions=True).name
    finally:
        frappe.flags.in_install = prev


def make_user(tag: str, roles: list[str]) -> str:
    email = f"_tst_e2_{tag}_{uid()}@assetcore.test"
    doc = frappe.get_doc({
        "doctype": "User", "email": email, "first_name": f"E2 {tag}", "enabled": 1,
        "user_type": "System User", "send_welcome_email": 0,
        "roles": [{"role": r} for r in dict.fromkeys([BASE_ROLE, *roles])],
    })
    doc.flags.ignore_permissions = True
    doc.insert()
    frappe.clear_cache(user=email)
    return email


def drop_users(emails: list[str]) -> None:
    for e in emails:
        frappe.db.delete("Has Role", {"parent": e})
        frappe.db.delete("Notification Log", {"for_user": e})
        frappe.db.delete("User", {"name": e})


def purge_e2(assets: list[str]) -> None:
    """Xoá phiếu kiểm định/phiếu sửa/khoá/tài sản/model/regulation tạm của test."""
    for a in assets:
        for name in frappe.get_all(DT_INSP, filters={"asset": a}, pluck="name"):
            frappe.db.delete("IMM Inspection Finding", {"parent": name})
            frappe.db.delete(DT_INSP, {"name": name})
        frappe.db.delete("IMM Audit Trail", {"asset": a})
        purge_asset(a)
    for m in frappe.get_all("IMM Device Model", filters={"model_name": ("like", f"{PREFIX}%")},
                            pluck="name"):
        if not frappe.db.exists("AC Asset", {"device_model": m}):
            frappe.db.delete("IMM Device Model", {"name": m})
    for r in frappe.get_all(DT_REG, filters={"code": ("like", f"{PREFIX}%")}, pluck="name"):
        frappe.db.delete("IMM Inspection Deadline Rule", {"parent": r})
        frappe.db.delete(DT_REG, {"name": r})
    for d in frappe.get_all("AC Department", filters={"department_code": ("like", f"{PREFIX}%")},
                            pluck="name"):
        if not frappe.db.exists("AC Asset", {"department": d}):
            frappe.db.delete("AC Department", {"name": d})


def performed(asset: str, regulation: str, *, result: str, org: str, inspection_date: str,
              valid_until: str | None = None, cert: bool = True,
              inspection_type: str = "Định kỳ", findings: list[dict] | None = None) -> str:
    """Phiếu đang ở ``Performed`` (đi qua workflow thật) — sẵn sàng ``Xác nhận``."""
    from frappe.model.workflow import apply_workflow

    doc = frappe.get_doc({
        "doctype": DT_INSP, "asset": asset, "regulation": regulation,
        "inspection_type": inspection_type, "workflow_state": "Planned",
    }).insert(ignore_permissions=True)
    doc.inspection_org = org
    doc.planned_date = inspection_date
    doc.save(ignore_permissions=True)
    apply_workflow(doc.as_dict(), "Đặt lịch")
    doc.reload()
    doc.update({"result": result, "inspection_date": inspection_date,
                "org_registration_no": "ĐK-01", "valid_until": valid_until,
                "certificate_no": "GCN-001" if cert else None,
                "certificate_file": "/files/gcn-test.pdf" if cert else None})
    for f in findings or []:
        doc.append("findings", f)
    doc.save(ignore_permissions=True)
    apply_workflow(doc.as_dict(), "Nhập kết quả")
    return doc.name
