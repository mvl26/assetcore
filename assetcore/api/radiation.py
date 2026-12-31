# Copyright (c) 2026, AssetCore Team
"""API nhân viên bức xạ, liều kế (IMM-06). Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §3."""
from __future__ import annotations

import frappe

from assetcore.services import radiation as svc
from assetcore.services.shared import rbac
from assetcore.utils.api_handler import handle, parse_json


@frappe.whitelist()
def list_workers(include_left: int = 0) -> dict:
    """Nhân viên bức xạ, người cần xử lý đứng trước."""
    rbac.require("radiation.read")
    return handle(svc.list_workers, include_left)


@frappe.whitelist()
def get_worker(name: str) -> dict:
    """Hồ sơ một người kèm liều từng quý."""
    rbac.require("radiation.read")
    return handle(svc.get_worker, name)


@frappe.whitelist(methods=["POST"])
def save_worker(payload: str = "") -> dict:
    """Thêm hoặc sửa hồ sơ."""
    rbac.require("radiation.write")
    return handle(svc.save_worker, parse_json(payload, default={}))


@frappe.whitelist(methods=["POST"])
def record_dose(name: str, year: int, quarter: int, dose_msv: float, reading_date: str = "") -> dict:
    """Ghi liều một quý."""
    rbac.require("radiation.write")
    return handle(svc.record_dose, name, year, quarter, dose_msv, reading_date)
