# Copyright (c) 2026, AssetCore Team
"""IMM-00 — BR-00-59: khoá ngừng hoạt động NHIỀU NGUỒN + ``out_of_service_reason``.

Bối cảnh (PLAN P1 §1.3 nợ #3): nguồn khoá "Out of Service" trước đây SUY RA từ
``root_doctype`` của lifecycle event GẦN NHẤT (``imm11._oos_hold_source``). Khi hai
nguồn cùng khoá một thiết bị (vd hiệu chuẩn hỏng + thu hồi), nguồn thứ hai đè nguồn thứ
nhất ⇒ hệ thống không biết còn ai đang giữ khoá, và nguồn nào gỡ trước thì thiết bị
"sống lại" dù nguồn kia chưa gỡ.

Mô hình mới: mỗi nguồn khoá là 1 bản ghi ``AC Asset Service Hold`` (asset, source_doctype,
source_name, reason, is_active). ``AC Asset.out_of_service_reason`` là rollup chỉ đọc các
khoá đang hiệu lực. Thiết bị CHỈ trở lại Active khi MỌI khoá đã gỡ.

Run: bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm00.test_imm00_service_hold
"""
from __future__ import annotations

import time

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now

from assetcore.services import asset_hold
from assetcore.services.imm00 import InvalidAssetTransition, transition_asset_status
from assetcore.tests._helpers._asset_cleanup import purge_asset

_HOLD = "AC Asset Service Hold"
_OOS = "Out of Service"


def _make_asset(tag: str) -> str:
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    try:
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatHold"}, "name")
        if not cat:
            cat = frappe.get_doc({
                "doctype": "AC Asset Category", "category_name": "_TestCatHold",
            }).insert(ignore_permissions=True).name
        return frappe.get_doc({
            "doctype": "AC Asset",
            "asset_name": f"_Test Asset HOLD-{tag}",
            "asset_category": cat,
            "manufacturer_sn": f"SN-HOLD-{tag}-{int(time.time() * 1000) % 10_000_000}",
            "lifecycle_status": "Active",
        }).insert(ignore_permissions=True).name
    finally:
        frappe.flags.in_install = prev


def _incident(asset: str, status: str = "Open") -> str:
    return frappe.get_doc({
        "doctype": "Incident Report", "asset": asset,
        "reported_by": "Administrator", "reported_at": now(),
        "incident_type": "Malfunction", "severity": "High",
        "status": status, "description": "_Test hold source",
    }).insert(ignore_permissions=True).name


def _active_sources(asset: str) -> list[tuple[str, str]]:
    return sorted(
        (h["source_doctype"], h["source_name"]) for h in asset_hold.active_holds(asset)
    )


def _lifecycle(asset: str) -> str:
    return frappe.db.get_value("AC Asset", asset, "lifecycle_status")


class TestServiceHoldMultiSource(FrappeTestCase):
    """TC-00-HOLD-01..09."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.asset = _make_asset(self._testMethodName[-12:])

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        purge_asset(self.asset)
        frappe.db.commit()

    def _oos(self, source: str, doctype: str = "Incident Report") -> None:
        transition_asset_status(
            self.asset, _OOS, root_doctype=doctype, root_record=source,
            reason=f"khoá bởi {source}",
        )

    def test_oos_records_hold_and_reason(self) -> None:
        a = _incident(self.asset)
        self._oos(a)
        self.assertEqual(_active_sources(self.asset), [("Incident Report", a)])
        reason = frappe.db.get_value("AC Asset", self.asset, "out_of_service_reason") or ""
        self.assertIn(a, reason)
        self.assertIn("Sự cố", reason)

    def test_hold_placement_is_audited(self) -> None:
        a = _incident(self.asset)
        self._oos(a)
        hold = asset_hold.active_holds(self.asset)[0]["name"]
        self.assertTrue(frappe.db.exists("IMM Audit Trail", {
            "asset": self.asset, "ref_doctype": _HOLD, "ref_name": hold,
        }), "đặt khoá phải ghi IMM Audit Trail qua log_audit_event")

    def test_second_source_while_already_oos_adds_a_hold(self) -> None:
        # RED-prove: code cũ return sớm khi prev == to ⇒ nguồn thứ hai không được ghi.
        a, b = _incident(self.asset), _incident(self.asset)
        self._oos(a)
        self._oos(b)
        self.assertEqual(_active_sources(self.asset),
                         sorted([("Incident Report", a), ("Incident Report", b)]))
        self.assertEqual(_lifecycle(self.asset), _OOS)

    def test_place_hold_is_idempotent(self) -> None:
        a = _incident(self.asset)
        h1 = asset_hold.place_hold(self.asset, "Incident Report", a, reason="x")
        h2 = asset_hold.place_hold(self.asset, "Incident Report", a, reason="x")
        self.assertEqual(h1, h2)
        self.assertEqual(len(asset_hold.active_holds(self.asset)), 1)

    def test_one_source_released_keeps_asset_out_of_service(self) -> None:
        a, b = _incident(self.asset), _incident(self.asset)
        self._oos(a)
        self._oos(b)
        final = transition_asset_status(
            self.asset, "Active", root_doctype="Incident Report", root_record=a,
            reason="sự cố A xử lý xong",
        )
        self.assertEqual(final, _OOS)
        self.assertEqual(_lifecycle(self.asset), _OOS,
                         "còn khoá B ⇒ KHÔNG được trở lại hoạt động")
        self.assertEqual(_active_sources(self.asset), [("Incident Report", b)])
        reason = frappe.db.get_value("AC Asset", self.asset, "out_of_service_reason") or ""
        self.assertIn(b, reason)
        self.assertNotIn(a, reason)

    def test_last_source_released_restores_active(self) -> None:
        a, b = _incident(self.asset), _incident(self.asset)
        self._oos(a)
        self._oos(b)
        transition_asset_status(self.asset, "Active", root_doctype="Incident Report", root_record=a)
        final = transition_asset_status(
            self.asset, "Active", root_doctype="Incident Report", root_record=b)
        self.assertEqual(final, "Active")
        self.assertEqual(_lifecycle(self.asset), "Active")
        self.assertEqual(asset_hold.active_holds(self.asset), [])
        self.assertFalse(frappe.db.get_value("AC Asset", self.asset, "out_of_service_reason"))

    def test_return_from_other_state_with_open_hold_lands_out_of_service(self) -> None:
        # OoS (khoá A) → Under Repair → yêu cầu Active từ nguồn khác: còn khoá A ⇒ về OoS.
        a, b = _incident(self.asset), _incident(self.asset)
        self._oos(a)
        transition_asset_status(self.asset, "Under Repair", root_doctype="Incident Report", root_record=b)
        final = transition_asset_status(
            self.asset, "Active", root_doctype="Incident Report", root_record=b)
        self.assertEqual(final, _OOS)
        self.assertEqual(_lifecycle(self.asset), _OOS)
        self.assertEqual(_active_sources(self.asset), [("Incident Report", a)])

    def test_resolved_operational_source_is_auto_released(self) -> None:
        # Khoá do Sự cố A; A đã đóng trong lúc thiết bị đang ở trạng thái khác ⇒ lần yêu
        # cầu Active kế tiếp tự gỡ khoá A (nguồn đã hết hiệu lực) và cho trở lại hoạt động.
        a, b = _incident(self.asset), _incident(self.asset)
        self._oos(a)
        transition_asset_status(self.asset, "Under Repair", root_doctype="Incident Report", root_record=b)
        frappe.db.set_value("Incident Report", a, "status", "Closed", update_modified=False)
        final = transition_asset_status(
            self.asset, "Active", root_doctype="Incident Report", root_record=b)
        self.assertEqual(final, "Active")
        self.assertEqual(asset_hold.active_holds(self.asset), [])

    def test_manual_return_to_active_with_open_holds_is_refused(self) -> None:
        a = _incident(self.asset)
        self._oos(a)
        with self.assertRaises(InvalidAssetTransition) as ctx:
            transition_asset_status(self.asset, "Active", reason="thao tác tay")
        # C10: thông báo không lộ mã quy tắc, không «..» dù lý do khoá kết thúc bằng dấu chấm.
        msg = str(ctx.exception)
        self.assertNotIn("BR-00-59", msg)
        self.assertNotIn("..", msg)
        one = asset_hold.blocking_text([{"source_doctype": "Incident Report", "source_name": a,
                                         "reason": "Hỏng nguồn."}])
        self.assertTrue(one.endswith("Hỏng nguồn"), one)
        self.assertEqual(_lifecycle(self.asset), _OOS)
        self.assertEqual(_active_sources(self.asset), [("Incident Report", a)])

    def test_workflow_return_to_active_with_open_holds_is_refused(self) -> None:
        a = _incident(self.asset)
        self._oos(a)
        doc = frappe.get_doc("AC Asset", self.asset)
        doc.lifecycle_status = "Active"
        frappe.flags.in_workflow_apply = True
        try:
            with self.assertRaises(frappe.ValidationError):
                doc.save(ignore_permissions=True)
        finally:
            frappe.flags.in_workflow_apply = False
        self.assertEqual(_lifecycle(self.asset), _OOS)

    def test_release_is_audited_and_keeps_history(self) -> None:
        a = _incident(self.asset)
        self._oos(a)
        hold = asset_hold.active_holds(self.asset)[0]["name"]
        n = asset_hold.release_holds(self.asset, "Incident Report", a, note="đã xử lý")
        self.assertEqual(n, 1)
        row = frappe.db.get_value(_HOLD, hold, ["is_active", "released_by", "released_at"], as_dict=True)
        self.assertEqual(row.is_active, 0)
        self.assertTrue(row.released_by and row.released_at, "giữ lịch sử, không xoá khoá")
        self.assertGreaterEqual(frappe.db.count("IMM Audit Trail", {
            "asset": self.asset, "ref_doctype": _HOLD, "ref_name": hold,
        }), 2, "đặt + gỡ = 2 bản ghi audit")


class TestServiceHoldBackfillPatch(FrappeTestCase):
    """Patch v3_2.013: thiết bị đang OoS từ trước BR-00-59 được dựng đúng 1 khoá."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.asset = _make_asset(f"patch{int(time.time()) % 1000}")

    def tearDown(self) -> None:
        purge_asset(self.asset)
        frappe.db.commit()

    def test_patch_rebuilds_hold_from_latest_event_and_is_idempotent(self) -> None:
        import importlib

        a = _incident(self.asset)
        transition_asset_status(self.asset, _OOS, root_doctype="Incident Report", root_record=a)
        # Mô phỏng dữ liệu cũ: OoS nhưng chưa có khoá.
        frappe.db.delete(_HOLD, {"asset": self.asset})
        patch = importlib.import_module("assetcore.patches.v3_2.013_backfill_asset_service_hold")
        self.assertGreaterEqual(patch.backfill(), 1)
        self.assertEqual(_active_sources(self.asset), [("Incident Report", a)])
        self.assertIn(a, frappe.db.get_value("AC Asset", self.asset, "out_of_service_reason") or "")
        before = len(asset_hold.active_holds(self.asset))
        patch.backfill()
        self.assertEqual(len(asset_hold.active_holds(self.asset)), before, "chạy lần 2 là no-op")


class TestServiceHoldReasonCode(FrappeTestCase):
    """#30 (§10.1): lý do ngừng sử dụng có cấu trúc + danh sách khoá cho màn chi tiết."""

    def setUp(self) -> None:
        frappe.set_user("Administrator")
        self.asset = _make_asset(self._testMethodName[-12:])

    def tearDown(self) -> None:
        frappe.set_user("Administrator")
        purge_asset(self.asset)
        frappe.db.commit()

    def test_reason_code_defaults_from_source(self) -> None:
        from assetcore.services.shared.constants import HoldReason

        a = _incident(self.asset)
        transition_asset_status(self.asset, _OOS, root_doctype="Incident Report", root_record=a)
        self.assertEqual(asset_hold.active_holds(self.asset)[0]["reason_code"], HoldReason.BREAKDOWN)
        manual = asset_hold.place_hold(self.asset, "AC Asset", self.asset, reason="tay")
        self.assertEqual(frappe.db.get_value(_HOLD, manual, "reason_code"), HoldReason.MANUAL)

    def test_explicit_reason_code_wins_and_invalid_falls_back(self) -> None:
        from assetcore.services.shared.constants import HoldReason

        a, b = _incident(self.asset), _incident(self.asset)
        h1 = asset_hold.place_hold(self.asset, "Incident Report", a,
                                   reason_code=HoldReason.RECALL)
        h2 = asset_hold.place_hold(self.asset, "Incident Report", b, reason_code="Bogus")
        self.assertEqual(frappe.db.get_value(_HOLD, h1, "reason_code"), HoldReason.RECALL)
        self.assertEqual(frappe.db.get_value(_HOLD, h2, "reason_code"), HoldReason.BREAKDOWN)
        self.assertEqual(asset_hold.resolve_reason_code("Some Future DocType"), HoldReason.OTHER)

    def test_manual_transition_records_chosen_reason_code(self) -> None:
        """#30a — nút «→ Ngừng hoạt động» gửi reason_code; mã lạ bị từ chối, không đổi trạng thái."""
        from assetcore.api.imm00 import transition_status
        from assetcore.services.shared.constants import HoldReason

        bad = transition_status(self.asset, _OOS, reason="x", reason_code="Bogus")
        self.assertFalse(bad.get("success"), bad)
        self.assertNotEqual(_lifecycle(self.asset), _OOS)
        ok = transition_status(self.asset, _OOS, reason="Màn hình không lên",
                               reason_code=HoldReason.BREAKDOWN)
        self.assertTrue(ok.get("success"), ok)
        hold = asset_hold.active_holds(self.asset)[0]
        self.assertEqual((hold["source_doctype"], hold["reason_code"]),
                         ("AC Asset", HoldReason.BREAKDOWN))

    def test_every_source_has_a_label_and_a_reason(self) -> None:
        from assetcore.services.shared.constants import HoldReason

        self.assertEqual(set(HoldReason.BY_SOURCE), set(asset_hold.SOURCE_LABELS))
        self.assertEqual(set(HoldReason.LABELS), set(HoldReason.ALL))
        options = frappe.get_meta(_HOLD).get_field("reason_code").options.split("\n")
        self.assertEqual([o for o in options if o], list(HoldReason.ALL))

    def test_list_holds_active_first_with_labels_and_history(self) -> None:
        a, b = _incident(self.asset), _incident(self.asset)
        transition_asset_status(self.asset, _OOS, root_doctype="Incident Report", root_record=a)
        transition_asset_status(self.asset, _OOS, root_doctype="Incident Report", root_record=b)
        asset_hold.release_holds(self.asset, "Incident Report", a, note="đã xử lý")
        rows = asset_hold.list_holds(self.asset)
        self.assertEqual([r["source_name"] for r in rows], [b, a])
        self.assertEqual([r["is_active"] for r in rows], [1, 0])
        self.assertEqual(rows[0]["reason_label"], "Sự cố, hỏng hóc")
        self.assertIn("Sự cố", rows[0]["source_label"])
        self.assertEqual(rows[1]["release_note"], "đã xử lý")
        self.assertEqual(len(asset_hold.list_holds(self.asset, include_released=False)), 1)

    def test_get_asset_exposes_service_holds(self) -> None:
        from assetcore.api.imm00 import get_asset

        a = _incident(self.asset)
        transition_asset_status(self.asset, _OOS, root_doctype="Incident Report", root_record=a)
        res = get_asset(self.asset)
        data = res.get("data") if isinstance(res, dict) else None
        self.assertTrue(data, res)
        self.assertEqual([h["source_name"] for h in data["service_holds"]], [a])

    def test_backfill_patch_fills_missing_reason_code(self) -> None:
        import importlib

        from assetcore.services.shared.constants import HoldReason

        a = _incident(self.asset)
        hold = asset_hold.place_hold(self.asset, "Incident Report", a)
        unknown = asset_hold.place_hold(self.asset, "AC Asset", self.asset)
        frappe.db.set_value(_HOLD, hold, "reason_code", "")
        frappe.db.set_value(_HOLD, unknown, {"reason_code": "", "source_doctype": "Some Future DocType"})
        importlib.import_module("assetcore.patches.v3_3.005_hold_reason_code").execute()
        self.assertEqual(frappe.db.get_value(_HOLD, hold, "reason_code"), HoldReason.BREAKDOWN)
        self.assertEqual(frappe.db.get_value(_HOLD, unknown, "reason_code"), HoldReason.OTHER)
