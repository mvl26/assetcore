# Copyright (c) 2026, AssetCore Team
"""Fixture dùng chung cho test P1-E4 (IMM-14 xử lý tài sản).

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class).
Hồ sơ bệnh viện, tham số pháp lý và phân cấp thẩm quyền ghi trong savepoint ⇒ tự hoàn.
"""
from __future__ import annotations

import time

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from assetcore.services import imm14, imm14_disposal as disposal
from assetcore.tests._helpers.device_model import ensure_category, make_device_model
from assetcore.tests._helpers.e5_norm import _HP_CACHE, ensure_legal_params, set_profile

DT = "Asset Decommission"
DT_ASSET = "AC Asset"
DT_PROFILE = "IMM Hospital Profile"
DT_RULE = "IMM Disposal Authority Rule"
REASON = "Thiết bị hư hỏng nặng, chi phí sửa vượt ngưỡng, khoa đề nghị xử lý."
FILE = "/private/files/_e4_test.pdf"


def uid() -> str:
    """Hậu tố duy nhất cho tên fixture."""
    return f"{int(time.time() * 1000) % 10_000_000}{frappe.generate_hash(length=4)}"


def insert_asset_bypass_workflow(data: dict) -> str:
    """Insert AC Asset bỏ qua workflow guard (fixture), cho phép lifecycle != Draft."""
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        doc = frappe.get_doc({"doctype": DT_ASSET, **data})
        doc.flags.ignore_mandatory = True
        doc.flags.ignore_links = True
        return doc.insert(ignore_permissions=True).name
    finally:
        frappe.flags.in_install = prev


def add_authority_rule(disposal_type: str, level: str, *, min_oc: float = 0,
                       max_oc: float = 0, min_rv: float = 0, max_rv: float = 0,
                       effective_from: str = "2026-01-01", effective_to: str | None = None,
                       ref: str = "QĐ phân cấp test E4") -> str:
    """Thêm 1 dòng phân cấp vào hồ sơ bệnh viện (bảng con, ghi thẳng)."""
    row = frappe.get_doc({
        "doctype": DT_RULE, "parent": DT_PROFILE, "parenttype": DT_PROFILE,
        "parentfield": "disposal_authority_rules", "disposal_type": disposal_type,
        "min_original_cost": min_oc, "max_original_cost": max_oc, "min_revalued": min_rv,
        "max_revalued": max_rv, "authority_level": level, "legal_reference": ref,
        "effective_from": effective_from, "effective_to": effective_to,
        "idx": 1 + frappe.db.count(DT_RULE, {"parent": DT_PROFILE}),
    })
    row.db_insert()
    return row.name


class DisposalTestBase(FrappeTestCase):
    """Dựng hồ sơ bệnh viện công lập + tham số + phân cấp; mỗi test trong savepoint."""

    PUBLIC = True

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self._sp = f"e4_{frappe.generate_hash(length=8)}"
        frappe.db.savepoint(self._sp)
        ensure_legal_params()
        set_profile(public=self.PUBLIC)
        frappe.db.delete(DT_RULE, {"parent": DT_PROFILE})
        for t in disposal.DISPOSAL_TYPES:
            add_authority_rule(t, disposal.AUTH_UNIT_HEAD, max_oc=500_000_000)
            add_authority_rule(t, disposal.AUTH_SUPERIOR, min_oc=500_000_000)

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point=self._sp)
        frappe.cache.delete_value(_HP_CACHE)
        frappe.flags.e4_enforce_trash_guard = False

    # ── master ──────────────────────────────────────────────────────────────
    def asset(self, *, lifecycle: str = "Active", risk: str = "Medium",
              gross: float = 200_000_000, useful_life: int = 5,
              commissioned_years_ago: int = 8, radiation: bool = False,
              stores_patient_data: bool = False) -> str:
        """AC Asset test (bỏ workflow). ``radiation`` ⇒ gắn model bức xạ."""
        data = {"asset_name": f"_E4 Máy {uid()}", "lifecycle_status": lifecycle,
                "risk_classification": risk, "gross_purchase_amount": gross,
                "accumulated_depreciation": gross * 0.9,
                "current_book_value": gross * 0.1, "useful_life_years": useful_life,
                "commissioning_date": add_days(nowdate(), -365 * commissioned_years_ago)}
        if radiation or stores_patient_data:
            data["device_model"] = self.model(radiation=radiation,
                                              stores_patient_data=stores_patient_data)
        return insert_asset_bypass_workflow(data)

    def model(self, *, radiation: bool = False, stores_patient_data: bool = False) -> str:
        cat = ensure_category("_E4 Thiết bị test")
        return make_device_model(f"_E4 Model {uid()}", cat, byt_class="B",
                                 is_radiation_device=int(radiation),
                                 stores_patient_data=int(stores_patient_data))

    def record(self, asset: str, *, disposal_type: str = disposal.TYPE_LIQUIDATION,
               dossier_no: str = "", **kw) -> str:
        """Hồ sơ Draft qua service (đường thật)."""
        return imm14.create_decommission(
            asset=asset, disposal_type=disposal_type, decommission_reason=REASON,
            responsible="Administrator", dossier_no=dossier_no, **kw)["name"]

    def go(self, name: str, action: str, **values) -> dict:
        return disposal.transition_decommission(name, action, values or None)

    def state(self, name: str) -> str:
        return frappe.db.get_value(DT, name, "workflow_state")

    def asset_status(self, asset: str) -> str:
        return frappe.db.get_value(DT_ASSET, asset, "lifecycle_status")

    # ── đi nhanh tới từng bước (tài sản công, không bức xạ) ───────────────────
    def to_committee(self, name: str) -> None:
        self.go(name, "send_assessment")
        # Chi phí sửa = 50% nguyên giá ⇒ luôn vượt ngưỡng 30% (NĐ 186/2025 Đ28) dù nguyên giá lớn.
        asset = frappe.db.get_value(DT, name, "asset")
        gross = frappe.db.get_value(DT_ASSET, asset, "gross_purchase_amount") or 0
        self.go(name, "submit_committee", liquidation_form=disposal.FORM_DISMANTLE,
                liquidation_ground=disposal.GROUND_REPAIR,
                estimated_repair_cost=max(100_000_000, gross * 0.5))

    def to_proposal(self, name: str, *, dossier_complete_date: str | None = None) -> None:
        self.to_committee(name)
        self.go(name, "submit_proposal", committee_minutes_file=FILE, proposal_file=FILE,
                dossier_complete_date=dossier_complete_date or nowdate())

    def to_decided(self, name: str, *, outcome: str = disposal.OUTCOME_APPROVED) -> None:
        self.to_proposal(name)
        self.go(name, "record_decision", decision_no="QĐ-01/E4", decision_date=nowdate(),
                decision_file=FILE, decision_outcome=outcome)

    def execution_values(self) -> dict:
        return {"execution_done_date": nowdate(), "decontaminated": 1,
                "decontamination_note": "Khử khuẩn bề mặt", "patient_data_sanitized": 1,
                "sanitization_note": "Xoá ổ cứng"}

    def to_executed(self, name: str) -> None:
        self.to_decided(name)
        self.go(name, "start_execution")
        self.go(name, "confirm_executed", **self.execution_values())

    def make_user(self, roles: list[str]) -> str:
        email = f"_e4_{uid()}@assetcore.test"
        u = frappe.get_doc({"doctype": "User", "email": email, "first_name": "E4",
                            "send_welcome_email": 0, "user_type": "System User"})
        u.insert(ignore_permissions=True)
        u.add_roles(*roles)
        from assetcore.services.shared import rbac  # noqa: PLC0415
        rbac.invalidate_capabilities(email)
        return email
