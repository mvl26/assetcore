# Copyright (c) 2026, AssetCore Team
"""IMM-01 §P1-E5 — tiêu chuẩn định mức TT 10/2026/TT-BYT (TC-IMM01-E5-01…13).

Nguồn: docs/imm-01/07_Testing_QA.md §P1-E5.B; BR-01-12…24.

Mỗi test chạy trong savepoint riêng (``FrappeTestCase`` chỉ rollback cuối class).

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm01.test_imm01_norm
"""
from __future__ import annotations

import json
import os
from unittest import mock

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_years, nowdate

from assetcore.repositories.norm_repo import NormRepo
from assetcore.services import imm01_norm as svc
from assetcore.services.shared import ServiceError
from assetcore.tests._helpers.e5_norm import DT_NORM, NormFixture, set_profile
from assetcore.tests._helpers.paths import DOCTYPE_DIR, FIXTURES_DIR
from assetcore.utils.messages import MSG


# ═════════════════════════════════════════════════════════════════════════════
# TC-01 / 02 / 10 — đếm + chặn duyệt (COO §6.8 tiêu chí 1)
# ═════════════════════════════════════════════════════════════════════════════

class TestNormEvaluation(NormFixture):

    def test_tc01_exceeds_counts(self) -> None:
        """TC-IMM01-E5-01: 18 hiện có + 1 đang mua + xin 2 > 20 ⇒ vượt."""
        dept, _t, cat, norm = self.scenario_ventilator()
        nr = self.nr(cat, dept, 2)
        self.assertEqual(nr.current_qty, 18)
        self.assertEqual(nr.in_procurement_qty, 1)
        self.assertEqual(nr.remaining_norm, 1)
        self.assertEqual(nr.exceeds_norm, 1)
        self.assertEqual(nr.norm_ref, norm.name)
        self.assertEqual(nr.norm_max_qty, 20)

    def test_tc01_within_norm(self) -> None:
        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 1)
        self.assertEqual(nr.exceeds_norm, 0)

    def test_tc02_final_approval_requires_reason_and_file(self) -> None:
        """TC-IMM01-E5-02: thiếu lý do HOẶC thiếu quyết định ⇒ chặn; đủ cả hai ⇒ qua."""
        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 2)
        for reason, f in (("", None), ("Bổ sung cho ca bệnh tăng", None),
                          ("", "/files/qd-dieu-chinh.pdf")):
            nr.norm_exception_reason, nr.norm_adjustment_file = reason, f
            with self.assertRaises(ServiceError) as ctx:
                svc.gate_g06_norm(nr)
            self.assertMsg(ctx, MSG.IMM01_NORM_EXCEEDED)
            self.assertIn("TT 10/2026", ctx.exception.message)
        nr.norm_exception_reason = "Bổ sung cho ca bệnh tăng"
        nr.norm_adjustment_file = "/files/qd-dieu-chinh.pdf"
        svc.gate_g06_norm(nr)  # không raise
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "event_type": "needs_request_norm_exception", "ref_name": nr.name}))

    def test_tc02_gate_wired_into_needs_validate(self) -> None:
        """Cổng G06 nối vào ``imm01._check_workflow_gates`` ở state Approved."""
        from assetcore.services import imm01

        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 2)
        nr.workflow_state = svc.NR_FINAL_APPROVAL_STATE
        with mock.patch.object(svc, "gate_g06_norm") as gate:
            try:
                imm01._check_workflow_gates(nr)
            except Exception:  # noqa: BLE001 — cổng khác (G01…) không thuộc phạm vi
                pass
        gate.assert_called_once()

    def test_tc10_recheck_at_approval(self) -> None:
        """TC-IMM01-E5-10: lưu lúc chưa vượt; thêm tài sản; duyệt cuối tính lại và chặn."""
        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 1)
        self.assertEqual(nr.exceeds_norm, 0)
        self.assets(cat, dept, 1)
        svc.validate_norm_on_needs_request(nr)
        self.assertEqual(nr.exceeds_norm, 1)
        with self.assertRaises(ServiceError) as ctx:
            svc.gate_g06_norm(nr)
        self.assertMsg(ctx, MSG.IMM01_NORM_EXCEEDED)

    def test_in_procurement_from_decision_minus_minted(self) -> None:
        """BR-01-14 (a): Decision đã submit — số lượng trừ tài sản đã mint."""
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        fake_pd = frappe._dict(name="PD-E5-X", spec_ref="TS-E5-X", quantity=3)
        spec = {"TS-E5-X": frappe._dict(source_needs_request="NR-E5-X", device_model_ref=None,
                                        device_category=cat, quantity=3)}
        minted = {"PD-E5-X": [frappe._dict(device_model=None, asset_category=cat)]}
        with mock.patch.object(NormRepo, "submitted_decisions", return_value=[fake_pd]), \
                mock.patch.object(NormRepo, "decision_items", return_value=[]), \
                mock.patch.object(NormRepo, "specs", return_value=spec), \
                mock.patch.object(NormRepo, "nr_departments", return_value={"NR-E5-X": dept}), \
                mock.patch.object(NormRepo, "minted_assets_by_decision", return_value=minted):
            self.assertEqual(svc.count_in_procurement(t, dept), 2)
            self.assertEqual(svc.count_in_procurement(t, "khoa-khac"), 0)

    def test_approved_nr_in_decision_not_double_counted(self) -> None:
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        self.norm([{"equipment_type": t, "department": dept, "max_quantity": 50}])
        nr = self.nr(cat, dept, 2, approved=True)
        self.assertEqual(svc.count_in_procurement(t, dept), 2)
        with mock.patch.object(NormRepo, "nrs_in_decisions", return_value={nr.name}):
            self.assertEqual(svc.count_in_procurement(t, dept), 0)
        self.assertEqual(svc.count_in_procurement(t, dept, exclude_nr=nr.name), 0)

    def test_decommissioned_asset_not_counted(self) -> None:
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        a = self.assets(cat, dept, 2)
        frappe.db.set_value("AC Asset", a[0], "lifecycle_status", "Decommissioned")
        self.assertEqual(svc.count_current(t, dept), 1)
        self.assertEqual(svc.count_current(t), 1)

    def test_tc04_ownership_rules(self) -> None:
        """TC-IMM01-E5-04: máy đặt không tính, máy tài trợ vẫn tính (AC Asset.ownership — E6b)."""
        from assetcore.services.imm03_placed import OWNERSHIP_THIRD_PARTY

        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        base = svc.count_current(t, dept)
        self.assets(cat, dept, 2, ownership=OWNERSHIP_THIRD_PARTY)
        self.assets(cat, dept, 1, ownership=svc.OWNERSHIP_HOSPITAL, acquisition_type="Tài trợ")
        self.assertEqual(svc.count_current(t, dept), base + 1)

    def test_tc07_department_and_hospital_lines(self) -> None:
        """TC-IMM01-E5-07: dòng khoa còn 3, dòng toàn viện còn 1, xin 2 ⇒ vượt, dòng toàn viện."""
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        other = self.dept("Nội")
        self.assets(cat, dept, 2)
        self.assets(cat, other, 3)
        norm = self.norm([
            {"equipment_type": t, "department": dept, "max_quantity": 5},
            {"equipment_type": t, "department": None, "max_quantity": 6},
        ])
        nr = self.nr(cat, dept, 2)
        self.assertEqual(nr.exceeds_norm, 1)
        hosp = [ln for ln in norm.lines if not ln.department][0]
        self.assertEqual(nr.norm_line, hosp.name)
        self.assertEqual(nr.remaining_norm, 1)

    def test_non_norm_request_type_skipped(self) -> None:
        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 5, request_type="Upgrade")
        self.assertFalse(nr.exceeds_norm)
        self.assertIsNone(nr.norm_ref)


# ═════════════════════════════════════════════════════════════════════════════
# TC-03 / 08 — chưa có định mức; chế độ chỉ cảnh báo
# ═════════════════════════════════════════════════════════════════════════════

class TestNormMissing(NormFixture):

    def test_tc03_missing_norm_blocks(self) -> None:
        """TC-IMM01-E5-03 (COO §6.8 tiêu chí 2)."""
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        with self.assertRaises(ServiceError) as ctx:
            self.nr(cat, dept, 1)
        self.assertMsg(ctx, MSG.IMM01_NORM_MISSING)
        self.assertIn("Chưa có tiêu chuẩn định mức cho chủng loại này theo TT 10/2026",
                      ctx.exception.message)

    def test_missing_equipment_type_blocks(self) -> None:
        dept = self.dept()
        cat = self.category(None)
        with self.assertRaises(ServiceError) as ctx:
            self.nr(cat, dept, 1)
        self.assertMsg(ctx, MSG.IMM01_EQUIPMENT_TYPE_REQUIRED)

    def test_tc08_warning_only_when_disabled(self) -> None:
        """TC-IMM01-E5-08: ``norm_check_enabled = 0`` ⇒ lưu được, có cảnh báo."""
        set_profile(public=False)
        dept, t = self.dept(), self.etype()
        cat = self.category(t)
        nr = self.nr(cat, dept, 1)
        self.assertTrue(nr.name)
        res = svc.evaluate_for_request(needs_request=nr.name)
        self.assertFalse(res["check_enabled"])
        self.assertEqual(res["message_code"], MSG.IMM01_NORM_MISSING_WARNING)
        self.assertIn("TT 10/2026", res["message"])

    def test_tc08_exceeded_warning_does_not_block_approval(self) -> None:
        set_profile(public=False)
        dept, _t, cat, _n = self.scenario_ventilator()
        nr = self.nr(cat, dept, 3)
        self.assertEqual(nr.exceeds_norm, 1)
        svc.gate_g06_norm(nr)  # chỉ cảnh báo

    def test_profile_default_follows_public_flag(self) -> None:
        from assetcore.services import hospital_profile

        set_profile(public=True, enabled=None)
        self.assertTrue(hospital_profile.norm_check_enabled())
        set_profile(public=False, enabled=None)
        self.assertFalse(hospital_profile.norm_check_enabled())


# ═════════════════════════════════════════════════════════════════════════════
# TC-05 / 06 / 12 / 13 — vòng đời quyết định định mức
# ═════════════════════════════════════════════════════════════════════════════

class TestNormLifecycle(NormFixture):

    def test_tc05_issue_supersedes_overlapping(self) -> None:
        """TC-IMM01-E5-05: bản mới Issued ⇒ bản cũ trùng dòng + hiệu lực chồng ⇒ Superseded."""
        dept, t = self.dept(), self.etype()
        old = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 10}],
                        valid_from=add_days(nowdate(), -100))
        new = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 12}])
        old.reload()
        self.assertEqual(old.workflow_state, "Superseded")
        self.assertEqual(old.superseded_by, new.name)
        self.assertEqual(new.workflow_state, "Issued")

    def test_tc05_non_overlapping_kept(self) -> None:
        dept, t = self.dept(), self.etype()
        old = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 10}],
                        valid_from=add_years(nowdate(), -5), valid_to=add_years(nowdate(), -4))
        self.norm([{"equipment_type": t, "department": dept, "max_quantity": 12}])
        old.reload()
        self.assertEqual(old.workflow_state, "Issued")

    def test_tc05_duplicate_line_in_same_norm_blocked(self) -> None:
        dept, t = self.dept(), self.etype()
        with self.assertRaises(ServiceError) as ctx:
            self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1},
                       {"equipment_type": t, "department": dept, "max_quantity": 2}],
                      state="Draft")
        self.assertMsg(ctx, MSG.IMM01_NORM_OVERLAP)

    def test_tc06_issue_requires_decision_file(self) -> None:
        """TC-IMM01-E5-06 (a): thiếu ``decision_file`` ⇒ không ban hành được."""
        dept, t = self.dept(), self.etype()
        doc = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                        state="Pending Approval", decision_file=None)
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_norm(doc.name, svc.NormAction.ISSUE)
        self.assertMsg(ctx, MSG.IMM01_NORM_DECISION_REQUIRED)
        with self.assertRaises(ServiceError):
            apply_workflow(frappe.get_doc(DT_NORM, doc.name), svc.NormAction.ISSUE)

    def test_tc06_publish_requires_publication_url(self) -> None:
        """TC-IMM01-E5-06 (b): công khai thiếu ``publication_url`` ⇒ chặn."""
        dept, t = self.dept(), self.etype()
        doc = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}])
        doc.published_on = nowdate()
        doc.save(ignore_permissions=True)
        with self.assertRaises(ServiceError) as ctx:
            apply_workflow(frappe.get_doc(DT_NORM, doc.name), svc.NormAction.PUBLISH)
        self.assertMsg(ctx, MSG.IMM01_NORM_PUBLICATION_REQUIRED)

    def test_default_validity_from_legal_parameter(self) -> None:
        dept, t = self.dept(), self.etype()
        doc = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                        state="Draft", valid_from="2027-01-01")
        self.assertEqual(str(doc.valid_to), "2029-12-31")

    def test_tc12_incomplete_profile_blocks(self) -> None:
        """TC-IMM01-E5-12 (BR-01-24)."""
        set_profile(public=True, complete=False)
        dept, t = self.dept(), self.etype()
        with self.assertRaises(ServiceError) as ctx:
            self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                      state="Draft")
        self.assertMsg(ctx, MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)

    def test_tc13_every_transition_audited(self) -> None:
        """TC-IMM01-E5-13: Gửi duyệt / Trả lại / Ban hành / Công khai / Hết hiệu lực."""
        dept, t = self.dept(), self.etype()
        doc = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                        state="Pending Approval")
        doc = apply_workflow(doc, svc.NormAction.RETURN)
        doc = apply_workflow(doc, svc.NormAction.SUBMIT)
        doc = apply_workflow(doc, svc.NormAction.ISSUE)
        doc.published_on = nowdate()
        doc.publication_url = "https://bv.example.vn/cong-khai"
        doc.save(ignore_permissions=True)
        doc = apply_workflow(doc, svc.NormAction.PUBLISH)
        frappe.db.set_value(DT_NORM, doc.name, "valid_to", add_days(nowdate(), -1))
        svc.expire_norms()
        events = set(frappe.get_all("IMM Audit Trail", filters={"ref_name": doc.name},
                                    pluck="event_type"))
        for ev in ("norm_submitted_for_approval", "norm_returned", "norm_issued",
                   "norm_published", "norm_expired"):
            self.assertIn(ev, events)

    def test_tc09_expire_and_remind_once(self) -> None:
        """TC-IMM01-E5-09: valid_to hôm qua ⇒ Expired; còn 90 ngày ⇒ nhắc đúng 1 lần."""
        dept, t = self.dept(), self.etype()
        t2 = self.etype("Monitor")
        old = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                        valid_from=add_days(nowdate(), -400), valid_to=add_days(nowdate(), -1))
        soon = self.norm([{"equipment_type": t2, "department": dept, "max_quantity": 1}],
                         valid_to=add_days(nowdate(), 90))
        svc.expire_norms()
        self.assertEqual(frappe.db.get_value(DT_NORM, old.name, "workflow_state"), "Expired")
        with mock.patch("assetcore.services.notifications._dispatch") as disp:
            svc.remind_norm_expiry()
            svc.remind_norm_expiry()
        n = frappe.db.count("IMM Audit Trail", {"event_type": "norm_expiry_reminded",
                                                "ref_name": soon.name})
        self.assertEqual(n, 1)
        self.assertEqual(sum(1 for c in disp.call_args_list
                             if c.args[3].name == soon.name), 1)

    def test_allowed_transitions_by_role(self) -> None:
        self.assertEqual([a["action"] for a in svc.allowed_transitions("Draft", ["Norm User"])],
                         [svc.NormAction.SUBMIT])
        self.assertEqual(svc.allowed_transitions("Pending Approval", ["Norm User"]), [])
        acts = {a["action"] for a in svc.allowed_transitions("Pending Approval",
                                                             ["Norm Manager"])}
        self.assertEqual(acts, {svc.NormAction.RETURN, svc.NormAction.ISSUE})
        # Hành động hệ thống không quảng cáo cho người dùng.
        self.assertEqual({a["action"] for a in svc.allowed_transitions(
            "Issued", ["AssetCore Super Admin"])}, {svc.NormAction.PUBLISH})

    def test_sec_update_norm_respects_state_role(self) -> None:
        """SEC — Norm User sửa được bản nháp nhưng KHÔNG sửa bản đang chờ duyệt."""
        from assetcore.tests._helpers.inspection_fixtures import make_user

        dept, t = self.dept(), self.etype()
        draft = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 5}],
                          state="Draft")
        pending = self.norm([{"equipment_type": self.etype(), "department": dept,
                              "max_quantity": 5}], state="Pending Approval")
        frappe.set_user(make_user("normu", ["Norm User"]))
        svc.update_norm(draft.name, {"issued_by": "Phó giám đốc"})
        with self.assertRaises(ServiceError) as ctx:
            svc.update_norm(pending.name, {"issued_by": "Sửa ngầm khi chờ duyệt"})
        self.assertEqual(ctx.exception.message_code, MSG.IMM01_NORM_NOT_EDITABLE)

    def test_sec_evaluation_redacted_without_norm_read(self) -> None:
        """SEC — thiếu ``norm.read`` ⇒ không nhận dòng định mức / đơn giá trần."""
        dept, t = self.dept(), self.etype()
        self.norm([{"equipment_type": t, "department": dept, "max_quantity": 5,
                    "max_unit_price": 1_000_000}])
        with mock.patch("assetcore.services.shared.rbac.can", return_value=False):
            out = svc.evaluate_for_request(equipment_type=t, department=dept, quantity=1)
        self.assertTrue(out["has_norm"])
        self.assertEqual(out["norm_max_qty"], 5)
        self.assertEqual((out["lines"], out["max_unit_price"], out["norm_line"]), ([], None, None))
        with mock.patch("assetcore.services.shared.rbac.can", return_value=True):
            full = svc.evaluate_for_request(equipment_type=t, department=dept, quantity=1)
        self.assertTrue(full["lines"])

    def test_invalid_action_rejected(self) -> None:
        dept, t = self.dept(), self.etype()
        doc = self.norm([{"equipment_type": t, "department": dept, "max_quantity": 1}],
                        state="Draft")
        with self.assertRaises(ServiceError) as ctx:
            svc.transition_norm(doc.name, svc.NormAction.ISSUE)
        self.assertMsg(ctx, MSG.IMM01_NORM_ACTION_INVALID)

    def test_status_report_and_public_export(self) -> None:
        dept, t, _cat, norm = self.scenario_ventilator()
        rep = svc.norm_status_report(equipment_type=t)
        row = [r for r in rep["rows"] if r["norm_ref"] == norm.name][0]
        self.assertEqual((row["max_quantity"], row["current_qty"], row["in_procurement_qty"],
                          row["remaining"]), (20, 18, 1, 1))
        pub = svc.norm_status_report(equipment_type=t, public=True)
        self.assertNotIn("current_qty", pub["rows"][0])
        fname, content = svc.export_norm_public(norm.name)
        self.assertTrue(fname.endswith(".xlsx"))
        self.assertTrue(content[:2] == b"PK")

    def test_equipment_type_cycle_blocked(self) -> None:
        a, b = self.etype("A"), self.etype("B")
        frappe.db.set_value("IMM Equipment Type", a, "parent_type", b)
        doc = frappe.get_doc("IMM Equipment Type", b)
        doc.parent_type = a
        with self.assertRaises(ServiceError) as ctx:
            doc.save(ignore_permissions=True)
        self.assertMsg(ctx, MSG.IMM01_EQUIPMENT_TYPE_CYCLE)

    def test_resolver_prefers_model_then_category(self) -> None:
        t = self.etype()
        cat = self.category(t)
        self.assertEqual(svc.resolve_equipment_type(None, cat), t)
        if not frappe.get_meta("IMM Device Model").has_field("equipment_type"):
            # E1 chưa thêm field: resolver dùng category qua model → category.
            with mock.patch.object(NormRepo, "model_categories", return_value={"M-X": cat}):
                self.assertEqual(svc.resolve_equipment_type("M-X"), t)
            return
        with mock.patch.object(NormRepo, "model_types", return_value={"M-X": "T-MODEL"}):
            self.assertEqual(svc.resolve_equipment_type("M-X", cat), "T-MODEL")


# ═════════════════════════════════════════════════════════════════════════════
# TC-11 — guard workflow ⇄ service ⇄ DocPerm (không cần DB ghi)
# ═════════════════════════════════════════════════════════════════════════════

class TestNormWorkflowContract(FrappeTestCase):
    """TC-IMM01-E5-11 (PLAN D2): workflow fixture ⇄ NORM_TRANSITIONS ⇄ DocPerm."""

    @classmethod
    def _wf(cls) -> dict:
        with open(os.path.join(FIXTURES_DIR, "imm_equipment_norm_workflow.json"),
                  encoding="utf-8") as fh:
            docs = json.load(fh)
        wfs = [d for d in docs if d.get("doctype") == "Workflow"]
        assert len(wfs) == 1
        return wfs[0]

    def test_transitions_match_service_ssot(self) -> None:
        wf = self._wf()
        self.assertEqual(wf["name"], svc.WORKFLOW_NAME)
        self.assertEqual(wf["document_type"], DT_NORM)
        got: dict[tuple, set] = {}
        for tr in wf["transitions"]:
            got.setdefault((tr["state"], tr["action"], tr["next_state"]), set()).add(tr["allowed"])
        want = {(s, a, n): set(roles) for s, edges in svc.NORM_TRANSITIONS.items()
                for a, n, roles in edges}
        self.assertEqual(got, want)

    def test_states_and_docstatus(self) -> None:
        wf = self._wf()
        states = {s["state"]: str(s["doc_status"]) for s in wf["states"]}
        self.assertEqual(set(states), set(svc.NormState.ALL))
        self.assertEqual(states["Draft"], "0")
        self.assertEqual(states["Pending Approval"], "0")
        for s in ("Issued", "Published", "Superseded", "Expired"):
            self.assertEqual(states[s], "1")

    def test_admin_override_on_every_edge(self) -> None:
        wf = self._wf()
        edges: dict[tuple, set] = {}
        for tr in wf["transitions"]:
            edges.setdefault((tr["state"], tr["action"]), set()).add(tr["allowed"])
        for k, roles in edges.items():
            self.assertTrue({"AssetCore Super Admin", "System Manager"} <= roles, k)

    def test_docperm_covers_transition_roles(self) -> None:
        path = os.path.join(DOCTYPE_DIR, "imm_equipment_norm", "imm_equipment_norm.json")
        with open(path, encoding="utf-8") as fh:
            perms = {p["role"]: p for p in json.load(fh)["permissions"]}
        wf = self._wf()
        states = {s["state"]: str(s["doc_status"]) for s in wf["states"]}
        for tr in wf["transitions"]:
            p = perms.get(tr["allowed"])
            self.assertIsNotNone(p, f"{tr['allowed']} thiếu DocPerm")
            self.assertTrue(p.get("write"), tr)
            if states[tr["state"]] == "0" and states[tr["next_state"]] == "1":
                self.assertTrue(p.get("submit"), f"{tr['allowed']} cần submit cho {tr}")

    def test_new_states_have_workflow_state_records(self) -> None:
        with open(os.path.join(FIXTURES_DIR, "imm_equipment_norm_workflow.json"),
                  encoding="utf-8") as fh:
            docs = json.load(fh)
        with open(os.path.join(FIXTURES_DIR, "workflow_state.json"), encoding="utf-8") as fh:
            known = {d["name"] for d in json.load(fh)}
        known |= {d["name"] for d in docs if d.get("doctype") == "Workflow State"}
        for s in svc.NormState.ALL:
            self.assertIn(s, known)
