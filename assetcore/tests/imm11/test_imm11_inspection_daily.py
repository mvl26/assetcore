# Copyright (c) 2026, AssetCore Team
"""IMM-11 P1-E2 — scheduler ``daily_check``: sinh kế hoạch, nhắc 60/30/7, digest lộ trình."""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import inspection as svc
from assetcore.tests._helpers import inspection_fixtures as fx


def tearDownModule() -> None:  # noqa: N802
    assets = frappe.get_all("AC Asset", filters={"asset_name": ("like", f"{fx.PREFIX}%")},
                            pluck="name")
    fx.purge_e2(assets)
    frappe.db.commit()


def _notes(user: str, asset: str) -> list[str]:
    return frappe.get_all("Notification Log", filters={"for_user": user, "document_name": asset},
                          pluck="subject")


class TestInspectionDaily(FrappeTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        fx.ensure_fields()

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.users: list[str] = []
        self.reg = fx.make_regulation("D")
        self.model = fx.make_model(self.reg)
        self.org = fx.make_supplier()

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        fx.drop_users(self.users)

    def _user(self, tag: str, roles: list[str]) -> str:
        u = fx.make_user(tag, roles)
        self.users.append(u)
        return u

    def test_reminder_on_30_day_offset_to_inspection_user_and_dept_head(self) -> None:
        """BR-11-33 — nhắc mốc 30 ngày (2027-12-02 là thứ Năm) tới Inspection User + trưởng khoa."""
        iu = self._user("iu", ["Inspection User"])
        head = self._user("head", ["Corrective Manager"])
        dept = fx.make_department(head)
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01", department=dept)
        frappe.cache().delete_keys("insp_remind:")
        svc.daily_check(today="2027-12-02")
        for u in (iu, head):
            subjects = _notes(u, asset)
            self.assertTrue(any("còn 30 ngày" in s for s in subjects), (u, subjects))
        # chạy lại cùng ngày không gửi trùng
        before = len(_notes(iu, asset))
        svc.daily_check(today="2027-12-02")
        self.assertEqual(len(_notes(iu, asset)), before)

    def test_no_reminder_on_other_days(self) -> None:
        iu = self._user("iu2", ["Inspection User"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        svc.daily_check(today="2027-12-03")
        self.assertFalse(_notes(iu, asset))

    def test_overdue_day_notifies_manager(self) -> None:
        mgr = self._user("mgr", ["Inspection Manager"])
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        frappe.cache().delete_keys("insp_remind:")
        svc.daily_check(today="2028-01-01")
        self.assertTrue(any("Quá hạn kiểm định" in s for s in _notes(mgr, asset)))

    def test_plans_first_inspection_when_not_inspected(self) -> None:
        """BR-11-34 — chưa kiểm định ⇒ sinh phiếu Planned Lần đầu (idempotent)."""
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        svc.daily_check(today="2027-06-01")
        svc.daily_check(today="2027-06-02")
        rows = frappe.get_all(fx.DT_INSP, filters={"asset": asset, "docstatus": 0},
                              fields=["inspection_type", "workflow_state", "auto_generated"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].inspection_type, "Lần đầu")
        self.assertEqual(rows[0].auto_generated, 1)

    def test_plans_periodic_at_lead_days_before_expiry(self) -> None:
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01")
        valid_until = frappe.utils.add_months(frappe.utils.nowdate(), 12)
        name = fx.performed(asset, self.reg, result="Đạt", org=self.org,
                            inspection_date=frappe.utils.nowdate(), valid_until=valid_until)
        svc.transition_inspection(name, "Xác nhận")
        svc.daily_check(today=frappe.utils.add_days(valid_until, -61))
        self.assertFalse(frappe.db.exists(fx.DT_INSP, {"asset": asset, "docstatus": 0}))
        svc.daily_check(today=frappe.utils.add_days(valid_until, -60))
        self.assertEqual(frappe.db.get_value(fx.DT_INSP, {"asset": asset, "docstatus": 0},
                                             "inspection_type"), "Định kỳ")
        # quá hạn ⇒ khoá, nguồn khoá là phiếu Định kỳ đang mở
        svc.daily_check(today=frappe.utils.add_days(valid_until, 1))
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
                         "Out of Service")

    def test_error_on_one_asset_does_not_stop_run(self) -> None:
        a1 = fx.make_asset(self.model, commissioning_date="2026-03-01")
        a2 = fx.make_asset(self.model, commissioning_date="2026-03-01")
        orig = svc.refresh_asset

        def boom(asset, **kw):
            if asset == a1:
                raise RuntimeError("x")
            return orig(asset, **kw)

        svc.refresh_asset = boom
        try:
            stats = svc.daily_check(today="2027-12-15")
        finally:
            svc.refresh_asset = orig
        self.assertGreaterEqual(stats["errors"], 1)
        self.assertEqual(frappe.db.get_value("AC Asset", a2, "inspection_status"),
                         "Chưa kiểm định")

    def test_roadmap_progress_and_digest_window(self) -> None:
        """BR-11-35 — digest chỉ gửi trong cửa sổ lộ trình đọc từ cấu hình."""
        dept = fx.make_department(None)
        fx.make_asset(self.model, commissioning_date="2026-03-01", department=dept)
        prog = svc.get_roadmap_progress(as_of="2027-09-01", department=dept)
        self.assertEqual(prog["total"]["total"], 1)
        self.assertEqual(prog["total"]["remaining"], 1)
        # Báo cáo hiển thị TÊN khoa (không lộ mã AC-DEPT-…); mã vẫn trả để lọc.
        row = prog["by_department"][0]
        self.assertEqual(row["department"], dept)
        self.assertEqual(row["department_name"],
                         frappe.db.get_value("AC Department", dept, "department_name"))
        self.assertEqual(str(prog["deadline"]), "2028-01-01")
        self.assertTrue(svc.monthly_roadmap_digest(today="2027-09-01")["sent"])
        self.assertFalse(svc.monthly_roadmap_digest(today="2028-02-01")["sent"])

    def test_plan_report_and_kpis(self) -> None:
        dept = fx.make_department(None)
        asset = fx.make_asset(self.model, commissioning_date="2026-03-01", department=dept)
        plan = svc.get_inspection_plan(year=2028, department=dept)
        self.assertEqual([r["asset"] for r in plan["items"]], [asset])
        k = svc.get_inspection_kpis()
        self.assertGreaterEqual(k["total"], 1)
        self.assertGreaterEqual(k["not_inspected"], 1)
