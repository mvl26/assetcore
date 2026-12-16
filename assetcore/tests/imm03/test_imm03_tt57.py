# Copyright (c) 2026, AssetCore Team
"""IMM-03 — Phân nhóm TBYT theo TT 57/2025/TT-BYT (hotfix E6a, kế hoạch P1 D4).

Căn cứ: NĐ 214/2025 Đ146 + TT 57/2025/TT-BYT Điều 4 (tiêu chí 6 nhóm),
Điều 6 khoản 2 (áp dụng cho gói thầu có kế hoạch LCNT phê duyệt từ 01/01/2027),
Phụ lục (9 cơ quan tham chiếu).

Tiêu chí nghiệm thu (tài liệu nghiệp vụ §7.6 dòng 1):
    Cho trước kế hoạch lựa chọn nhà thầu duyệt ngày 15/01/2027.
    Khi lưu dòng máy thở không có nhóm.
    Thì hệ thống chặn.

Ngoài phạm vi hotfix (Đợt 2): kiểm tra `meets_group` theo giấy phép lưu hành của
hàng trúng thầu.
"""
from __future__ import annotations

import json
import os
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.services import imm03 as svc
from assetcore.tests._helpers.paths import DOCTYPE_DIR, FIXTURES_DIR


def _dt_json(name: str) -> str:
    return os.path.join(DOCTYPE_DIR, name, f"{name}.json")


_ITEM_JSON = _dt_json("imm_procurement_item")
_DECISION_JSON = _dt_json("imm_procurement_decision")
_AUTHORITY_JSON = _dt_json("imm_tt57_reference_authority")
_FIXTURE_JSON = os.path.join(FIXTURES_DIR, "imm_tt57_reference_authority.json")


def _load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

_GROUPS = ["Nhóm 1", "Nhóm 2", "Nhóm 3", "Nhóm 4", "Nhóm 5", "Nhóm 6", "Không phân nhóm"]


def _row(**kwargs) -> SimpleNamespace:
    """Dòng hàng hoá hợp lệ đầy đủ; truyền kwargs để làm hỏng một trường."""
    base = {
        "idx": 1,
        "item_description": "Máy thở",
        "tt57_group": "Nhóm 1",
        "standard_evidence_type": "Chứng nhận hợp chuẩn",
        "group_justification": "Khoa Hồi sức cần thiết bị đạt chuẩn cao nhất",
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


def _decision(items: list | None = None, state: str = "Method Selected") -> SimpleNamespace:
    return SimpleNamespace(
        name="PD-TEST-TT57",
        workflow_state=state,
        plan_ref="PLAN-TEST",
        items=items if items is not None else [_row()],
    )


def _raised_code(fn, *args) -> str:
    """Gọi validator, trả message_code đã gắn vào response khi bị chặn."""
    frappe.local.response = frappe._dict()
    with patch.object(frappe, "throw", side_effect=frappe.ValidationError):
        try:
            fn(*args)
        except frappe.ValidationError:
            return frappe.local.response.get("message_code", "")
    return ""


class TestTT57Applicability(FrappeTestCase):
    """Mốc áp dụng: ngày phê duyệt kế hoạch LCNT ≥ ngày hiệu lực cấu hình."""

    def setUp(self) -> None:
        # Cô lập khỏi site_config: test mặc định giả định mốc 2027-01-01; test
        # override tự patch lại khoá này.
        conf = patch.dict(frappe.conf, {"assetcore_tt57_effective_from": None})
        conf.start()
        self.addCleanup(conf.stop)

    def test_plan_approved_after_effective_date_applies(self) -> None:
        with patch.object(svc, "_tt57_reference_date", return_value=date(2027, 1, 15)):
            self.assertTrue(svc.tt57_grouping_applies(_decision()))

    def test_plan_approved_on_effective_date_applies(self) -> None:
        with patch.object(svc, "_tt57_reference_date", return_value=date(2027, 1, 1)):
            self.assertTrue(svc.tt57_grouping_applies(_decision()))

    def test_plan_approved_before_effective_date_does_not_apply(self) -> None:
        with patch.object(svc, "_tt57_reference_date", return_value=date(2026, 12, 31)):
            self.assertFalse(svc.tt57_grouping_applies(_decision()))

    def test_effective_date_is_configurable_by_site_config(self) -> None:
        """Mốc pháp lý là cấu hình (CLAUDE.md §19 — không hardcode)."""
        with patch.object(svc, "_tt57_reference_date", return_value=date(2026, 6, 1)), \
             patch.dict(frappe.conf, {"assetcore_tt57_effective_from": "2026-01-01"}):
            self.assertTrue(svc.tt57_grouping_applies(_decision()))

    def test_reference_date_prefers_plan_approved_date(self) -> None:
        with patch.object(frappe.db, "get_value", return_value=date(2027, 2, 1)):
            self.assertEqual(svc._tt57_reference_date(_decision()), date(2027, 2, 1))

    def test_reference_date_falls_back_to_today_without_plan(self) -> None:
        """Không có kế hoạch duyệt ⇒ lấy hôm nay (bảo thủ: sau mốc thì bắt buộc)."""
        doc = _decision()
        doc.plan_ref = None
        with patch.object(svc, "getdate", return_value=date(2027, 3, 1)):
            self.assertEqual(svc._tt57_reference_date(doc), date(2027, 3, 1))


class TestTT57GroupingRule(FrappeTestCase):
    """BR-03-TT57: mỗi dòng TBYT phải có nhóm, căn cứ tiêu chuẩn và lý do."""

    def setUp(self) -> None:
        self._p = patch.object(svc, "tt57_grouping_applies", return_value=True)
        self._p.start()

    def tearDown(self) -> None:
        self._p.stop()

    def test_acceptance_row_without_group_is_blocked(self) -> None:
        """§7.6: kế hoạch duyệt 15/01/2027, dòng máy thở không có nhóm ⇒ chặn."""
        doc = _decision([_row(tt57_group="")])
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, doc), "IMM03-TT57-GROUP-REQUIRED"
        )

    def test_row_without_justification_is_blocked(self) -> None:
        doc = _decision([_row(group_justification="  ")])
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, doc),
            "IMM03-TT57-JUSTIFICATION-REQUIRED",
        )

    def test_grouped_row_without_evidence_type_is_blocked(self) -> None:
        doc = _decision([_row(standard_evidence_type="")])
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, doc),
            "IMM03-TT57-EVIDENCE-REQUIRED",
        )

    def test_ungrouped_row_needs_no_evidence_but_needs_justification(self) -> None:
        ok = _decision([_row(tt57_group="Không phân nhóm", standard_evidence_type="")])
        self.assertEqual(_raised_code(svc._validate_tt57_grouping, ok), "")
        bad = _decision([_row(tt57_group="Không phân nhóm", group_justification="")])
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, bad),
            "IMM03-TT57-JUSTIFICATION-REQUIRED",
        )

    def test_evidence_type_must_be_admissible_for_group(self) -> None:
        """TT57 Đ4: nhóm 1–2 chỉ nhận chứng nhận hợp chuẩn."""
        doc = _decision([_row(tt57_group="Nhóm 2",
                              standard_evidence_type="Tài liệu của chủ sở hữu")])
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, doc),
            "IMM03-TT57-EVIDENCE-NOT-ADMISSIBLE",
        )

    def test_evidence_admissibility_table(self) -> None:
        cases = {
            ("Nhóm 1", "Chứng nhận hợp chuẩn"): True,
            ("Nhóm 3", "Kết quả đánh giá sự phù hợp"): True,
            ("Nhóm 4", "Tài liệu của chủ sở hữu"): False,
            ("Nhóm 5", "Tài liệu của chủ sở hữu"): True,
            ("Nhóm 6", "Chứng nhận hợp chuẩn"): True,
        }
        for (group, evidence), expected in cases.items():
            with self.subTest(group=group, evidence=evidence):
                self.assertIs(svc.tt57_evidence_admissible(group, evidence), expected)

    def test_complete_row_passes(self) -> None:
        self.assertEqual(_raised_code(svc._validate_tt57_grouping, _decision()), "")

    def test_no_items_allowed_in_draft(self) -> None:
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, _decision([], state="Draft")), ""
        )

    def test_no_items_blocked_after_draft(self) -> None:
        self.assertEqual(
            _raised_code(svc._validate_tt57_grouping, _decision([], state="Method Selected")),
            "IMM03-TT57-ITEMS-REQUIRED",
        )

    def test_rule_skipped_before_effective_date(self) -> None:
        self._p.stop()
        with patch.object(svc, "tt57_grouping_applies", return_value=False):
            doc = _decision([_row(tt57_group="")], state="Method Selected")
            self.assertEqual(_raised_code(svc._validate_tt57_grouping, doc), "")
        self._p.start()

    def test_validate_decision_wires_tt57_rule(self) -> None:
        """Controller validate() phải gọi luật TT57 (anti-pattern #2: thiếu wiring)."""
        doc = _decision()
        with patch.object(svc, "_validate_gate_g04_method"), \
             patch.object(svc, "_vr04_envelope_check"), \
             patch.object(svc, "_vr07_unique_decision_per_spec"), \
             patch.object(svc, "_validate_tt57_grouping") as rule:
            svc.validate_decision(doc)
        rule.assert_called_once_with(doc)


class TestTT57Schema(FrappeTestCase):
    """Guard tĩnh: DocType JSON + fixture khớp hợp đồng hotfix."""

    @staticmethod
    def _fields(path) -> dict:
        data = _load(path)
        return data, {f["fieldname"]: f for f in data["fields"]}

    def test_decision_has_items_table(self) -> None:
        data, fields = self._fields(_DECISION_JSON)
        self.assertEqual(fields["items"]["fieldtype"], "Table")
        self.assertEqual(fields["items"]["options"], "IMM Procurement Item")
        self.assertIn("items", data["field_order"])

    def test_item_child_table_contract(self) -> None:
        data, fields = self._fields(_ITEM_JSON)
        self.assertEqual(data.get("istable"), 1)
        for fn in ("device_model", "item_description", "quantity", "tt57_group",
                   "technical_standards", "standard_evidence_type",
                   "group_justification", "grouping_doc", "contract_model"):
            self.assertIn(fn, fields, f"thiếu field {fn}")
        self.assertEqual(fields["tt57_group"]["options"].split("\n")[1:], _GROUPS)
        self.assertEqual(fields["grouping_doc"]["fieldtype"], "Attach")
        self.assertEqual(set(data["field_order"]), set(fields))

    def test_authority_fixture_has_nine_appendix_authorities(self) -> None:
        rows = _load(_FIXTURE_JSON)
        self.assertEqual(len(rows), 9)
        for r in rows:
            self.assertEqual(r["doctype"], "IMM TT57 Reference Authority")
            self.assertEqual(r["in_appendix"], 1)
            self.assertTrue(r["legal_reference"])
            self.assertTrue(r["effective_from"])
        _data, fields = self._fields(_AUTHORITY_JSON)
        for r in rows:
            unknown = set(r) - set(fields) - {"doctype", "name", "modified", "docstatus"}
            self.assertEqual(unknown, set(), f"fixture có field lạ: {unknown}")

    def test_authority_fixture_registered_in_hooks(self) -> None:
        from assetcore import hooks
        names = [f["dt"] if isinstance(f, dict) else f for f in hooks.fixtures]
        self.assertIn("IMM TT57 Reference Authority", names)


class _FakeRow(SimpleNamespace):
    def as_dict(self) -> dict:
        return dict(vars(self))


class _FakeDecision(SimpleNamespace):
    """Decision giả: ghi lại `set`/`save` để kiểm tra mà không cần master data."""

    def set(self, field: str, rows: list) -> None:
        setattr(self, field, [_FakeRow(name=f"row{i}", **r) for i, r in enumerate(rows)])

    def save(self) -> None:
        self.saved = True

    def check_permission(self, ptype: str) -> None:
        self.checked_ptype = ptype


class TestSaveDecisionItems(FrappeTestCase):
    """Service `save_decision_items` — lớp ghi cho bảng dòng hàng hoá trên SPA."""

    def _doc(self, docstatus: int = 0, state: str = "Draft") -> _FakeDecision:
        return _FakeDecision(
            name="PD-TEST-ITEMS", docstatus=docstatus, workflow_state=state, saved=False,
            items=[_FakeRow(name="old-1", grouping_doc="/private/files/qd.pdf")],
        )

    #: (file_url, attached_to_name) của File coi như tồn tại — mô phỏng tệp đã tải lên.
    files: tuple = ()

    def _exists(self, doc):
        def fake(dt, filters=None, *a, **kw):
            if dt == "File":
                f = filters or {}
                return (f.get("file_url"), f.get("attached_to_name")) in self.files
            return bool(doc)
        return fake

    def _call(self, doc, items):
        with patch.object(frappe.db, "exists", side_effect=self._exists(doc)), \
             patch.object(frappe, "get_doc", return_value=doc), \
             patch.object(svc, "log_audit_event") as audit:
            out = svc.save_decision_items("PD-TEST-ITEMS", items)
            self.last_audit = audit
            return out

    def test_audit_not_bound_to_asset(self) -> None:
        """`asset` là Link AC Asset — truyền mã Decision làm audit hỏng âm thầm."""
        self._call(self._doc(), [{"item_description": "Monitor", "tt57_group": "Nhóm 3"}])
        kwargs = self.last_audit.call_args.kwargs
        self.assertEqual(kwargs["asset"], "")
        self.assertEqual(kwargs["ref_doctype"], "IMM Procurement Decision")
        self.assertEqual(kwargs["ref_name"], "PD-TEST-ITEMS")

    def test_audit_event_type_is_allowed_option(self) -> None:
        """`IMM Audit Trail.event_type` là Select — giá trị ngoài options làm insert lỗi."""
        options = frappe.get_meta("IMM Audit Trail").get_field("event_type").options.split("\n")
        self.assertIn("imm03_decision_items_saved", options)

    def _code(self, doc, items) -> str:
        from assetcore.utils.errors import ServiceError
        with self.assertRaises(ServiceError) as cm:
            self._call(doc, items)
        return cm.exception.message_code

    def test_rejects_non_list_payload(self) -> None:
        self.assertEqual(self._code(self._doc(), {"x": 1}), "VAL-INVALID-PARAMS")

    def test_rejects_oversized_payload(self) -> None:
        self.assertEqual(self._code(self._doc(), [{}] * 201), "VAL-INVALID-PARAMS")

    def test_not_found(self) -> None:
        self.assertEqual(self._code(None, []), "BIZ-NOT-FOUND")

    def test_submitted_decision_is_locked(self) -> None:
        self.assertEqual(self._code(self._doc(docstatus=1), []), "BIZ-BAD-STATE")

    def test_pending_approval_is_locked(self) -> None:
        """docstatus 0 nhưng đã trình duyệt → không được đổi hàng hoá."""
        for state in ("Award Recommended", "Pending Approval"):
            doc = self._doc(state=state)
            self.assertEqual(self._code(doc, []), "BIZ-BAD-STATE", state)
            self.assertFalse(doc.saved, state)

    def test_drafting_states_are_editable(self) -> None:
        for state in ("Draft", "Method Selected", "Negotiation"):
            doc = self._doc(state=state)
            self._call(doc, [])
            self.assertTrue(doc.saved, state)

    def test_checks_write_permission_on_record(self) -> None:
        doc = self._doc()
        self._call(doc, [])
        self.assertEqual(doc.checked_ptype, "write")

    def test_saves_whitelisted_fields_and_keeps_attachment(self) -> None:
        doc = self._doc()
        out = self._call(doc, [
            {"name": "old-1", "item_description": "Máy thở", "tt57_group": "Nhóm 1",
             "parent": "PD-OTHER", "docstatus": 1},
            {"item_description": "Monitor", "tt57_group": "Nhóm 3"},
        ])
        self.assertTrue(doc.saved)
        self.assertEqual(len(out["items"]), 2)
        first, second = doc.items
        self.assertEqual(first.grouping_doc, "/private/files/qd.pdf")
        self.assertIsNone(second.grouping_doc)
        for row in doc.items:
            self.assertFalse(hasattr(row, "parent"))
            self.assertFalse(hasattr(row, "docstatus"))
        self.assertEqual(first.tt57_group, "Nhóm 1")

    # ── P1 #25: văn bản phân nhóm tải lên từ SPA ─────────────────────────────
    def test_grouping_doc_from_other_record_rejected(self) -> None:
        doc = self._doc()
        self.assertEqual(self._code(doc, [{"name": "old-1", "item_description": "Máy thở",
                                           "grouping_doc": "/files/hack.pdf"}]),
                         "VAL-INVALID-PARAMS")
        self.assertFalse(doc.saved)

    def test_grouping_doc_uploaded_to_this_decision_accepted(self) -> None:
        self.files = (("/private/files/pn-moi.pdf", "PD-TEST-ITEMS"),)
        doc = self._doc()
        self._call(doc, [{"item_description": "Monitor", "grouping_doc": "/private/files/pn-moi.pdf"},
                         {"name": "old-1", "item_description": "Máy thở",
                          "grouping_doc": "/private/files/qd.pdf"}])
        self.assertEqual([r.grouping_doc for r in doc.items],
                         ["/private/files/pn-moi.pdf", "/private/files/qd.pdf"])

    def test_grouping_doc_cleared_with_empty_value(self) -> None:
        doc = self._doc()
        self._call(doc, [{"name": "old-1", "item_description": "Máy thở", "grouping_doc": ""}])
        self.assertIsNone(doc.items[0].grouping_doc)
