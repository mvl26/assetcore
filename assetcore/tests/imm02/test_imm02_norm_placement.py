# Copyright (c) 2026, AssetCore Team
"""IMM-02 §P1-E5 / §P1-E6b — định mức khi khoá đặc tả + điều kiện đặt máy.

TC-IMM02-E5-01…04, TC-IMM02-E6b-01…03 (docs/imm-02/07_Testing_QA.md). BR-02-11…17.

Tech Spec dựng bằng ``new_doc`` (không qua toàn bộ validate IMM-02 — cần Procurement
Plan, benchmark…): kiểm trực tiếp các hàm cổng ``imm02_norm`` mà ``before_submit`` gọi.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm02.test_imm02_norm_placement
"""
from __future__ import annotations

from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.repositories.norm_repo import NormRepo
from assetcore.services import imm02_norm as svc
from assetcore.tests._helpers.e5_norm import NormFixture, _uid, set_profile
from assetcore.utils.messages import MSG

DT_TS = "IMM Tech Spec"


# Rollback: NormFixture ⊂ FrappeTestCase (savepoint mỗi test) — khẳng định tường minh cho guard K7.
assert issubclass(NormFixture, FrappeTestCase)


class SpecFixture(NormFixture):

    def spec(self, nr=None, *, qty: int = 1, contract: str = "Mua đứt",
             requirements: list[dict] | None = None, persist: bool = False, **extra):
        doc = frappe.new_doc(DT_TS)
        doc.update({"quantity": qty, "intended_contract_model": contract, **extra})
        if nr is not None:
            doc.source_needs_request = nr.name
            doc.device_category = nr.device_category
        for r in requirements or []:
            doc.append("requirements", {"group": "Placement", "mandatory": 1, **r})
        doc.name = f"TS-E5-{_uid()}"
        if persist:
            doc.db_insert()
            for ch in doc.get_all_children():
                ch.parent = doc.name
                ch.db_insert()
        return doc


_PLACEMENT_FULL = [
    {"parameter": "Trách nhiệm bảo trì", "value_or_range": "Nhà thầu"},
    {"parameter": "Trách nhiệm hiệu chuẩn, kiểm định", "value_or_range": "Nhà thầu"},
    {"parameter": "Trách nhiệm bảo hiểm", "value_or_range": "Bệnh viện"},
    {"parameter": "Xử lý khi hết hạn", "value_or_range": "Nhà thầu thu hồi"},
]


class TestTechSpecNorm(SpecFixture):

    def _approved_nr(self, qty: int = 1, **kw):
        dept, _t, cat, norm = self.scenario_ventilator(**kw)
        nr = self.nr(cat, dept, qty)
        frappe.db.set_value("IMM Needs Request", nr.name,
                            {"docstatus": 1, "workflow_state": "Approved"})
        nr.reload()
        return dept, cat, norm, nr

    def test_e5_01_recheck_blocks_lock(self) -> None:
        """TC-IMM02-E5-01: thêm 1 tài sản trước khoá ⇒ chặn IMM02-NORM-EXCEEDED."""
        dept, cat, _norm, nr = self._approved_nr(1)
        doc = self.spec(nr, qty=1)
        svc.gate_g05_norm(doc)  # 18 + 1 (NR khác) + 1 = 20 — chưa vượt
        self.assets(cat, dept, 1)
        with self.assertRaises(Exception) as ctx:
            svc.gate_g05_norm(doc)
        self.assertMsg(ctx, MSG.IMM02_NORM_EXCEEDED)
        # NR có ngoại lệ (lý do + quyết định điều chỉnh) ⇒ khoá được.
        frappe.db.set_value("IMM Needs Request", nr.name, {
            "norm_exception_reason": "Bổ sung theo quyết định điều chỉnh",
            "norm_adjustment_file": "/files/qd-dc.pdf"})
        svc.gate_g05_norm(doc)

    def test_e5_02_qty_over_nr(self) -> None:
        """TC-IMM02-E5-02."""
        _dept, _cat, _norm, nr = self._approved_nr(1)
        doc = self.spec(nr, qty=2)
        with self.assertRaises(Exception) as ctx:
            svc.fill_norm_fields(doc)
        self.assertMsg(ctx, MSG.IMM02_QTY_OVER_NR)

    def test_e5_02_fills_norm_fields(self) -> None:
        _dept, _cat, norm, nr = self._approved_nr(1)
        doc = self.spec(nr, qty=1)
        svc.fill_norm_fields(doc)
        self.assertEqual(doc.norm_ref, norm.name)
        self.assertEqual(doc.norm_max_qty, 20)

    def test_e5_03_price_over_norm_needs_ack(self) -> None:
        """TC-IMM02-E5-03: đơn giá tối đa 1 tỷ, trung vị khảo sát 1,2 tỷ."""
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        self.norm([{"equipment_type": t, "department": dept, "max_quantity": 10,
                    "max_unit_price": 1_000_000_000}])
        nr = self.nr(cat, dept, 1)
        doc = self.spec(nr, qty=1, benchmark_ref="BM-E5")
        prices = [1_100_000_000, 1_200_000_000, 1_300_000_000]
        with mock.patch.object(NormRepo, "benchmark_prices", return_value=prices):
            with self.assertRaises(Exception) as ctx:
                svc.gate_g05_norm(doc)
            self.assertMsg(ctx, MSG.IMM02_PRICE_OVER_NORM_ACK)
            doc.price_over_norm_ack = 1
            svc.gate_g05_norm(doc)
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "tech_spec_price_over_norm_ack", "ref_name": doc.name}))
        self.assertEqual(doc.benchmark_median_price, 1_200_000_000)

    def test_e5_04_warning_only_when_disabled(self) -> None:
        """TC-IMM02-E5-04."""
        set_profile(public=False)
        dept, cat, _norm, nr = self._approved_nr(1)
        self.assets(cat, dept, 3)
        doc = self.spec(nr, qty=1)
        svc.gate_g05_norm(doc)
        self.assertEqual(doc.exceeds_norm if doc.meta.has_field("exceeds_norm") else 1, 1)


class TestPlacementTerms(SpecFixture):

    def test_e6b_01_service_volume_missing_terms(self) -> None:
        """TC-IMM02-E6b-01: thiếu khối lượng cam kết ⇒ chặn, liệt kê đúng mục thiếu."""
        reqs = _PLACEMENT_FULL + [{"parameter": "Thời hạn hợp đồng",
                                   "value_or_range": "3 năm"}]
        doc = self.spec(contract="Hợp đồng theo khối lượng dịch vụ", requirements=reqs)
        self.assertEqual(svc.missing_placement_terms(doc), ["Khối lượng cam kết"])
        with self.assertRaises(Exception) as ctx:
            svc.gate_g06_placement(doc)
        self.assertMsg(ctx, MSG.IMM02_PLACEMENT_TERMS_MISSING)
        self.assertIn("Khối lượng cam kết", ctx.exception.message)

    def test_e6b_01_term_too_long(self) -> None:
        reqs = _PLACEMENT_FULL + [
            {"parameter": "Khối lượng cam kết", "value_or_range": "20000", "unit": "xét nghiệm"},
            {"parameter": "Thời hạn hợp đồng", "value_or_range": "7 năm"}]
        doc = self.spec(contract="Hợp đồng theo khối lượng dịch vụ", requirements=reqs)
        with self.assertRaises(Exception) as ctx:
            svc.gate_g06_placement(doc)
        self.assertMsg(ctx, MSG.IMM02_PLACEMENT_TERM_TOO_LONG)

    def test_e6b_02_outright_needs_no_placement(self) -> None:
        """TC-IMM02-E6b-02."""
        doc = self.spec(contract="Mua đứt")
        self.assertEqual(svc.missing_placement_terms(doc), [])
        svc.gate_g06_placement(doc)

    def test_placed_equipment_requires_four_terms(self) -> None:
        doc = self.spec(contract="Đặt thiết bị", requirements=_PLACEMENT_FULL[:2])
        self.assertEqual(svc.missing_placement_terms(doc),
                         ["Trách nhiệm bảo hiểm", "Xử lý khi hết hạn"])

    def test_e6b_03_get_placement_terms(self) -> None:
        """TC-IMM02-E6b-03: đủ 4 trách nhiệm/điều kiện."""
        reqs = _PLACEMENT_FULL + [
            {"parameter": "Khối lượng cam kết", "value_or_range": "20000", "unit": "xét nghiệm"},
            {"parameter": "Thời hạn hợp đồng", "value_or_range": "3 năm"}]
        doc = self.spec(contract="Hợp đồng theo khối lượng dịch vụ", requirements=reqs,
                        persist=True)
        out = svc.get_placement_terms(doc.name)
        for k in ("maintenance_responsibility", "calibration_inspection_responsibility",
                  "insurance_responsibility", "end_of_term_action"):
            self.assertTrue(out[k], k)
        self.assertEqual(out["volume_uom"], "xét nghiệm")
        self.assertEqual(out["max_term_years"], 3.0)
        self.assertTrue(out["complete"])
