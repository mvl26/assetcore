# Copyright (c) 2026, AssetCore Team
"""P1-E1 / NT-12 — điểm EM, chương trình IPM và resolver chu kỳ PM (docs/imm-08 §P1-E1).

Tiêu chí nghiệm thu COO §2.8 AC-E1-01…04 + BR-08-21…34 → TC-IMM08-E1-01…18
(07_Testing_QA §P1-E1.B). TC-IMM08-E1-15 (không còn mặc định cứng 180/365) là guard
tĩnh ở ``tests/guards/test_pm_interval_single_resolver.py``.

Run: bench --site <site> run-tests --module assetcore.tests.imm08.test_em_scoring
"""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, nowdate, now_datetime

from assetcore.services import em_scoring as em
from assetcore.services import imm08
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers._asset_cleanup import purge_assets_created_after
from assetcore.tests._helpers.device_model import (
    ensure_category,
    make_asset_of_model,
    make_device_model,
)

_CAT = "_TestCatE1EM"
_CAT_PLAIN = "_TestCatE1EMPlain"
_PREFIX = "_Test EM Model"
_PM_USER = "_test_em_pm_user@example.com"
_PM_MANAGER = "_test_em_pm_manager@example.com"
_MODULE_START = None


def setUpModule():  # noqa: N802
    global _MODULE_START
    frappe.set_user("Administrator")
    _MODULE_START = now_datetime()


def tearDownModule():  # noqa: N802
    frappe.set_user("Administrator")
    purge_assets_created_after(_MODULE_START)
    frappe.db.sql("DELETE FROM `tabAsset Repair` WHERE name LIKE %s", ("_TEST-E1-RP-%",))
    models = frappe.get_all("IMM Device Model", {"model_name": ["like", f"{_PREFIX}%"]}, pluck="name")
    if models:
        frappe.db.sql("DELETE FROM `tabIMM EM Scoring` WHERE device_model IN %s", (tuple(models),))
    for name in models:
        frappe.delete_doc("IMM Device Model", name, force=True, ignore_permissions=True)
    frappe.db.commit()


# ─── Fixture helpers ─────────────────────────────────────────────────────────

def _uniq(label: str) -> str:
    return f"{_PREFIX} {label} {frappe.generate_hash(length=6)}"


def _ensure_user(email: str, roles: list[str]) -> str:
    if not frappe.db.exists("User", email):
        user = frappe.get_doc({
            "doctype": "User", "email": email, "first_name": email.split("@")[0],
            "send_welcome_email": 0, "enabled": 1, "user_type": "System User",
        })
        user.insert(ignore_permissions=True)
    user = frappe.get_doc("User", email)
    have = {r.role for r in user.roles}
    for role in roles + ["AssetCore System User"]:
        if role not in have and frappe.db.exists("Role", role):
            user.append("roles", {"role": role})
    user.save(ignore_permissions=True)
    return email


def _ensure_template(cat: str) -> str:
    det = f"PMCT-{cat}-Semi-Annual"
    if frappe.db.exists("PM Checklist Template", det):
        return det
    return imm08.create_template({
        "template_name": "_Test EM Template",
        "asset_category": cat,
        "pm_type": "Semi-Annual",
        "checklist_items": [
            {"description": "_Test EM item", "measurement_type": "Pass/Fail", "is_critical": 1},
        ],
    })["name"]


def _scores(function: int, risk: int, maint: int, history: int) -> dict:
    return {
        "function_score": str(function),
        "risk_score": str(risk),
        "maintenance_score": str(maint),
        "history_factor": str(history),
    }


def _approved_scoring(model: str, function=9, risk=4, maint=4, history=0, **extra) -> str:
    res = em.create_em_scoring({"device_model": model, **_scores(function, risk, maint, history), **extra})
    em.submit_em_scoring(res["name"])
    em.approve_em_scoring(res["name"])
    return res["name"]


# ─── Unit: compute_em (BR-08-21/22/23) ───────────────────────────────────────

class TestComputeEm(FrappeTestCase):
    """TC-IMM08-E1-01, -02, -05, -17 — hàm thuần, không đụng DB."""

    def test_tc01_ac_e1_01_em17_in_program_6_months(self):
        out = em.compute_em(_scores(9, 4, 4, 0))
        self.assertEqual(out, {"em_number": 17, "in_ipm_program": 1, "suggested_ipm_months": 6})

    def test_tc02_ac_e1_02_em19_four_months(self):
        out = em.compute_em(_scores(10, 5, 4, 0))
        self.assertEqual(out["em_number"], 19)
        self.assertEqual(out["suggested_ipm_months"], 4)

    def test_tc03_ac_e1_03_em2_not_in_program(self):
        out = em.compute_em(_scores(2, 1, 1, -2))
        self.assertEqual(out["em_number"], 2)
        self.assertEqual(out["in_ipm_program"], 0)

    def test_tc05_boundaries(self):
        cases = [
            # (scores, em, in_program, suggested)
            ((5, 3, 3, 0), 11, 0, 0),
            ((6, 3, 3, 0), 12, 1, 12),
            ((8, 3, 3, 0), 14, 1, 12),
            ((7, 3, 4, 0), 14, 1, 6),
            ((9, 3, 3, 0), 15, 1, 6),
            ((10, 5, 3, 0), 18, 1, 6),
            ((10, 5, 3, 1), 19, 1, 4),
        ]
        for scores, em_no, in_prog, months in cases:
            with self.subTest(scores=scores):
                out = em.compute_em(_scores(*scores))
                self.assertEqual(
                    (out["em_number"], out["in_ipm_program"], out["suggested_ipm_months"]),
                    (em_no, in_prog, months))

    def test_tc17_four_months_is_122_days_tri_annual(self):
        self.assertEqual(imm08.months_to_days(4), 122)
        self.assertEqual(imm08.months_to_days(6), 183)
        self.assertEqual(imm08.months_to_days(12), 365)
        self.assertEqual(imm08.pm_type_for_interval(122), "Tri-Annual")
        self.assertEqual(imm08.pm_type_for_interval(90), "Quarterly")
        self.assertEqual(imm08.pm_type_for_interval(183), "Semi-Annual")
        self.assertEqual(imm08.pm_type_for_interval(365), "Annual")
        opts = frappe.get_meta("PM Schedule").get_field("pm_type").options.split("\n")
        self.assertIn("Tri-Annual", opts)


# ─── Integration: scoring workflow ───────────────────────────────────────────

class TestEmScoringWorkflow(FrappeTestCase):
    """TC-IMM08-E1-04, -06, -07, -08, -10, -13, -14."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT_PLAIN)
        self.model = make_device_model(_uniq("wf"), self.cat, byt_class="B")

    def tearDown(self):
        frappe.set_user("Administrator")

    def test_create_computes_server_side(self):
        """AC-E1-01: lưu chấm điểm → server tính em_number/in_ipm/suggested."""
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0),
                                    "em_number": 99})
        doc = frappe.get_doc("IMM EM Scoring", res["name"])
        self.assertEqual((doc.em_number, doc.in_ipm_program, doc.suggested_ipm_months), (17, 1, 6))
        self.assertEqual(doc.approved_ipm_months, 6)
        self.assertEqual(doc.workflow_state, "Draft")

    def test_tc04_ac_e1_04_longer_cycle_needs_reason(self):
        """AC-E1-04: duyệt 12 khi đề xuất 6, không lý do → chặn; có lý do → lưu được."""
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        with self.assertRaises((ServiceError, frappe.ValidationError)):
            em.update_em_scoring(res["name"], {"approved_ipm_months": 12})
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", res["name"], "approved_ipm_months"), 6)
        em.update_em_scoring(res["name"], {"approved_ipm_months": 12,
                                           "deviation_reason": "Nhà sản xuất khuyến cáo 12 tháng"})
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", res["name"], "approved_ipm_months"), 12)

    def test_tc06_new_approval_supersedes_old(self):
        first = _approved_scoring(self.model)
        second = _approved_scoring(self.model, history=1)
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", first, "workflow_state"), "Superseded")
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", first, "superseded_by"), second)
        self.assertEqual(
            frappe.db.count("IMM EM Scoring", {"device_model": self.model, "workflow_state": "Approved"}), 1)
        self.assertEqual(em.latest_approved(self.model)["name"], second)

    def test_tc07_approved_and_superseded_cannot_be_deleted(self):
        first = _approved_scoring(self.model)
        second = _approved_scoring(self.model, history=1)
        for name in (first, second):
            with self.subTest(name=name):
                with self.assertRaises(frappe.ValidationError):
                    frappe.delete_doc("IMM EM Scoring", name, ignore_permissions=True)
                self.assertTrue(frappe.db.exists("IMM EM Scoring", name))

    def test_tc08_approval_updates_assets_of_model(self):
        a1 = make_asset_of_model(self.model, self.cat, "_Test EM Asset 1")
        a2 = make_asset_of_model(self.model, self.cat, "_Test EM Asset 2")
        _approved_scoring(self.model)  # EM 17
        for a in (a1, a2):
            self.assertEqual(frappe.db.get_value("AC Asset", a, "em_number"), 17)
            self.assertEqual(frappe.db.get_value("AC Asset", a, "in_ipm_program"), 1)
        a3 = make_asset_of_model(self.model, self.cat, "_Test EM Asset 3")
        self.assertEqual(frappe.db.get_value("AC Asset", a3, "em_number"), 17)
        for f in ("em_number", "in_ipm_program"):
            df = frappe.get_meta("AC Asset").get_field(f)
            self.assertEqual(int(df.read_only or 0), 1, f)

    def test_tc10_low_em_for_class_d_warns_not_blocks(self):
        model_d = make_device_model(_uniq("D-low"), self.cat, byt_class="D")
        res = em.create_em_scoring({"device_model": model_d, **_scores(5, 3, 3, 0)})  # EM 11
        em.submit_em_scoring(res["name"])
        out = em.approve_em_scoring(res["name"])
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", res["name"], "workflow_state"), "Approved")
        self.assertTrue(out["warnings"])
        self.assertEqual(out["warnings"][0]["code"], "IMM08-EM-LOW-FOR-CLASS")

    def test_tc13_transitions_run_with_domain_roles(self):
        """TC-IMM08-E1-13 (D2): PM User gửi duyệt; PM Manager duyệt/trả lại; PM User không duyệt được."""
        _ensure_user(_PM_USER, ["PM User"])
        _ensure_user(_PM_MANAGER, ["PM Manager"])

        frappe.set_user(_PM_USER)
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        with self.assertRaises((ServiceError, frappe.PermissionError, frappe.ValidationError)):
            em.approve_em_scoring(res["name"])

        frappe.set_user(_PM_MANAGER)
        em.return_em_scoring(res["name"], "Bổ sung căn cứ điểm bảo trì")
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", res["name"], "workflow_state"), "Draft")

        frappe.set_user(_PM_USER)
        em.submit_em_scoring(res["name"])
        frappe.set_user(_PM_MANAGER)
        out = em.approve_em_scoring(res["name"])
        self.assertEqual(out["workflow_state"], "Approved")
        doc = frappe.get_doc("IMM EM Scoring", res["name"])
        self.assertEqual(doc.approved_by, _PM_MANAGER)
        self.assertEqual(str(doc.valid_until), str(add_months(doc.approved_on, 12)))

    def test_tc13b_return_requires_reason(self):
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        with self.assertRaises(ServiceError):
            em.return_em_scoring(res["name"], "")

    def test_sec_return_by_unauthorized_leaves_no_reason(self):
        """SEC — PM User không có quyền «Trả lại» ⇒ bị chặn VÀ không để lại return_reason."""
        _ensure_user(_PM_USER, ["PM User"])
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        frappe.set_user(_PM_USER)
        with self.assertRaises(ServiceError):
            em.return_em_scoring(res["name"], "Ghi đè lý do trái phép")
        frappe.set_user("Administrator")
        self.assertFalse(frappe.db.get_value("IMM EM Scoring", res["name"], "return_reason"))

    def test_sec_approved_scoring_locks_model_and_stamp(self):
        """SEC — bản đã duyệt: đổi device_model / valid_until qua doc.save đều bị chặn."""
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        em.approve_em_scoring(res["name"])
        other = make_device_model(_uniq("lk"), self.cat, byt_class="B")
        for field, value in (("device_model", other), ("valid_until", "2099-01-01")):
            doc = frappe.get_doc("IMM EM Scoring", res["name"])
            doc.set(field, value)
            with self.assertRaises(frappe.ValidationError):
                doc.save()

    def test_tc14_each_transition_audited_and_chain_valid(self):
        from assetcore.utils.lifecycle import verify_audit_chain

        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        name = res["name"]

        def _count():
            return frappe.db.count("IMM Audit Trail", {"ref_doctype": "IMM EM Scoring", "ref_name": name})

        base = _count()
        em.submit_em_scoring(name)
        self.assertEqual(_count(), base + 1)
        em.return_em_scoring(name, "Xem lại điểm rủi ro")
        self.assertEqual(_count(), base + 2)
        em.submit_em_scoring(name)
        em.approve_em_scoring(name)
        self.assertEqual(_count(), base + 4)
        row = frappe.get_all("IMM Audit Trail", {"ref_doctype": "IMM EM Scoring", "ref_name": name},
                             ["from_status", "to_status", "asset"], order_by="creation desc", limit=1)[0]
        self.assertEqual((row.from_status, row.to_status), ("Pending Approval", "Approved"))
        self.assertFalse(row.asset)
        self.assertTrue(verify_audit_chain("")["valid"])

    def test_get_em_scoring_exposes_allowed_actions(self):
        res = em.create_em_scoring({"device_model": self.model, **_scores(9, 4, 4, 0)})
        data = em.get_em_scoring(res["name"])
        self.assertIn("Gửi duyệt", [a["action"] for a in data["allowed_actions"]])
        self.assertEqual(data["em_number"], 17)
        # người chấm hiển thị bằng TÊN (không phải slug email); chưa duyệt ⇒ None
        self.assertEqual(data["scored_by_name"], frappe.utils.get_fullname("Administrator"))
        self.assertIsNone(data["approved_by_name"])


# ─── Integration: resolver + PM generation (BR-08-25/30/31) ──────────────────

class TestPmIntervalResolver(FrappeTestCase):
    """TC-IMM08-E1-03, -09, -16, -18."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT, default_pm_required=0, default_pm_interval_days=0)
        _ensure_template(self.cat)

    def tearDown(self):
        frappe.db.set_value("AC Asset Category", self.cat, {"default_pm_interval_days": 0})

    def test_tc09_min_of_candidates(self):
        model = make_device_model(_uniq("res-min"), self.cat, pm_interval_days=365)
        _approved_scoring(model)  # 6 tháng → 183 ngày
        frappe.db.set_value("AC Asset Category", self.cat, "default_pm_interval_days", 180)
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 1")
        detail = imm08.resolve_pm_interval_detail(asset)
        self.assertEqual(detail["interval_days"], 180)
        self.assertEqual(detail["source"], "category")
        self.assertEqual(detail["candidates"]["em"], 183)

    def test_tc09_only_em(self):
        model = make_device_model(_uniq("res-em"), self.cat)
        name = _approved_scoring(model)
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 2")
        self.assertEqual(imm08.resolve_pm_interval(asset), 183)
        frappe.db.set_value("IMM EM Scoring", name, "approved_ipm_months", 0)
        detail = imm08.resolve_pm_interval_detail(asset)
        self.assertEqual(detail["interval_days"], 183)  # rơi về suggested_ipm_months
        self.assertEqual(detail["source"], "em")

    def test_tc18_manufacturer_wins_and_asset_value_is_own(self):
        model = make_device_model(_uniq("res-mfr"), self.cat, manufacturer_pm_interval_days=90,
                                  pm_interval_days=200)
        _approved_scoring(model)  # 183
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 3", pm_interval_days=200)
        detail = imm08.resolve_pm_interval_detail(asset)
        self.assertEqual(detail["interval_days"], 90)
        self.assertEqual(detail["source"], "manufacturer")
        frappe.db.set_value("IMM Device Model", model, "pm_interval_days", 30)
        doc = frappe.get_doc("AC Asset", asset)
        doc.save(ignore_permissions=True)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "pm_interval_days"), 200)

    def test_tc16_no_em_still_generates_with_warning(self):
        model = make_device_model(_uniq("res-noem"), self.cat, is_pm_required=1, pm_interval_days=180)
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 4", is_pm_required=1)
        detail = imm08.resolve_pm_interval_detail(asset)
        self.assertTrue(detail["em_missing"])
        self.assertIn("Chưa chấm điểm EM", detail["warning"])
        self.assertFalse(detail["skip"])
        scheds = frappe.get_all("PM Schedule", {"asset_ref": asset}, ["pm_interval_days", "pm_type"])
        self.assertEqual(len(scheds), 1)
        self.assertEqual(scheds[0].pm_interval_days, 180)

    def test_tc03_not_in_program_no_schedule_on_any_path(self):
        """AC-E1-03: EM 2 đã duyệt → không sinh PM Schedule ở cả 3 đường."""
        model = make_device_model(_uniq("res-low"), self.cat, is_pm_required=1, pm_interval_days=180)
        _approved_scoring(model, function=2, risk=1, maint=1, history=-2)
        self.assertIsNone(imm08.resolve_pm_interval(make_asset_of_model(
            model, self.cat, "_Test EM Res 5a")))

        # Đường 1 — tạo tài sản is_pm_required=1.
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 5", is_pm_required=1)
        self.assertEqual(frappe.db.count("PM Schedule", {"asset_ref": asset}), 0)
        self.assertEqual(frappe.db.get_value("AC Asset", asset, "in_ipm_program"), 0)

        # Đường 2 — hook nghiệm thu.
        fake = frappe._dict(final_asset=asset, name="_TEST-E1-COMM", commissioning_date=nowdate())
        self.assertIsNone(imm08.create_pm_schedule_from_commissioning(fake))
        self.assertEqual(frappe.db.count("PM Schedule", {"asset_ref": asset}), 0)

        # Đường 3 — áp template danh mục.
        out = imm08.apply_template_to_category_assets(_ensure_template(self.cat))
        self.assertEqual(frappe.db.count("PM Schedule", {"asset_ref": asset}), 0)
        self.assertGreaterEqual(out["skipped_not_in_ipm"], 1)

        # API tạo lịch tay cũng bị chặn (BR-08-30).
        with self.assertRaises(ServiceError):
            imm08.create_schedule({"asset_ref": asset, "pm_type": "Annual",
                                   "checklist_template": _ensure_template(self.cat)})

    def test_approval_recomputes_open_schedule_and_audits(self):
        """BR-08-31/34: duyệt EM làm đổi chu kỳ PM Schedule đang mở + audit trên PM Schedule."""
        model = make_device_model(_uniq("res-recalc"), self.cat, is_pm_required=1, pm_interval_days=365)
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 6", is_pm_required=1)
        sched = frappe.get_all("PM Schedule", {"asset_ref": asset}, ["name", "pm_interval_days"])[0]
        self.assertEqual(sched.pm_interval_days, 365)
        res = em.create_em_scoring({"device_model": model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        out = em.approve_em_scoring(res["name"])
        self.assertEqual(out["pm_schedules_updated"], 1)
        self.assertEqual(frappe.db.get_value("PM Schedule", sched.name, "pm_interval_days"), 183)
        audit = frappe.get_all("IMM Audit Trail",
                               {"ref_doctype": "PM Schedule", "ref_name": sched.name, "asset": asset},
                               ["from_status", "to_status"], order_by="creation desc", limit=1)
        self.assertEqual((audit[0].from_status, audit[0].to_status), ("365", "183"))

    def test_preview_endpoint_shape(self):
        model = make_device_model(_uniq("res-prev"), self.cat)
        asset = make_asset_of_model(model, self.cat, "_Test EM Res 7")
        out = em.get_pm_interval_preview(asset)
        for key in ("interval_days", "source", "candidates", "em_missing", "warning", "skip"):
            self.assertIn(key, out)


# ─── Scheduler jobs (BR-08-32/33) ────────────────────────────────────────────

class TestEmSchedulers(FrappeTestCase):
    """TC-IMM08-E1-11, -12."""

    def setUp(self):
        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT_PLAIN)

    def _repair(self, asset: str, months_ago: int) -> str:
        name = f"_TEST-E1-RP-{frappe.generate_hash(length=8)}"
        frappe.db.sql(
            "INSERT INTO `tabAsset Repair` (name, asset_ref, open_datetime, repair_type, docstatus,"
            " creation, modified, owner, modified_by) VALUES (%s, %s, %s, 'Corrective', 0,"
            " NOW(), NOW(), 'Administrator', 'Administrator')",
            (name, asset, add_months(now_datetime(), -months_ago)),
        )
        return name

    def test_tc11_monthly_history_suggestion_creates_one_draft(self):
        model = make_device_model(_uniq("hist"), self.cat)
        current = _approved_scoring(model, history=-2)
        assets = [make_asset_of_model(model, self.cat, f"_Test EM Hist {i}") for i in range(3)]
        for i in range(6):
            self._repair(assets[i % 3], months_ago=i + 1)   # 6 phiếu / 3 máy / 30 tháng
        recall_repair = self._repair(assets[0], months_ago=2)  # phiếu từ thu hồi — không đếm
        self._repair(assets[1], months_ago=40)                 # ngoài cửa sổ 30 tháng

        with patch.object(em, "_non_failure_repair_names", return_value={recall_repair}):
            out = em.suggest_history_factor()
            drafts = frappe.get_all("IMM EM Scoring",
                                    {"device_model": model, "workflow_state": "Draft"},
                                    ["name", "history_factor", "history_source", "function_score"])
            self.assertEqual(len(drafts), 1)
            self.assertEqual(int(drafts[0].history_factor), 0)   # 2 lần/máy/30 th → 15 th/lần
            self.assertEqual(drafts[0].history_source, "Gợi ý tự động")
            self.assertEqual(drafts[0].function_score, "9")
            self.assertIn(model, out["models_drafted"])
            self.assertEqual(frappe.db.get_value("IMM EM Scoring", current, "workflow_state"), "Approved")

            em.suggest_history_factor()
            self.assertEqual(
                frappe.db.count("IMM EM Scoring", {"device_model": model, "workflow_state": "Draft"}), 1)

    def test_history_factor_from_interval(self):
        # số lần hỏng / máy / 30 tháng → khoảng TB giữa 2 lần hỏng = 30 / số lần
        cases = [(0, -2), (0.5, -2), (1, -1), (2, 0), (3, 0), (4, 1), (5, 2), (6, 2)]
        for per_device, expected in cases:
            with self.subTest(per_device=per_device):
                self.assertEqual(em.history_factor_from_rate(per_device), expected)

    def test_tc12_expiry_notice_30_days_not_31(self):
        m30 = make_device_model(_uniq("exp30"), self.cat)
        m31 = make_device_model(_uniq("exp31"), self.cat)
        s30 = _approved_scoring(m30)
        s31 = _approved_scoring(m31)
        frappe.db.set_value("IMM EM Scoring", s30, "valid_until", add_days(nowdate(), 30))
        frappe.db.set_value("IMM EM Scoring", s31, "valid_until", add_days(nowdate(), 31))
        out = em.notify_expiring(30)
        self.assertIn(s30, out["notified"])
        self.assertNotIn(s31, out["notified"])

    def test_scheduler_jobs_wired(self):
        hooks = frappe.get_hooks("scheduler_events")
        self.assertIn("assetcore.services.em_scoring.suggest_history_factor", hooks.get("monthly", []))
        self.assertIn("assetcore.services.em_scoring.notify_expiring", hooks.get("daily", []))


class TestIpmProgramReport(FrappeTestCase):
    """COO §2.7 — báo cáo chương trình IPM theo điểm EM."""

    def test_report_row_has_deviation(self):
        frappe.set_user("Administrator")
        cat = ensure_category(_CAT_PLAIN)
        model = make_device_model(_uniq("rep"), cat)
        res = em.create_em_scoring({"device_model": model, **_scores(9, 4, 4, 0)})
        em.submit_em_scoring(res["name"])
        em.update_em_scoring(res["name"], {"approved_ipm_months": 12, "deviation_reason": "Theo NSX"})
        em.approve_em_scoring(res["name"])
        data = em.get_ipm_program_report({"device_model": model})
        row = next(r for r in data["rows"] if r["device_model"] == model)
        self.assertEqual((row["em_number"], row["in_ipm_program"], row["suggested_ipm_months"],
                          row["approved_ipm_months"], row["deviation_months"]), (17, 1, 6, 12, 6))


class TestLowEmInspectionWarning(FrappeTestCase):
    """#30 (QT5, BR-08-26): EM < 12 cũng cảnh báo khi model thuộc danh mục phải kiểm định E2.

    Dữ liệu tạo trong từng test ⇒ rollback per-test (regulation + model không lọt ra site).
    """

    def setUp(self):
        from assetcore.tests._helpers import inspection_fixtures as fx

        frappe.set_user("Administrator")
        self.cat = ensure_category(_CAT)
        self.reg = fx.make_regulation("EM")

    def _doc(self, model: str, em_number: int, cls: str = "B") -> frappe._dict:
        return frappe._dict(device_model=model, em_number=em_number, byt_device_class=cls)

    def _codes(self, model: str, em_number: int, cls: str = "B") -> list[str]:
        return [w["code"] for w in em.low_em_warnings(self._doc(model, em_number, cls))]

    def test_class_b_on_inspection_list_warns_below_12_only(self):
        model = make_device_model(_uniq("B-insp"), self.cat, byt_class="B",
                                  inspection_regulation=self.reg)
        self.assertEqual(self._codes(model, 11), ["IMM08-EM-LOW-FOR-INSPECTION"])
        self.assertEqual(self._codes(model, 12), [])
        msg = em.low_em_warnings(self._doc(model, 11))[0]["message"]
        self.assertIn("kiểm định", msg)
        self.assertIn("11", msg)
        # C10: thông báo nêu TÊN model, không nêu mã bản ghi.
        self.assertIn(frappe.db.get_value("IMM Device Model", model, "model_name"), msg)
        self.assertNotIn(model, msg)

    def test_not_on_inspection_list_class_b_no_warning(self):
        model = make_device_model(_uniq("B-plain"), self.cat, byt_class="B")
        self.assertEqual(self._codes(model, 5), [])

    def test_class_d_on_inspection_list_gets_both_warnings(self):
        model = make_device_model(_uniq("D-insp"), self.cat, byt_class="D",
                                  inspection_regulation=self.reg)
        self.assertEqual(self._codes(model, 11, "D"),
                         ["IMM08-EM-LOW-FOR-CLASS", "IMM08-EM-LOW-FOR-INSPECTION"])

    def test_expired_regulation_does_not_warn(self):
        model = make_device_model(_uniq("B-expired"), self.cat, byt_class="B",
                                  inspection_regulation=self.reg)
        frappe.db.set_value("IMM Inspection Regulation", self.reg, "effective_to",
                            add_days(nowdate(), -1))
        self.assertEqual(self._codes(model, 11), [])

    def test_approval_returns_inspection_warning_without_blocking(self):
        model = make_device_model(_uniq("B-approve"), self.cat, byt_class="B",
                                  inspection_regulation=self.reg)
        res = em.create_em_scoring({"device_model": model, **_scores(5, 3, 3, 0)})  # EM 11
        em.submit_em_scoring(res["name"])
        out = em.approve_em_scoring(res["name"])
        self.assertEqual(frappe.db.get_value("IMM EM Scoring", res["name"], "workflow_state"),
                         "Approved")
        self.assertIn("IMM08-EM-LOW-FOR-INSPECTION", [w["code"] for w in out["warnings"]])
