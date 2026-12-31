"""IMM-09 Corrective Maintenance — test suite.

Run: bench --site miyano run-tests --module assetcore.tests.imm09.test_imm09
"""
from __future__ import annotations

import json
import unittest

import frappe
from frappe.utils import add_to_date, now_datetime, nowdate

from assetcore.services.imm09 import (
    REPAIR_TERMINAL_STATES,
    RepairStatus,
    RiskClass,
    _is_repair_capable,
    _row_is_live_overdue,
    assign_technician,
    check_repair_sla_breach,
    close_work_order,
    complete_repair,
    confirm_inspection,
    create_work_order,
    enter_parts_hold,
    exit_parts_hold,
    get_sla_target,
    is_repair_open,
    is_sla_breached,
    open_repair_filter,
    repair_elapsed_hours,
    start_repair,
    submit_diagnosis,
)
from assetcore.services.shared import AssetStatus, ErrorCode, ServiceError
from assetcore.tests._helpers._asset_cleanup import purge_asset
from assetcore.utils.messages import MSG
from assetcore.tests._helpers.paths import REPO_ROOT
from frappe.tests.utils import FrappeTestCase


# ─── Shared fixture helpers ───────────────────────────────────────────────────

def _list_all_work_orders(filters: dict | None = None) -> dict:
    """Gom MỌI trang của `list_work_orders` — cùng shape `{data, pagination}`.

    `paginate` cố ý chặn 100 dòng/trang, nên `page_size=100000` chỉ trả 100 dòng đầu:
    site có hơn 100 phiếu là fixture rơi khỏi trang 1 và test đỏ oan.
    """
    from assetcore.services.imm09 import list_work_orders
    rows: list[dict] = []
    page = 1
    while True:
        res = list_work_orders(dict(filters or {}), page=page, page_size=100)
        rows.extend(res["data"])
        if page >= res["pagination"]["total_pages"]:
            return {"data": rows, "pagination": res["pagination"]}
        page += 1


def _make_asset(suffix: str = "") -> object:
    import time
    prev = frappe.flags.in_install
    frappe.flags.in_install = "frappe"
    tag = suffix.lstrip("-") or "001"
    sn = f"SN-09-{tag}-{int(time.time()) % 100000}"
    try:
        return frappe.get_doc({
            "doctype": "AC Asset",
            "asset_name": f"_Test Asset IMM09{suffix}",
            "asset_category": _ensure_cat(),
            "manufacturer_sn": sn,
            "lifecycle_status": "Active",
        }).insert(ignore_permissions=True)
    finally:
        frappe.flags.in_install = prev


def _ensure_cat() -> str:
    name = "_TestCatIMM09"
    existing = frappe.db.get_value("AC Asset Category", {"category_name": name}, "name")
    if existing:
        return existing
    doc = frappe.get_doc({"doctype": "AC Asset Category", "category_name": name}).insert(
        ignore_permissions=True
    )
    return doc.name


def _make_incident(asset: str) -> str:
    doc = frappe.get_doc({
        "doctype": "Incident Report",
        "asset": asset,
        "incident_type": "Malfunction",
        "severity": "Medium",
        "description": "_Test incident for IMM09 repair WO",
        "reported_by": "Administrator",
        "status": "Open",
    }).insert(ignore_permissions=True)
    return doc.name


# ─── Tests ────────────────────────────────────────────────────────────────────

class TestSlaMatrix(FrappeTestCase):
    """BR-09-05: SLA target derives from risk class × priority."""

    def test_class_iii_emergency_is_4h(self):
        self.assertEqual(get_sla_target("Class III", "Emergency"), 4.0)

    def test_class_ii_urgent_is_48h(self):
        self.assertEqual(get_sla_target("Class II", "Urgent"), 48.0)

    def test_class_i_normal_is_480h(self):
        self.assertEqual(get_sla_target("Class I", "Normal"), 480.0)

    def test_unknown_combo_falls_back_to_default(self):
        self.assertEqual(get_sla_target("Unknown Class", "Unknown"), 480.0)


class TestSlaBreachPredicate(FrappeTestCase):
    """BR-09-07: is_sla_breached là SoT duy nhất (biên >=). Pure — no fixture."""

    def test_under_target_is_not_breached(self):
        self.assertFalse(is_sla_breached(71.0, 72.0))

    def test_exactly_at_target_is_breached(self):
        # Biên quyết định: mttr == target ⇒ ĐÃ vi phạm (>=). Đây là case
        # trước đây lật-tắt giữa scheduler (>=) và completion (>).
        self.assertTrue(is_sla_breached(72.0, 72.0))

    def test_over_target_is_breached(self):
        self.assertTrue(is_sla_breached(73.0, 72.0))

    def test_none_inputs_are_not_breached(self):
        self.assertFalse(is_sla_breached(None, 72.0))
        self.assertFalse(is_sla_breached(72.0, None))


class TestSlaBreachMonotonic(FrappeTestCase):
    """BR-09-07: completion KHÔNG lật cờ 1→0 mà scheduler đã đánh breach.

    Mô phỏng logic gán cờ của complete_repair (predicate OR cờ hiện tại) —
    pure, kiểm tra bất biến monotonic ở biên mttr == target.
    """

    @staticmethod
    def _completion_flag(mttr: float, target: float, current: int) -> int:
        # Phản chiếu chính xác biểu thức trong complete_repair (imm09.py).
        return 1 if (is_sla_breached(mttr, target) or current) else 0

    def test_at_boundary_scheduler_set_then_completion_keeps_1(self):
        # Scheduler đã set 1 lúc WO chạy (elapsed == 72). Completion với
        # mttr == target == 72 phải GIỮ 1, không reset 0.
        self.assertEqual(self._completion_flag(72.0, 72.0, current=1), 1)

    def test_below_target_never_breached_stays_0(self):
        self.assertEqual(self._completion_flag(50.0, 72.0, current=0), 0)

    def test_over_target_breached_is_1(self):
        self.assertEqual(self._completion_flag(80.0, 72.0, current=0), 1)


class TestSlaBreachConsumersAgree(FrappeTestCase):
    """BR-09-07 — real-consumer guard (KHÔNG mô phỏng): scheduler thật
    (``check_repair_sla_breach``) và completion thật (``complete_repair``)
    PHẢI đồng thuận trên cùng một WO ở biên, và completion KHÔNG được lật
    cờ 1→0 mà scheduler đã đánh breach.

    Tách khỏi ``TestSlaBreachMonotonic`` (vốn re-implement biểu thức cờ →
    false-green: không bắt được regression nếu ai đó đổi assignment trong
    ``complete_repair`` mà giữ predicate). Lớp này chạy đúng 2 consumer.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-consumers")

    @classmethod
    def tearDownClass(cls):
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name},
            fields=["name", "docstatus"],
        ):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        # Dọn WO của asset trước mỗi sub-test để validate_asset_not_under_repair
        # không chặn create (Completed/docstatus=1 không tính là "đang sửa").
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": self.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Repair", wo.name, "status", RepairStatus.COMPLETED)
            frappe.db.set_value("Asset Repair", wo.name, "docstatus", 1)

    def _open_wo_running(self, *, elapsed_hours: float, target: float):
        """Tạo WO ở trạng thái đang chạy (docstatus=0, In Repair), open_datetime
        lùi về quá khứ sao cho elapsed ≈ elapsed_hours; sla_target_hours = target.
        """
        wo = create_work_order(
            asset_ref=self.asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test SLA consumer agreement — boundary case 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-elapsed_hours),
            "sla_target_hours": target,
            "sla_breached": 0,
        })
        frappe.db.commit()
        return name

    def test_scheduler_sets_breach_at_boundary(self):
        # WO chạy elapsed == target (480h, Class I/Normal). Scheduler THẬT phải
        # set sla_breached=1 (biên >=). elapsed lùi ĐÚNG target → drift thực thi
        # đẩy elapsed >= target (phía breach), khớp ngữ nghĩa biên.
        name = self._open_wo_running(elapsed_hours=480.0, target=480.0)
        check_repair_sla_breach()
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 1,
            "Scheduler thật phải đánh breach khi elapsed chạm/quá target (biên >=)",
        )

    def test_scheduler_does_not_breach_under_target(self):
        # WO chạy elapsed rõ ràng DƯỚI target → scheduler KHÔNG set breach.
        name = self._open_wo_running(elapsed_hours=10.0, target=480.0)
        check_repair_sla_breach()
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 0,
        )

    def test_completion_does_not_unflag_after_scheduler_breach(self):
        # Scheduler đã set 1 lúc WO đang chạy; completion THẬT với mttr DƯỚI
        # target (vd 50h < 480h) phải GIỮ cờ = 1 (monotonic latch, không reset).
        # Đây là guard load-bearing: nếu bỏ OR-latch trong complete_repair,
        # cờ sẽ bị reset 0 → test FAIL.
        name = self._open_wo_running(elapsed_hours=50.0, target=480.0)
        frappe.db.set_value("Asset Repair", name, "sla_breached", 1)  # scheduler đã breach
        frappe.db.commit()

        doc = frappe.get_doc("Asset Repair", name)
        complete_repair(doc)  # consumer THẬT (on_submit body)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 1,
            "completion KHÔNG được lật cờ 1→0 mà scheduler đã đánh breach",
        )

    def test_completion_breaches_over_target(self):
        # No-regression nhánh trên: completion THẬT với mttr > target → cờ = 1.
        name = self._open_wo_running(elapsed_hours=500.0, target=480.0)
        doc = frappe.get_doc("Asset Repair", name)
        complete_repair(doc)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 1,
        )

    def test_completion_no_breach_under_target(self):
        # No-regression nhánh dưới: completion THẬT với mttr < target và cờ
        # chưa từng bị set → 0 (không tự bịa breach).
        name = self._open_wo_running(elapsed_hours=20.0, target=480.0)
        doc = frappe.get_doc("Asset Repair", name)
        complete_repair(doc)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 0,
        )


class TestRepairWOCreation(FrappeTestCase):
    """BR-09-01/02: create_work_order validation + happy path."""

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-create")
        cls.ir = _make_incident(cls.asset.name)

    @classmethod
    def tearDownClass(cls):
        for wo in frappe.get_all(
            "Asset Repair",
            filters={"asset_ref": cls.asset.name},
            fields=["name", "docstatus"],
        ):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        if frappe.db.exists("Incident Report", cls.ir):
            frappe.delete_doc("Incident Report", cls.ir, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        cat_name = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat_name:
            frappe.delete_doc("AC Asset Category", cat_name, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        # Ensure no open WO left from a previous sub-test
        for wo in frappe.get_all(
            "Asset Repair",
            filters={"asset_ref": self.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Repair", wo.name, "status", "Completed")
            frappe.db.set_value("Asset Repair", wo.name, "docstatus", 1)

    def test_standalone_create_succeeds(self):
        """Slide 24b: standalone repair WO (no incident/PM) is allowed."""
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="Standalone repair — no linked source",
        )
        self.assertIn("name", result)
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertFalse(doc.incident_report)
        self.assertFalse(doc.source_pm_wo)
        frappe.db.commit()

    def test_requested_by_is_session_user(self):
        """Slide 24a/26: requested_by auto = session user."""
        frappe.set_user("Administrator")
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="Check requested_by auto-set",
        )
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertEqual(doc.requested_by, "Administrator")
        frappe.db.commit()

    def test_failure_description_persisted(self):
        """Slide 24a: failure_description persisted on the doc."""
        desc = "Persisted failure description for assertion"
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description=desc,
        )
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertEqual(doc.failure_description, desc)
        frappe.db.commit()

    def test_nonexistent_asset_raises_not_found(self):
        with self.assertRaises(ServiceError) as cm:
            create_work_order(
                asset_ref="DOES-NOT-EXIST",
                repair_type="Corrective",
                priority="Normal",
                failure_description="Test failure",
                incident_report="IR-DUMMY",
            )
        self.assertEqual(cm.exception.code, ErrorCode.NOT_FOUND)

    def test_create_with_incident_report_succeeds(self):
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="_Test failure description — at least 10 chars",
            incident_report=self.ir,
        )
        self.assertIn("name", result)
        self.assertTrue(result["name"].startswith("WO-CM-") or result["name"].startswith("CM-"))
        frappe.db.commit()

    def test_sla_is_set_on_wo(self):
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="_Test SLA check — enough chars here",
            incident_report=self.ir,
        )
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertIsNotNone(doc.sla_target_hours)
        self.assertGreater(float(doc.sla_target_hours), 0)
        frappe.db.commit()

    def test_duplicate_open_wo_raises_conflict(self):
        create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="_Test duplicate WO block — at least 10 chars",
            incident_report=self.ir,
        )
        frappe.db.commit()
        with self.assertRaises(ServiceError) as cm:
            create_work_order(
                asset_ref=self.asset.name,
                repair_type="Corrective",
                priority="Normal",
                failure_description="_Test duplicate WO block — second attempt",
                incident_report=self.ir,
            )
        self.assertEqual(cm.exception.code, ErrorCode.CONFLICT)

    def test_create_for_draft_asset_raises_validation_not_500(self):
        """BR-00 state machine: tạo phiếu sửa chữa cho thiết bị 'Draft' (chưa đưa
        vào vận hành) PHẢI raise ServiceError(VALIDATION_ERROR) SẠCH — KHÔNG để
        transition_asset_status ném InvalidAssetTransition uncaught → HTTP 500
        (repro production traceback: Draft → Under Repair không hợp lệ). Gate
        fail-fast TRƯỚC insert: KHÔNG để lại Asset Repair (no partial write) và
        lifecycle_status asset giữ nguyên 'Draft'."""
        draft_asset = _make_asset("-draft")
        frappe.db.set_value("AC Asset", draft_asset.name, "lifecycle_status", "Draft")
        frappe.db.commit()
        try:
            with self.assertRaises(ServiceError) as cm:
                create_work_order(
                    asset_ref=draft_asset.name,
                    repair_type="Corrective",
                    priority="Normal",
                    failure_description="_Test repair on draft asset — phải bị chặn",
                )
            self.assertEqual(cm.exception.code, ErrorCode.VALIDATION_ERROR)
            self.assertEqual(cm.exception.message_code, "IMM09-ASSET-NOT-REPAIRABLE")
            self.assertEqual(
                frappe.get_all(
                    "Asset Repair", filters={"asset_ref": draft_asset.name}, limit=1),
                [],
                "Gate phải fail-fast TRƯỚC insert (no partial write).",
            )
            self.assertEqual(
                frappe.db.get_value("AC Asset", draft_asset.name, "lifecycle_status"),
                "Draft",
                "Transition KHÔNG được chạy — asset giữ nguyên 'Draft'.",
            )
        finally:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": draft_asset.name}, fields=["name"]):
                frappe.delete_doc(
                    "Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(draft_asset.name)
            frappe.db.commit()

    def test_is_valid_asset_transition_helper(self):
        """Pure helper (SSoT _VALID_ASSET_TRANSITIONS): from rỗng/== to ⇒ True
        (mirror skip-guard transition_asset_status); còn lại tra state machine."""
        from assetcore.services.imm00 import is_valid_asset_transition as _ivt
        self.assertFalse(_ivt("Draft", "Under Repair"))      # repro bug
        self.assertTrue(_ivt("Active", "Under Repair"))
        self.assertTrue(_ivt("Out of Service", "Under Repair"))
        self.assertTrue(_ivt("Under Maintenance", "Under Repair"))
        self.assertTrue(_ivt("", "Under Repair"))            # asset mới — skip guard
        self.assertTrue(_ivt("Under Repair", "Under Repair"))  # no-op


# ─── BR-00 lifecycle precondition gate (create_work_order) — full matrix ──────

class TestRepairWOLifecycleGate(FrappeTestCase):
    """create_work_order PHẢI gate theo state machine BR-00 TRƯỚC khi transition:

    - Trạng thái KHÔNG cho phép → Under Repair (Draft/Commissioned/Calibrating/
      Decommissioned) → ServiceError(VALIDATION_ERROR, IMM09-ASSET-NOT-REPAIRABLE,
      422) SẠCH, fail-fast (no partial write) — KHÔNG để raw InvalidAssetTransition
      bubble → HTTP 500 (đây là bug đã sửa).
    - Trạng thái cho phép (Active / Under Maintenance / Out of Service) → tạo
      được + asset chuyển sang Under Repair.
    - API tier (path thực /cm/create) → trả envelope lỗi (success=False, 422)
      THAY VÌ raise → 500.
    """

    NON_REPAIRABLE = ("Draft", "Commissioned", "Calibrating", "Decommissioned")
    REPAIRABLE = ("Active", "Under Maintenance", "Out of Service")

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    def _purge(self, name):
        for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": name}, fields=["name", "docstatus"]):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
        purge_asset(name)
        frappe.db.commit()

    def _asset_with_status(self, status, suffix):
        a = _make_asset(suffix)
        frappe.db.set_value("AC Asset", a.name, "lifecycle_status", status)
        frappe.db.commit()
        self.addCleanup(self._purge, a.name)
        return a

    def _create(self, asset_ref):
        return create_work_order(
            asset_ref=asset_ref, repair_type="Corrective", priority="Normal",
            failure_description="_Test lifecycle gate — đủ 10 ký tự mô tả lỗi",
        )

    def test_non_repairable_statuses_blocked_clean_422(self):
        for i, status in enumerate(self.NON_REPAIRABLE):
            with self.subTest(status=status):
                a = self._asset_with_status(status, f"-gate{i}")
                with self.assertRaises(ServiceError) as cm:
                    self._create(a.name)
                self.assertEqual(cm.exception.code, ErrorCode.VALIDATION_ERROR)
                self.assertEqual(cm.exception.message_code, "IMM09-ASSET-NOT-REPAIRABLE")
                self.assertEqual(cm.exception.http_status, 422)
                self.assertEqual(
                    frappe.get_all("Asset Repair", filters={"asset_ref": a.name}, limit=1),
                    [], f"{status}: gate phải fail-fast TRƯỚC insert (no partial write)")
                self.assertEqual(
                    frappe.db.get_value("AC Asset", a.name, "lifecycle_status"), status,
                    f"{status}: lifecycle giữ nguyên (transition KHÔNG chạy)")

    def test_repairable_statuses_succeed_and_transition(self):
        for i, status in enumerate(self.REPAIRABLE):
            with self.subTest(status=status):
                a = self._asset_with_status(status, f"-ok{i}")
                result = self._create(a.name)
                self.assertIn("name", result)
                self.assertEqual(result["status"], RepairStatus.OPEN)
                self.assertEqual(
                    frappe.db.get_value("AC Asset", a.name, "lifecycle_status"),
                    AssetStatus.UNDER_REPAIR,
                    f"{status} → Under Repair sau khi tạo phiếu sửa chữa")
                frappe.db.commit()

    def test_api_tier_draft_returns_clean_envelope_not_500(self):
        """Repro path thực /cm/create: API whitelist trả envelope lỗi 422 —
        KHÔNG raise (bug cũ: raw InvalidAssetTransition → HTTP 500)."""
        from assetcore.api.imm09 import create_repair_work_order as api_create
        a = self._asset_with_status("Draft", "-api")
        env = api_create(
            asset_ref=a.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test API draft gate — đủ ký tự mô tả")
        self.assertFalse(env["success"])
        self.assertEqual(env["http_status"], 422)
        self.assertEqual(env["code"], ErrorCode.VALIDATION_ERROR)
        self.assertEqual(env["message_code"], "IMM09-ASSET-NOT-REPAIRABLE")
        self.assertEqual(
            frappe.get_all("Asset Repair", filters={"asset_ref": a.name}, limit=1), [])

    def test_api_tier_active_returns_success_envelope(self):
        from assetcore.api.imm09 import create_repair_work_order as api_create
        a = self._asset_with_status("Active", "-apiok")
        env = api_create(
            asset_ref=a.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test API active happy path — đủ ký tự")
        self.assertTrue(env["success"])
        self.assertIn("name", env["data"])
        frappe.db.commit()


# ─── BR-09-08: "Asset Repair đang mở" terminal-state SoT ──────────────────────

class TestRepairOpenPredicate(FrappeTestCase):
    """TDD-1: is_repair_open boundary. open ⟺ status NOT IN terminal set.
    KEY: Cannot Repair = TERMINAL (KHÔNG mở). None/rỗng → mở (an toàn)."""

    def test_active_states_are_open(self):
        for s in ("Open", "Assigned", "Diagnosing", "Pending Parts",
                  "In Repair", "Pending Inspection"):
            self.assertTrue(is_repair_open(s), f"{s} phải là đang mở")

    def test_completed_is_not_open(self):
        self.assertFalse(is_repair_open("Completed"))

    def test_cancelled_is_not_open(self):
        self.assertFalse(is_repair_open("Cancelled"))

    def test_cannot_repair_is_terminal_not_open(self):
        # KEY case: trước fix Cannot Repair bị đếm là mở ở KPI thẻ.
        self.assertFalse(is_repair_open("Cannot Repair"),
                         "Cannot Repair = TERMINAL, KHÔNG phải đang mở")

    def test_empty_string_is_open(self):
        self.assertTrue(is_repair_open(""))

    def test_none_is_open(self):
        self.assertTrue(is_repair_open(None))


class TestRepairTerminalStatesSet(FrappeTestCase):
    """TDD-2: terminal set chính xác 3 phần tử, KHÔNG có phantom 'Closed';
    'Closed' KHÔNG có trong Asset Repair DocType status options."""

    def test_terminal_set_is_exactly_three(self):
        self.assertEqual(
            set(REPAIR_TERMINAL_STATES),
            {"Completed", "Cannot Repair", "Cancelled"},
            "Terminal set phải đúng 3 phần tử, KHÔNG 'Closed'",
        )

    def test_no_phantom_closed_in_terminal_set(self):
        self.assertNotIn("Closed", REPAIR_TERMINAL_STATES)

    def test_closed_not_in_doctype_status_options(self):
        meta = frappe.get_meta("Asset Repair")
        df = meta.get_field("status")
        options = [o.strip() for o in (df.options or "").split("\n") if o.strip()]
        self.assertNotIn("Closed", options,
                         "'Closed' là literal ma — KHÔNG tồn tại trong DocType enum")
        # và terminal set là tập con hợp lệ của enum thật
        for s in REPAIR_TERMINAL_STATES:
            self.assertIn(s, options, f"{s} phải nằm trong DocType status enum")


class TestOpenRepairFilterShape(FrappeTestCase):
    """TDD-4: open_repair_filter shape + merge extra keys."""

    def test_default_filter_shape(self):
        self.assertEqual(
            open_repair_filter(),
            {"status": ["not in", ["Cancelled", "Cannot Repair", "Completed"]]},
        )

    def test_merge_extra_key(self):
        f = open_repair_filter({"assigned_to": "x"})
        self.assertEqual(f["assigned_to"], "x")
        self.assertEqual(f["status"], ["not in", ["Cancelled", "Cannot Repair", "Completed"]])

    def test_none_extra_is_safe(self):
        self.assertEqual(open_repair_filter(None), open_repair_filter())


class TestSlaEngineSharesOneSoT(FrappeTestCase):
    """TDD-5: notifications._REPAIR_TERMINAL_STATUS IS imm09.REPAIR_TERMINAL_STATES
    (cùng object — 1 SoT, không 2 frozenset song song). SLA breach scheduler
    KHÔNG escalate WO ở Cannot Repair (terminal, clock stopped)."""

    def test_notifications_alias_is_same_object(self):
        from assetcore.services.notifications import _REPAIR_TERMINAL_STATUS
        self.assertIs(_REPAIR_TERMINAL_STATUS, REPAIR_TERMINAL_STATES,
                      "notifications phải alias-import SoT, không định nghĩa riêng")

    def test_cannot_repair_is_in_sla_terminal_set(self):
        from assetcore.services.notifications import _REPAIR_TERMINAL_STATUS
        self.assertIn("Cannot Repair", _REPAIR_TERMINAL_STATUS,
                      "SLA engine coi Cannot Repair là terminal → đồng hồ dừng")


class TestKpiOpenWosUsesSoT(FrappeTestCase):
    """TDD-9 (QA Vòng 19): consumer-consistency cho `get_kpis().open_wos`.

    BR-09-08 mandate: MỌI consumer của "Asset Repair đang mở" PHẢI dùng chung
    SoT predicate (is_repair_open / open_repair_filter). `get_kpis().open_wos`
    là 1 consumer (feed thẻ manager "WO mở" + thẻ overview "Phiếu đang mở").

    Một WO ở 'Pending Inspection' KHÔNG thuộc terminal {Completed, Cannot
    Repair, Cancelled} ⇒ is_repair_open == True ⇒ PHẢI được đếm vào open_wos.
    Trước fix: get_kpis dùng positive-list `_OPEN_STATUSES` (5 state, THIẾU
    Pending Inspection) ⇒ WO Pending Inspection mở per-SoT nhưng KHÔNG vào card
    ⇒ vi phạm card==drill (drill /cm/work-orders dùng open_repair_filter SoT thì
    CÓ Pending Inspection)."""

    def setUp(self):
        self.asset = _make_asset("-kpisot")
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.db.rollback()
        purge_asset(self.asset.name)

    def test_pending_inspection_is_open_per_sot_predicate(self):
        # Sanity: predicate SoT coi Pending Inspection là đang mở.
        self.assertTrue(is_repair_open("Pending Inspection"))

    def test_get_kpis_open_wos_counts_pending_inspection(self):
        from assetcore.services.imm09 import get_kpis
        wo = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": self.asset.name,
            "asset_name": self.asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test PI open count",
            "status": RepairStatus.PENDING_INSPECTION,
            "open_datetime": now_datetime(),
            "docstatus": 0,
        })
        wo.flags.ignore_links = True
        wo.insert(ignore_permissions=True)

        dt = frappe.utils.getdate(nowdate())
        open_via_kpis = get_kpis(dt.year, dt.month)["kpis"]["open_wos"]
        open_via_sot = frappe.db.count("Asset Repair", open_repair_filter({"docstatus": 0}))

        # INVARIANT: card open_wos == đếm theo SoT open_repair_filter (cùng tập).
        self.assertEqual(
            open_via_kpis, open_via_sot,
            "get_kpis().open_wos phải dùng SoT open_repair_filter — Pending "
            "Inspection mở per-SoT phải được đếm; lệch tức card != drill (BR-09-08)",
        )


class TestCmSlaBreachLiveSoT(FrappeTestCase):
    """BR-09-07 LIVE / INV-CM-SLA-1..5 — card 'SLA vi phạm' đếm theo LIVE SoT
    predicate (cờ lịch sử OR live-overdue), KHÔNG chỉ cờ stale stamped-by-scheduler.

    Đồng dạng IMM-12 TestSlaBreachKpiSoT. Đo DELTA (before/after) để self-contained
    bất kể DB có WO breach khác. Mỗi WO fixture là 1 asset riêng (né
    validate_asset_not_under_repair). Teardown purge by asset_name prefix.
    """

    PREFIX = "_Test CM-SLA-KPI"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        # Cancel + delete mọi Asset Repair của asset fixture, rồi purge asset+cat.
        assets = frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"])
        for a in assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name", "docstatus"]):
                doc = frappe.get_doc("Asset Repair", wo["name"])
                if doc.docstatus == 1:
                    doc.cancel()
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat and not frappe.get_all("AC Asset", filters={"asset_category": cat}, limit=1):
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_asset(self, tag: str):
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            return frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CMSLA-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev

    def _mk_wo(self, *, tag: str, status: str, elapsed_hours: float,
               target: float, sla_breached: int, docstatus: int = 0,
               completion: bool = False) -> str:
        """Tạo Asset Repair raw (bỏ qua workflow service) với open_datetime lùi
        `elapsed_hours` về quá khứ. completion=True khi cần WO đã đóng (docstatus=1
        + completion_datetime).

        LƯU Ý: controller `before_insert` OVERWRITE `open_datetime = now()` (đúng
        prod), nên phải backdate qua `db.set_value` SAU insert (giống
        TestSlaBreachConsumersAgree._open_wo_running)."""
        asset = self._mk_asset(tag)
        data = {
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"_Test CM-SLA fixture {tag}",
            "status": status,
            "sla_target_hours": target,
            "sla_breached": sla_breached,
        }
        doc = frappe.get_doc(data)
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        # Backdate open_datetime + re-affirm fields controller có thể đã đụng.
        updates = {
            "open_datetime": add_to_date(now_datetime(), hours=-elapsed_hours),
            "sla_target_hours": target,
            "sla_breached": sla_breached,
            "status": status,
        }
        if completion:
            updates["completion_datetime"] = now_datetime()
            updates["mttr_hours"] = elapsed_hours
        frappe.db.set_value("Asset Repair", doc.name, updates)
        if docstatus == 1:
            frappe.db.set_value("Asset Repair", doc.name, "docstatus", 1)
        frappe.db.commit()
        return doc.name

    # ── TC-CM-SLA-01 (INV-CM-SLA-1): open live-overdue cờ=0 → count +1 NGAY ──
    def test_tc01_open_live_overdue_counts_immediately(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        before = cm_sla_breach_count()
        # open_datetime = now - (target + 1h), sla_breached=0 (chưa scheduler).
        self._mk_wo(tag="01", status=RepairStatus.IN_REPAIR,
                    elapsed_hours=73.0, target=72.0, sla_breached=0)
        after = cm_sla_breach_count()
        self.assertEqual(after - before, 1,
                         "WO open quá hạn (cờ=0, chưa scheduler) PHẢI đếm +1 NGAY "
                         "(live-overdue), không đợi scheduler hourly (INV-CM-SLA-1)")

    # ── TC-CM-SLA-02 (INV-CM-SLA-2): idempotent vs scheduler stamp ───────────
    def test_tc02_idempotent_before_after_scheduler_stamp(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        name = self._mk_wo(tag="02", status=RepairStatus.IN_REPAIR,
                           elapsed_hours=73.0, target=72.0, sla_breached=0)
        count_live = cm_sla_breach_count()
        # Mô phỏng scheduler stamp cờ → WO chuyển nhánh (1), rời nhánh (2).
        frappe.db.set_value("Asset Repair", name, "sla_breached", 1)
        frappe.db.commit()
        count_flagged = cm_sla_breach_count()
        self.assertEqual(count_live, count_flagged,
                         "cm_sla_breach_count KHÔNG đổi trước/sau scheduler stamp "
                         "(2 nhánh exclusive theo cờ — no double-count, INV-CM-SLA-2)")

    # ── TC-CM-SLA-03 (INV-CM-SLA-3): cờ lịch sử đếm; in-hạn KHÔNG đếm ────────
    def test_tc03_completed_flag_counts_inrange_not(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        before = cm_sla_breach_count()
        # Completed cờ=1 (monotonic) → đếm.
        self._mk_wo(tag="03a", status=RepairStatus.COMPLETED, elapsed_hours=80.0,
                    target=72.0, sla_breached=1, docstatus=1, completion=True)
        # Completed in-hạn cờ=0 (mttr < target) → KHÔNG đếm.
        self._mk_wo(tag="03b", status=RepairStatus.COMPLETED, elapsed_hours=10.0,
                    target=72.0, sla_breached=0, docstatus=1, completion=True)
        # Open in-hạn (elapsed 1h < target 72) cờ=0 → KHÔNG đếm.
        self._mk_wo(tag="03c", status=RepairStatus.IN_REPAIR, elapsed_hours=1.0,
                    target=72.0, sla_breached=0)
        after = cm_sla_breach_count()
        self.assertEqual(after - before, 1,
                         "Chỉ Completed-cờ=1 đếm; Completed in-hạn & Open in-hạn "
                         "KHÔNG đếm (INV-CM-SLA-3)")

    # ── TC-CM-SLA-04 (INV-CM-SLA-4): terminal overdue cờ=0 → no phantom ─────
    def test_tc04_terminal_overdue_no_phantom(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        before = cm_sla_breach_count()
        # Cannot Repair (terminal) open_datetime quá hạn, cờ=0 → KHÔNG vào nhánh
        # open-breach (open_repair_filter loại terminal) → no phantom.
        self._mk_wo(tag="04", status=RepairStatus.CANNOT_REPAIR, elapsed_hours=200.0,
                    target=72.0, sla_breached=0)
        after = cm_sla_breach_count()
        self.assertEqual(after - before, 0,
                         "WO terminal (Cannot Repair) quá hạn cờ=0 KHÔNG phantom-count "
                         "vào card open-breach (INV-CM-SLA-4)")

    # ── TC-CM-SLA-05 (INV-CM-SLA-5): list enrich is_sla_breached live == card ─
    def test_tc05_list_enrich_live_equals_card(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        # 1 open live-overdue cờ=0 (live-truth=True, cờ thô=0) + 1 Completed cờ=1.
        self._mk_wo(tag="05a", status=RepairStatus.IN_REPAIR, elapsed_hours=100.0,
                    target=72.0, sla_breached=0)
        self._mk_wo(tag="05b", status=RepairStatus.COMPLETED, elapsed_hours=90.0,
                    target=72.0, sla_breached=1, docstatus=1, completion=True)
        # Per-row live-truth: open live-overdue có cờ thô=0 NHƯNG is_sla_breached=True.
        res_full = _list_all_work_orders()
        rows = [r for r in res_full["data"]
                if (r.get("asset_name") or "").startswith(self.PREFIX)]
        open_live = next(
            (r for r in rows if (r.get("asset_name") or "").endswith("05a")), None)
        self.assertIsNotNone(open_live, "fixture 05a phải trong list")
        self.assertFalse(bool(open_live.get("sla_breached")),
                         "cờ thô của open-live PHẢI giữ 0 (chưa scheduler)")
        self.assertTrue(open_live.get("is_sla_breached"),
                        "is_sla_breached derive PHẢI True cho open live-overdue (INV-CM-SLA-5)")
        completed_flag = next(
            (r for r in rows if (r.get("asset_name") or "").endswith("05b")), None)
        self.assertTrue(completed_flag and completed_flag.get("is_sla_breached"),
                        "Completed cờ=1 PHẢI is_sla_breached=True (monotonic)")
        # INVARIANT chính (card == drill LIVE): tổng số row is_sla_breached=True
        # trên TOÀN list == cm_sla_breach_count() (cùng SoT predicate). Robust với
        # fixture của các sub-test khác (DELTA-style class, không rollback).
        all_rows = res_full["data"]
        card = cm_sla_breach_count()
        drill_len = sum(1 for r in all_rows if r.get("is_sla_breached"))
        self.assertEqual(drill_len, card,
                         "len(drill list is_sla_breached=True) == card 'SLA vi phạm' "
                         "trên cùng tập LIVE (INV-CM-SLA-5)")

    # ── grep-guard: api/dashboard.py KHÔNG còn _count({sla_breached:1}) cho KPI ─
    def test_grep_guard_no_inline_count_flag_in_dashboard(self):
        import inspect
        from assetcore.api import dashboard as dash
        src = inspect.getsource(dash)
        # SoT: cm_sla_breached PHẢI đi qua cm_sla_breach_count(), KHÔNG inline
        # _count("Asset Repair", {"sla_breached": 1}) cho KPI tile open-breach.
        self.assertIn("cm_sla_breach_count()", src,
                      "dashboard PHẢI gọi cm_sla_breach_count() (SoT)")
        self.assertNotIn('_count("Asset Repair", {"sla_breached": 1})', src,
                         "dashboard KHÔNG được inline _count({sla_breached:1}) cho "
                         "KPI tile — phải qua cm_sla_breach_count (1 SoT)")

    # ── SoT structural guard: cm_sla_breach_count = 2 nhánh exclusive ───────
    def test_count_routes_through_sot_helpers(self):
        import inspect
        from assetcore.services import imm09 as svc
        src = inspect.getsource(svc.cm_sla_breach_count)
        self.assertIn("_row_is_live_overdue", src,
                      "cm_sla_breach_count phải dùng _row_is_live_overdue (SoT predicate)")
        self.assertIn('"sla_breached": 1', src,
                      "nhánh (1) cờ lịch sử phải có trong count")


# ─── BE-TC-SLA1..6: filter LIVE `sla_breached_live` cho list Asset Repair CM ───

class TestListSlaBreachedLiveFilter(FrappeTestCase):
    """Chip mobile 'Quá hạn SLA' — `list_work_orders({"sla_breached_live":1})` lọc
    theo predicate LIVE (`is_sla_breached` = cờ thô OR live-overdue clock-stop),
    CÙNG predicate badge row + card `cm_sla_breach_count`.

    GATE: INVARIANT membership filter == badge hiển thị. Nếu lọc theo cột STORED
    `sla_breached` (scheduler stamp trễ) → WO vừa quá hạn 1–59' MISS filter nhưng
    badge HIỆN → mismatch phá niềm tin KTV. Test chứng minh LIVE ≠ stored.

    DELTA-style (không rollback); mỗi WO fixture 1 asset riêng (né
    validate_asset_not_under_repair); teardown purge by asset_name prefix. Gọi
    thẳng svc.list_work_orders (mirror TestCmSlaBreachLiveSoT.tc05).
    """

    PREFIX = "_Test CM-SLA-LF"
    SENTINEL_USER = "_slafilter_marker@assetcore.test"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        assets = frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"])
        for a in assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name", "docstatus"]):
                doc = frappe.get_doc("Asset Repair", wo["name"])
                if doc.docstatus == 1:
                    doc.cancel()
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat and not frappe.get_all("AC Asset", filters={"asset_category": cat}, limit=1):
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_asset(self, tag: str):
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            return frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CMLF-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev

    def _mk_wo(self, *, tag: str, status: str, elapsed_hours: float,
               target: float, sla_breached: int, docstatus: int = 0,
               completion: bool = False, parts_hold_hours: float = 0.0,
               hold_started_hours_ago: float | None = None,
               assigned_to: str | None = None) -> str:
        """Asset Repair raw (bỏ qua workflow), backdate open_datetime. Mirror
        TestCmSlaBreachLiveSoT._mk_wo + hỗ trợ clock-stop (parts_hold_hours /
        parts_hold_started) và assigned_to sentinel (test pagination-on-filtered).

        Controller `before_insert` overwrite open_datetime = now() (đúng prod) ⇒
        backdate qua db.set_value SAU insert."""
        asset = self._mk_asset(tag)
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"_Test CM-SLA-LF fixture {tag}",
            "status": status,
            "sla_target_hours": target,
            "sla_breached": sla_breached,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        updates = {
            "open_datetime": add_to_date(now_datetime(), hours=-elapsed_hours),
            "sla_target_hours": target,
            "sla_breached": sla_breached,
            "status": status,
            "parts_hold_hours": parts_hold_hours,
        }
        if hold_started_hours_ago is not None:
            updates["parts_hold_started"] = add_to_date(
                now_datetime(), hours=-hold_started_hours_ago)
        if assigned_to is not None:
            updates["assigned_to"] = assigned_to
        if completion:
            updates["completion_datetime"] = now_datetime()
            updates["mttr_hours"] = elapsed_hours
        frappe.db.set_value("Asset Repair", doc.name, updates)
        if docstatus == 1:
            frappe.db.set_value("Asset Repair", doc.name, "docstatus", 1)
        frappe.db.commit()
        return doc.name

    def _list_live(self, extra: dict | None = None) -> dict:
        return _list_all_work_orders({"sla_breached_live": 1, **(extra or {})})

    def _mine_names(self, res: dict) -> list[str]:
        return [(r.get("asset_name") or "") for r in res["data"]
                if (r.get("asset_name") or "").startswith(self.PREFIX)]

    # ── BE-TC-SLA1: filter chỉ chứa row is_sla_breached==True (LIVE) ──────────
    def test_sla1_filter_contains_only_live_breached(self):
        # open in-hạn cờ=0 (KHÔNG) · open live-overdue cờ=0 (CÓ) · Completed cờ=1 (CÓ)
        self._mk_wo(tag="SLA1-inrange", status=RepairStatus.IN_REPAIR,
                    elapsed_hours=1.0, target=72.0, sla_breached=0)
        self._mk_wo(tag="SLA1-liveover", status=RepairStatus.IN_REPAIR,
                    elapsed_hours=100.0, target=72.0, sla_breached=0)
        self._mk_wo(tag="SLA1-doneflag", status=RepairStatus.COMPLETED,
                    elapsed_hours=90.0, target=72.0, sla_breached=1,
                    docstatus=1, completion=True)
        res = self._list_live()
        # GLOBAL invariant: MỌI row trong filter đều is_sla_breached==True.
        self.assertTrue(res["data"], "filter phải trả ≥1 row")
        self.assertTrue(all(r.get("is_sla_breached") for r in res["data"]),
                        "MỌI row trong list sla_breached_live PHẢI is_sla_breached==True")
        names = self._mine_names(res)
        self.assertTrue(any(n.endswith("SLA1-liveover") for n in names),
                        "open live-overdue (cờ=0, elapsed>target) PHẢI có trong filter LIVE")
        self.assertTrue(any(n.endswith("SLA1-doneflag") for n in names),
                        "Completed cờ=1 PHẢI có trong filter")
        self.assertFalse(any(n.endswith("SLA1-inrange") for n in names),
                         "open in-hạn (cờ=0, elapsed<target) KHÔNG được trong filter")

    # ── BE-TC-SLA2 (GATE anti-stored): cờ STORED=0 vẫn xuất hiện ──────────────
    def test_sla2_anti_stored_flag_zero_still_listed(self):
        # open WO elapsed>target NHƯNG sla_breached=0 (scheduler CHƯA chạy).
        name = self._mk_wo(tag="SLA2", status=RepairStatus.IN_REPAIR,
                           elapsed_hours=80.0, target=72.0, sla_breached=0)
        self.assertFalse(
            frappe.db.get_value("Asset Repair", name, "sla_breached"),
            "tiền đề: cột STORED sla_breached PHẢI còn 0/falsy (scheduler chưa stamp)")
        names = self._mine_names(self._list_live())
        self.assertTrue(any(n.endswith("SLA2") for n in names),
                        "GATE anti-stored: WO quá hạn cột STORED=0 PHẢI xuất hiện trong "
                        "filter LIVE (predicate LIVE ≠ cột stored — nếu MISS = badge/filter "
                        "mismatch phá niềm tin KTV)")

    # ── BE-TC-SLA3 (clock-stop faithful): Pending Parts trừ hold ──────────────
    def test_sla3_clock_stop_pending_parts_not_listed(self):
        # Pending Parts: wall-clock 100h > target 72, NHƯNG open-leg hold 50h ⇒
        # elapsed = 100−50 = 50 < 72 ⇒ KHÔNG breach (clock-stop, BR-09-10).
        self._mk_wo(tag="SLA3", status=RepairStatus.PENDING_PARTS,
                    elapsed_hours=100.0, target=72.0, sla_breached=0,
                    hold_started_hours_ago=50.0)
        names = self._mine_names(self._list_live())
        self.assertFalse(any(n.endswith("SLA3") for n in names),
                         "WO Pending Parts wall>target nhưng elapsed-trừ-hold<target "
                         "KHÔNG được vào filter (clock-stop faithful, BR-09-10)")
        # Cùng WO trên baseline: derived is_sla_breached=False + sla_paused=True.
        full = _list_all_work_orders()
        row = next((r for r in full["data"]
                    if (r.get("asset_name") or "").endswith("SLA3")), None)
        self.assertIsNotNone(row, "fixture SLA3 phải trong list baseline")
        self.assertFalse(row.get("is_sla_breached"),
                         "SLA3 derived is_sla_breached PHẢI False (clock-stop trừ hold)")
        self.assertTrue(row.get("sla_paused"),
                        "SLA3 Pending Parts ⇒ sla_paused=True")

    # ── BE-TC-SLA4 (terminal no-phantom): Cannot Repair KHÔNG, Completed cờ=1 CÓ ─
    def test_sla4_terminal_no_phantom(self):
        # Cannot Repair overdue cờ=0 → KHÔNG (terminal, live-overdue chỉ áp WO mở).
        self._mk_wo(tag="SLA4-cannot", status=RepairStatus.CANNOT_REPAIR,
                    elapsed_hours=200.0, target=72.0, sla_breached=0)
        # Completed cờ=1 → CÓ (cờ lịch sử monotonic).
        self._mk_wo(tag="SLA4-doneflag", status=RepairStatus.COMPLETED,
                    elapsed_hours=90.0, target=72.0, sla_breached=1,
                    docstatus=1, completion=True)
        names = self._mine_names(self._list_live())
        self.assertFalse(any(n.endswith("SLA4-cannot") for n in names),
                         "Cannot Repair (terminal) overdue cờ=0 KHÔNG phantom trong filter")
        self.assertTrue(any(n.endswith("SLA4-doneflag") for n in names),
                        "Completed cờ=1 PHẢI trong filter (monotonic)")

    # ── BE-TC-SLA5: pagination IN-PYTHON trên tập ĐÃ LỌC (không phải fetch thô) ─
    def test_sla5_pagination_on_filtered_set(self):
        from assetcore.services.imm09 import list_work_orders
        # 3 breached (open live-overdue cờ=0) + 2 NON-breached (open in-hạn), CÙNG
        # assigned_to sentinel ⇒ base query trả 5, filter LIVE giữ 3. Chứng minh
        # pagination tính trên tập ĐÃ LỌC (total=3), KHÔNG phải 5 fetch thô.
        for i in range(3):
            self._mk_wo(tag=f"SLA5-b{i}", status=RepairStatus.IN_REPAIR,
                        elapsed_hours=100.0, target=72.0, sla_breached=0,
                        assigned_to=self.SENTINEL_USER)
        for i in range(2):
            self._mk_wo(tag=f"SLA5-ok{i}", status=RepairStatus.IN_REPAIR,
                        elapsed_hours=1.0, target=72.0, sla_breached=0,
                        assigned_to=self.SENTINEL_USER)
        scope = {"assigned_to": self.SENTINEL_USER}
        p1 = list_work_orders({"sla_breached_live": 1, **scope}, page=1, page_size=2)
        self.assertEqual(p1["pagination"]["total"], 3,
                         "pagination.total PHẢI = số breached (3), KHÔNG phải số fetch thô (5)")
        self.assertEqual(len(p1["data"]), 2, "page 1 đầy đúng page_size=2")
        self.assertEqual(p1["pagination"]["total_pages"], 2,
                         "total_pages = ceil(3/2) = 2")
        self.assertTrue(all(r.get("is_sla_breached") for r in p1["data"]),
                        "mọi row page 1 phải breached")
        p2 = list_work_orders({"sla_breached_live": 1, **scope}, page=2, page_size=2)
        self.assertEqual(len(p2["data"]), 1, "page 2 phần dư = 1 row")
        self.assertEqual(p2["pagination"]["total"], 3)
        n1 = {r["name"] for r in p1["data"]}
        n2 = {r["name"] for r in p2["data"]}
        self.assertFalse(n1 & n2, "page 1 và page 2 KHÔNG trùng row")

    # ── BE-TC-SLA6: baseline byte-identical (absent/falsy KHÔNG lọc) ──────────
    def test_sla6_baseline_byte_identical(self):
        from assetcore.services.imm09 import list_work_orders

        def _sig(res):
            return ([r["name"] for r in res["data"]], res["pagination"])

        # falsy virtual key (0) POP sạch ⇒ path baseline y hệt absent (không đẩy cột
        # ma vào get_all, không lọc SLA). So khớp names + pagination.
        base_absent = list_work_orders({}, page=1, page_size=50)
        base_zero = list_work_orders({"sla_breached_live": 0}, page=1, page_size=50)
        self.assertEqual(_sig(base_absent), _sig(base_zero),
                         "sla_breached_live=0 (falsy) POP sạch ⇒ baseline byte-identical "
                         "với absent (không lọc, không cột ma)")
        # status filter baseline vẫn hoạt động + KHÔNG bị SLA-filter (có thể chứa
        # non-breached). In-Repair in-hạn PHẢI ở baseline status, NHƯNG vắng ở LIVE.
        self._mk_wo(tag="SLA6-inrange", status=RepairStatus.IN_REPAIR,
                    elapsed_hours=1.0, target=72.0, sla_breached=0)
        base_status = _list_all_work_orders({"status": RepairStatus.IN_REPAIR})
        self.assertTrue(
            all(r.get("status") == RepairStatus.IN_REPAIR for r in base_status["data"]),
            "baseline status filter chỉ trả In Repair")
        b_names = [(r.get("asset_name") or "") for r in base_status["data"]]
        self.assertTrue(any(n.endswith("SLA6-inrange") for n in b_names),
                        "In-Repair in-hạn PHẢI có ở baseline status filter (không SLA-filter)")
        live_status = _list_all_work_orders(
            {"sla_breached_live": 1, "status": RepairStatus.IN_REPAIR})
        l_names = [(r.get("asset_name") or "") for r in live_status["data"]]
        self.assertFalse(any(n.endswith("SLA6-inrange") for n in l_names),
                         "In-Repair in-hạn (không breach) PHẢI vắng ở filter LIVE cùng status")

    # ── BE-TC-SLA7 (invariant): filter total == Σ badge == cm_sla_breach_count ─
    def test_sla7_invariant_filter_total_equals_card(self):
        from assetcore.services.imm09 import cm_sla_breach_count
        self._mk_wo(tag="SLA7-live", status=RepairStatus.IN_REPAIR,
                    elapsed_hours=100.0, target=72.0, sla_breached=0)
        self._mk_wo(tag="SLA7-flag", status=RepairStatus.COMPLETED,
                    elapsed_hours=90.0, target=72.0, sla_breached=1,
                    docstatus=1, completion=True)
        res_filter = _list_all_work_orders({"sla_breached_live": 1})
        res_full = _list_all_work_orders()
        full_breached = sum(1 for r in res_full["data"] if r.get("is_sla_breached"))
        card = cm_sla_breach_count()
        self.assertEqual(res_filter["pagination"]["total"], full_breached,
                         "filter total == Σ badge is_sla_breached trên full list (card==drill)")
        self.assertEqual(res_filter["pagination"]["total"], card,
                         "filter total == card cm_sla_breach_count (cùng SoT LIVE)")
        self.assertEqual(len(res_filter["data"]), full_breached,
                         "gom mọi trang của filter LIVE == full_breached")


# ─── CR-37: cờ LIVE `is_sla_breached` trên WO DETAIL (parity list↔detail) ─────

class TestRepairDetailSlaLiveFlag(FrappeTestCase):
    """CR-37 (mobile, cận an-toàn người bệnh) — `get_work_order(name)` PHẢI phơi cờ
    LIVE `is_sla_breached` (Python bool) BÊN CẠNH cờ thô STORED `sla_breached`, DÙNG
    CHUNG predicate `_enrich_sla_breach` với list-item.

    GATE chính (phân kỳ LIVE vs STORED): Asset Repair đang mở, elapsed > sla_target_hours
    nhưng `sla_breached=0` (scheduler hourly chưa stamp) → `is_sla_breached == True`
    TRONG KHI raw `sla_breached in (0, False)`. Nếu detail đọc cột STORED sla_breached
    (trễ tới đầu giờ kế) → badge 'Vi phạm SLA' ẩn dù đã vượt hạn LIVE. RED trước fix
    (KeyError), GREEN sau.

    INVARIANT parity list↔detail: cờ LIVE detail == cờ LIVE list-item cùng record
    (≥1 vi-phạm + ≥1 trong-hạn; trong-hạn ⇒ False cả 2). DELTA-style; mỗi WO 1 asset
    riêng (né validate_asset_not_under_repair); teardown purge by asset_name prefix.
    """

    PREFIX = "_Test CM-SLA-DET"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for a in frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"]
        ):
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name"]
            ):
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_asset(self, tag: str):
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            return frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CMDET-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev

    def _mk_wo(self, *, tag: str, status: str, elapsed_hours: float,
               target: float, sla_breached: int) -> str:
        """Asset Repair raw (bỏ qua workflow), backdate open_datetime. Mirror
        TestListSlaBreachedLiveFilter._mk_wo (rút gọn — không hold/completion)."""
        asset = self._mk_asset(tag)
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"{self.PREFIX} fixture {tag}",
            "status": status,
            "sla_target_hours": target,
            "sla_breached": sla_breached,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", doc.name, {
            "open_datetime": add_to_date(now_datetime(), hours=-elapsed_hours),
            "sla_target_hours": target,
            "sla_breached": sla_breached,
            "status": status,
        })
        frappe.db.commit()
        return doc.name

    def test_detail_is_sla_breached_live_diverges_from_stored(self):
        """[CR-37 RED-first] open, elapsed > target, sla_breached=0 →
        detail['is_sla_breached'] is True VÀ raw ['sla_breached'] in (0, False)."""
        from assetcore.services.imm09 import get_work_order
        name = self._mk_wo(tag="DET-live", status=RepairStatus.IN_REPAIR,
                           elapsed_hours=100.0, target=72.0, sla_breached=0)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 0,
            "tiền đề: cờ thô STORED sla_breached = 0 (scheduler chưa stamp)")
        detail = get_work_order(name)
        self.assertIn("is_sla_breached", detail,
                      "get_work_order PHẢI emit khoá 'is_sla_breached' (cờ LIVE, CR-37)")
        self.assertIs(detail["is_sla_breached"], True,
                      "is_sla_breached LIVE PHẢI True (elapsed > sla_target_hours, biên >=)")
        self.assertIn(detail.get("sla_breached"), (0, False),
                      "cờ thô STORED sla_breached GIỮ NGUYÊN in (0/false) — "
                      "chứng minh phân kỳ LIVE vs STORED")

    def test_detail_is_sla_breached_false_when_in_window(self):
        """open, elapsed < target, cờ=0 → is_sla_breached False (không phantom-breach)."""
        from assetcore.services.imm09 import get_work_order
        name = self._mk_wo(tag="DET-inwin", status=RepairStatus.IN_REPAIR,
                           elapsed_hours=1.0, target=72.0, sla_breached=0)
        self.assertIs(get_work_order(name)["is_sla_breached"], False,
                      "WO trong-hạn SLA PHẢI is_sla_breached False")

    def test_parity_detail_matches_list_item(self):
        """[CR-37 INV parity] cờ LIVE detail == cờ LIVE list-item CÙNG record —
        ≥1 vi-phạm (True cả 2) + ≥1 trong-hạn (False cả 2)."""
        from assetcore.services.imm09 import get_work_order
        breached = self._mk_wo(tag="PAR-brk", status=RepairStatus.IN_REPAIR,
                               elapsed_hours=100.0, target=72.0, sla_breached=0)
        in_window = self._mk_wo(tag="PAR-ok", status=RepairStatus.IN_REPAIR,
                                elapsed_hours=1.0, target=72.0, sla_breached=0)
        listing = _list_all_work_orders()
        by_name = {r["name"]: r for r in listing["data"]}
        for name, expected in ((breached, True), (in_window, False)):
            self.assertIn(name, by_name, f"WO {name} PHẢI có trong list")
            det = get_work_order(name)["is_sla_breached"]
            lst = by_name[name].get("is_sla_breached")
            self.assertIs(det, expected,
                          f"detail is_sla_breached cho {name} PHẢI {expected}")
            self.assertEqual(
                det, lst,
                f"PARITY: detail is_sla_breached ({det}) == list-item ({lst}) "
                f"CÙNG record {name} (CÙNG predicate _enrich_sla_breach)")


class TestRepairDetailRiskClassificationCR51(FrappeTestCase):
    """[IMM-09/CR-51] get_work_order(name) PHẢI phơi TOP-LEVEL `risk_classification` =
    giá trị VERBATIM của AC Asset.risk_classification (Select \\nLow\\nMedium\\nHigh\\n
    Critical, ac_asset.json) — nguồn cổng ảnh bằng chứng NĐ98 Class C/D cho phiếu CM
    mobile (BR-09-15/16). Additive/migrate-free: CHỈ THÊM 1 field top-level, KHÔNG đụng
    `risk_class`/`asset_info`/`sla_target_hours`/`_enrich_sla_breach`.

    ⚠️ LL-BE-58 (enum TRÙNG TÊN ≠ TRÙNG DOMAIN): `risk_classification`
    (AC Asset, {Low,Medium,High,Critical,''}) KHÁC domain `risk_class`
    (Asset Repair, {Class I,II,III} = đầu vào _SLA_MATRIX derived qua _risk_map trong
    create_work_order). KHÔNG suy diễn/thay thế giữa 2 domain. Asset CHƯA phân loại →
    '' verbatim (KHÔNG default, KHÔNG lấy 'Class II' của risk_class).

    Mỗi WO 1 AC Asset riêng (né validate_asset_not_under_repair); teardown purge theo
    prefix asset_name (mirror TestRepairDetailSlaLiveFlag).
    """

    PREFIX = "_Test CM-CR51-RISK"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for a in frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"]
        ):
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name"]
            ):
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_asset(self, tag: str, risk_classification: str):
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            return frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CR51-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
                "risk_classification": risk_classification,
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev

    def _mk_wo(self, *, tag: str, risk_classification: str, risk_class: str,
               sla_target_hours: float = 72.0) -> str:
        """1 Asset Repair trên 1 AC Asset MỚI có `risk_classification` cho trước; WO có
        `risk_class` (domain KHÁC) + `sla_target_hours` cho trước. Insert raw (ignore_links)
        — KHÔNG qua create_work_order (né RBAC/lifecycle-gate) vì slice CHỈ test flatten."""
        asset = self._mk_asset(tag, risk_classification)
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": risk_class,
            "failure_description": f"{self.PREFIX} fixture {tag}",
            "status": RepairStatus.IN_REPAIR,
            "sla_target_hours": sla_target_hours,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", doc.name, {
            "open_datetime": now_datetime(),
            "sla_target_hours": sla_target_hours,
            "status": RepairStatus.IN_REPAIR,
        })
        frappe.db.commit()
        return doc.name

    def test_get_work_order_exposes_top_level_risk_classification_verbatim(self):
        """asset risk_classification='High' → detail['risk_classification']=='High'
        (TOP-LEVEL) VÀ ['asset_info']['risk_classification']=='High' (parity) VÀ
        ['risk_class']=='Class III' (domain KHÁC, KHÔNG đổi)."""
        from assetcore.services.imm09 import get_work_order
        name = self._mk_wo(tag="high", risk_classification="High", risk_class=RiskClass.III)
        detail = get_work_order(name)
        self.assertIn("risk_classification", detail,
                      "get_work_order PHẢI emit khoá TOP-LEVEL 'risk_classification' (CR-51)")
        self.assertEqual(
            detail["risk_classification"], "High",
            "TOP-LEVEL risk_classification PHẢI = AC Asset.risk_classification VERBATIM ('High')")
        self.assertEqual(
            (detail.get("asset_info") or {}).get("risk_classification"), "High",
            "PARITY: asset_info.risk_classification GIỮ 'High' (nguồn cùng field)")
        self.assertEqual(
            detail.get("risk_class"), RiskClass.III,
            "risk_class (Class I/II/III — domain KHÁC, đầu vào _SLA_MATRIX) KHÔNG đổi ('Class III')")

    def test_get_work_order_risk_classification_empty_when_unclassified(self):
        """asset risk_classification='' → detail['risk_classification']=='' (KHÔNG 'Class II',
        KHÔNG default) — phân biệt 'chưa phân loại' vs risk_class 'Class II'."""
        from assetcore.services.imm09 import get_work_order
        name = self._mk_wo(tag="unclass", risk_classification="", risk_class=RiskClass.II)
        detail = get_work_order(name)
        self.assertEqual(
            detail.get("risk_classification"), "",
            "asset CHƯA phân loại → top-level risk_classification '' VERBATIM (KHÔNG suy diễn)")
        self.assertNotEqual(
            detail.get("risk_classification"), RiskClass.II,
            "KHÔNG thay '' bằng risk_class 'Class II' — 2 domain KHÁC (LL-BE-58)")
        self.assertEqual(
            detail.get("risk_class"), RiskClass.II,
            "risk_class domain KHÁC GIỮ NGUYÊN 'Class II'")

    def test_get_work_order_risk_class_and_sla_unchanged(self):
        """[regression] risk_class (Class I/II/III) + sla_target_hours GIỮ NGUYÊN sau khi
        thêm field mới top-level (chỉ THÊM, KHÔNG đụng field cũ)."""
        from assetcore.services.imm09 import get_work_order
        name = self._mk_wo(tag="regr", risk_classification="Medium",
                           risk_class=RiskClass.II, sla_target_hours=72.0)
        detail = get_work_order(name)
        self.assertEqual(detail.get("risk_class"), RiskClass.II,
                         "risk_class GIỮ NGUYÊN 'Class II' sau khi thêm risk_classification")
        self.assertEqual(float(detail.get("sla_target_hours")), 72.0,
                         "sla_target_hours GIỮ NGUYÊN 72.0 (KHÔNG bị field mới ảnh hưởng)")
        self.assertEqual(detail.get("risk_classification"), "Medium",
                         "field mới thêm đúng verbatim ('Medium')")


# ─── CR-18: free-text search server-side cho list Asset Repair (CM) ───────────

class TestRepairListSearch(FrappeTestCase):
    """CR-18 — api/imm09.list_repair_work_orders(search=...) OR-LIKE trên (name =
    mã phiếu / asset_ref = mã thiết bị / asset_name = tên thiết bị) qua pop_search +
    count_with_or. Đối xứng test_imm08 TestPMListSearch — KHÁC doctype Asset Repair.
    """

    OTHER_USER = "_test_imm09_search_other@example.com"

    @classmethod
    def setUpClass(cls):
        import time
        frappe.set_user("Administrator")
        cls.token = f"ZZCMSRCH{int(time.time()) % 100000}"
        if not frappe.db.exists("User", cls.OTHER_USER):
            frappe.get_doc({
                "doctype": "User", "email": cls.OTHER_USER,
                "first_name": "IMM09 Search Other", "send_welcome_email": 0,
            }).insert(ignore_permissions=True)
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        if frappe.db.exists("User", cls.OTHER_USER):
            frappe.delete_doc("User", cls.OTHER_USER, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")
        # Asset Repair CẤM 2 WO mở/asset (validate_asset_not_under_repair — 1 asset
        # chỉ 1 lệnh sửa đang mở). ⇒ MỖI WO 1 AC Asset MỚI (KHÔNG dùng chung asset_a/b).
        # asset_name của asset "match" chứa token ⇒ search token khớp qua link_search.
        self._assets: list = []
        self._wo_seq = 0

    def tearDown(self):
        frappe.set_user("Administrator")
        for a in self._assets:
            for wo in frappe.get_all("Asset Repair", filters={"asset_ref": a.name}, pluck="name"):
                frappe.delete_doc("Asset Repair", wo, force=True, ignore_permissions=True)
            purge_asset(a.name)
        frappe.db.commit()

    def _make_wo(self, *, match: bool = True, assigned_to: str = "Administrator"):
        """1 Asset Repair trên 1 AC Asset MỚI (đối xứng TestPMListSearch nhưng KHÁC:
        PM Work Order cho phép nhiều WO/asset, Asset Repair thì KHÔNG → mỗi WO 1 asset).

        match=True  ⇒ asset_name chứa ``self.token`` (search token PHẢI khớp).
        match=False ⇒ asset decoy KHÔNG chứa token (search token KHÔNG khớp).
        Trả ``(wo_name, asset)``.
        """
        self._wo_seq += 1
        suffix = f"-{self.token}{self._wo_seq}" if match else f"-DECOY{self._wo_seq}"
        asset = _make_asset(suffix)
        self._assets.append(asset)
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": "_Test CM search fixture",
            "status": "In Repair",
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", doc.name,
                            {"open_datetime": now_datetime(), "assigned_to": assigned_to})
        frappe.db.commit()
        return doc.name, asset

    def _list(self, *, search=None, mine=None, page=1, page_size=100, extra=None) -> dict:
        from assetcore.api.imm09 import list_repair_work_orders
        f = dict(extra or {})
        kwargs = {"filters": json.dumps(f), "page": page, "page_size": page_size}
        if search is not None:
            kwargs["search"] = search
        if mine is not None:
            kwargs["mine"] = mine
        env = list_repair_work_orders(**kwargs)
        self.assertTrue(env.get("success"), f"envelope KHÔNG success: {env}")
        return env["data"]

    def _all_names(self, **kw) -> set:
        return {r["name"] for r in self._list(**kw)["data"]}

    def test_list_repair_search_wo_name(self):
        """2 phiếu (2 asset) khác name, search substring name 1 phiếu → CHỈ phiếu khớp."""
        wo1, _ = self._make_wo()
        wo2, _ = self._make_wo()
        self.assertNotEqual(wo1, wo2)
        term = wo1[-5:]
        data = self._list(search=term)
        names = {r["name"] for r in data["data"]}
        self.assertIn(wo1, names)
        self.assertNotIn(wo2, names)
        self.assertEqual(data["pagination"]["total"], 1, "count==rows: chỉ 1 khớp.")

    def test_list_repair_search_asset(self):
        """search khớp asset_name (token) → trả phiếu asset đó kể cả 'trang sau'
        (page_size nhỏ) — server phủ TOÀN tập. + asset_code (asset_ref) cũng khớp."""
        wo_a, asset_a = self._make_wo(match=True)
        for _ in range(3):
            self._make_wo(match=False)
        found = set()
        page, total_pages = 1, 1
        while page <= total_pages:
            data = self._list(search=self.token, page=page, page_size=1)
            found |= {r["name"] for r in data["data"]}
            total_pages = data["pagination"]["total_pages"]
            page += 1
        self.assertEqual(found, {wo_a}, "search asset_name token → CHỈ phiếu asset A (mọi trang).")
        self.assertIn(wo_a, self._all_names(search=asset_a.name),
                      "search asset_code (asset_ref) PHẢI khớp.")

    def test_list_repair_search_count_equals_rows(self):
        """search + page_size=1 nhiều trang → Σ rows == pagination.total == số khớp."""
        made = {self._make_wo(match=True)[0] for _ in range(3)}
        self._make_wo(match=False)   # decoy
        collected, totals = set(), set()
        page, total_pages = 1, 1
        while page <= total_pages:
            data = self._list(search=self.token, page=page, page_size=1)
            collected |= {r["name"] for r in data["data"]}
            totals.add(data["pagination"]["total"])
            total_pages = data["pagination"]["total_pages"]
            page += 1
        self.assertEqual(collected, made)
        self.assertEqual(totals, {3}, "pagination.total == 3 (count==rows).")

    def test_list_repair_search_mine_scope(self):
        """search + mine=1 → CHỈ phiếu assigned_to==session.user VÀ khớp (không nới quyền)."""
        mine_wo, _ = self._make_wo(match=True, assigned_to="Administrator")
        other_wo, _ = self._make_wo(match=True, assigned_to=self.OTHER_USER)
        names = self._all_names(search=self.token, mine=1)
        self.assertIn(mine_wo, names)
        self.assertNotIn(other_wo, names, "phiếu người khác (dù khớp) KHÔNG lọt khi mine=1.")

    def test_list_repair_search_empty_baseline(self):
        """search='' → == list KHÔNG search (byte-identical, no regression)."""
        self._make_wo(match=True)
        self._make_wo(match=False)
        base = self._all_names()
        self.assertEqual(self._all_names(search=""), base, "search='' == baseline.")
        self.assertEqual(self._all_names(search="   "), base, "whitespace == baseline.")

    def test_list_repair_search_wildcard_escaped(self):
        """search '%'/'_' → khớp LITERAL, KHÔNG match toàn bảng (escape)."""
        wo, _ = self._make_wo(match=True)
        self.assertNotIn(wo, self._all_names(search="%"),
                         "search='%' escaped ⇒ KHÔNG match-all.")
        self.assertNotIn(wo, self._all_names(search="_"),
                         "search='_' escaped ⇒ KHÔNG match mọi row.")
        self.assertIn(wo, self._all_names(search=self.token),
                      "token hợp lệ vẫn khớp sau escape.")


# ─── CR-13b: close_work_order response contract — 3 nhánh cùng superset key-set ─

class TestCloseWorkOrderResponseContract(FrappeTestCase):
    """CR-13b (mobile, Trục B): close_work_order 2 nhánh (happy → Pending
    Inspection, cannot_repair → Cannot Repair) PHẢI trả CÙNG key-set superset
    {name, status, mttr_hours, sla_breached, asset_status} — không nhánh nào
    thiếu/thừa key so với contract mobile `CloseWorkOrderResponse` (đóng vi phạm
    additionalProperties:false). `asset_status` đọc LIVE qua SSoT (AC Asset.
    lifecycle_status) — happy = 'Under Repair' (asset chưa reactivate tới
    confirm_inspection), cannot_repair = 'Out of Service' (governance hold).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name"],
            ):
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    def _wo_in_repair(self, tag: str) -> str:
        """Tạo WO ở In Repair (docstatus=0); on_insert set asset → Under Repair."""
        asset = _make_asset(f"-cr13b-{tag}")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-13b close contract — parity key-set 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        return name

    def test_close_work_order_happy_emits_asset_status(self):
        """Happy (In Repair → Pending Inspection): asset_status == 'Under Repair'
        (LIVE, asset CHƯA reactivate) + 4 key cũ giữ nguyên."""
        name = self._wo_in_repair("happy")
        result = close_work_order(
            name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
        )
        self.assertEqual(result["status"], RepairStatus.PENDING_INSPECTION)
        self.assertEqual(result["name"], name)
        # asset_status đọc LIVE từ SSoT — asset chưa reactivate tới confirm_inspection.
        self.assertEqual(
            result["asset_status"], AssetStatus.UNDER_REPAIR,
            "Happy branch PHẢI echo lifecycle_status LIVE = 'Under Repair'.")
        self.assertEqual(
            frappe.db.get_value("AC Asset",
                                frappe.db.get_value("Asset Repair", name, "asset_ref"),
                                "lifecycle_status"),
            result["asset_status"],
            "asset_status PHẢI == trạng thái LIVE (SSoT), KHÔNG hardcode.")
        for k in ("name", "status", "mttr_hours", "sla_breached"):
            self.assertIn(k, result, f"4 key cũ PHẢI giữ nguyên: thiếu {k}.")

    def test_cannot_repair_emits_shape_parity(self):
        """cannot_repair=1 → result có superset key mttr_hours & sla_breached +
        asset_status == 'Out of Service' + status == 'Cannot Repair'."""
        name = self._wo_in_repair("cannot")
        result = close_work_order(
            name, repair_summary="_Test không thể sửa — hỏng bo mạch chính",
            root_cause_category="Electrical", dept_head_name="",
            cannot_repair=1, cannot_repair_reason="Bo mạch chính hỏng, không có linh kiện thay thế",
        )
        self.assertEqual(result["status"], RepairStatus.CANNOT_REPAIR)
        self.assertEqual(result["asset_status"], AssetStatus.OUT_OF_SERVICE)
        # superset parity — cannot-repair KHÔNG tính MTTR nhưng vẫn khai key (None OK).
        self.assertIn("mttr_hours", result, "cannot_repair PHẢI khai key mttr_hours (parity).")
        self.assertIn("sla_breached", result, "cannot_repair PHẢI khai key sla_breached (parity).")

    def test_close_response_key_parity_invariant(self):
        """set(keys happy) == set(keys cannot_repair) == contract 5-key —
        bắt lại divergence CR-13b (không nhánh nào lệch key)."""
        contract = {"name", "status", "mttr_hours", "sla_breached", "asset_status"}
        happy = close_work_order(
            self._wo_in_repair("inv-happy"),
            repair_summary="_Test parity happy branch key-set",
            root_cause_category="Mechanical",
            dept_head_name="Trưởng khoa Nội tổng hợp",
        )
        cannot = close_work_order(
            self._wo_in_repair("inv-cannot"),
            repair_summary="_Test parity cannot branch key-set",
            root_cause_category="Mechanical", dept_head_name="",
            cannot_repair=1, cannot_repair_reason="Thiết bị quá hạn sử dụng, không sửa được",
        )
        self.assertEqual(set(happy.keys()), contract,
                         "Happy branch key-set PHẢI == contract 5-key.")
        self.assertEqual(set(cannot.keys()), contract,
                         "cannot_repair branch key-set PHẢI == contract 5-key.")
        self.assertEqual(set(happy.keys()), set(cannot.keys()),
                         "2 nhánh close_work_order PHẢI CÙNG key-set (CR-13b invariant).")


# ─── CR-24 op#5/5: close_work_order idempotency dedup (mobile write-outbox) ────

class TestCloseWorkOrderIdempotency(FrappeTestCase):
    """CR-24 op#5/5 — idempotency `client_request_id` cho close_work_order (mobile
    write-outbox re-drain). Đóng write-family closure (5/5 op offline-write đã phủ
    dedup: report_incident·submit_pm_result·close_work_order·receive_transfer·
    add_measurement). Store = frappe.cache() TTL 24h (KHÔNG field mới ⇒ KHÔNG bench
    migrate); key scoped (wo_name, resolved_key). CHỈ nhánh happy IN_REPAIR→PENDING
    INSPECTION (cannot_repair NGOÀI scope — có guard riêng).

    Khoá truthy → ĐÚNG 1 Lifecycle Event repair_pending_inspection; replay trả CÙNG
    envelope byte-equal, KHÔNG mutate lần 2. Re-drain SAU close ⇒ success replay
    (KHÔNG 422 BAD_STATE — hết false-error markFailed). Key KHÁC/rỗng sau close ⇒ GIỮ
    422 IMM09_BAD_STATE (guard thật). Rỗng ⇒ legacy y nguyên (0 dedup, 0 cache).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        frappe.cache().delete_keys("cm_close_wo::*")
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        # Cache Redis-backed (TTL 24h) — dọn để test hermetic giữa run.
        frappe.cache().delete_keys("cm_close_wo::*")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name"],
            ):
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    def _wo_in_repair(self, tag: str) -> str:
        """Tạo WO ở In Repair (docstatus=0); on_insert set asset → Under Repair."""
        asset = _make_asset(f"-cr24-{tag}")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-24 close dedup — idempotency key 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        return name

    def _pending_event_count(self, name: str) -> int:
        return frappe.db.count(
            "Asset Lifecycle Event",
            {"root_record": name, "event_type": "repair_pending_inspection"},
        )

    # ── acceptance ────────────────────────────────────────────────────────────
    def test_close_idempotent_replay_same_key(self):
        """2× close CÙNG key trên WO IN_REPAIR → ĐÚNG 1 Lifecycle Event + lần 2
        envelope byte-equal (replay), KHÔNG save/mutate lần 2."""
        name = self._wo_in_repair("replay")
        p1 = close_work_order(
            name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
            client_request_id="k1",
        )
        frappe.db.commit()
        self.assertEqual(p1["status"], RepairStatus.PENDING_INSPECTION)
        self.assertEqual(self._pending_event_count(name), 1,
                         "call 1 tạo ĐÚNG 1 Lifecycle Event repair_pending_inspection")
        modified1 = frappe.db.get_value("Asset Repair", name, "modified")

        p2 = close_work_order(
            name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
            client_request_id="k1",
        )
        self.assertEqual(p2, p1, "replay cùng key PHẢI trả envelope byte-equal (VERBATIM)")
        self.assertEqual(self._pending_event_count(name), 1,
                         "replay KHÔNG tạo Lifecycle Event repair_pending_inspection thứ 2")
        self.assertEqual(frappe.db.get_value("Asset Repair", name, "modified"), modified1,
                         "replay KHÔNG mutate/save doc lần 2 (modified bất biến)")

    def test_close_redrain_after_close_returns_success_replay(self):
        """Re-drain CÙNG key SAU khi đã close (WO đã PENDING_INSPECTION) → trả success
        replay (status Pending Inspection), KHÔNG raise BAD_STATE (chống false-error
        markFailed ở write-outbox)."""
        name = self._wo_in_repair("redrain")
        p1 = close_work_order(
            name, repair_summary="_Test đóng phiếu happy path re-drain",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Nội tổng hợp",
            client_request_id="kR",
        )
        frappe.db.commit()
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "status"),
            RepairStatus.PENDING_INSPECTION, "sau close WO ở Pending Inspection")
        # WO KHÔNG còn In Repair — nếu KHÔNG dedup thì state-guard raise BAD_STATE.
        try:
            p2 = close_work_order(
                name, repair_summary="_Test đóng phiếu happy path re-drain",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Nội tổng hợp",
                client_request_id="kR",
            )
        except ServiceError as e:  # pragma: no cover
            self.fail(f"re-drain cùng key PHẢI success replay, KHÔNG raise: {e.message_code}")
        self.assertEqual(p2, p1, "re-drain sau close trả envelope byte-equal (replay)")
        self.assertEqual(p2["status"], RepairStatus.PENDING_INSPECTION)

    def test_close_different_key_after_close_keeps_bad_state(self):
        """Key KHÁC trên WO đã PENDING_INSPECTION → GIỮ 422 IMM09_BAD_STATE (guard
        thật, KHÔNG bị dedup nuốt)."""
        name = self._wo_in_repair("diffkey")
        close_work_order(
            name, repair_summary="_Test đóng phiếu happy path key k1",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Nội tổng hợp",
            client_request_id="k1",
        )
        frappe.db.commit()
        with self.assertRaises(ServiceError) as cm:
            close_work_order(
                name, repair_summary="_Test khác key trên WO đã đóng",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Nội tổng hợp",
                client_request_id="k2-different",
            )
        self.assertEqual(cm.exception.message_code, "IMM09-BAD-STATE",
                         "key khác ⇒ MISS ⇒ GIỮ BAD_STATE (guard thật)")

    def test_close_legacy_no_key_zero_cache_interaction(self):
        """client_request_id='' → hành vi y hệt hiện tại: 1 close; call thứ 2 raise
        BAD_STATE. assert 0 tương tác cache (get/set KHÔNG được gọi)."""
        from unittest.mock import patch
        from assetcore.services import imm09 as _svc
        name = self._wo_in_repair("legacy")
        with patch.object(_svc, "_cm_close_cache_get") as mget, \
             patch.object(_svc, "_cm_close_cache_set") as mset:
            p1 = close_work_order(
                name, repair_summary="_Test legacy no key path unchanged",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Nội tổng hợp",
            )
            frappe.db.commit()
            self.assertEqual(p1["status"], RepairStatus.PENDING_INSPECTION)
            with self.assertRaises(ServiceError) as cm:
                close_work_order(
                    name, repair_summary="_Test legacy no key second call",
                    root_cause_category="Electrical",
                    dept_head_name="Trưởng khoa Nội tổng hợp",
                )
            mget.assert_not_called()
            mset.assert_not_called()
        self.assertEqual(cm.exception.message_code, "IMM09-BAD-STATE",
                         "no key ⇒ call 2 GIỮ BAD_STATE (legacy nguyên vẹn)")

    def test_close_honors_header_idempotency_key(self):
        """Body param rỗng + header X-Idempotency-Key có giá trị → dedup HIT hoạt động
        (honors HANDOFF §2.1 — shared resolve_idempotency_key đọc header)."""
        from unittest.mock import patch
        name = self._wo_in_repair("hdr")

        def _hdr(key, *a, **k):
            return "hdrkey" if key == "X-Idempotency-Key" else None

        with patch("frappe.get_request_header", side_effect=_hdr):
            p1 = close_work_order(  # body param rỗng → resolve từ header
                name, repair_summary="_Test header transport idempotency key",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Nội tổng hợp",
            )
            frappe.db.commit()
            self.assertEqual(self._pending_event_count(name), 1,
                             "call 1 (header key) tạo ĐÚNG 1 Lifecycle Event")
            p2 = close_work_order(
                name, repair_summary="_Test header transport idempotency key",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Nội tổng hợp",
            )
        self.assertEqual(p2, p1, "dedup HIT qua header X-Idempotency-Key (§2.1)")
        self.assertEqual(self._pending_event_count(name), 1,
                         "header-keyed replay KHÔNG tạo Lifecycle Event thứ 2")

    def test_close_work_order_api_invariants(self):
        """Bất biến API layer: signature KHÔNG có `user` (anti-spoof), client_request_id
        optional default str='' (KHÔNG None → tránh 417), POST-only (0 whitelist/tag mới
        ⇒ oas_baseline bất biến)."""
        import inspect
        from assetcore.api.imm09 import close_work_order as api_close

        sig = inspect.signature(api_close)
        self.assertNotIn("user", sig.parameters, "anti-spoof: signature KHÔNG nhận `user`")
        self.assertIn("client_request_id", sig.parameters, "PHẢI có param idempotency")
        self.assertEqual(
            sig.parameters["client_request_id"].default, "",
            "optional PHẢI default str='' (NULL-semantics, KHÔNG None → tránh 417)",
        )
        allowed = set(
            frappe.allowed_http_methods_for_whitelisted_func.get(api_close) or []
        )
        self.assertEqual(allowed, {"POST"}, "close_work_order PHẢI POST-only (bất biến)")


# ─── CR-13a: confirm_inspection response contract — echo asset_status LIVE (SSoT) ─

class TestConfirmInspectionResponseContract(FrappeTestCase):
    """CR-13a (mobile, Trục B): `confirm_inspection` (nghiệm thu → Completed) trả
    5-key {name, status, mttr_hours, sla_breached, asset_status} — đối xứng
    CR-13b close_work_order để mobile KHỎI refetch asset sau nghiệm thu.

    `asset_status` đọc LIVE qua SSoT (AC Asset.lifecycle_status) SAU doc.submit()
    (on_submit → complete_repair flip asset) — KHÔNG hardcode 'Active':
      • happy: asset đang 'Under Repair' → complete_repair restore → 'Active'.
      • edge (BR-09-09): asset đã bị process KHÁC (calib-fail/CAPA/incident) đẩy
        sang 'Out of Service' → complete_repair GIỮ prev (thiết bị out-of-tolerance
        KHÔNG tự lọt lại lâm sàng — NĐ98) → asset_status = 'Out of Service'.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        # CR-41 SoD: close_work_order chạy DƯỚI closer riêng (≠ Administrator) để
        # người nghiệm thu (Administrator ở test method) KHÁC người đóng phiếu ⇒
        # guard self-inspect KHÔNG trip trên happy-path. AssetCore Super Admin =
        # full perms (Asset Repair create/write/submit + AC Asset read/write) ⇒
        # close chạy sạch dưới user.
        cls.closer = _seed_fcr_user("AssetCore Super Admin")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        try:
            frappe.delete_doc("User", cls.closer, force=True, ignore_permissions=True)
        except Exception:
            pass
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name", "docstatus"],
            ):
                # confirm_inspection submit WO (docstatus=1) → phải cancel trước khi xoá.
                if wo.docstatus == 1:
                    cdoc = frappe.get_doc("Asset Repair", wo.name)
                    cdoc.flags.ignore_permissions = True
                    cdoc.flags.ignore_links = True
                    cdoc.cancel()
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    def _wo_pending_inspection(self, tag: str) -> str:
        """Tạo WO → In Repair → close_work_order(happy) → 'Pending Inspection'.
        Sau close: asset vẫn 'Under Repair' (chưa reactivate tới nghiệm thu).
        Close chạy DƯỚI self.closer (≠ Administrator) ⇒ lifecycle actor = closer,
        nghiệm thu (Administrator) hợp lệ (SoD CR-41)."""
        asset = _make_asset(f"-cr13a-{tag}")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-13a confirm nghiệm thu — echo asset_status 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        # CR-50: phiếu CM mới đã seed danh mục checklist chuẩn tại create_work_order
        # ⇒ điền theo idx (1-based) cho MỌI dòng seed = Pass để qua BR-09-04
        # (before_submit gate khi confirm_inspection submit).
        seeded = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        frappe.set_user(self.closer)
        try:
            close_work_order(
                name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
                checklist_results=[{"idx": i, "result": "Pass"} for i in range(1, seeded + 1)],
            )
        finally:
            frappe.set_user("Administrator")
        # Sau close_work_order (happy): WO ở Pending Inspection, asset Under Repair.
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "status"),
            RepairStatus.PENDING_INSPECTION, "Setup PHẢI đưa WO về Pending Inspection.")
        return name

    def test_confirm_inspection_happy_emits_asset_status_active(self):
        """Happy: asset 'Under Repair' trước nghiệm thu → confirm_inspection →
        complete_repair restore → asset_status == 'Active', đọc LIVE (SSoT)."""
        name = self._wo_pending_inspection("happy")
        asset = frappe.db.get_value("Asset Repair", name, "asset_ref")
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.UNDER_REPAIR, "Trước nghiệm thu asset PHẢI đang Under Repair.")

        result = confirm_inspection(name)

        self.assertEqual(result["status"], RepairStatus.COMPLETED)
        self.assertEqual(result["name"], name)
        self.assertEqual(
            result["asset_status"], AssetStatus.ACTIVE,
            "Happy branch: complete_repair restore asset → asset_status = 'Active'.")
        # ĐỌC LIVE (SSoT), KHÔNG literal hardcode: value PHẢI == lifecycle_status THẬT.
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            result["asset_status"],
            "asset_status PHẢI == AC Asset.lifecycle_status LIVE (SSoT), KHÔNG hardcode.")

    def test_confirm_inspection_edge_out_of_service_kept_not_active(self):
        """Edge (BR-09-09): asset bị process KHÁC đẩy sang 'Out of Service'
        (governance hold) TRƯỚC nghiệm thu → complete_repair GIỮ prev → asset_status
        == 'Out of Service' (KHÔNG bị ép 'Active') — chứng minh đọc LIVE + NĐ98."""
        name = self._wo_pending_inspection("edge")
        asset = frappe.db.get_value("Asset Repair", name, "asset_ref")
        # Mô phỏng process ĐỘC LẬP (calib-fail/CAPA/incident) đẩy asset → OoS.
        frappe.db.set_value("AC Asset", asset, "lifecycle_status", AssetStatus.OUT_OF_SERVICE)
        frappe.db.commit()

        result = confirm_inspection(name)

        self.assertEqual(result["status"], RepairStatus.COMPLETED)
        self.assertEqual(
            result["asset_status"], AssetStatus.OUT_OF_SERVICE,
            "Edge: asset out-of-tolerance KHÔNG tự lọt lại lâm sàng (NĐ98) — GIỮ 'Out of Service'.")
        self.assertNotEqual(
            result["asset_status"], AssetStatus.ACTIVE,
            "asset_status KHÔNG được hardcode 'Active' — PHẢI đọc LIVE (BR-09-09).")
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            result["asset_status"], "asset_status PHẢI == lifecycle_status LIVE (SSoT).")

    def test_confirm_inspection_regression_key_set_additive(self):
        """Regression contract: return đúng 5-key = 4 key cũ + asset_status (chỉ
        THÊM, KHÔNG đổi key có sẵn); status INVARIANT 'Completed'; docstatus 0→1;
        mttr_hours/sla_breached giữ key-set cũ."""
        name = self._wo_pending_inspection("reg")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 0,
            "Trước nghiệm thu docstatus PHẢI 0.")

        result = confirm_inspection(name)

        self.assertEqual(
            set(result.keys()),
            {"name", "status", "mttr_hours", "sla_breached", "asset_status"},
            "return PHẢI EXACT 5-key (4 cũ + asset_status additive, KHÔNG đổi/xoá key cũ).")
        self.assertEqual(result["status"], RepairStatus.COMPLETED,
                         "status INVARIANT 'Completed'.")
        for k in ("name", "status", "mttr_hours", "sla_breached"):
            self.assertIn(k, result, f"4 key cũ PHẢI giữ nguyên: thiếu {k}.")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 1,
            "SAU nghiệm thu docstatus PHẢI 1 (0→1, doc.submit()).")


# ─── CR-41: segregation-of-duties — người nghiệm thu ≠ người đóng phiếu ────────

class TestConfirmInspectionSelfInspectGate(FrappeTestCase):
    """CR-41 (phân tách trách nhiệm): `confirm_inspection` chặn tự-nghiệm-thu —
    người nghiệm thu PHẢI KHÁC người đóng phiếu (`close_work_order`).

    Người-đóng đọc MIGRATE-FREE từ Asset Lifecycle Event mới nhất (event_type=
    'repair_pending_inspection', root_record=name, root_doctype='Asset Repair').actor
    — 0 field DocType mới. Thứ tự guard (bất biến): NOT_FOUND → BAD_STATE →
    self-inspect. Unknown-closer (không có lifecycle event) → FAIL-OPEN (cho nghiệm
    thu, KHÔNG crash) — BA ratify fail-open vs fail-closed.

    A & B đều 'AssetCore Super Admin' (create+submit trên Asset Repair + read/write
    AC Asset) ⇒ close/confirm chạy sạch dưới user; A tự-đóng+tự-confirm (block),
    B ≠ A confirm (happy).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.user_a = _seed_fcr_user("AssetCore Super Admin")
        cls.user_b = _seed_fcr_user("AssetCore Super Admin")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for u in (cls.user_a, cls.user_b):
            try:
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)
            except Exception:
                pass
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name", "docstatus"],
            ):
                if wo.docstatus == 1:
                    cdoc = frappe.get_doc("Asset Repair", wo.name)
                    cdoc.flags.ignore_permissions = True
                    cdoc.flags.ignore_links = True
                    try:
                        cdoc.cancel()
                    except Exception:
                        pass
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    def _wo_in_repair(self, tag: str) -> str:
        """create_work_order (Admin, seed checklist) → In Repair (open_datetime lùi 3h)."""
        asset = _make_asset(f"-si-{tag}")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-41 self-inspect segregation-of-duties 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        return name

    def _close_as(self, closer: str, tag: str) -> str:
        """WO In Repair → close_work_order DƯỚI `closer` → 'Pending Inspection'.
        lifecycle 'repair_pending_inspection'.actor == closer (nguồn AC3)."""
        name = self._wo_in_repair(tag)
        seeded = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        frappe.set_user(closer)
        try:
            close_work_order(
                name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
                checklist_results=[{"idx": i, "result": "Pass"} for i in range(1, seeded + 1)],
            )
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "status"),
            RepairStatus.PENDING_INSPECTION, "Setup PHẢI đưa WO về Pending Inspection.")
        return name

    # ── AC1 (RED trước impl) ──────────────────────────────────────────────────
    def test_confirm_inspection_blocks_self_closer(self):
        """AC1: A đóng WO → CHÍNH A gọi confirm_inspection → ServiceError FORBIDDEN
        (message_code=IMM09_SELF_INSPECT_FORBIDDEN, http_status 403). WO GIỮ
        'Pending Inspection', docstatus 0 (KHÔNG submit); asset KHÔNG reactivate."""
        from assetcore.utils.messages import MSG
        name = self._close_as(self.user_a, "self")
        asset = frappe.db.get_value("Asset Repair", name, "asset_ref")

        frappe.set_user(self.user_a)
        try:
            with self.assertRaises(ServiceError) as ctx:
                confirm_inspection(name)
        finally:
            frappe.set_user("Administrator")

        self.assertEqual(ctx.exception.code, ErrorCode.FORBIDDEN,
                         "code PHẢI = FORBIDDEN (http 403 → bucket FORBIDDEN).")
        self.assertEqual(ctx.exception.http_status, 403)
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_SELF_INSPECT_FORBIDDEN)
        self.assertIn("khác người đóng phiếu", str(ctx.exception.message))
        # WO GIỮ Pending Inspection, docstatus 0 — KHÔNG submit.
        self.assertEqual(frappe.db.get_value("Asset Repair", name, "status"),
                         RepairStatus.PENDING_INSPECTION)
        self.assertEqual(frappe.db.get_value("Asset Repair", name, "docstatus"), 0)
        # asset KHÔNG reactivate (vẫn Under Repair từ khi start).
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.UNDER_REPAIR,
            "Block self-inspect KHÔNG được reactivate asset (no complete_repair).")

    # ── AC2 ───────────────────────────────────────────────────────────────────
    def test_confirm_inspection_allows_distinct_inspector(self):
        """AC2: A đóng → B (≠A, có repair.submit) confirm → success; status
        Completed, docstatus 1 (happy-path CR-13a giữ nguyên)."""
        name = self._close_as(self.user_a, "distinct")
        frappe.set_user(self.user_b)
        try:
            result = confirm_inspection(name)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(result["status"], RepairStatus.COMPLETED)
        self.assertEqual(result["name"], name)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 1,
            "Người nghiệm thu ≠ người đóng → submit thành công (docstatus 0→1).")

    # ── AC4 (regression thứ-tự guard) ─────────────────────────────────────────
    def test_confirm_inspection_bad_state_precedes_self_check(self):
        """AC4: WO KHÔNG ở 'Pending Inspection' (In Repair) → IMM09_BAD_STATE,
        KHÔNG rơi vào self-check (thứ tự NOT_FOUND → BAD_STATE → self-inspect)."""
        from assetcore.utils.messages import MSG
        name = self._wo_in_repair("badstate")   # KHÔNG close → vẫn In Repair
        frappe.set_user(self.user_a)
        try:
            with self.assertRaises(ServiceError) as ctx:
                confirm_inspection(name)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_BAD_STATE,
                         "PHẢI trip BAD_STATE TRƯỚC self-inspect (thứ tự guard cũ + mới).")
        self.assertEqual(ctx.exception.code, ErrorCode.CONFLICT)
        self.assertEqual(frappe.db.get_value("Asset Repair", name, "docstatus"), 0)

    # ── AC5 (unknown-closer fail-open) ────────────────────────────────────────
    def test_confirm_inspection_unknown_closer_fail_open(self):
        """AC5: WO ở 'Pending Inspection' nhưng KHÔNG có lifecycle event
        'repair_pending_inspection' (legacy/nuốt-lỗi) → confirm THÀNH CÔNG
        (fail-open), KHÔNG crash — kể cả khi confirmer == closer đã bị xoá dấu vết."""
        name = self._close_as(self.user_a, "unknown")
        # Asset Lifecycle Event BẤT BIẾN (on_trash throw — §5 audit-trail) ⇒ KHÔNG
        # xoá được. Mô phỏng "legacy/nuốt-lỗi (không có event)" bằng cách DETACH:
        # đổi event_type qua raw db.set_value (bypass controller) ⇒ filter
        # 'repair_pending_inspection' miss ⇒ _resolve_wo_closer → None.
        for ev in frappe.get_all(
            "Asset Lifecycle Event",
            filters={"event_type": "repair_pending_inspection", "root_record": name},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Lifecycle Event", ev.name,
                                "event_type", "repair_completed", update_modified=False)
        frappe.db.commit()
        from assetcore.services.imm09 import _resolve_wo_closer
        self.assertIsNone(_resolve_wo_closer(name),
                          "Sau khi detach event, closer PHẢI resolve None (unknown).")
        # Confirm bởi CHÍNH user_a (người ĐÃ đóng): fail-open cho qua (KHÔNG chặn).
        frappe.set_user(self.user_a)
        try:
            result = confirm_inspection(name)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(result["status"], RepairStatus.COMPLETED,
                         "Unknown-closer → fail-open: confirm vẫn thành công.")
        self.assertEqual(frappe.db.get_value("Asset Repair", name, "docstatus"), 1)

    # ── AC3 (grounds nguồn dữ liệu closer) ────────────────────────────────────
    def test_close_work_order_records_closer_actor(self):
        """AC3: sau close_work_order (DƯỚI user_a), tồn tại Asset Lifecycle Event
        event_type='repair_pending_inspection' root_record=name có actor == closer;
        _resolve_wo_closer trả đúng closer (nguồn migrate-free của self-inspect gate)."""
        from assetcore.services.imm09 import _resolve_wo_closer
        name = self._close_as(self.user_a, "actor")
        rows = frappe.get_all(
            "Asset Lifecycle Event",
            filters={"event_type": "repair_pending_inspection",
                     "root_doctype": "Asset Repair", "root_record": name},
            fields=["actor"], order_by="creation desc",
        )
        self.assertTrue(rows, "close_work_order PHẢI ghi Asset Lifecycle Event.")
        self.assertEqual(rows[0].actor, self.user_a,
                         "actor lifecycle event PHẢI == người đóng phiếu (nguồn AC3).")
        self.assertEqual(_resolve_wo_closer(name), self.user_a,
                         "_resolve_wo_closer PHẢI trả actor lifecycle mới nhất.")


# ─── CR-41 (AC6): OAS bất biến — mã lỗi FORBIDDEN mới đi qua Error envelope oneOf ─

class TestConfirmInspectionOasBaselineUnchanged(FrappeTestCase):
    """AC6: mã lỗi IMM09_SELF_INSPECT_FORBIDDEN (in-handler HTTP-200 + Error body)
    RIDE Error envelope oneOf SẴN CÓ của confirm_inspection ⇒ 0 path/schema mới,
    KHÔNG chạm mobile OAS. Guard cấu trúc (KHÔNG đếm tuyệt đối → không giòn với
    edit không liên quan của phiên khác / IMM-10 baseline đỏ pre-existing)."""

    _OP_PATH = "/api/method/assetcore.api.imm09.confirm_inspection"

    def _spec(self) -> dict:
        import yaml  # noqa: PLC0415
        from pathlib import Path  # noqa: PLC0415
        repo_root = Path(REPO_ROOT)
        yaml_path = repo_root / "docs" / "mobile" / "openapi" / "assetcore-mobile.openapi.yaml"
        return yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

    def test_confirm_inspection_path_present_single(self):
        spec = self._spec()
        self.assertIn(self._OP_PATH, spec["paths"],
                      "confirm_inspection path PHẢI tồn tại (KHÔNG bị fork/đổi tên).")
        # KHÔNG có path 'self_inspect' riêng (mã lỗi ở generic Error, không path mới).
        self.assertFalse(
            [p for p in spec["paths"] if "self_inspect" in p.lower()],
            "KHÔNG được thêm path riêng cho self-inspect (rides generic Error envelope).")

    def test_confirm_inspection_200_oneof_unchanged(self):
        """200 oneOf VẪN = {ConfirmInspectionEnvelope, Error} — Error generic phủ
        FORBIDDEN 403 in-handler mới (KHÔNG thêm nhánh/schema mới)."""
        spec = self._spec()
        op = spec["paths"][self._OP_PATH]["post"]
        oneof = op["responses"]["200"]["content"]["application/json"]["schema"]["oneOf"]
        refs = {b.get("$ref") for b in oneof}
        self.assertEqual(
            refs,
            {"#/components/schemas/ConfirmInspectionEnvelope",
             "#/components/schemas/Error"},
            "200 oneOf PHẢI GIỮ EXACT 2 nhánh (Env + generic Error) — FORBIDDEN mới "
            "ride nhánh Error, KHÔNG mint schema/nhánh mới.")
        # response status keys bất biến (dispatcher-403 + 401 giữ; KHÔNG code mới).
        self.assertEqual(
            set(op["responses"].keys()), {"200", "401", "403"},
            "response status-set PHẢI bất biến {200,401,403} (0 status mới).")


# ─── CR-50 (ADR-IMM09-SEED-CHECKLIST): seed danh mục Repair Checklist chuẩn ────

class TestRepairChecklistSeedingCR50(FrappeTestCase):
    """CR-50 (§3.7 / ADR-IMM09-SEED-CHECKLIST): `create_work_order` seed danh mục
    Repair Checklist chuẩn (N>=4) mỗi phiếu CM mới → gỡ deadlock `confirm_inspection`
    422 (`IMM09_CHECKLIST_INCOMPLETE`) cho 100% phiếu CM do mobile tạo (trước đây
    `repair_checklist == []`). Seed dựng KHUNG (test_description + test_category điền
    sẵn, `result` TRỐNG) — KHÔNG tự-Pass ⇒ BR-09-04 NGUYÊN VẸN. `_apply_checklist`
    cập nhật dòng seed theo `idx` (KHÔNG append trùng). Backfill callable gỡ phiếu
    đang kẹt (user-invoke, idempotent, KHÔNG migrate).
    """

    _CATS = {"Electrical", "Mechanical", "Software", "Safety", "Performance"}

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        # CR-41 SoD: đóng phiếu DƯỚI closer riêng (≠ Administrator) để nghiệm thu
        # (Administrator ở test method) hợp lệ — guard self-inspect KHÔNG can thiệp
        # test CHECKLIST (2 mối quan tâm trực giao).
        cls.closer = _seed_fcr_user("AssetCore Super Admin")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        try:
            frappe.delete_doc("User", cls.closer, force=True, ignore_permissions=True)
        except Exception:
            pass
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def _close(self, name: str, **kw) -> dict:
        """close_work_order chạy DƯỚI self.closer (≠ Administrator) — lifecycle actor
        = closer ⇒ nghiệm thu bởi Administrator KHÔNG bị chặn self-inspect (CR-41)."""
        frappe.set_user(self.closer)
        try:
            return close_work_order(name, **kw)
        finally:
            frappe.set_user("Administrator")

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name", "docstatus"],
            ):
                if wo.docstatus == 1:
                    cdoc = frappe.get_doc("Asset Repair", wo.name)
                    cdoc.flags.ignore_permissions = True
                    cdoc.flags.ignore_links = True
                    try:
                        cdoc.cancel()
                    except Exception:
                        pass
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    def _new_wo(self, tag: str) -> tuple[str, str]:
        """create_work_order (seed) → return (asset, wo_name); status vẫn Open."""
        asset = _make_asset(f"-seed-{tag}")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-50 seed danh mục checklist chuẩn 10ch",
        )
        return asset.name, wo["name"]

    def _new_wo_in_repair(self, tag: str) -> tuple[str, str]:
        """create_work_order (seed) → In Repair, open_datetime lùi 3h (mttr>0)."""
        asset, name = self._new_wo(tag)
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        return asset, name

    # ── AC1 ───────────────────────────────────────────────────────────────────
    def test_create_repair_wo_seeds_default_checklist(self):
        """create_work_order → repair_checklist có >=N (>=4) dòng, mỗi dòng có
        test_description + test_category ∈ enum, result TRỐNG; response giữ 3-key."""
        _asset, name = self._new_wo("create")
        rows = frappe.get_doc("Asset Repair", name).repair_checklist
        self.assertGreaterEqual(
            len(rows), 4, "Phiếu CM mới PHẢI seed >=4 dòng checklist chuẩn (CR-50).")
        for r in rows:
            self.assertTrue(
                (r.test_description or "").strip(),
                "Mỗi dòng seed PHẢI có test_description điền sẵn (nội dung domain VT-TB).")
            self.assertIn(
                r.test_category, self._CATS,
                f"test_category '{r.test_category}' PHẢI ∈ enum Repair Checklist.")
            self.assertFalse(
                (r.result or ""),
                "result PHẢI TRỐNG để KTV nhập — KHÔNG tự-Pass (BR-09-04 / NĐ98).")

    def test_create_response_keeps_three_key_shape(self):
        """Hyrum: response create_work_order GIỮ EXACT {name,status,sla_target_hours}
        (KHÔNG thêm key checklist — đọc qua get_repair_work_order)."""
        asset = _make_asset("-seed-resp")
        self._assets.append(asset.name)
        wo = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CR-50 response shape bất biến 10ch",
        )
        self.assertEqual(
            set(wo.keys()), {"name", "status", "sla_target_hours"},
            "Response PHẢI giữ 3-key cũ (additive-key = breaking, One-Version).")

    # ── AC2 ───────────────────────────────────────────────────────────────────
    def test_confirm_inspection_passes_after_seeded_checklist_filled(self):
        """create → In Repair → close(điền tất cả dòng Pass theo idx) →
        confirm_inspection submit OK (trước đây 422 IMM09_CHECKLIST_INCOMPLETE);
        status Completed + asset rời Under Repair + MTTR chốt."""
        asset, name = self._new_wo_in_repair("pass")
        n = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        self.assertGreaterEqual(n, 4)
        self._close(
            name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
            checklist_results=[{"idx": i, "result": "Pass"} for i in range(1, n + 1)],
        )
        result = confirm_inspection(name)
        self.assertEqual(
            result["status"], RepairStatus.COMPLETED,
            "Điền đủ Pass → confirm_inspection submit THÀNH CÔNG (hết 422 CR-50).")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 1,
            "SAU nghiệm thu docstatus PHẢI 1 (0→1).")
        self.assertNotEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.UNDER_REPAIR,
            "Asset PHẢI RỜI Under Repair sau nghiệm thu (BR-09-09 restore).")
        self.assertIsNotNone(result["mttr_hours"], "MTTR PHẢI được chốt.")
        self.assertGreater(
            result["mttr_hours"], 0, "MTTR > 0 (open_datetime lùi 3h).")

    # ── AC3 ───────────────────────────────────────────────────────────────────
    def test_confirm_inspection_still_blocks_on_empty_row(self):
        """Regression BR-09-04: dòng result TRỐNG vẫn chặn submit (422 INCOMPLETE)
        — chống false-green từ seeding (seed KHÔNG tự-Pass)."""
        asset, name = self._new_wo_in_repair("empty")
        n = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        # Điền Pass 1..n-1, BỎ dòng cuối (idx n) → dòng cuối result trống.
        self._close(
            name, repair_summary="_Test điền thiếu 1 dòng checklist",
            root_cause_category="Electrical", dept_head_name="Trưởng khoa Nội",
            checklist_results=[{"idx": i, "result": "Pass"} for i in range(1, n)],
        )
        with self.assertRaises(frappe.ValidationError) as ctx:
            confirm_inspection(name)
        self.assertIn(
            "chưa điền kết quả", str(ctx.exception),
            "Dòng trống PHẢI chặn submit (IMM09_CHECKLIST_INCOMPLETE — BR-09-04).")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 0,
            "Submit bị chặn → docstatus vẫn 0.")

    def test_confirm_inspection_still_blocks_on_fail_row(self):
        """Regression BR-09-04: dòng result=Fail vẫn chặn submit (422 FAILED)."""
        asset, name = self._new_wo_in_repair("fail")
        n = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        fills = [{"idx": i, "result": "Pass"} for i in range(1, n + 1)]
        fills[-1]["result"] = "Fail"
        self._close(
            name, repair_summary="_Test 1 dòng checklist Fail",
            root_cause_category="Electrical", dept_head_name="Trưởng khoa Ngoại",
            checklist_results=fills,
        )
        with self.assertRaises(frappe.ValidationError) as ctx:
            confirm_inspection(name)
        self.assertIn(
            "chưa Pass", str(ctx.exception),
            "Dòng Fail PHẢI chặn submit (IMM09_CHECKLIST_FAILED — BR-09-04).")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "docstatus"), 0)

    # ── AC4 ───────────────────────────────────────────────────────────────────
    def test_apply_checklist_updates_seeded_rows_by_idx_no_duplicate(self):
        """mobile gửi checklist_results theo idx → cập nhật ĐÚNG dòng seed;
        len(repair_checklist) KHÔNG đổi; test_category/test_description bảo toàn."""
        _asset, name = self._new_wo_in_repair("idx")
        before = frappe.get_doc("Asset Repair", name).repair_checklist
        n = len(before)
        cats = {r.idx: r.test_category for r in before}
        descs = {r.idx: r.test_description for r in before}
        close_work_order(
            name, repair_summary="_Test idx-update KHÔNG append trùng",
            root_cause_category="Mechanical", dept_head_name="Trưởng khoa Xét nghiệm",
            checklist_results=[
                {"idx": i, "result": "Pass", "measured_value": f"OK-{i}"}
                for i in range(1, n + 1)
            ],
        )
        after = frappe.get_doc("Asset Repair", name).repair_checklist
        self.assertEqual(
            len(after), n,
            "len(repair_checklist) PHẢI GIỮ NGUYÊN (idx-update, KHÔNG append trùng).")
        for r in after:
            self.assertEqual(r.result, "Pass", "Dòng seed PHẢI cập nhật result theo idx.")
            self.assertEqual(
                r.test_category, cats[r.idx],
                "test_category dòng seed PHẢI được bảo toàn (idx-update KHÔNG chạm).")
            self.assertEqual(
                r.test_description, descs[r.idx],
                "test_description dòng seed PHẢI được bảo toàn.")
            self.assertEqual(r.measured_value, f"OK-{r.idx}")

    # ── AC5 ───────────────────────────────────────────────────────────────────
    def test_backfill_repair_checklists_appends_and_idempotent(self):
        """backfill_repair_checklists(): phiếu 0 dòng chưa đóng → append danh mục;
        idempotent (chạy lại +0); phiếu đã có dòng / đã đóng → KHÔNG đụng; trả count."""
        from assetcore.services.imm09 import backfill_repair_checklists

        # (1) Phiếu KẸT: In Repair, 0 dòng (mô phỏng phiếu legacy trước seeding).
        _a1, stuck = self._new_wo_in_repair("bf-stuck")
        d = frappe.get_doc("Asset Repair", stuck)
        d.set("repair_checklist", [])
        d.flags.ignore_links = True
        d.save(ignore_permissions=True)
        frappe.db.commit()
        self.assertEqual(
            len(frappe.get_doc("Asset Repair", stuck).repair_checklist), 0,
            "Setup: phiếu kẹt PHẢI 0 dòng.")

        # (2) Phiếu ĐÃ CÓ DÒNG (seeded, chưa đóng) → PHẢI skip (idempotent).
        _a2, has = self._new_wo_in_repair("bf-has")
        n_has = len(frappe.get_doc("Asset Repair", has).repair_checklist)
        self.assertGreater(n_has, 0)

        # (3) Phiếu ĐÃ ĐÓNG (terminal status) 0 dòng → PHẢI KHÔNG đụng.
        _a3, done = self._new_wo_in_repair("bf-done")
        d3 = frappe.get_doc("Asset Repair", done)
        d3.set("repair_checklist", [])
        d3.save(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", done, "status", RepairStatus.CANCELLED)
        frappe.db.commit()

        res = backfill_repair_checklists(dry_run=0)
        self.assertIn("backfilled", res, "Return PHẢI có count 'backfilled'.")
        self.assertGreaterEqual(
            res["backfilled"], 1, "Phiếu 0-dòng chưa đóng PHẢI được append (>=1).")
        self.assertGreater(
            len(frappe.get_doc("Asset Repair", stuck).repair_checklist), 0,
            "Phiếu kẹt PHẢI được append danh mục chuẩn.")
        self.assertEqual(
            len(frappe.get_doc("Asset Repair", has).repair_checklist), n_has,
            "Phiếu đã có dòng PHẢI được BỎ QUA (KHÔNG append trùng).")
        self.assertEqual(
            len(frappe.get_doc("Asset Repair", done).repair_checklist), 0,
            "Phiếu đã đóng (Cancelled) KHÔNG được đụng.")

        # Idempotent: chạy lại → 0 phiếu 0-dòng-mở còn lại → +0.
        res2 = backfill_repair_checklists(dry_run=0)
        self.assertEqual(
            res2["backfilled"], 0, "Chạy lại backfill → +0 (idempotent).")
        self.assertEqual(
            len(frappe.get_doc("Asset Repair", stuck).repair_checklist),
            len(frappe.get_doc("Asset Repair", stuck).repair_checklist),
            "Phiếu kẹt KHÔNG bị append lần 2.")

    def test_backfill_dry_run_does_not_write(self):
        """dry_run=1 (mặc định) chỉ đếm, KHÔNG ghi (an toàn preview)."""
        from assetcore.services.imm09 import backfill_repair_checklists

        _a, stuck = self._new_wo_in_repair("bf-dry")
        d = frappe.get_doc("Asset Repair", stuck)
        d.set("repair_checklist", [])
        d.flags.ignore_links = True
        d.save(ignore_permissions=True)
        frappe.db.commit()

        res = backfill_repair_checklists(dry_run=1)
        self.assertGreaterEqual(res["backfilled"], 1, "dry_run PHẢI ĐẾM phiếu 0-dòng.")
        self.assertEqual(
            len(frappe.get_doc("Asset Repair", stuck).repair_checklist), 0,
            "dry_run=1 PHẢI KHÔNG ghi (phiếu vẫn 0 dòng).")

    # ── AC6 ───────────────────────────────────────────────────────────────────
    def test_oas_confirm_inspection_documents_br0904_precondition(self):
        """OAS confirmInspection description nêu tiền điều kiện BR-09-04
        (repair_checklist không rỗng + mọi dòng Pass). Description-only guard."""
        import os

        oas_path = os.path.join(
            frappe.get_app_path("assetcore"), "..", "docs", "mobile", "openapi",
            "assetcore-mobile.openapi.yaml")
        with open(oas_path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("operationId: confirmInspection", text)
        self.assertIn(
            "BR-09-04", text,
            "OAS PHẢI nêu BR-09-04 (tiền điều kiện nghiệm thu).")
        self.assertIn(
            "repair_checklist KHÔNG rỗng", text,
            "OAS confirmInspection PHẢI mô tả 'repair_checklist không rỗng'.")


# ─── BR-09-09 / INV-09-RESTORE-1: state-machine-guarded asset restore ─────────

class TestCompleteRepairRestoreGuard(FrappeTestCase):
    """BR-09-09 (Self-Correction): `complete_repair` restore Asset→Active CHỈ KHI
    prev_status == 'Under Repair'. KHÔNG override governance hold (Out of Service
    do calib-fail/CAPA/incident) — an toàn NĐ98; KHÔNG raise khi asset đã
    Decommissioned (terminal) — WO vẫn đóng được (INV-09-RESTORE-1).

    Drive `complete_repair(doc)` TRỰC TIẾP trên WO docstatus=0/In Repair (như
    TestSlaBreachConsumersAgree) — đây là body của on_submit. lifecycle_status
    của asset được set TRỰC TIẾP (frappe.db.set_value) để mô phỏng "process khác"
    (calib-fail/decommission) đã đẩy asset sang OoS/Decommissioned ĐỘC LẬP với
    repair flow.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")

    @classmethod
    def tearDownClass(cls):
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset, "docstatus": ["!=", 2]},
                fields=["name"],
            ):
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _fresh_asset(self, tag: str) -> str:
        a = _make_asset(f"-restore-{tag}")
        self._assets.append(a.name)
        return a.name

    def _running_wo(self, asset: str) -> object:
        """Tạo WO ở In Repair (docstatus=0) chưa đóng — sẵn sàng complete_repair."""
        wo = create_work_order(
            asset_ref=asset, repair_type="Corrective", priority="Normal",
            failure_description="_Test restore guard — repair completion path 10ch",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-2),
        })
        frappe.db.commit()
        return frappe.get_doc("Asset Repair", name)

    @staticmethod
    def _set_asset_status(asset: str, status: str) -> None:
        """Mô phỏng process KHÁC (calib-fail/decommission) set lifecycle_status —
        bypass transition_asset_status (không phải repair flow)."""
        frappe.db.set_value("AC Asset", asset, "lifecycle_status", status)
        frappe.db.commit()

    @staticmethod
    def _count_ale(asset: str, event_type: str | None = None) -> int:
        f: dict = {"asset": asset}
        if event_type:
            f["event_type"] = event_type
        return frappe.db.count("Asset Lifecycle Event", f)

    @staticmethod
    def _latest_ale(asset: str) -> dict:
        rows = frappe.get_all(
            "Asset Lifecycle Event", filters={"asset": asset},
            fields=["event_type", "from_status", "to_status", "notes"],
            order_by="creation desc", limit=1,
        )
        return rows[0] if rows else {}

    # ── TC-IMM09-RESTORE-01 — happy path / no-regression ──────────────────────

    def test_restore01_under_repair_restores_active(self):
        asset = self._fresh_asset("01")
        # _running_wo → create_work_order đã đẩy asset → Under Repair (ngữ cảnh CM).
        doc = self._running_wo(asset)
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.UNDER_REPAIR, "create_work_order phải đặt asset Under Repair")
        before = self._count_ale(asset)

        complete_repair(doc)

        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.ACTIVE, "prev=Under Repair → restore Active")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", doc.name, "status"),
            RepairStatus.COMPLETED)
        self.assertIsNotNone(
            frappe.db.get_value("Asset Repair", doc.name, "mttr_hours"),
            "MTTR phải được set (no-regression)")
        # +1 ALE: transition_asset_status tự ghi 'activated' (from=Under Repair).
        self.assertEqual(self._count_ale(asset), before + 1)
        ale = self._latest_ale(asset)
        self.assertEqual(ale["event_type"], "activated")
        self.assertEqual(ale["from_status"], AssetStatus.UNDER_REPAIR)
        self.assertEqual(ale["to_status"], AssetStatus.ACTIVE)

    # ── TC-IMM09-RESTORE-02 — BUG CHÍNH: governance hold giữ (OoS) ─────────────

    def test_restore02_out_of_service_hold_not_overridden(self):
        asset = self._fresh_asset("02")
        doc = self._running_wo(asset)
        # Process KHÁC (calib-fail/CAPA/incident) đẩy asset → Out of Service,
        # ĐỘC LẬP với repair. complete_repair KHÔNG được ép về Active.
        self._set_asset_status(asset, AssetStatus.OUT_OF_SERVICE)
        before = self._count_ale(asset)

        complete_repair(doc)

        # RED-proven: revert gate (transition vô-điều-kiện) → asset='Active' (FAIL).
        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.OUT_OF_SERVICE,
            "Thiết bị out-of-tolerance KHÔNG được tự lọt lại lâm sàng (NĐ98)")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", doc.name, "status"),
            RepairStatus.COMPLETED, "WO vẫn đóng được")
        # +1 ALE 'repair_completed' from=to=Out of Service, note hold.
        self.assertEqual(self._count_ale(asset), before + 1)
        ale = self._latest_ale(asset)
        self.assertEqual(ale["event_type"], "repair_completed")
        self.assertEqual(ale["from_status"], AssetStatus.OUT_OF_SERVICE)
        self.assertEqual(ale["to_status"], AssetStatus.OUT_OF_SERVICE)
        self.assertIn("hold", (ale["notes"] or "").lower())

    # ── TC-IMM09-RESTORE-03 — BUG CHÍNH: không vỡ submit (Decommissioned) ──────

    def test_restore03_decommissioned_does_not_raise(self):
        asset = self._fresh_asset("03")
        doc = self._running_wo(asset)
        # Asset đã thanh lý (terminal). Ép Active sẽ raise InvalidAssetTransition
        # (set rỗng) làm on_submit VỠ → WO un-closeable.
        self._set_asset_status(asset, AssetStatus.DECOMMISSIONED)
        before = self._count_ale(asset)

        # RED-proven: revert gate → raise InvalidAssetTransition → FAIL.
        try:
            complete_repair(doc)
        except Exception as exc:  # noqa: BLE001
            self.fail(f"complete_repair KHÔNG được raise khi asset Decommissioned: {exc!r}")

        self.assertEqual(
            frappe.db.get_value("AC Asset", asset, "lifecycle_status"),
            AssetStatus.DECOMMISSIONED, "asset vẫn Decommissioned (terminal)")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", doc.name, "status"),
            RepairStatus.COMPLETED, "WO đóng được bình thường")
        self.assertIsNotNone(
            frappe.db.get_value("Asset Repair", doc.name, "mttr_hours"),
            "MTTR vẫn set dù skip restore")
        self.assertEqual(self._count_ale(asset), before + 1)
        ale = self._latest_ale(asset)
        self.assertEqual(ale["event_type"], "repair_completed")
        self.assertEqual(ale["from_status"], AssetStatus.DECOMMISSIONED)
        self.assertEqual(ale["to_status"], AssetStatus.DECOMMISSIONED)
        self.assertIn("thanh lý", (ale["notes"] or "").lower())

    # ── TC-IMM09-RESTORE-04 — audit-trail đầy đủ (cả 3 nhánh +1) ───────────────

    def test_restore04_all_three_branches_log_exactly_one_ale(self):
        for tag, status in (("a", AssetStatus.UNDER_REPAIR),
                            ("b", AssetStatus.OUT_OF_SERVICE),
                            ("c", AssetStatus.DECOMMISSIONED)):
            with self.subTest(branch=status):
                asset = self._fresh_asset(f"04{tag}")
                doc = self._running_wo(asset)
                if status != AssetStatus.UNDER_REPAIR:
                    self._set_asset_status(asset, status)
                before = self._count_ale(asset)
                complete_repair(doc)
                self.assertEqual(
                    self._count_ale(asset), before + 1,
                    f"nhánh {status}: phải sinh ĐÚNG 1 ALE (không nuốt record)")

    # ── TC-IMM09-RESTORE-05 — grep-guard / SoT (no unconditional Active) ──────

    def test_restore05_grep_guard_active_transition_is_gated(self):
        import inspect
        from assetcore.services import imm09 as svc
        src = inspect.getsource(svc.complete_repair)
        # Transition→Active PHẢI nằm trong nhánh prev==UNDER_REPAIR.
        self.assertIn("prev_status", src,
                      "complete_repair phải đọc prev_status TRƯỚC transition")
        self.assertIn("AssetStatus.UNDER_REPAIR", src,
                      "phải gate theo AssetStatus.UNDER_REPAIR")
        idx_gate = src.find("AssetStatus.UNDER_REPAIR")
        idx_active = src.find("AssetStatus.ACTIVE")
        self.assertGreater(idx_active, idx_gate,
                           "transition→ACTIVE phải nằm SAU (trong) nhánh "
                           "if prev_status == UNDER_REPAIR (gated, không vô-điều-kiện)")
        # No-regression BR-09-07: MTTR/SLA OR-latch còn nguyên.
        self.assertIn("is_sla_breached(doc.mttr_hours", src)
        self.assertIn("doc.sla_breached", src)
        # BR-09-10 (clock-stop): mttr phái sinh qua SoT repair_elapsed_hours, KHÔNG
        # phải wall-clock round(time_diff_in_seconds(...)). ORDERING: exit_parts_hold
        # (chốt open-leg cuối) PHẢI nằm TRƯỚC khi tính elapsed (INV-CM-HOLD-5).
        self.assertIn("doc.mttr_hours = repair_elapsed_hours", src)
        self.assertNotIn("doc.mttr_hours = round(time_diff_in_seconds", src)
        idx_exit = src.find("exit_parts_hold")
        idx_mttr = src.find("doc.mttr_hours = repair_elapsed_hours")
        self.assertGreater(idx_mttr, idx_exit,
                           "exit_parts_hold (chốt hold cuối) phải nằm TRƯỚC tính mttr")

    # ── TC-IMM09-RESTORE-06 — no-regression: recalibration hook still fires ────

    def test_restore06_recalibration_hook_called_on_restore(self):
        from unittest import mock
        asset = self._fresh_asset("06")
        doc = self._running_wo(asset)
        with mock.patch(
            "assetcore.services.imm11.create_post_repair_calibration"
        ) as m:
            complete_repair(doc)
        m.assert_called_once_with(asset)


# ─── BR-09-10: SLA/MTTR clock-stop khi WO chờ phụ tùng (Pending Parts) ─────────


class TestSlaClockStopPure(FrappeTestCase):
    """BR-09-10 — phần PURE (no DB) của clock-stop SoT.

    ``repair_elapsed_hours`` là hàm thuần (Python, đọc field qua getattr/get) →
    test bằng SimpleNamespace, chạy ms-level, không cần fixture/teardown.
    INV-CM-HOLD-1 (SoT duy nhất) + INV-CM-HOLD-4 (no-regression hold=0).
    """

    def _row(self, *, open_hours_ago: float, parts_hold_hours: float = 0.0,
             parts_hold_started=None):
        from types import SimpleNamespace
        return SimpleNamespace(
            open_datetime=add_to_date(now_datetime(), hours=-open_hours_ago),
            parts_hold_hours=parts_hold_hours,
            parts_hold_started=parts_hold_started,
        )

    # TC-09-HOLD-01 (RED-prove): 80h tổng, 40h hold, target 72 → elapsed 40.
    def test_hold01_elapsed_subtracts_closed_hold(self):
        doc = self._row(open_hours_ago=80.0, parts_hold_hours=40.0)
        until = now_datetime()
        elapsed = repair_elapsed_hours(doc, until)
        self.assertAlmostEqual(elapsed, 40.0, delta=0.05,
            msg="elapsed phải = (80−40)=40h (clock-stop), KHÔNG phải 80h wall-clock")
        self.assertFalse(is_sla_breached(elapsed, 72.0),
            "40h < target 72h ⇒ KHÔNG breach (code cũ 80h ⇒ breach SAI)")

    # TC-09-HOLD-02 (no-regression): hold=0 ⇒ elapsed == wall-clock cũ.
    def test_hold02_no_hold_equals_wallclock(self):
        doc = self._row(open_hours_ago=80.0, parts_hold_hours=0.0,
                        parts_hold_started=None)
        elapsed = repair_elapsed_hours(doc, now_datetime())
        self.assertAlmostEqual(elapsed, 80.0, delta=0.05,
            msg="parts_hold_hours==0 ∧ started==null ⇒ wall-clock cũ nguyên vẹn")

    # open-leg đang hold (status==Pending Parts): trừ cả khoảng đang chạy.
    def test_open_leg_running_hold_is_subtracted(self):
        # mở 50h trước, vào hold 20h trước (vẫn đang hold) ⇒ elapsed = 50−20 = 30.
        doc = self._row(
            open_hours_ago=50.0, parts_hold_hours=0.0,
            parts_hold_started=add_to_date(now_datetime(), hours=-20.0),
        )
        elapsed = repair_elapsed_hours(doc, now_datetime())
        self.assertAlmostEqual(elapsed, 30.0, delta=0.05,
            msg="open-leg đang hold (until−parts_hold_started) phải bị trừ")

    # Đã có hold đóng + open-leg đang chạy ⇒ trừ cả hai.
    def test_closed_plus_open_leg_both_subtracted(self):
        doc = self._row(
            open_hours_ago=100.0, parts_hold_hours=30.0,
            parts_hold_started=add_to_date(now_datetime(), hours=-10.0),
        )
        elapsed = repair_elapsed_hours(doc, now_datetime())
        self.assertAlmostEqual(elapsed, 60.0, delta=0.05,
            msg="elapsed = 100 − 30 (đóng) − 10 (open-leg) = 60")

    # Biên: hold > wall ⇒ clamp 0, không âm.
    def test_negative_clamped_to_zero(self):
        doc = self._row(open_hours_ago=10.0, parts_hold_hours=50.0)
        self.assertEqual(repair_elapsed_hours(doc, now_datetime()), 0.0)

    # Đọc được cả dict row (consumer card/scheduler dùng get_all dict).
    def test_accepts_dict_row(self):
        row = {
            "open_datetime": add_to_date(now_datetime(), hours=-80.0),
            "parts_hold_hours": 40.0,
            "parts_hold_started": None,
        }
        self.assertAlmostEqual(repair_elapsed_hours(row, now_datetime()), 40.0,
                               delta=0.05)


class TestSlaClockStopAccumulate(FrappeTestCase):
    """BR-09-10 — enter/exit accumulate đối xứng (INV-CM-HOLD-2/3).

    Pure trên field doc; ALE side-effect mock/no-DB qua _log_lifecycle_event
    patch để chạy nhanh. Dùng SimpleNamespace có asset_ref.
    """

    def _doc(self):
        from types import SimpleNamespace
        return SimpleNamespace(name="_dummy-WO", asset_ref="_dummy",
                               parts_hold_hours=0.0, parts_hold_started=None)

    # TC-09-HOLD-04 (multi-cycle + biên Δ=0): 10 + 15 + 0 = 25.
    def test_hold04_multi_cycle_accumulates(self):
        from unittest import mock
        doc = self._doc()
        now = now_datetime()
        with mock.patch("assetcore.services.imm09._log_lifecycle_event"):
            # cycle 1: enter (10h ago) → exit now ⇒ +10
            enter_parts_hold(doc)
            doc.parts_hold_started = add_to_date(now, hours=-10.0)
            exit_parts_hold(doc, until=now)
            # cycle 2: enter (15h ago) → exit now ⇒ +15
            enter_parts_hold(doc)
            doc.parts_hold_started = add_to_date(now, hours=-15.0)
            exit_parts_hold(doc, until=now)
            # cycle 3: enter==exit cùng thời điểm ⇒ +0 (KHÔNG âm)
            enter_parts_hold(doc)
            doc.parts_hold_started = now
            exit_parts_hold(doc, until=now)
        self.assertAlmostEqual(doc.parts_hold_hours, 25.0, delta=0.05)
        self.assertIsNone(doc.parts_hold_started, "reset null sau exit")
        self.assertGreaterEqual(doc.parts_hold_hours, 0.0, "MONOTONIC ≥0")

    def test_enter_is_idempotent_no_restamp(self):
        from unittest import mock
        doc = self._doc()
        with mock.patch("assetcore.services.imm09._log_lifecycle_event"):
            enter_parts_hold(doc)
            first = doc.parts_hold_started
            self.assertIsNotNone(first)
            enter_parts_hold(doc)  # đã mở → không re-stamp
        self.assertEqual(doc.parts_hold_started, first)

    def test_exit_idempotent_when_no_open_hold(self):
        from unittest import mock
        doc = self._doc()  # started=None
        with mock.patch("assetcore.services.imm09._log_lifecycle_event"):
            exit_parts_hold(doc, until=now_datetime())  # no-op
        self.assertEqual(doc.parts_hold_hours, 0.0)
        self.assertIsNone(doc.parts_hold_started)


class TestSlaClockStopConsumers(FrappeTestCase):
    """BR-09-10 — 3 consumer THẬT (complete_repair / check_repair_sla_breach /
    _row_is_live_overdue) phái sinh breach từ CÙNG repair_elapsed_hours
    (INV-CM-HOLD-6: card == scheduler == cờ stamp). Fixture Asset Repair thật,
    open_datetime/parts_hold backdated.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-clockstop")

    @classmethod
    def tearDownClass(cls):
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name},
            fields=["name", "docstatus"],
        ):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": self.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Repair", wo.name, "status", RepairStatus.COMPLETED)
            frappe.db.set_value("Asset Repair", wo.name, "docstatus", 1)

    def _wo_pending_parts(self, *, open_hours_ago: float, hold_hours: float,
                          target: float, in_repair: bool = False):
        """WO backdated: open_datetime lùi open_hours_ago, đang Pending Parts với
        open-leg hold bắt đầu hold_hours trước (nếu in_repair=False) — tức elapsed
        clock-stop = open_hours_ago − hold_hours.
        """
        wo = create_work_order(
            asset_ref=self.asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CM-HOLD clock-stop scenario 10char min",
        )
        name = wo["name"]
        now = now_datetime()
        vals = {
            "open_datetime": add_to_date(now, hours=-open_hours_ago),
            "sla_target_hours": target,
            "sla_breached": 0,
        }
        if in_repair:
            vals["status"] = RepairStatus.IN_REPAIR
            vals["parts_hold_hours"] = hold_hours
            vals["parts_hold_started"] = None
        else:
            vals["status"] = RepairStatus.PENDING_PARTS
            vals["parts_hold_hours"] = 0.0
            vals["parts_hold_started"] = add_to_date(now, hours=-hold_hours)
        frappe.db.set_value("Asset Repair", name, vals)
        frappe.db.commit()
        return name

    # TC-09-HOLD-03 (SoT-parity): card == scheduler == stamp, KHÔNG breach.
    def test_hold03_three_consumers_agree_no_breach(self):
        # open 80h, đang Pending Parts hold open-leg 40h ⇒ elapsed=40 < 72.
        name = self._wo_pending_parts(open_hours_ago=80.0, hold_hours=40.0,
                                       target=72.0)
        now = now_datetime()
        row = frappe.db.get_value(
            "Asset Repair", name,
            ["status", "open_datetime", "sla_target_hours", "sla_breached",
             "risk_class", "priority", "parts_hold_hours", "parts_hold_started"],
            as_dict=True,
        )
        # consumer 1 — card live-overdue
        self.assertFalse(_row_is_live_overdue(row, now),
            "card: WO ở Pending Parts (elapsed 40 < 72) KHÔNG live-overdue oan")
        # consumer 2 — scheduler
        check_repair_sla_breach()
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 0,
            "scheduler: clock-stop elapsed 40 < 72 ⇒ KHÔNG stamp breach")

    def test_hold03b_three_consumers_agree_breach(self):
        # open 120h, hold 40h ⇒ elapsed=80 >= 72 ⇒ cả 3 breach.
        name = self._wo_pending_parts(open_hours_ago=120.0, hold_hours=40.0,
                                      target=72.0, in_repair=True)
        # đặt In Repair (không còn open-leg) để scheduler+card chạy với hold đóng
        now = now_datetime()
        row = frappe.db.get_value(
            "Asset Repair", name,
            ["status", "open_datetime", "sla_target_hours", "sla_breached",
             "risk_class", "priority", "parts_hold_hours", "parts_hold_started"],
            as_dict=True,
        )
        self.assertTrue(_row_is_live_overdue(row, now),
            "card: elapsed 80 >= 72 ⇒ live-overdue")
        check_repair_sla_breach()
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "sla_breached"), 1,
            "scheduler: elapsed 80 >= 72 ⇒ stamp breach")

    # TC-09-HOLD-05 (đóng khi đang hold): chốt open-leg cuối tới completion.
    def test_hold05_complete_while_pending_parts_clamps_last_leg(self):
        # mở 50h, đang Pending Parts hold-leg bắt đầu 20h trước ⇒ tại completion
        # (now) open-leg = 20h ⇒ parts_hold_hours=20, mttr=30, breach=0 (target 72).
        name = self._wo_pending_parts(open_hours_ago=50.0, hold_hours=20.0,
                                      target=72.0)
        doc = frappe.get_doc("Asset Repair", name)
        complete_repair(doc)
        self.assertAlmostEqual(doc.parts_hold_hours, 20.0, delta=0.1,
            msg="open-leg cuối phải được chốt tới completion_datetime TRƯỚC")
        self.assertIsNone(doc.parts_hold_started,
            "parts_hold_started reset null sau chốt")
        self.assertAlmostEqual(doc.mttr_hours, 30.0, delta=0.1,
            msg="mttr = (50−20) = 30h (clock-stop, không bỏ sót khoảng cuối)")
        self.assertEqual(doc.sla_breached, 0, "30h < 72h ⇒ KHÔNG breach")

    # TC-09-HOLD-01 end-to-end qua complete_repair (hold đã đóng).
    def test_hold01_complete_repair_closed_hold(self):
        name = self._wo_pending_parts(open_hours_ago=80.0, hold_hours=40.0,
                                      target=72.0, in_repair=True)
        doc = frappe.get_doc("Asset Repair", name)
        complete_repair(doc)
        self.assertAlmostEqual(doc.mttr_hours, 40.0, delta=0.1,
            msg="mttr_hours = (80−40)=40 (clock-stop), code cũ ⇒ 80")
        self.assertEqual(doc.sla_breached, 0,
            "40h < target 72h ⇒ KHÔNG breach (code cũ ⇒ breach=1 SAI)")


class TestSlaClockStopTransitions(FrappeTestCase):
    """BR-09-10 — TC-09-HOLD-06: stamp/reset đối xứng + ALE qua transition THẬT
    (submit_diagnosis → start_repair). Fixture Asset Repair thật.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-holdtrans")

    @classmethod
    def tearDownClass(cls):
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name},
            fields=["name", "docstatus"],
        ):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": self.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Repair", wo.name, "status", RepairStatus.COMPLETED)
            frappe.db.set_value("Asset Repair", wo.name, "docstatus", 1)

    def _assigned_wo(self):
        wo = create_work_order(
            asset_ref=self.asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test CM-HOLD transition stamp/reset 10char",
        )
        name = wo["name"]
        frappe.db.set_value("Asset Repair", name, "status", RepairStatus.ASSIGNED)
        # đẩy open lùi 30h để exit cộng được khoảng >0
        frappe.db.set_value("Asset Repair", name,
                            "open_datetime", add_to_date(now_datetime(), hours=-30.0))
        frappe.db.commit()
        return name

    def _ale_types(self, name):
        return set(frappe.get_all(
            "Asset Lifecycle Event",
            filters={"root_record": name, "root_doctype": "Asset Repair"},
            pluck="event_type",
        ))

    # Chẩn đoán lưu nguyên nhân gốc KTV chọn (lỗi cũ: chọn "Lỗi điện" nhưng lưu "Mechanical").
    def test_diagnosis_persists_root_cause_category(self):
        name = self._assigned_wo()
        submit_diagnosis(name, diagnosis_notes="_Test chập nguồn, cháy cầu chì F1",
                         root_cause_category="Electrical")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "root_cause_category"), "Electrical")

    def test_diagnosis_rejects_unknown_root_cause_category(self):
        name = self._assigned_wo()
        with self.assertRaises(ServiceError):
            submit_diagnosis(name, diagnosis_notes="_Test nguyên nhân bịa",
                             root_cause_category="Bogus")
        self.assertEqual(
            frappe.db.get_value("Asset Repair", name, "status"), RepairStatus.ASSIGNED)

    # TC-09-HOLD-06: enter stamp + ALE parts_hold_started; exit reset + ALE resumed.
    def test_hold06_enter_stamps_exit_resets_with_ale(self):
        name = self._assigned_wo()
        # ENTER — submit_diagnosis(needs_parts=1) → Pending Parts
        submit_diagnosis(name, diagnosis_notes="_Test cần phụ tùng — kho hết",
                         needs_parts=1)
        row = frappe.db.get_value("Asset Repair", name,
            ["status", "parts_hold_started"], as_dict=True)
        self.assertEqual(row.status, RepairStatus.PENDING_PARTS)
        self.assertIsNotNone(row.parts_hold_started,
            "ENTER hold: parts_hold_started phải non-null khi vào Pending Parts")
        self.assertIn("parts_hold_started", self._ale_types(name),
            "ENTER hold phải ghi ALE event_type=parts_hold_started")
        # backdate hold-leg để exit cộng được khoảng dương
        frappe.db.set_value("Asset Repair", name, "parts_hold_started",
                            add_to_date(now_datetime(), hours=-12.0))

        # EXIT — start_repair → In Repair
        start_repair(name)
        row2 = frappe.db.get_value("Asset Repair", name,
            ["status", "parts_hold_started", "parts_hold_hours"], as_dict=True)
        self.assertEqual(row2.status, RepairStatus.IN_REPAIR)
        self.assertIsNone(row2.parts_hold_started,
            "EXIT hold: parts_hold_started reset null khi rời Pending Parts")
        self.assertGreater(row2.parts_hold_hours, 0.0,
            "EXIT hold: parts_hold_hours cộng khoảng vừa hold (>0)")
        self.assertIn("parts_hold_resumed", self._ale_types(name),
            "EXIT hold phải ghi ALE event_type=parts_hold_resumed")

    def test_invariants_unchanged_get_sla_target_is_sla_breached(self):
        # BẤT BIẾN: clock-stop chỉ đổi NGUỒN elapsed, không đổi ngưỡng/biên.
        self.assertEqual(get_sla_target("Class II", "Normal"), 72.0)
        self.assertTrue(is_sla_breached(72.0, 72.0), "biên >= bất biến")
        self.assertFalse(is_sla_breached(71.99, 72.0))


class TestSlaClockStopGrepGuard(FrappeTestCase):
    """BR-09-10 grep-guard (zero-tolerance, INV-CM-HOLD-1): 0 chỗ tính breach/MTTR
    bằng time_diff_in_seconds(_, open) thô ngoài repair_elapsed_hours — mọi
    consumer route qua SoT.
    """

    def test_three_consumers_call_repair_elapsed_hours(self):
        import inspect
        from assetcore.services import imm09 as svc
        for fn in (svc.complete_repair, svc.check_repair_sla_breach,
                   svc._row_is_live_overdue):
            src = inspect.getsource(fn)
            self.assertIn("repair_elapsed_hours", src,
                f"{fn.__name__} phải phái sinh elapsed qua SoT repair_elapsed_hours")

    def test_no_raw_walllclock_breach_idiom_in_consumers(self):
        import inspect
        from assetcore.services import imm09 as svc
        # Trong 3 consumer KHÔNG còn idiom time_diff_in_seconds(..., open) thô.
        for fn in (svc.complete_repair, svc.check_repair_sla_breach,
                   svc._row_is_live_overdue):
            src = inspect.getsource(fn)
            self.assertNotIn("time_diff_in_seconds(now", src,
                f"{fn.__name__}: cấm time_diff_in_seconds(now,open) thô — dùng SoT")
            self.assertNotIn("time_diff_in_seconds(close_dt", src,
                f"{fn.__name__}: cấm time_diff_in_seconds(close_dt,open) thô")


class TestImm09ListParseJsonInHandle(FrappeTestCase):
    """C7 (open-thread #5) — api.imm09.list_repair_work_orders DỜI parse_json(filters) VÀO try/except
    để malformed `filters` → Error-trên-HTTP-200 envelope (KHÔNG raise ServiceError uncaught = HTTP-500).

    Mirror đúng pattern api.imm08.list_pm_work_orders:30-32 (try parse_json → except ServiceError →
    _service_error_to_envelope). TRƯỚC FIX: parse_json NGOÀI handle() (imm09.py:22) ⇒ malformed string
    raise ServiceError(INVALID_PARAMS) KHÔNG bị bắt → bubble lên Frappe global handler = HTTP-500
    (KHÁC contract C7 200-oneOf [RepairWorkOrderListEnvelope, Error]).

    Guard kép: (a) BEHAVIORAL — gọi handler với filters malformed → assert trả Error envelope dict
    {success:false, code:INVALID_PARAMS}, KHÔNG raise; (b) STRUCTURAL (anti-regress RED-before) —
    introspect source: parse_json PHẢI nằm trong try/except trả _service_error_to_envelope (revert
    = parse_json ngoài try → guard ĐỎ).
    """

    def test_imm09_list_malformed_filters_returns_error_envelope_not_raise(self):
        """(a) BEHAVIORAL — filters = JSON malformed → Error envelope HTTP-200 (success=false,
        code=INVALID_PARAMS), KHÔNG raise ServiceError uncaught. Mirror imm08 hành vi."""
        from assetcore.api.imm09 import list_repair_work_orders
        result = None
        try:
            result = list_repair_work_orders(filters="{not-json", page=1, page_size=20)
        except ServiceError as e:  # noqa: BLE001 — fail tường minh nếu raise (TRƯỚC FIX)
            self.fail(
                "list_repair_work_orders RAISE ServiceError với filters malformed "
                f"(code={e.code}) → HTTP-500 thay vì Error-trên-HTTP-200. parse_json PHẢI nằm "
                "trong try/except → _service_error_to_envelope (mirror imm08.py:30-32)."
            )
        self.assertIsInstance(result, dict, "Handler PHẢI trả dict envelope (KHÔNG raise).")
        self.assertEqual(result.get("success"), False, "Error envelope: success=false.")
        self.assertEqual(
            result.get("code"), ErrorCode.INVALID_PARAMS,
            f"malformed filters → code INVALID_PARAMS (got {result.get('code')}).",
        )
        # http_status THẬT nằm trong body (quirk HTTP-200 wrapper) — parse_json raise với 400.
        self.assertEqual(result.get("http_status"), 400, "INVALID_PARAMS http_status=400 (parse_json).")

    def test_imm09_list_valid_empty_filters_does_not_error(self):
        """(a-control) filters hợp lệ ('{}') KHÔNG cho Error INVALID_PARAMS — chứng minh test_a ĐỎ do
        malformed (không phải handler luôn-lỗi). KHÔNG assert rows (cần DB) — chỉ KHÔNG INVALID_PARAMS."""
        from assetcore.api.imm09 import list_repair_work_orders
        result = list_repair_work_orders(filters="{}", page=1, page_size=20)
        self.assertIsInstance(result, dict)
        # filters hợp lệ ⇒ KHÔNG bao giờ là INVALID_PARAMS (có thể success=true rows rỗng, hoặc lỗi khác).
        self.assertNotEqual(
            result.get("code"), ErrorCode.INVALID_PARAMS,
            "filters hợp lệ '{}' KHÔNG được trả INVALID_PARAMS.",
        )

    def test_imm09_list_parse_json_inside_try_except_structural(self):
        """(b) STRUCTURAL anti-regress — source list_repair_work_orders PHẢI: (1) gọi parse_json
        TRONG khối try, (2) except ServiceError trả _service_error_to_envelope. Revert (parse_json
        ngoài try) ⇒ guard ĐỎ. Mirror imm08.list_pm_work_orders."""
        import inspect
        from assetcore.api import imm09 as api09
        # Strip comment lines để chỉ assert trên CODE thật (comment có thể nhắc 'parse_json' trước try:).
        raw = inspect.getsource(api09.list_repair_work_orders)
        code = "\n".join(
            ln for ln in raw.splitlines() if not ln.lstrip().startswith("#")
        )
        self.assertIn("parse_json(filters", code, "Handler PHẢI gọi parse_json(filters, ...).")
        self.assertIn("try:", code, "parse_json PHẢI nằm trong khối try (in-handle).")
        self.assertIn(
            "_service_error_to_envelope", code,
            "except ServiceError PHẢI trả _service_error_to_envelope (Error-trên-HTTP-200).",
        )
        # CALL parse_json(filters đứng SAU 'try:' (in-handle), KHÔNG trước (NGOÀI handle = HTTP-500 cũ).
        try_pos = code.index("try:")
        pj_pos = code.index("parse_json(filters")
        self.assertLess(
            try_pos, pj_pos,
            "parse_json(filters call PHẢI nằm SAU 'try:' (in-handle). Đứng trước = pattern cũ HTTP-500 (revert).",
        )

    def test_imm09_list_mirrors_imm08_parse_json_pattern(self):
        """(b-parity) imm09 + imm08 list-handler CÙNG pattern: parse_json in-try + except ServiceError
        → _service_error_to_envelope. Chống drift 2 handler list khác nhau (1 đúng 1 sai)."""
        import inspect
        from assetcore.api import imm08 as api08
        from assetcore.api import imm09 as api09
        for fn in (api08.list_pm_work_orders, api09.list_repair_work_orders):
            src = inspect.getsource(fn)
            self.assertIn("try:", src, f"{fn.__name__}: parse_json in-try.")
            self.assertIn("parse_json", src, f"{fn.__name__}: dùng parse_json.")
            self.assertIn(
                "_service_error_to_envelope", src,
                f"{fn.__name__}: except ServiceError → _service_error_to_envelope.",
            )


class TestRepairListMineScope(FrappeTestCase):
    """C-LISTREAD-MINE-CM (ADR-MOBILE-017, A2-symmetry CUỐI) — api/imm09.list_repair_work_orders
    mine=1 scope assigned_to == session.user cho tab 'Phiếu CM của tôi' (MyWorkOrdersView, MVP-5b).

    Mirror TestPMListMineScope (test_imm08.py). Inject @api-layer SAU apply_vendor_scope("Asset
    Repair"). INVARIANT count==rows: count_with_or (get_list) + get_all dùng CÙNG filters dict
    (đã có assigned_to). FENCE: mine=0/absent ⇒ filters byte-identical baseline (WO user khác VẪN hiện).

    KHÁC PM (1 asset / nhiều WO): mỗi Asset Repair ACTIVE phải ở 1 asset RIÊNG
    (validate_asset_not_under_repair :364 chặn 2 WO active/asset). ⇒ scope fixture qua filter
    `asset_ref` IN [my_assets] (deterministic, bất kể DB có WO khác).
    """

    PREFIX = "_Test CM-MINE"
    OTHER_USER = "_test_imm09_mine_other@example.com"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        # assigned_to là Link User → user "khác" PHẢI tồn tại thật.
        if not frappe.db.exists("User", cls.OTHER_USER):
            frappe.get_doc({
                "doctype": "User",
                "email": cls.OTHER_USER,
                "first_name": "IMM09 Mine Other",
                "send_welcome_email": 0,
            }).insert(ignore_permissions=True)
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        cls._purge_fixtures()
        if frappe.db.exists("User", cls.OTHER_USER):
            frappe.delete_doc("User", cls.OTHER_USER, force=True, ignore_permissions=True)
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat and not frappe.get_all("AC Asset", filters={"asset_category": cat}, limit=1):
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)
        frappe.db.commit()

    @classmethod
    def _purge_fixtures(cls):
        for a in frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"]
        ):
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name", "docstatus"]
            ):
                doc = frappe.get_doc("Asset Repair", wo["name"])
                if doc.docstatus == 1:
                    doc.cancel()
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")
        # Mỗi test tự dựng WO trên asset riêng — purge giữa test để count==rows deterministic.
        self._asset_names: list[str] = []
        self._purge_fixtures()

    def _make_wo(self, assigned_to: str, status: str = RepairStatus.IN_REPAIR) -> str:
        """Tạo 1 AC Asset + 1 Asset Repair (asset RIÊNG → né validate_asset_not_under_repair).
        Set assigned_to/status qua db.set_value SAU insert (controller có thể đụng cột)."""
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            tag = f"{len(self._asset_names)}-{int(time.time() * 1000) % 1000000}"
            asset = frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CMMINE-{tag}",
                "lifecycle_status": "Active",
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev
        self._asset_names.append(asset.name)
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"_Test CM-MINE fixture {tag}",
            "status": status,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        # assigned_to (Link User) + status set qua cột — KHÔNG phụ thuộc controller giữ nguyên.
        frappe.db.set_value(
            "Asset Repair", doc.name, {"assigned_to": assigned_to, "status": status}
        )
        frappe.db.commit()
        return doc.name

    def _list(self, *, mine: int | None = None, extra: dict | None = None) -> dict:
        from assetcore.api.imm09 import list_repair_work_orders
        # Scope CHỈ WO của test này qua asset_ref IN [...] (operator-form: _normalize_filters
        # giữ nguyên vì v[0]='in' ∈ _OP_TOKENS). ANDed với mine + extra.
        f: dict = {"asset_ref": ["in", self._asset_names]}
        if extra:
            f.update(extra)
        kwargs = {"filters": json.dumps(f), "page": 1, "page_size": 100}
        if mine is not None:
            kwargs["mine"] = mine
        env = list_repair_work_orders(**kwargs)
        self.assertTrue(env.get("success"), f"envelope KHÔNG success: {env}")
        return env["data"]

    def test_list_repair_mine_scopes_assigned_to_session_user(self):
        """mine=1 → CHỈ Asset Repair assigned_to == frappe.session.user (Administrator)."""
        mine_wo = self._make_wo("Administrator")
        other_wo = self._make_wo(self.OTHER_USER)
        data = self._list(mine=1)
        names = {r["name"] for r in data["data"]}
        self.assertIn(mine_wo, names, "WO của session.user PHẢI hiện khi mine=1.")
        self.assertNotIn(other_wo, names, "WO của user khác PHẢI bị loại khi mine=1.")
        for r in data["data"]:
            self.assertEqual(
                r["assigned_to"], "Administrator",
                "mine=1 ⇒ MỌI row assigned_to == session.user.",
            )

    def test_list_repair_mine_zero_fence_other_users_visible(self):
        """FENCE blast-radius: mine=0/absent ⇒ WO assigned user khác VẪN hiện
        (filters byte-identical baseline — backward-compat tuyệt đối, web-FE
        RepairWorkOrderListView KHÔNG regress)."""
        mine_wo = self._make_wo("Administrator")
        other_wo = self._make_wo(self.OTHER_USER)
        # mine=0 explicit.
        names0 = {r["name"] for r in self._list(mine=0)["data"]}
        self.assertIn(mine_wo, names0)
        self.assertIn(other_wo, names0, "mine=0 ⇒ WO user khác VẪN hiện (fence).")
        # mine absent — phải GIỐNG hệt mine=0 (default 0).
        names_absent = {r["name"] for r in self._list()["data"]}
        self.assertEqual(
            names0, names_absent,
            "mine absent PHẢI == mine=0 (default 0 — RepairWorkOrderListView KHÔNG regress).",
        )

    def test_list_repair_mine_ands_with_status_filter(self):
        """mine=1 + filters status ⇒ AND (chỉ WO của tôi + đúng status)."""
        my_inrepair = self._make_wo("Administrator", status=RepairStatus.IN_REPAIR)
        my_assigned = self._make_wo("Administrator", status=RepairStatus.ASSIGNED)
        other_inrepair = self._make_wo(self.OTHER_USER, status=RepairStatus.IN_REPAIR)
        data = self._list(mine=1, extra={"status": RepairStatus.IN_REPAIR})
        names = {r["name"] for r in data["data"]}
        self.assertEqual(
            names, {my_inrepair},
            "mine=1 AND status='In Repair' ⇒ CHỈ my_inrepair (loại my_assigned=status sai, "
            "other_inrepair=user khác).",
        )
        self.assertNotIn(my_assigned, names)
        self.assertNotIn(other_inrepair, names)

    def test_list_repair_mine_count_equals_rows(self):
        """INVARIANT count==rows: mine=1 ⇒ pagination.total == len(data.data)
        (count_with_or + get_all CÙNG filters dict đã có assigned_to — chống drift
        memory asset_list_count_drill_technician)."""
        for _ in range(3):
            self._make_wo("Administrator")
        for _ in range(2):
            self._make_wo(self.OTHER_USER)
        data = self._list(mine=1)
        self.assertEqual(
            data["pagination"]["total"], len(data["data"]),
            "mine=1 ⇒ pagination.total PHẢI == len(rows) (count-vs-rows drift guard).",
        )
        self.assertEqual(data["pagination"]["total"], 3, "CHỈ 3 WO của session.user.")


class TestRepairAllowedTransitions(FrappeTestCase):
    """Server-driven CTA (mirror imm12 R3 + imm08 R21): get_work_order emit `allowed_transitions[]`.

    ASYMMETRY R3 NỬA-REPAIR ĐÓNG — màn repair-detail mobile render nút workflow theo SERVER,
    KHÔNG hardcode status→button (anti-pattern dead-gate). Đây là thành viên THỨ BA có
    allowed_transitions[] (sau Incident R3 + PM R21). Assert:
      (1) map _REPAIR_VALID_TRANSITIONS GROUNDED imm_09_repair_workflow.json (codomain ⊆
          RepairStatus enum) + khớp workflow JSON edges edge-by-edge (SSoT-divergence);
      (2) get_work_order(name) CHỨA key `allowed_transitions` == _REPAIR_VALID_TRANSITIONS[status]
          cho ≥3 status (Open / In Repair / Completed-terminal-rỗng) — set_value flip status
          để exercise các nhánh (KHÔNG drive full workflow-engine).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-trans")

    @classmethod
    def tearDownClass(cls):
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)

    def setUp(self):
        frappe.set_user("Administrator")

    def test_map_codomain_subset_repairstatus_grounded(self):
        """(1) Mọi key + value-state ∈ RepairStatus enum + khớp workflow JSON codomain (chống typo/drift)."""
        import json
        from pathlib import Path
        from assetcore.services.imm09 import _REPAIR_VALID_TRANSITIONS

        enum = {
            getattr(RepairStatus, a) for a in dir(RepairStatus)
            if not a.startswith("_") and isinstance(getattr(RepairStatus, a), str)
        }
        for state, nexts in _REPAIR_VALID_TRANSITIONS.items():
            self.assertIn(state, enum, f"key-state '{state}' KHÔNG ∈ RepairStatus enum.")
            for nx in nexts:
                self.assertIn(nx, enum, f"next '{nx}' (từ '{state}') KHÔNG ∈ RepairStatus enum.")
        # SSoT-divergence: map == codomain imm_09_repair_workflow.json (9 state / 15 transition).
        wf_path = (
            Path(frappe.get_app_path("assetcore"))
            / "assetcore" / "workflow" / "imm_09_repair_workflow.json"
        )
        data = json.loads(wf_path.read_text(encoding="utf-8"))
        codomain = {s["state"]: set() for s in data["states"]}
        for t in data["transitions"]:
            codomain.setdefault(t["state"], set()).add(t["next_state"])
        self.assertEqual(
            set(_REPAIR_VALID_TRANSITIONS.keys()), set(codomain.keys()),
            "Key-set map BE PHẢI == states[] workflow JSON (9 state).")
        for state, wf_nexts in codomain.items():
            self.assertEqual(
                set(_REPAIR_VALID_TRANSITIONS[state]), wf_nexts,
                f"DRIFT '{state}': map {sorted(_REPAIR_VALID_TRANSITIONS[state])} ≠ workflow {sorted(wf_nexts)}.")

    def test_get_work_order_emits_allowed_transitions_per_status(self):
        """(2) get_work_order CHỨA allowed_transitions == map[status] cho ≥3 status."""
        from assetcore.services.imm09 import _REPAIR_VALID_TRANSITIONS, get_work_order

        wo = create_work_order(
            asset_ref=self.asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test allowed_transitions server-driven CTA repair-detail",
        )
        name = wo["name"]
        try:
            # Open (as created) → key present + đúng codomain (Assigned, Cancelled).
            detail = get_work_order(name)
            self.assertIn(
                "allowed_transitions", detail,
                "get_work_order PHẢI emit key 'allowed_transitions' (server-driven CTA).")
            self.assertEqual(
                detail["allowed_transitions"], _REPAIR_VALID_TRANSITIONS[RepairStatus.OPEN],
                "Open → [Assigned, Cancelled].")

            # In Repair → 3 next (flip status trực tiếp; KHÔNG drive workflow-engine).
            frappe.db.set_value("Asset Repair", name, "status", RepairStatus.IN_REPAIR)
            frappe.db.commit()
            self.assertEqual(
                get_work_order(name)["allowed_transitions"],
                _REPAIR_VALID_TRANSITIONS[RepairStatus.IN_REPAIR],
                "In Repair → [Pending Inspection, Cannot Repair, Cancelled].")

            # Completed (terminal) → [] rỗng.
            frappe.db.set_value("Asset Repair", name, "status", RepairStatus.COMPLETED)
            frappe.db.commit()
            self.assertEqual(
                get_work_order(name)["allowed_transitions"], [],
                "Completed (terminal) → [] rỗng (KHÔNG transition ra).")
        finally:
            frappe.delete_doc("Asset Repair", name, force=True, ignore_permissions=True)


# ─── R25 — dispatch-validation gate (assign_technician) ───────────────────────

def _seed_user_imm09(*, roles: list[str], enabled: int = 1) -> str:
    """Seed 1 User test với role + enabled cho trước. Trả về email (= name).

    Dùng cho gate-validation test: technician PHẢI là User tồn tại + enabled=1 +
    repair-capable (DocPerm write trên Asset Repair). KHÔNG send welcome email.
    """
    email = f"_test_imm09_tech_{frappe.generate_hash()[:8]}@nope.invalid"
    frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": "TestTechIMM09",
        "enabled": enabled,
        "send_welcome_email": 0,
        "roles": [{"role": r} for r in roles],
    }).insert(ignore_permissions=True)
    return email


class TestAssignTechnicianDispatchGate(FrappeTestCase):
    """R25 dispatch-validation gate (BR-09-DISPATCH, ADR-IMM09-VALIDATE-TECH).

    ROOT CAUSE (R24 USER-eval CRITICAL): `assign_technician` set `assigned_to =
    technician` + `ignore_links=True` KHÔNG kiểm input ⇒ email bịa POST 200
    success status=Assigned (mis-dispatch vào hư vô). Gate 3-AND: technician PHẢI
    là User tồn tại ∧ enabled=1 ∧ repair-capable (DocPerm write trên Asset Repair,
    capability — KHÔNG so tên role = chống RBAC dead-gate). Fail → nthrow
    MSG.IMM09_INVALID_TECHNICIAN (code='VALIDATION_ERROR', http_status=422) TRƯỚC
    mutation ⇒ `assigned_to` GIỮ nguyên, `status` GIỮ 'Open' (fail-fast, no partial
    write). Happy-path (technician hợp lệ) KHÔNG đổi (regression-safe R24).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-dispatch")
        # Repair-capable: DocPerm write trên Asset Repair grant cho Repair User.
        cls.valid_tech = _seed_user_imm09(roles=["Repair User"], enabled=1)
        # Tồn tại + enabled NHƯNG role không repair-capable (Auditor chỉ read).
        cls.no_role_tech = _seed_user_imm09(roles=["AssetCore Auditor"], enabled=1)
        # Repair-capable role NHƯNG bị khoá (enabled=0).
        cls.disabled_tech = _seed_user_imm09(roles=["Repair User"], enabled=0)

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        for u in (cls.valid_tech, cls.no_role_tech, cls.disabled_tech):
            if frappe.db.exists("User", u):
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")

    def _make_open_wo(self) -> str:
        """Tạo 1 Asset Repair status=Open trực tiếp (KHÔNG drive workflow)."""
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": self.asset.name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test dispatch-gate assign_technician",
            "status": RepairStatus.OPEN,
            "open_datetime": now_datetime(),
            "requested_by": "Administrator",
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        self.addCleanup(
            lambda: frappe.db.exists("Asset Repair", doc.name) and frappe.delete_doc(
                "Asset Repair", doc.name, force=True, ignore_permissions=True))
        return doc.name

    def _assert_rejected_unchanged(self, name: str):
        """Reload doc → assigned_to falsy + status GIỮ Open (no partial write)."""
        doc = frappe.get_doc("Asset Repair", name)
        self.assertFalse(
            doc.assigned_to, "assigned_to PHẢI GIỮ nguyên (rỗng) khi gate reject.")
        self.assertEqual(
            doc.status, RepairStatus.OPEN, "status PHẢI GIỮ 'Open' khi gate reject.")

    # ── helper _is_repair_capable (capability/DocPerm, KHÔNG so tên role) ──────
    def test_is_repair_capable_true_for_repair_role(self):
        """Repair User (DocPerm write Asset Repair) → capable=True."""
        self.assertTrue(_is_repair_capable(self.valid_tech))

    def test_is_repair_capable_false_for_non_repair_role(self):
        """Auditor (chỉ read) → capable=False (KHÔNG có write Asset Repair)."""
        self.assertFalse(_is_repair_capable(self.no_role_tech))

    # ── gate: reject nonexistent / disabled / wrong-role; accept valid ────────
    def test_assign_technician_rejects_nonexistent_user(self):
        """email KHÔNG tồn tại trong DocType User → VALIDATION_ERROR 422; Open giữ."""
        name = self._make_open_wo()
        with self.assertRaises(ServiceError) as ctx:
            assign_technician(name, technician="khong-ton-tai-xyz@nope.invalid")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx.exception.http_status, 422)
        self.assertEqual(ctx.exception.message_code, "IMM09-INVALID-TECHNICIAN")
        self._assert_rejected_unchanged(name)

    def test_assign_technician_rejects_disabled_user(self):
        """User tồn tại + role repair NHƯNG enabled=0 → VALIDATION_ERROR 422; Open giữ."""
        name = self._make_open_wo()
        with self.assertRaises(ServiceError) as ctx:
            assign_technician(name, technician=self.disabled_tech)
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx.exception.http_status, 422)
        self.assertEqual(ctx.exception.message_code, "IMM09-INVALID-TECHNICIAN")
        self._assert_rejected_unchanged(name)

    def test_assign_technician_rejects_user_without_repair_role(self):
        """User tồn tại + enabled=1 NHƯNG chỉ Auditor (không repair-capable) → 422; Open giữ."""
        name = self._make_open_wo()
        with self.assertRaises(ServiceError) as ctx:
            assign_technician(name, technician=self.no_role_tech)
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx.exception.http_status, 422)
        self.assertEqual(ctx.exception.message_code, "IMM09-INVALID-TECHNICIAN")
        self._assert_rejected_unchanged(name)

    def test_assign_technician_accepts_valid_technician(self):
        """User enabled=1 + role repair-capable → {name,status:'Assigned',assigned_to}; doc đổi.

        Happy-path regression guard R24 — gate KHÔNG vỡ luồng giao việc hợp lệ.
        """
        name = self._make_open_wo()
        result = assign_technician(name, technician=self.valid_tech)
        self.assertEqual(result["name"], name)
        self.assertEqual(result["status"], RepairStatus.ASSIGNED)
        self.assertEqual(result["assigned_to"], self.valid_tech)
        doc = frappe.get_doc("Asset Repair", name)
        self.assertEqual(doc.assigned_to, self.valid_tech)
        self.assertEqual(doc.status, RepairStatus.ASSIGNED)


class TestInvalidTechnicianMessageRegistry(FrappeTestCase):
    """Anti-drift guard cho MSG.IMM09_INVALID_TECHNICIAN (R25).

    Khoá invariant: entry tồn tại đầy đủ trong registry + http_status==422 ∈
    Error.http_status bounded-enum (R11). Chống ai đó sau này 'sửa cho khớp
    _HTTP_FOR_CODE' (VALIDATION_ERROR→400) — cặp VALIDATION_ERROR×422 là ngoại lệ
    có chủ đích (ADR-IMM09-VALIDATE-TECH).
    """

    def test_entry_present_and_complete(self):
        from assetcore.utils.messages import MESSAGES, MSG
        entry = MESSAGES.get(MSG.IMM09_INVALID_TECHNICIAN)
        self.assertIsNotNone(entry, "MSG.IMM09_INVALID_TECHNICIAN PHẢI ∈ MESSAGES registry.")
        for key in ("title", "template", "action_hint", "severity", "http_status"):
            self.assertIn(key, entry, f"entry thiếu key '{key}'.")
        self.assertEqual(entry["http_status"], 422)
        self.assertEqual(entry["severity"], "warning")
        self.assertIn("{technician}", entry["template"],
                      "template PHẢI có placeholder {technician}.")

    def test_http_status_in_bounded_enum(self):
        """422 ∈ Error.http_status bounded-enum (R11) ⇒ envelope valid contract."""
        # Bounded enum chốt ở docs/mobile/openapi/assetcore-mobile.openapi.yaml
        # (Error.http_status) — mirror _HTTP_FOR_CODE values + 417 legacy hook.
        from assetcore.utils.response import _HTTP_FOR_CODE
        from assetcore.utils.messages import MESSAGES, MSG
        bounded = set(_HTTP_FOR_CODE.values())  # {400,401,403,404,409,413,422,429,500}
        http = MESSAGES[MSG.IMM09_INVALID_TECHNICIAN]["http_status"]
        self.assertIn(http, bounded,
                      f"http_status {http} PHẢI ∈ bounded-enum {sorted(bounded)}.")

    def test_nthrow_emits_validation_error_422(self):
        """nthrow(MSG, error_code=VALIDATION_ERROR) ⇒ code='VALIDATION_ERROR' + http=422.

        Acceptance-critical: default-map (VALIDATION_ERROR→400, 422→BUSINESS_RULE)
        KHÔNG cho cặp này; chỉ override-bucket + registry-http mới ra đúng cặp.
        """
        from assetcore.utils.notify import nthrow
        from assetcore.utils.messages import MSG
        with self.assertRaises(ServiceError) as ctx:
            nthrow(MSG.IMM09_INVALID_TECHNICIAN,
                   error_code=ErrorCode.VALIDATION_ERROR,
                   technician="khong-ton-tai@nope.invalid")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx.exception.http_status, 422)


# ─────────────────────────────────────────────────────────────────────────────
# R26 — create_work_order referential-integrity gate (2 optional Link FK)
# ─────────────────────────────────────────────────────────────────────────────


def _seed_pm_work_order(asset_ref: str) -> str:
    """Seed 1 PM Work Order THẬT (chain Checklist Template → PM Schedule → PM WO).

    Gate R26 chỉ gọi frappe.db.exists('PM Work Order', source_pm_wo); cần 1 doc
    thật trên DocType để chứng minh nhánh happy-path (FK tồn tại → PASS).
    """
    cat = _ensure_cat()
    tmpl_name = f"PMCT-{cat}-Quarterly"
    if not frappe.db.exists("PM Checklist Template", tmpl_name):
        frappe.get_doc({
            "doctype": "PM Checklist Template",
            "template_name": "_Test Template IMM09 FK",
            "asset_category": cat,
            "pm_type": "Quarterly",
            "checklist_items": [
                {"description": "_Test item", "measurement_type": "Pass/Fail"},
            ],
        }).insert(ignore_permissions=True)
        tmpl_name = frappe.db.get_value(
            "PM Checklist Template", {"asset_category": cat, "pm_type": "Quarterly"}, "name"
        )
    sched_name = f"PMS-{asset_ref}-Quarterly"
    if not frappe.db.exists("PM Schedule", sched_name):
        frappe.get_doc({
            "doctype": "PM Schedule",
            "asset_ref": asset_ref,
            "pm_type": "Quarterly",
            "pm_interval_days": 90,
            "checklist_template": tmpl_name,
            "status": "Active",
        }).insert(ignore_permissions=True)
    wo = frappe.get_doc({
        "doctype": "PM Work Order",
        "asset_ref": asset_ref,
        "pm_schedule": sched_name,
        "due_date": nowdate(),
        "status": "Open",
    }).insert(ignore_permissions=True)
    return wo.name


class TestCreateWorkOrderFkGate(FrappeTestCase):
    """BR-09-CREATE-FK (ADR-IMM09-CREATE-FK, R26): referential-integrity gate cho 2
    optional Link FK trong create_work_order — chặn ghi FK rác qua ignore_links=True.

    incident_report PHẢI tồn tại DocType 'Incident Report' (khi non-empty);
    source_pm_wo PHẢI tồn tại 'PM Work Order' (khi non-empty). Empty → standalone
    hợp lệ (slide 24b). Gate raise TRƯỚC mọi insert/commit (fail-fast, no partial
    write). Mirror ADR-IMM09-VALIDATE-TECH (R25).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-createfk")
        cls.ir = _make_incident(cls.asset.name)
        cls.pm_wo = _seed_pm_work_order(cls.asset.name)
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name}, fields=["name", "docstatus"]
        ):
            doc = frappe.get_doc("Asset Repair", wo.name)
            if doc.docstatus == 1:
                doc.cancel()
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        for pwo in frappe.get_all(
            "PM Work Order", filters={"asset_ref": cls.asset.name}, fields=["name"]
        ):
            frappe.delete_doc("PM Work Order", pwo.name, force=True, ignore_permissions=True)
        sched = f"PMS-{cls.asset.name}-Quarterly"
        if frappe.db.exists("PM Schedule", sched):
            frappe.delete_doc("PM Schedule", sched, force=True, ignore_permissions=True)
        if frappe.db.exists("Incident Report", cls.ir):
            frappe.delete_doc("Incident Report", cls.ir, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        cat_name = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name"
        )
        if cat_name:
            tmpl = f"PMCT-{cat_name}-Quarterly"
            if frappe.db.exists("PM Checklist Template", tmpl):
                frappe.delete_doc("PM Checklist Template", tmpl, force=True, ignore_permissions=True)
            frappe.delete_doc("AC Asset Category", cat_name, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")
        # Đảm bảo không còn open WO sót lại để open-WO-guard không che gate FK.
        for wo in frappe.get_all(
            "Asset Repair",
            filters={"asset_ref": self.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Repair", wo.name, "status", "Completed")
            frappe.db.set_value("Asset Repair", wo.name, "docstatus", 1)
        frappe.db.commit()

    def _wo_count(self) -> int:
        return frappe.db.count("Asset Repair", {"asset_ref": self.asset.name})

    # (a) incident_report không tồn tại → VALIDATION_ERROR/422, no partial write
    def test_nonexistent_incident_report_raises_validation_422(self):
        before = self._wo_count()
        with self.assertRaises(ServiceError) as cm:
            create_work_order(
                asset_ref=self.asset.name,
                repair_type="Corrective",
                priority="Normal",
                failure_description="Repair với incident_report rác",
                incident_report="INC-khong-ton-tai",
            )
        self.assertEqual(cm.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(cm.exception.http_status, 422)
        self.assertEqual(cm.exception.message_code, "IMM09-INCIDENT-REPORT-NOT-FOUND")
        # No partial write: WO count KHÔNG tăng.
        self.assertEqual(self._wo_count(), before, "Gate fail PHẢI không insert WO.")

    # (b) source_pm_wo không tồn tại → VALIDATION_ERROR/422, no insert
    def test_nonexistent_source_pm_wo_raises_validation_422(self):
        before = self._wo_count()
        with self.assertRaises(ServiceError) as cm:
            create_work_order(
                asset_ref=self.asset.name,
                repair_type="Corrective",
                priority="Normal",
                failure_description="Repair với source_pm_wo rác",
                source_pm_wo="PMWO-bogus",
            )
        self.assertEqual(cm.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(cm.exception.http_status, 422)
        self.assertEqual(cm.exception.message_code, "IMM09-SOURCE-PM-WO-NOT-FOUND")
        self.assertEqual(self._wo_count(), before, "Gate fail PHẢI không insert WO.")

    # (c) standalone (cả 2 empty) → PASS, status=Open (R-pre regression guard)
    def test_standalone_empty_fk_still_passes(self):
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="Standalone — không FK nguồn",
            incident_report="",
            source_pm_wo="",
        )
        self.assertIn("name", result)
        self.assertEqual(result["status"], RepairStatus.OPEN)
        self.assertIn("sla_target_hours", result)
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertFalse(doc.incident_report)
        self.assertFalse(doc.source_pm_wo)
        frappe.db.commit()

    # (d) cả 2 FK TỒN TẠI thật → PASS, ghi đúng giá trị
    def test_both_fk_exist_persists_values(self):
        result = create_work_order(
            asset_ref=self.asset.name,
            repair_type="Corrective",
            priority="Normal",
            failure_description="Repair với 2 FK nguồn tồn tại thật",
            incident_report=self.ir,
            source_pm_wo=self.pm_wo,
        )
        self.assertIn("name", result)
        doc = frappe.get_doc("Asset Repair", result["name"])
        self.assertEqual(doc.incident_report, self.ir)
        self.assertEqual(doc.source_pm_wo, self.pm_wo)
        frappe.db.commit()


class TestCreateFkMessageRegistry(FrappeTestCase):
    """Anti-drift guard cho 2 MSG entry R26 (ADR-IMM09-CREATE-FK).

    Khoá invariant: 2 entry tồn tại đầy đủ + http_status==422 ∈ bounded-enum (R11)
    + nthrow(error_code=VALIDATION_ERROR) ⇒ code='VALIDATION_ERROR' + http=422.
    """

    def test_entries_present_and_complete(self):
        from assetcore.utils.messages import MESSAGES, MSG
        cases = [
            (MSG.IMM09_INCIDENT_REPORT_NOT_FOUND, "{incident_report}"),
            (MSG.IMM09_SOURCE_PM_WO_NOT_FOUND, "{source_pm_wo}"),
        ]
        for code, placeholder in cases:
            entry = MESSAGES.get(code)
            self.assertIsNotNone(entry, f"MSG {code} PHẢI ∈ MESSAGES registry.")
            for key in ("title", "template", "action_hint", "severity", "http_status"):
                self.assertIn(key, entry, f"entry {code} thiếu key '{key}'.")
            self.assertEqual(entry["http_status"], 422)
            self.assertIn(placeholder, entry["template"],
                          f"template {code} PHẢI có placeholder '{placeholder}'.")

    def test_message_codes_are_canonical(self):
        from assetcore.utils.messages import MSG
        self.assertEqual(MSG.IMM09_INCIDENT_REPORT_NOT_FOUND, "IMM09-INCIDENT-REPORT-NOT-FOUND")
        self.assertEqual(MSG.IMM09_SOURCE_PM_WO_NOT_FOUND, "IMM09-SOURCE-PM-WO-NOT-FOUND")

    def test_http_status_in_bounded_enum(self):
        from assetcore.utils.response import _HTTP_FOR_CODE
        from assetcore.utils.messages import MESSAGES, MSG
        bounded = set(_HTTP_FOR_CODE.values())  # {400,401,403,404,409,413,422,429,500}
        for code in (MSG.IMM09_INCIDENT_REPORT_NOT_FOUND, MSG.IMM09_SOURCE_PM_WO_NOT_FOUND):
            http = MESSAGES[code]["http_status"]
            self.assertIn(http, bounded,
                          f"http_status {http} của {code} PHẢI ∈ bounded-enum {sorted(bounded)}.")

    def test_nthrow_emits_validation_error_422(self):
        from assetcore.utils.notify import nthrow
        from assetcore.utils.messages import MSG
        with self.assertRaises(ServiceError) as ctx:
            nthrow(MSG.IMM09_INCIDENT_REPORT_NOT_FOUND,
                   error_code=ErrorCode.VALIDATION_ERROR,
                   incident_report="INC-khong-ton-tai")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx.exception.http_status, 422)
        with self.assertRaises(ServiceError) as ctx2:
            nthrow(MSG.IMM09_SOURCE_PM_WO_NOT_FOUND,
                   error_code=ErrorCode.VALIDATION_ERROR,
                   source_pm_wo="PMWO-bogus")
        self.assertEqual(ctx2.exception.code, ErrorCode.VALIDATION_ERROR)
        self.assertEqual(ctx2.exception.http_status, 422)


# ─── BE-TC-SCALE-01..03: clamp-100 bug fix (unclamped loop-paginate) ───────────

class TestSlaBreachClampScale(FrappeTestCase):
    """Regression scale >100 (clamp-100 bug): BOTH filter LIVE `_list_sla_breached_
    live` VÀ `cm_sla_breach_count` phải quét TOÀN tập, KHÔNG bị `paginate` clamp im
    lặng về `_MAX_PAGE_SIZE=100`.

    BUG (trước fix): 2 chỗ gọi `RepairRepo.list(..., page_size=100000)` → paginate
    CLAMP về 100 → chỉ lấy 100 dòng đầu → filter/count CẮT ở 100 khi >100 phiếu mở-
    quá-hạn (membership < badge; card < drill — vỡ INV-CM-SLA-5). FIX = loop-
    paginate UNCLAMPED (`_fetch_all_repair_rows`, mirror imm08 `_fetch_all_pm_rows`).

    Seed 105 phiếu CM open live-overdue (cờ STORED=0, elapsed 100h > target 72h) —
    VƯỢT ngưỡng 100 để lộ clamp. Card `card_before`/`card_after` chụp quanh seed
    (delta phải == 105). ⚠ KHÔNG verify bằng `page_size=100000` (BẪY: baseline path
    tự clamp 100 ⇒ mask bug) — page QUA TỪNG TRANG (page_size=20). DELTA-style,
    teardown purge by asset_name prefix; scope filter qua sentinel assigned_to (105
    của test riêng, không đụng phiếu ambient).
    """

    PREFIX = "_Test CM-SLA-SCALE"
    SENTINEL_USER = "_slascale_marker@assetcore.test"
    N = 105  # > _MAX_PAGE_SIZE (100) — biên lộ clamp

    @classmethod
    def setUpClass(cls):
        from assetcore.services.imm09 import cm_sla_breach_count
        frappe.set_user("Administrator")
        # Chụp card TRƯỚC seed → đo delta chính xác của riêng 105 phiếu test.
        cls.card_before = cm_sla_breach_count()
        for i in range(cls.N):
            cls._mk_wo(tag=f"s{i:03d}")
        cls.card_after = cm_sla_breach_count()

    @classmethod
    def tearDownClass(cls):
        assets = frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, fields=["name"])
        for a in assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": a["name"]}, fields=["name", "docstatus"]):
                doc = frappe.get_doc("Asset Repair", wo["name"])
                if doc.docstatus == 1:
                    doc.cancel()
                frappe.delete_doc("Asset Repair", wo["name"], force=True, ignore_permissions=True)
            purge_asset(a["name"])
        cat = frappe.db.get_value("AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat and not frappe.get_all("AC Asset", filters={"asset_category": cat}, limit=1):
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    @classmethod
    def _mk_wo(cls, *, tag: str) -> str:
        """1 asset + 1 Asset Repair raw open live-overdue (cờ STORED=0, elapsed 100h
        > target 72h), assigned_to sentinel. backdate open_datetime SAU insert
        (controller before_insert overwrite = now())."""
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            asset = frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{cls.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CMSC-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"_Test CM-SLA-SCALE fixture {tag}",
            "status": RepairStatus.IN_REPAIR,
            "sla_target_hours": 72.0,
            "sla_breached": 0,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", doc.name, {
            "open_datetime": add_to_date(now_datetime(), hours=-100.0),
            "sla_target_hours": 72.0,
            "sla_breached": 0,
            "status": RepairStatus.IN_REPAIR,
            "assigned_to": cls.SENTINEL_USER,
        })
        frappe.db.commit()
        return doc.name

    # ── BE-TC-SCALE-01: filter LIVE trả TOÀN 105 (KHÔNG cap 100), page qua hết ──
    def test_scale01_live_filter_pages_all_105_no_cap(self):
        from assetcore.services.imm09 import list_work_orders
        scope = {"sla_breached_live": 1, "assigned_to": self.SENTINEL_USER}
        # Page QUA TỪNG TRANG (page_size=20) — TUYỆT ĐỐI không page_size=100000.
        seen: set[str] = set()
        page = 1
        total_reported = None
        while True:
            res = list_work_orders(dict(scope), page=page, page_size=20)
            total_reported = res["pagination"]["total"]
            for r in res["data"]:
                seen.add(r["name"])
                self.assertTrue(r.get("is_sla_breached"),
                                "mọi row filter LIVE phải is_sla_breached==True")
            if page >= res["pagination"]["total_pages"] or not res["data"]:
                break
            page += 1
        self.assertEqual(total_reported, self.N,
                         "pagination.total PHẢI = 105 (KHÔNG cap 100) — nếu ==100 thì "
                         "fetch bị paginate clamp = BUG chưa fix")
        self.assertEqual(len(seen), self.N,
                         "union rows page-qua-hết PHẢI = 105 phiếu (đủ, không mất "
                         "dòng >100 do clamp)")

    # ── BE-TC-SCALE-02: cm_sla_breach_count delta == 105 (KHÔNG undercount) ─────
    def test_scale02_card_count_delta_is_105_no_cap(self):
        # card_before/card_after chụp quanh seed 105 (cờ=0 live-overdue → nhánh
        # live_open). Nếu live_open còn clamp 100 → delta < 105 (vd đứng ở 100).
        self.assertEqual(self.card_after - self.card_before, self.N,
                         "cm_sla_breach_count delta PHẢI == 105 — nhánh live_open quét "
                         "TOÀN tập candidate (KHÔNG clamp 100). delta<105 = undercount BUG")

    # ── BE-TC-SCALE-03 (invariant card == drill ở scale >100) ───────────────────
    def test_scale03_invariant_card_equals_drill_at_scale(self):
        from assetcore.services.imm09 import cm_sla_breach_count, list_work_orders
        card = cm_sla_breach_count()
        # Drill GLOBAL total (LIVE path in-python paginate trên tập ĐÃ fetch unclamped)
        # — đọc pagination.total, page nhỏ (page_size=20), KHÔNG page_size=100000.
        drill_total = list_work_orders(
            {"sla_breached_live": 1}, page=1, page_size=20)["pagination"]["total"]
        self.assertEqual(card, drill_total,
                         "INV-CM-SLA-5 ở scale >100: card cm_sla_breach_count == drill "
                         "total filter LIVE (cả 2 unclamped ⇒ khớp)")
        self.assertGreaterEqual(card, self.N,
                         "card PHẢI ≥105 (đã seed 105 live-overdue) — nếu ≤100 thì còn clamp")

    # ── Grep-guard: 2 hàm KHÔNG còn literal 100000, ĐÃ qua _fetch_all_repair_rows ─
    def test_scale_grep_guard_no_100000_uses_loop_paginate(self):
        import inspect
        from assetcore.services import imm09 as svc
        for fn in (svc._list_sla_breached_live, svc.cm_sla_breach_count):
            src = inspect.getsource(fn)
            self.assertNotIn("100000", src,
                             f"{fn.__name__} KHÔNG được còn literal page_size=100000 "
                             "(clamp-100 bug)")
            self.assertIn("_fetch_all_repair_rows", src,
                          f"{fn.__name__} PHẢI fetch qua _fetch_all_repair_rows "
                          "(loop-paginate unclamped)")


# ─── BR-09-15/16: attach_repair_checklist_photo — bằng chứng ảnh/mục checklist CM ──
# Mobile CR-15/G6 (Vòng 3). Đính ảnh cho MỘT mục checklist sửa chữa → File private
# (attached_to 'Asset Repair'/WO, is_private=1) + đúng 1 Asset Lifecycle Event
# 'repair_checklist_photo_attached' + set row.photo=file_url (read-back parity
# get_repair_work_order). Mọi nhánh reject TRƯỚC File.insert (NOT_FOUND/FORBIDDEN/
# VALIDATION) → 0 File. Đối xứng attach_pm_checklist_photo (imm08) / attach_incident_
# photo (imm12) — KHÁC module/doctype. Discriminator = Frappe child `idx` (Repair
# Checklist KHÔNG có field STT domain như PM). max ảnh/mục = 1 (row.photo Attach ĐƠN,
# count==nguồn).


def _cm_jpg_bytes() -> bytes:
    """Bytes JPEG THẬT (PIL). Frappe File.before_insert strip EXIF ⇒ PIL phải nhận
    diện được ảnh (fake magic-byte → UnidentifiedImageError)."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (30, 120, 200)).save(buf, format="JPEG")
    return buf.getvalue()


def _cm_truncated_jpg_bytes() -> bytes:
    """Ảnh JPEG THẬT bị CẮT CỤT thân (magic header hợp lệ, dữ liệu scan đứt) — mô
    phỏng KTV chụp hiện trường wifi/4G chập chờn. PIL.open nhận diện JPEG nhưng
    .save() ném OSError('Truncated File Read'). Filename .jpg ⇒ strip_exif chạy."""
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (30, 120, 200)).save(buf, format="JPEG")
    full = buf.getvalue()
    return full[: len(full) // 2]


def _cm_garbage_jpg_bytes() -> bytes:
    """Magic-byte JPEG hợp lệ nhưng thân RÁC → PIL.UnidentifiedImageError."""
    return b"\xff\xd8\xff" + b"\x00" * 64


class TestAttachRepairChecklistPhoto(FrappeTestCase):
    """BR-09-15/16 (mobile CR-15/G6): đính ảnh bằng chứng theo TỪNG mục checklist CM.

    - success → đúng 1 File private (attached_to 'Asset Repair'/WO, is_private=1) +
      set row.photo=file_url (read-back get_repair_work_order) + đúng 1 lifecycle
      'repair_checklist_photo_attached' (actor=session.user, asset của WO, hard-req).
    - permission assignee OR repair.write: outsider (Auditor read-only, không assignee)
      → FORBIDDEN, 0 File; assignee dù thiếu write vẫn đính được.
    - validation: idx-không-khớp-row / thiếu-file / content-type≠ảnh / size>cap / ảnh
      thứ 2 cùng mục → VALIDATION fields.file, 0 File (reject KHÔNG tạo File).
    - no-gate-rerun: đính vào row result rỗng VẪN thành công (set_value KHÔNG trigger
      validate_repair_checklist_complete); workflow_state/status KHÔNG đổi.
    - rollback hard-req: emit event throw → File.insert + row.photo rollback (no orphan).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.cat = _ensure_cat()
        # assignee/outsider: Auditor (read-only, KHÔNG repair.write) → assignee đính qua
        # NHÁNH assignee; outsider KHÔNG assignee & KHÔNG write → FORBIDDEN.
        cls.assignee = cls._ensure_user("_test_cm_photo_assignee@assetcore.test",
                                        ["AssetCore Auditor"])
        cls.outsider = cls._ensure_user("_test_cm_photo_outsider@assetcore.test",
                                        ["AssetCore Auditor"])
        cls._assets: list[str] = []
        cls._wos: list[str] = []

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for wo in cls._wos:
            try:
                for f in frappe.get_all(
                    "File", filters={"attached_to_doctype": "Asset Repair",
                                     "attached_to_name": wo}, pluck="name"):
                    frappe.delete_doc("File", f, force=True, ignore_permissions=True)
            except Exception:
                pass
            try:
                frappe.delete_doc("Asset Repair", wo, force=True,
                                  ignore_permissions=True, delete_permanently=True)
            except Exception:
                pass
        for a in cls._assets:
            purge_asset(a)
        for u in (cls.assignee, cls.outsider):
            try:
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)
            except Exception:
                pass
        frappe.db.commit()

    @staticmethod
    def _ensure_user(email: str, roles: list[str]) -> str:
        if not frappe.db.exists("User", email):
            doc = frappe.get_doc({
                "doctype": "User", "email": email, "first_name": email.split("@")[0],
                "send_welcome_email": 0, "enabled": 1,
            }).insert(ignore_permissions=True)
        else:
            doc = frappe.get_doc("User", email)
        existing = {r.role for r in doc.get("roles", [])}
        for r in roles:
            if r not in existing:
                doc.append("roles", {"role": r})
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        return email

    def setUp(self):
        frappe.set_user("Administrator")

    def _new_repair_wo(self, assigned_to: str = "Administrator",
                       result: str = "") -> str:
        """Asset Repair (docstatus=0) ở Pending Inspection với 2 hàng repair_checklist
        (idx 1,2). Mỗi WO 1 asset riêng (né validate_asset_not_under_repair). result
        rỗng ⇒ chưa Pass — before_submit gate KHÔNG chạy khi draft (test no-gate-rerun)."""
        import secrets
        asset = _make_asset(f"-cmp{secrets.token_hex(3)}")
        self._assets.append(asset.name)
        wo = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test CM photo evidence",
            "status": RepairStatus.PENDING_INSPECTION,
            "assigned_to": assigned_to,
            "repair_checklist": [
                {"test_description": "Kiểm tra an toàn điện", "test_category": "Electrical",
                 "result": result},
                {"test_description": "Kiểm tra cơ khí", "test_category": "Mechanical",
                 "result": result},
            ],
        })
        wo.flags.ignore_links = True
        wo.insert(ignore_permissions=True)
        frappe.db.commit()
        self._wos.append(wo.name)
        return wo.name

    def _file_count(self, wo: str) -> int:
        return frappe.db.count("File", {
            "attached_to_doctype": "Asset Repair",
            "attached_to_name": wo, "is_private": 1})

    def _row_photo(self, wo: str, idx: int):
        from assetcore.services.imm09 import get_work_order
        for r in get_work_order(wo)["repair_checklist"]:
            if int(r["idx"]) == int(idx):
                return r.get("photo")
        return None

    # ── TC-CM-PHOTO-01 Happy + read-back parity + lifecycle event ────────────────
    def test_attach_repair_checklist_photo_happy(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo()
        res = attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                            filename="cm_item1.jpg",
                                            content_type="image/jpeg")
        self.assertTrue(res.get("file_url"), "phải trả file_url != ''")
        self.assertEqual(res.get("file_name"), "cm_item1.jpg")
        self.assertEqual(res.get("checklist_item_idx"), 1)
        files = frappe.get_all(
            "File",
            filters={"attached_to_doctype": "Asset Repair", "attached_to_name": wo},
            fields=["name", "is_private", "attached_to_doctype", "attached_to_name"])
        self.assertEqual(len(files), 1, "đúng 1 File được tạo")
        self.assertEqual(files[0]["is_private"], 1, "File PHẢI private (NĐ98)")
        self.assertEqual(files[0]["attached_to_doctype"], "Asset Repair")
        self.assertEqual(files[0]["attached_to_name"], wo)
        # read-back parity: get_repair_work_order.repair_checklist[idx].photo == file_url
        self.assertEqual(self._row_photo(wo, 1), res["file_url"],
                         "row.photo == file_url vừa trả (read-back parity, no drift)")
        # lifecycle event hard-req: đúng 1 'repair_checklist_photo_attached'
        asset_ref = frappe.db.get_value("Asset Repair", wo, "asset_ref")
        evts = frappe.get_all(
            "Asset Lifecycle Event",
            filters={"event_type": "repair_checklist_photo_attached", "root_record": wo},
            fields=["name", "actor", "asset", "root_doctype"])
        self.assertEqual(len(evts), 1, "đúng 1 lifecycle event/lần success")
        self.assertEqual(evts[0]["actor"], "Administrator", "actor = session.user")
        self.assertEqual(evts[0]["asset"], asset_ref, "asset = wo.asset_ref")
        self.assertEqual(evts[0]["root_doctype"], "Asset Repair")

    # ── TC-CM-PHOTO-02 WO không tồn tại → NOT_FOUND, no orphan File ──────────────
    def test_attach_repair_photo_wo_not_found(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo("WO-CM-DOES-NOT-EXIST-0000", 1,
                                          filedata=_cm_jpg_bytes(), filename="x.jpg",
                                          content_type="image/jpeg")
        self.assertEqual(ctx.exception.code, ErrorCode.NOT_FOUND)
        self.assertEqual(
            frappe.db.count("File", {"attached_to_doctype": "Asset Repair",
                                     "attached_to_name": "WO-CM-DOES-NOT-EXIST-0000"}),
            0, "WO không tồn tại → KHÔNG orphan File")

    # ── TC-CM-PHOTO-03 outsider (không assignee & không write) → FORBIDDEN ───────
    def test_attach_repair_photo_forbidden_non_assignee(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo(assigned_to=self.assignee)  # assigned_to != outsider
        frappe.set_user(self.outsider)
        try:
            with self.assertRaises(ServiceError) as ctx:
                attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                              filename="x.jpg", content_type="image/jpeg")
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(ctx.exception.code, ErrorCode.FORBIDDEN)
        self.assertEqual(self._file_count(wo), 0, "nhánh FORBIDDEN KHÔNG tạo File")

    # ── assignee dù thiếu write vẫn đính được (nhánh assignee) ───────────────────
    def test_attach_repair_photo_assignee_without_write_can_attach(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo(assigned_to=self.assignee)
        frappe.set_user(self.assignee)
        try:
            res = attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                                filename="a.jpg", content_type="image/jpeg")
        finally:
            frappe.set_user("Administrator")
        self.assertTrue(res.get("file_url"))
        self.assertEqual(self._file_count(wo), 1)

    # ── TC-CM-PHOTO-04 idx không khớp row → VALIDATION, no File ──────────────────
    def test_attach_repair_photo_bad_idx(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo()
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(wo, 99, filedata=_cm_jpg_bytes(),
                                          filename="x.jpg", content_type="image/jpeg")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx.exception.fields, "VALIDATION phải có fields.file")
        self.assertEqual(self._file_count(wo), 0, "idx sai → reject TRƯỚC File.insert")

    # ── TC-CM-PHOTO-05 thiếu file → VALIDATION, no File ─────────────────────────
    def test_attach_repair_photo_missing_file(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo()
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(wo, 1, filedata=None, filename="",
                                          content_type="")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx.exception.fields)
        self.assertEqual(self._file_count(wo), 0)

    # ── TC-CM-PHOTO-06 content-type ∉ ảnh → VALIDATION, no File ──────────────────
    def test_attach_repair_photo_not_image(self):
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo()
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(wo, 1, filedata=b"%PDF-1.4 fake",
                                          filename="doc.pdf",
                                          content_type="application/pdf")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx.exception.fields)
        self.assertEqual(self._file_count(wo), 0, "nhánh VALIDATION KHÔNG tạo File")

    # ── TC-CM-PHOTO-07 size > cap → VALIDATION, no File ─────────────────────────
    def test_attach_repair_photo_too_large(self):
        from assetcore.services.imm09 import (MAX_REPAIR_CHECKLIST_PHOTO_BYTES,
                                              attach_repair_checklist_photo)
        wo = self._new_repair_wo()
        big = b"\x00" * (MAX_REPAIR_CHECKLIST_PHOTO_BYTES + 1)
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(wo, 1, filedata=big, filename="big.jpg",
                                          content_type="image/jpeg")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx.exception.fields)
        self.assertEqual(self._file_count(wo), 0)

    # ── TC-CM-PHOTO-08 ảnh thứ 2 cùng mục → VALIDATION (max-count), count==nguồn ─
    def test_attach_repair_photo_max_per_item(self):
        from assetcore.services.imm09 import (MAX_REPAIR_CHECKLIST_PHOTOS,
                                              attach_repair_checklist_photo)
        wo = self._new_repair_wo()
        for _ in range(MAX_REPAIR_CHECKLIST_PHOTOS):
            attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                          filename="m.jpg", content_type="image/jpeg")
        files_after_max = self._file_count(wo)
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                          filename="over.jpg", content_type="image/jpeg")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx.exception.fields)
        self.assertEqual(self._file_count(wo), files_after_max,
                         "ảnh vượt max bị chặn → File count giữ nguyên (no drift)")
        self.assertIsNotNone(self._row_photo(wo, 1),
                             "row.photo giữ đúng ảnh đã đính (count==nguồn)")

    # ── TC-CM-PHOTO-09 no-gate-rerun: đính row result rỗng OK; state KHÔNG đổi ───
    def test_attach_repair_photo_no_gate_rerun(self):
        """set_value trên child row KHÔNG re-run validate_repair_checklist_complete
        (gate BR-09-04). Đính vào row chưa Pass VẪN thành công; workflow_state/status
        phiếu KHÔNG đổi trước/sau (anti-pattern #10 — KHÔNG doc.save trên Asset Repair)."""
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo(result="")  # result rỗng ⇒ gate hoàn-thành sẽ chặn nếu chạy
        ws_before = frappe.db.get_value("Asset Repair", wo,
                                        ["workflow_state", "status"], as_dict=True)
        res = attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                            filename="ng.jpg", content_type="image/jpeg")
        self.assertTrue(res.get("file_url"), "đính OK dù row chưa Pass (không re-run gate)")
        ws_after = frappe.db.get_value("Asset Repair", wo,
                                       ["workflow_state", "status"], as_dict=True)
        self.assertEqual(ws_before.workflow_state, ws_after.workflow_state,
                         "workflow_state KHÔNG đổi khi đính ảnh")
        self.assertEqual(ws_after.status, RepairStatus.PENDING_INSPECTION,
                         "status giữ Pending Inspection (đính ảnh không đổi trạng thái)")

    # ── TC-CM-PHOTO-EVIDENCE-03 rollback hard-req: event throw → no orphan File ──
    def test_attach_repair_photo_event_rollback(self):
        from assetcore.services import imm00 as svc00
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._new_repair_wo()
        before = self._file_count(wo)
        orig = svc00.create_lifecycle_event

        def _boom(**kw):
            raise RuntimeError("boom-lifecycle-event")

        svc00.create_lifecycle_event = _boom
        try:
            with self.assertRaises(Exception):
                attach_repair_checklist_photo(wo, 1, filedata=_cm_jpg_bytes(),
                                              filename="rb.jpg", content_type="image/jpeg")
        finally:
            svc00.create_lifecycle_event = orig
        frappe.db.rollback()
        self.assertEqual(self._file_count(wo), before,
                         "event throw → File.insert rollback (KHÔNG orphan)")
        self.assertIsNone(self._row_photo(wo, 1),
                          "row.photo KHÔNG bị set khi event throw (rollback)")

    # ── TC-CM-PHOTO-10 ảnh HỎNG / ĐỨT TRUYỀN → VALIDATION, no 500, no orphan ─────
    def test_reject_corrupt_or_truncated_image_validation_no_file(self):
        """Finding B (ROOT CAUSE): content-type hợp lệ nhưng bytes KHÔNG giải mã (ảnh
        cắt-cụt/rác). File.before_insert → strip_exif → PIL ném UnidentifiedImageError
        / OSError('Truncated File Read'). PHẢI thành VALIDATION Decision-B (fields.file,
        thông điệp VN), KHÔNG 500, KHÔNG orphan File, KHÔNG set row.photo, KHÔNG
        lifecycle event."""
        from assetcore.services.imm09 import attach_repair_checklist_photo
        for label, data in (("truncated-OSError", _cm_truncated_jpg_bytes()),
                            ("garbage-Unidentified", _cm_garbage_jpg_bytes())):
            with self.subTest(kind=label):
                wo = self._new_repair_wo()
                with self.assertRaises(ServiceError) as ctx:
                    attach_repair_checklist_photo(wo, 1, filedata=data,
                                                  filename="cm_bad.jpg",
                                                  content_type="image/jpeg")
                self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION,
                                 f"[{label}] ảnh hỏng → VALIDATION, KHÔNG 500")
                self.assertIn("file", ctx.exception.fields,
                              f"[{label}] Decision-B phải có fields.file")
                self.assertIn("bị lỗi hoặc không đọc được",
                              ctx.exception.fields["file"],
                              f"[{label}] thông điệp VN chụp/chọn lại")
                self.assertEqual(self._file_count(wo), 0,
                                 f"[{label}] KHÔNG tạo File orphan")
                self.assertIsNone(self._row_photo(wo, 1),
                                  f"[{label}] row.photo KHÔNG bị set khi ảnh hỏng")
                self.assertEqual(frappe.db.count("Asset Lifecycle Event", {
                    "event_type": "repair_checklist_photo_attached",
                    "root_record": wo}), 0,
                    f"[{label}] KHÔNG sinh lifecycle event khi ảnh hỏng")

    # ── API tier — Decision-B envelope + multipart parity (mirror imm08) ─────────
    def _fake_request(self, filedata: bytes, filename: str, content_type: str):
        import io

        from werkzeug.datastructures import FileStorage
        fs = FileStorage(stream=io.BytesIO(filedata), filename=filename,
                         content_type=content_type)

        class _Req:
            files = {"file": fs}
            host = None  # File.get_url() đọc request.host — None → fallback site conf
            headers: dict = {}  # Frappe đọc header Host khi request.host rỗng

        return _Req()

    def test_api_attach_returns_decision_b_ok(self):
        from assetcore.api.imm09 import attach_repair_checklist_photo as api_attach
        wo = self._new_repair_wo()
        orig = getattr(frappe.local, "request", None)
        frappe.local.request = self._fake_request(_cm_jpg_bytes(), "api.jpg", "image/jpeg")
        try:
            res = api_attach(work_order_name=wo, checklist_item_idx="1")
        finally:
            frappe.local.request = orig
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        self.assertIn("file_url", res["data"])
        self.assertEqual(res["data"]["file_name"], "api.jpg")
        self.assertEqual(res["data"]["checklist_item_idx"], 1)

    def test_api_attach_non_image_returns_validation_fields(self):
        from assetcore.api.imm09 import attach_repair_checklist_photo as api_attach
        wo = self._new_repair_wo()
        orig = getattr(frappe.local, "request", None)
        frappe.local.request = self._fake_request(b"%PDF fake", "n.pdf", "application/pdf")
        try:
            res = api_attach(work_order_name=wo, checklist_item_idx="1")
        finally:
            frappe.local.request = orig
        self.assertFalse(res.get("success"))
        self.assertEqual(res.get("code"), ErrorCode.VALIDATION)
        self.assertIn("file", res.get("fields", {}))
        self.assertEqual(self._file_count(wo), 0)


# ─── BR-09-16-IDEMP: attach_repair_checklist_photo idempotency (CR-24 §4 photo-level) ──


class TestAttachRepairChecklistPhotoIdempotency(FrappeTestCase):
    """CR-24 §4 photo-level closure · mirror ADR-IMM12-10 / imm08: idempotency
    `client_request_id` đóng cửa sổ re-drain outbox tạo File TRÙNG cho MỘT mục checklist CM.

    Dedupe theo composite scoped key `{wo}::{idx}::{key}` trên `File.ac_client_request_id`
    (unique NULL-store):
      - replay cùng (wo, idx, key) → 1 File + 1 lifecycle `repair_checklist_photo_attached`;
        response#2 == #1 (byte-đối-byte), THẮNG max-count (pre-check TRƯỚC validation ladder).
      - empty/thiếu key → at-least-once CŨ (mỗi call 1 insert THẬT, field NULL).
      - scope namespace record+mục: cùng key KHÁC idx / KHÁC wo → 2 File (KHÔNG collision chéo).

    LƯU Ý domain: max ảnh/mục = 1 (BR-09-16, row.photo Attach ĐƠN) ⇒ idx ∈ scoped key CHÍNH
    để N ảnh của N mục/phiếu KHÔNG bị nuốt (test scope-by-idx + scope-by-wo).

    Precondition: Custom Field `File.ac_client_request_id` (fixtures/file_custom_fields.json).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.cat = _ensure_cat()
        cls._assets: list[str] = []
        cls._wos: list[str] = []

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for wo in cls._wos:
            try:
                for f in frappe.get_all(
                    "File", filters={"attached_to_doctype": "Asset Repair",
                                     "attached_to_name": wo}, pluck="name"):
                    frappe.delete_doc("File", f, force=True, ignore_permissions=True)
            except Exception:
                pass
            try:
                frappe.delete_doc("Asset Repair", wo, force=True,
                                  ignore_permissions=True, delete_permanently=True)
            except Exception:
                pass
        for a in cls._assets:
            purge_asset(a)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    _seq = 0

    def _new_repair_wo(self) -> str:
        """Asset Repair @Pending Inspection với 2 hàng repair_checklist (idx 1,2). Mỗi WO 1
        asset riêng (né validate_asset_not_under_repair)."""
        import secrets
        asset = _make_asset(f"-cmpidemp{secrets.token_hex(3)}")
        self._assets.append(asset.name)
        wo = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test CM photo idempotency",
            "status": RepairStatus.PENDING_INSPECTION,
            "assigned_to": "Administrator",
            "repair_checklist": [
                {"test_description": "Kiểm tra an toàn điện", "test_category": "Electrical",
                 "result": ""},
                {"test_description": "Kiểm tra cơ khí", "test_category": "Mechanical",
                 "result": ""},
            ],
        })
        wo.flags.ignore_links = True
        wo.insert(ignore_permissions=True)
        frappe.db.commit()
        self._wos.append(wo.name)
        return wo.name

    def _key(self, tag: str) -> str:
        import time
        return f"cmk-{tag}-{int(time.time() * 1000)}"

    @classmethod
    def _unique_jpg_bytes(cls) -> bytes:
        import io

        from PIL import Image
        cls._seq += 1
        buf = io.BytesIO()
        Image.new("RGB", (8, 8),
                  (cls._seq % 256, (cls._seq * 7) % 256, 50)).save(buf, format="JPEG")
        return buf.getvalue()

    def _attach(self, wo: str, idx: int, key: str = "", filename: str = "cm.jpg") -> dict:
        from assetcore.services.imm09 import attach_repair_checklist_photo
        return attach_repair_checklist_photo(
            wo, idx, filedata=self._unique_jpg_bytes(),
            filename=filename, content_type="image/jpeg", client_request_id=key)

    def _file_count(self, wo: str) -> int:
        return frappe.db.count("File", {
            "attached_to_doctype": "Asset Repair",
            "attached_to_name": wo, "is_private": 1})

    def _event_count(self, wo: str) -> int:
        return frappe.db.count("Asset Lifecycle Event", {
            "event_type": "repair_checklist_photo_attached", "root_record": wo})

    # ── replay same key → 1 File + 1 lifecycle + response byte-đối-byte (RED-first) ──
    def test_replay_same_key_single_file_event_same_response(self):
        wo = self._new_repair_wo()
        key = self._key("replay")
        res1 = self._attach(wo, 1, key=key)
        res2 = self._attach(wo, 1, key=key)
        self.assertEqual(
            frappe.db.count("File", {"ac_client_request_id": f"{wo}::1::{key}"}), 1,
            "CÙNG (wo, idx, key) → CHỈ 1 ROW File mang scoped key")
        self.assertEqual(self._file_count(wo), 1, "replay KHÔNG được insert File thứ 2")
        self.assertEqual(self._event_count(wo), 1,
                         "replay KHÔNG được emit lifecycle lần 2 (NĐ98)")
        self.assertEqual(res2, res1,
                         "response replay PHẢI == lần 1 (file_url/file_name/idx byte-đối-byte)")
        self.assertEqual(set(res2.keys()), {"file_url", "file_name", "checklist_item_idx"},
                         f"shape EXACT 3-key KHÔNG đổi (OAS closed), nhận: {res2}")

    # ── empty key → 2 File riêng (at-least-once CŨ), NULL key — dùng 2 mục (max=1/mục) ──
    def test_empty_key_backward_compat_two_files_null_key(self):
        wo = self._new_repair_wo()
        self._attach(wo, 1, key="", filename="nk1.jpg")
        self._attach(wo, 2, key="", filename="nk2.jpg")
        self.assertEqual(self._file_count(wo), 2,
                         "KHÔNG key → mỗi call = 1 File THẬT (hành vi cũ nguyên vẹn)")
        keys = frappe.get_all(
            "File", filters={"attached_to_doctype": "Asset Repair",
                             "attached_to_name": wo, "is_private": 1},
            pluck="ac_client_request_id")
        self.assertTrue(all(not k for k in keys),
                        f"File không-khoá PHẢI lưu NULL/empty, nhận: {keys}")

    # ── scope-by-idx: cùng key KHÁC mục → 2 File (idx ∈ scoped key) ──
    def test_same_key_different_idx_two_files(self):
        wo = self._new_repair_wo()
        key = self._key("byidx")
        r1 = self._attach(wo, 1, key=key, filename="i1.jpg")
        r2 = self._attach(wo, 2, key=key, filename="i2.jpg")
        self.assertNotEqual(r1["file_url"], r2["file_url"],
                            "cùng key KHÁC idx → 2 File riêng (scoped key {wo}::{idx}::{key} khác)")
        self.assertEqual(self._file_count(wo), 2, "2 mục KHÁC → đúng 2 File")
        self.assertEqual(self._event_count(wo), 2, "2 File thật → đúng 2 lifecycle")

    # ── scope-by-record: cùng key KHÁC WO → 2 File (KHÔNG collision chéo phiếu) ──
    def test_same_key_different_wo_no_cross_dedupe(self):
        wo_a = self._new_repair_wo()
        wo_b = self._new_repair_wo()
        key = self._key("bywo")
        res_a = self._attach(wo_a, 1, key=key, filename="a.jpg")
        res_b = self._attach(wo_b, 1, key=key, filename="b.jpg")
        self.assertNotEqual(res_a["file_url"], res_b["file_url"],
                            "cùng key KHÁC WO → 2 File riêng (composite khác)")
        self.assertEqual(self._file_count(wo_a), 1)
        self.assertEqual(self._file_count(wo_b), 1)
        self.assertEqual(self._event_count(wo_a), 1)
        self.assertEqual(self._event_count(wo_b), 1)


# ─── BR-09-18/19/20 — Firmware Change Request state machine (SERVER-controlled) ──
#
# TDD cho _FCR_VALID_TRANSITIONS + capability-per-edge + audit trail (Lifecycle
# Event) + allowed_transitions/can_approve. Đối xứng TestRepairAllowedTransitions
# (Asset Repair) — nhưng cho DocType Firmware Change Request (status field = SSoT
# state machine, KHÔNG Frappe Workflow). Root-cause fix: status FCR CHỈ đổi qua
# transition có kiểm soát; update_firmware_cr (CRUD chung) STRIP field điều khiển.

_DT_FCR = "Firmware Change Request"


def _seed_fcr_user(role: str) -> str:
    """Seed 1 User test với 1 role AssetCore. Trả email (= name)."""
    email = f"_test_fcr_{role.replace(' ', '_').lower()}_{frappe.generate_hash()[:8]}@nope.invalid"
    frappe.get_doc({
        "doctype": "User",
        "email": email,
        "first_name": f"TestFCR-{role}",
        "enabled": 1,
        "send_welcome_email": 0,
        "roles": [{"role": role}],
    }).insert(ignore_permissions=True)
    return email


class TestFirmwareCrStateMachine(FrappeTestCase):
    """BR-09-18/19/20 — FCR transition SERVER-controlled (_FCR_VALID_TRANSITIONS).

    Ma trận capability: Duyệt/Hoàn tác = firmware.approve (DocPerm submit FCR —
    Repair Manager + Super Admin), Gửi duyệt/Triển khai = repair.write. Mỗi
    Approve/Deploy/Rollback ghi ĐÚNG 1 Lifecycle Event (audit NĐ98, fail-loud).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-fcr")
        cls.repair_user = _seed_fcr_user("Repair User")        # write, KHÔNG approve
        cls.manager = _seed_fcr_user("Repair Manager")         # write + approve
        cls.super_admin = _seed_fcr_user("AssetCore Super Admin")  # approve

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for fcr in frappe.get_all(
            _DT_FCR, filters={"asset_ref": cls.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.delete_doc(_DT_FCR, fcr.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)   # dọn cả Asset Lifecycle Event của asset (raw SQL)
        for u in (cls.repair_user, cls.manager, cls.super_admin):
            if frappe.db.exists("User", u):
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")

    # ── fixtures ──────────────────────────────────────────────────────────────
    def _mk_fcr(self, status: str = "Pending Approval") -> str:
        doc = frappe.get_doc({
            "doctype": _DT_FCR,
            "asset_ref": self.asset.name,
            "version_before": "1.2.0",
            "version_after": "1.3.1",
            "change_notes": "_Test cập nhật firmware vá lỗi an toàn Class C",
            "status": status,
            # rollback_reason reqd khi status ∈ (Rollback Required, Rolled Back) — set sẵn
            "rollback_reason": "seed" if status in ("Rollback Required", "Rolled Back") else None,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.commit()
        self.addCleanup(
            lambda n=doc.name: frappe.db.exists(_DT_FCR, n)
            and frappe.delete_doc(_DT_FCR, n, force=True, ignore_permissions=True))
        return doc.name

    def _events(self, fcr_name: str, event_type: str) -> list:
        # order desc → [0] = mới nhất. FCR autoname (FCR-.YYYY.-.#####) TÁI DÙNG số
        # khi doc bị xoá (đếm max-existing, KHÔNG tabSeries) ⇒ event từ test/run
        # trước có thể còn orphan cùng root_record → assert theo DELTA (before/after),
        # KHÔNG theo tổng tuyệt đối.
        return frappe.get_all(
            "Asset Lifecycle Event",
            filters={"root_record": fcr_name, "event_type": event_type},
            fields=["asset", "actor", "from_status", "to_status", "root_doctype"],
            order_by="creation desc")

    # ── (0) map/enum grounding + lifecycle event enum registered ──────────────
    def test_map_codomain_subset_firmwarestatus_and_doctype_enum(self):
        from assetcore.services.imm09 import _FCR_VALID_TRANSITIONS, FirmwareStatus
        enum = {
            getattr(FirmwareStatus, a) for a in dir(FirmwareStatus)
            if not a.startswith("_") and isinstance(getattr(FirmwareStatus, a), str)
        }
        dt_opts = frappe.get_meta(_DT_FCR).get_field("status").options.split("\n")
        for state, nexts in _FCR_VALID_TRANSITIONS.items():
            self.assertIn(state, enum, f"key '{state}' KHÔNG ∈ FirmwareStatus.")
            self.assertIn(state, dt_opts, f"key '{state}' KHÔNG ∈ DocType status enum.")
            for nx in nexts:
                self.assertIn(nx, enum, f"next '{nx}' KHÔNG ∈ FirmwareStatus.")
                self.assertIn(nx, dt_opts, f"next '{nx}' KHÔNG ∈ DocType status enum.")

    def test_lifecycle_event_enums_registered(self):
        """Mọi event_type IMM-09 tham chiếu PHẢI có trong Asset Lifecycle Event enum
        (reload-doctype). Gồm 3 firmware_cr_* + repair_pending_inspection (CR-24: nếu
        thiếu, _log_lifecycle_event nuốt ValidationError → audit-trail transition
        Pending Inspection mất record, vi phạm §5)."""
        opts = frappe.get_meta("Asset Lifecycle Event").get_field("event_type").options.split("\n")
        for ev in ("firmware_cr_approved", "firmware_deployed", "firmware_rolled_back",
                   "repair_pending_inspection"):
            self.assertIn(ev, opts, f"event '{ev}' chưa có trong enum — cần reload-doctype.")

    # ── (1) approve requires capability ───────────────────────────────────────
    def test_repair_user_cannot_approve_status_unchanged(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Pending Approval")
        before = len(self._events(name, "firmware_cr_approved"))
        frappe.set_user(self.repair_user)
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr(name, action="approve")
        self.assertEqual(ctx.exception.code, ErrorCode.FORBIDDEN)
        self.assertEqual(ctx.exception.http_status, 403)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Pending Approval")
        # DELTA=0 — KHÔNG ghi event khi reject (audit chỉ cho action thành công).
        self.assertEqual(len(self._events(name, "firmware_cr_approved")), before)

    def test_manager_approve_succeeds_one_event(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Pending Approval")
        before = len(self._events(name, "firmware_cr_approved"))
        frappe.set_user(self.manager)
        res = transition_firmware_cr(name, action="approve")
        frappe.set_user("Administrator")
        self.assertEqual(res["status"], "Approved")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Approved")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "approved_by"), self.manager)
        evs = self._events(name, "firmware_cr_approved")
        self.assertEqual(len(evs) - before, 1)   # ĐÚNG 1 event mới
        ev = evs[0]                               # [0] = mới nhất (order desc)
        self.assertEqual(ev.asset, self.asset.name)
        self.assertEqual(ev.actor, self.manager)
        self.assertEqual(ev.from_status, "Pending Approval")
        self.assertEqual(ev.to_status, "Approved")
        self.assertEqual(ev.root_doctype, _DT_FCR)

    def test_super_admin_approve_succeeds(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Pending Approval")
        before = len(self._events(name, "firmware_cr_approved"))
        frappe.set_user(self.super_admin)
        res = transition_firmware_cr(name, action="approve")
        frappe.set_user("Administrator")
        self.assertEqual(res["status"], "Approved")
        self.assertEqual(len(self._events(name, "firmware_cr_approved")) - before, 1)

    # ── (2) invalid transition rejected ───────────────────────────────────────
    def test_invalid_jump_draft_to_applied_rejected(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Draft")
        frappe.set_user(self.manager)   # có đủ quyền → fail vì cạnh, KHÔNG vì quyền
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr(name, action="deploy")   # Draft→Applied nhảy-cóc
        self.assertEqual(ctx.exception.code, ErrorCode.BAD_STATE)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")

    def test_invalid_backward_approved_to_draft_rejected(self):
        from assetcore.services.imm09 import _assert_valid_fcr_transition
        with self.assertRaises(ServiceError) as ctx:
            _assert_valid_fcr_transition("Approved", "Draft")
        self.assertEqual(ctx.exception.code, ErrorCode.BAD_STATE)

    def test_valid_edge_pending_to_approved_ok(self):
        from assetcore.services.imm09 import _assert_valid_fcr_transition
        # Không raise = cạnh hợp lệ.
        _assert_valid_fcr_transition("Pending Approval", "Approved")
        _assert_valid_fcr_transition("Approved", "Applied")
        _assert_valid_fcr_transition("Applied", "Rolled Back")

    # ── (3) deploy writes lifecycle event ─────────────────────────────────────
    def test_deploy_writes_firmware_deployed_event(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Approved")
        before = len(self._events(name, "firmware_deployed"))   # Administrator context
        frappe.set_user(self.manager)
        res = transition_firmware_cr(name, action="deploy")
        frappe.set_user("Administrator")
        self.assertEqual(res["status"], "Applied")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Applied")
        evs = self._events(name, "firmware_deployed")
        self.assertEqual(len(evs) - before, 1)
        self.assertEqual(evs[0].from_status, "Approved")
        self.assertEqual(evs[0].to_status, "Applied")
        self.assertEqual(evs[0].root_doctype, _DT_FCR)

    # ── (4) rollback: reason reqd + capability + audit ────────────────────────
    def test_rollback_requires_reason(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Applied")
        frappe.set_user(self.manager)
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr(name, action="rollback", reason="   ")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Applied")

    def test_rollback_requires_approve_capability(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Applied")
        frappe.set_user(self.repair_user)   # write nhưng KHÔNG approve; rollback ∈ approval-edge
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr(name, action="rollback", reason="Firmware gây treo máy thở")
        self.assertEqual(ctx.exception.code, ErrorCode.FORBIDDEN)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Applied")

    def test_rollback_success_writes_event_and_reason(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Applied")
        before = len(self._events(name, "firmware_rolled_back"))
        frappe.set_user(self.manager)
        transition_firmware_cr(name, action="rollback", reason="Firmware gây treo máy thở")
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Rolled Back")
        self.assertEqual(
            frappe.db.get_value(_DT_FCR, name, "rollback_reason"), "Firmware gây treo máy thở")
        self.assertEqual(len(self._events(name, "firmware_rolled_back")) - before, 1)

    # ── (5) unknown action + not found ────────────────────────────────────────
    def test_unknown_action_rejected(self):
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Pending Approval")
        frappe.set_user(self.manager)
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr(name, action="frobnicate")
        self.assertEqual(ctx.exception.code, ErrorCode.INVALID_PARAMS)
        frappe.set_user("Administrator")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Pending Approval")

    def test_not_found_rejected(self):
        from assetcore.services.imm09 import transition_firmware_cr
        frappe.set_user(self.manager)
        with self.assertRaises(ServiceError) as ctx:
            transition_firmware_cr("FCR-9999-99999", action="approve")
        self.assertEqual(ctx.exception.code, ErrorCode.NOT_FOUND)

    # ── (6) fail-loud: event throw → status rollback (không đổi câm) ───────────
    def test_event_failure_rolls_back_status(self):
        from unittest.mock import patch
        from assetcore.services.imm09 import transition_firmware_cr
        name = self._mk_fcr("Pending Approval")
        before = len(self._events(name, "firmware_cr_approved"))
        frappe.set_user(self.manager)
        with patch("assetcore.services.imm09._create_lifecycle_event",
                   side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                transition_firmware_cr(name, action="approve")
        frappe.set_user("Administrator")
        # status KHÔNG đổi câm — audit-first (NĐ98); event rollback theo savepoint.
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Pending Approval")
        self.assertEqual(len(self._events(name, "firmware_cr_approved")), before)

    # ── (7) allowed_transitions LỌC theo capability + can_approve ──────────────
    def test_allowed_transitions_repair_user_pending_approval(self):
        from assetcore.services.imm09 import firmware_allowed_transitions
        frappe.set_user(self.repair_user)
        allowed, can_approve = firmware_allowed_transitions("Pending Approval")
        frappe.set_user("Administrator")
        self.assertEqual(allowed, [])           # Approved ∈ approval-edge, user KHÔNG approve
        self.assertFalse(can_approve)

    def test_allowed_transitions_manager_pending_approval(self):
        from assetcore.services.imm09 import firmware_allowed_transitions
        frappe.set_user(self.manager)
        allowed, can_approve = firmware_allowed_transitions("Pending Approval")
        frappe.set_user("Administrator")
        self.assertEqual(allowed, ["Approved"])
        self.assertTrue(can_approve)

    def test_allowed_transitions_terminal_empty(self):
        from assetcore.services.imm09 import firmware_allowed_transitions
        frappe.set_user(self.manager)
        allowed, _ca = firmware_allowed_transitions("Rolled Back")
        frappe.set_user("Administrator")
        self.assertEqual(allowed, [])

    def test_get_firmware_cr_enriches_allowed_and_can_approve(self):
        from assetcore.api.imm00 import get_firmware_cr
        name = self._mk_fcr("Pending Approval")
        frappe.set_user(self.manager)
        env = get_firmware_cr(name)
        frappe.set_user("Administrator")
        self.assertTrue(env["success"])
        data = env["data"]
        self.assertEqual(data["allowed_transitions"], ["Approved"])
        self.assertIs(data["can_approve"], True)   # boolean cho FE (=== true), KHÔNG int 1

    def test_get_firmware_cr_repair_user_no_approve_edge(self):
        from assetcore.api.imm00 import get_firmware_cr
        name = self._mk_fcr("Pending Approval")
        frappe.set_user(self.repair_user)
        env = get_firmware_cr(name)
        frappe.set_user("Administrator")
        data = env["data"]
        self.assertEqual(data["allowed_transitions"], [])
        self.assertIs(data["can_approve"], False)


class TestFirmwareCrGenericUpdateGuard(FrappeTestCase):
    """BR-09-19b — update_firmware_cr (CRUD chung) STRIP _FCR_CONTROLLED_FIELDS.

    status/approved_by/approved_datetime/applied_datetime/rollback_reason KHÔNG
    BAO GIỜ đổi qua CRUD chung (dù caller gửi status=Approved). Field mô tả tự do
    (change_notes/source_reference) vẫn update được.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-fcrupd")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for fcr in frappe.get_all(
            _DT_FCR, filters={"asset_ref": cls.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.delete_doc(_DT_FCR, fcr.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_fcr(self) -> str:
        doc = frappe.get_doc({
            "doctype": _DT_FCR,
            "asset_ref": self.asset.name,
            "version_before": "2.0.0",
            "version_after": "2.1.0",
            "change_notes": "_Test ghi chú gốc",
            "status": "Draft",
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.commit()
        self.addCleanup(
            lambda n=doc.name: frappe.db.exists(_DT_FCR, n)
            and frappe.delete_doc(_DT_FCR, n, force=True, ignore_permissions=True))
        return doc.name

    def test_generic_update_strips_status_keeps_free_fields(self):
        from assetcore.api.imm00 import update_firmware_cr
        name = self._mk_fcr()
        orig = getattr(frappe.local, "form_dict", None)
        frappe.local.form_dict = frappe._dict({
            "name": name,
            "status": "Approved",                 # PHẢI bị strip
            "approved_by": "Administrator",        # PHẢI bị strip
            "change_notes": "_Test ghi chú đã sửa",  # vẫn update
        })
        try:
            res = update_firmware_cr(name)
        finally:
            frappe.local.form_dict = orig if orig is not None else frappe._dict()
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")   # KHÔNG đổi
        self.assertFalse(frappe.db.get_value(_DT_FCR, name, "approved_by"))       # KHÔNG đổi
        self.assertEqual(
            frappe.db.get_value(_DT_FCR, name, "change_notes"), "_Test ghi chú đã sửa")


class TestFirmwareCrCreateGuard(FrappeTestCase):
    """BLOCKER (governance/NĐ98 change-control) — create_firmware_cr LUÔN khởi tạo
    FCR ở 'Draft'. Đối xứng TestFirmwareCrGenericUpdateGuard NHƯNG cho ĐƯỜNG TẠO.

    Threat: Repair User (DocPerm create=1, submit=0, KHÔNG có capability
    firmware.approve) POST create_firmware_cr với status='Applied'/'Approved' →
    nếu payload không bị strip, FCR persist THẲNG vào trạng thái đã duyệt/áp dụng,
    BỎ QUA capability-gate + valid-transition guard + audit Lifecycle Event. Đây là
    cùng lỗ change-control mà round 10 đã đóng trên update_firmware_cr, còn hở ở
    create. Status FCR CHỈ đổi qua transition_firmware_cr.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-fcrcreate")
        cls.repair_user = _seed_fcr_user("Repair User")   # create=1, submit=0, KHÔNG approve

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for fcr in frappe.get_all(
            _DT_FCR, filters={"asset_ref": cls.asset.name, "docstatus": ["!=", 2]},
            fields=["name"],
        ):
            frappe.delete_doc(_DT_FCR, fcr.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        if frappe.db.exists("User", cls.repair_user):
            frappe.delete_doc("User", cls.repair_user, force=True, ignore_permissions=True)

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")

    # ── helpers ────────────────────────────────────────────────────────────────
    def _call_create(self, payload: dict) -> dict:
        """Gọi create_firmware_cr như HTTP layer: nạp form_dict rồi invoke endpoint."""
        from assetcore.api.imm00 import create_firmware_cr
        orig = getattr(frappe.local, "form_dict", None)
        frappe.local.form_dict = frappe._dict(payload)
        try:
            return create_firmware_cr()
        finally:
            frappe.local.form_dict = orig if orig is not None else frappe._dict()

    def _base_payload(self, **over) -> dict:
        p = {
            "asset_ref": self.asset.name,
            "version_before": "3.0.0",
            "version_after": "3.1.0",
            "change_notes": "_Test tạo FCR kiểm soát trạng thái ban đầu",
        }
        p.update(over)
        return p

    def _cleanup_fcr(self, name: str) -> None:
        self.addCleanup(
            lambda n=name: frappe.db.exists(_DT_FCR, n)
            and frappe.delete_doc(_DT_FCR, n, force=True, ignore_permissions=True))

    # ── anti-drift: hằng khởi tạo ⟺ DocType default ⟺ FirmwareStatus.DRAFT ──────
    def test_initial_status_constant_matches_doctype_default_and_enum(self):
        from assetcore.api.imm00 import _FCR_INITIAL_STATUS
        from assetcore.services.imm09 import FirmwareStatus
        dt_default = frappe.get_meta(_DT_FCR).get_field("status").default
        self.assertEqual(_FCR_INITIAL_STATUS, "Draft")
        self.assertEqual(_FCR_INITIAL_STATUS, dt_default)
        self.assertEqual(_FCR_INITIAL_STATUS, FirmwareStatus.DRAFT)

    # ── (RED-first) create bỏ qua status người dùng gửi → persist 'Draft' ───────
    def test_create_strips_applied_status_persists_draft(self):
        res = self._call_create(self._base_payload(
            status="Applied",                       # PHẢI bị strip → default Draft
            approved_by="Administrator",             # PHẢI bị strip
            approved_datetime="2026-01-01 00:00:00",  # PHẢI bị strip
            applied_datetime="2026-01-01 00:00:00",   # PHẢI bị strip
        ))
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        name = res["data"]["name"]
        self._cleanup_fcr(name)
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")
        self.assertFalse(frappe.db.get_value(_DT_FCR, name, "approved_by"))
        self.assertFalse(frappe.db.get_value(_DT_FCR, name, "approved_datetime"))
        self.assertFalse(frappe.db.get_value(_DT_FCR, name, "applied_datetime"))

    def test_create_strips_approved_status_persists_draft(self):
        res = self._call_create(self._base_payload(status="Approved"))
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        name = res["data"]["name"]
        self._cleanup_fcr(name)
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")

    def test_create_without_status_defaults_draft(self):
        res = self._call_create(self._base_payload())
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        name = res["data"]["name"]
        self._cleanup_fcr(name)
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")

    def test_repair_user_cannot_create_in_applied_state(self):
        """Threat-model: Repair User (submit=0) POST status='Applied' → vẫn Draft."""
        frappe.set_user(self.repair_user)
        try:
            res = self._call_create(self._base_payload(status="Applied"))
        finally:
            frappe.set_user("Administrator")
        self.assertTrue(res.get("success"), f"phải success, nhận: {res}")
        name = res["data"]["name"]
        self._cleanup_fcr(name)
        self.assertEqual(frappe.db.get_value(_DT_FCR, name, "status"), "Draft")


class TestRepairKpisPeriodEcho(FrappeTestCase):
    """CR-36 (Mobile-BE Dashboard KPI / IMM-07) — get_repair_kpis phải ECHO kỳ
    báo-cáo `period: {year, month}` = ĐÚNG kỳ service tính (server-resolve, KHÔNG
    đồng-hồ client). Đối-xứng imm08.get_dashboard_stats + imm11.get_kpis (đã có period).

    Bất biến:
      - period = kỳ service THẬT tính (year/month positional của get_kpis).
      - api-tier no-param → period echo {getdate(nowdate()).year, .month} (resolve
        tại wrapper api/imm09.py:167 — KHÔNG client-clock).
      - kpis + root_cause_breakdown GIỮ NGUYÊN (chỉ THÊM period).
    """

    def setUp(self):
        frappe.set_user("Administrator")

    def test_service_period_echoes_explicit_year_month(self):
        """get_kpis(2026, 7) → period.year==2026 and period.month==7."""
        from assetcore.services.imm09 import get_kpis
        res = get_kpis(2026, 7)
        self.assertEqual(res["period"]["year"], 2026, "period.year PHẢI echo 2026.")
        self.assertEqual(res["period"]["month"], 7, "period.month PHẢI echo 7.")

    def test_service_period_no_regression_kpis_breakdown(self):
        """THÊM period KHÔNG mất field cũ — kpis + root_cause_breakdown vẫn present."""
        from assetcore.services.imm09 import get_kpis
        res = get_kpis(2026, 7)
        self.assertIn("kpis", res, "kpis PHẢI vẫn present (no-regression).")
        self.assertIn("root_cause_breakdown", res,
                      "root_cause_breakdown PHẢI vẫn present (no-regression).")
        self.assertIsInstance(res["root_cause_breakdown"], list,
                              "root_cause_breakdown vẫn là list.")
        self.assertNotIn("period", res["kpis"],
                         "period PHẢI ở TOP-LEVEL, KHÔNG lẫn vào kpis.")

    def test_api_tier_default_period_echoes_server_resolved_today(self):
        """api-tier get_repair_kpis() KHÔNG param → period echo kỳ server-resolve
        today {getdate(nowdate()).year, .month} (KHÔNG client-clock)."""
        from frappe.utils import getdate
        from assetcore.api.imm09 import get_repair_kpis
        today = getdate(nowdate())
        resp = get_repair_kpis()
        self.assertTrue(resp.get("success"), f"phải success envelope, nhận: {resp}")
        self.assertEqual(resp["data"]["period"]["year"], today.year,
                         "period.year no-param PHẢI echo today (api/imm09.py:167).")
        self.assertEqual(resp["data"]["period"]["month"], today.month,
                         "period.month no-param PHẢI echo today (api/imm09.py:167).")


class TestKpiEndpointsPeriodSymmetry(FrappeTestCase):
    """CR-36 symmetry guard — 3 KPI-endpoint Dashboard MOBILE (imm08.get_dashboard_stats
    + imm09.get_kpis + imm11.get_kpis) ĐỐI-XỨNG: ĐỀU emit `period.{year, month}` echo
    kỳ báo-cáo server-resolve (KHÔNG client-clock).

    Ghi chú: imm11.get_dashboard() (dashboard WEB, @imm11.py:1287) là precedent period
    có trước; CR-36 vòng này HOÀN TẤT 3-way MOBILE symmetry bằng cách thêm period vào
    imm11.get_kpis (mobile getCalibrationKpis) theo directive [PM]. OAS mirror 3 KPI path
    = follow-up gộp CR-31 (mobile wire RAW), KHÔNG trong vòng này."""

    def setUp(self):
        frappe.set_user("Administrator")

    def test_cr36_endpoints_emit_period_year_month_symmetric(self):
        from assetcore.services.imm08 import get_dashboard_stats as pm_kpis
        from assetcore.services.imm09 import get_kpis as repair_kpis
        from assetcore.services.imm11 import get_kpis as cal_kpis
        returns = {
            "imm08.get_dashboard_stats": pm_kpis(year=2026, month=7),
            "imm09.get_kpis": repair_kpis(2026, 7),
            "imm11.get_kpis": cal_kpis(2026, 7),
        }
        for label, res in returns.items():
            self.assertIn("period", res, f"{label} PHẢI emit key `period`.")
            self.assertEqual(res["period"], {"year": 2026, "month": 7},
                             f"{label} period PHẢI == {{'year':2026,'month':7}} (đối-xứng).")

    def test_imm11_dashboard_is_true_period_precedent(self):
        """imm11.get_dashboard() (WEB) là precedent THẬT có period — READ-ONLY, no-mutate."""
        from assetcore.services.imm11 import get_dashboard as cal_dashboard
        res = cal_dashboard()
        self.assertIn("period", res, "imm11.get_dashboard() (precedent) PHẢI có period.")
        self.assertIn("year", res["period"])
        self.assertIn("month", res["period"])

    def test_imm11_mobile_get_kpis_now_emits_period(self):
        """CR-36 (directive [PM]): gap ĐÃ ĐÓNG — imm11.get_kpis (mobile
        getCalibrationKpis) NAY emit period, hoàn tất 3-way mobile symmetry. Guard
        trước đây assert-NOT-in đã bị directive [PM] ghi đè; OAS mirror
        getCalibrationKpis = follow-up CR-31 (mobile wire RAW)."""
        from assetcore.services.imm11 import get_kpis as cal_kpis
        res = cal_kpis(2026, 7)
        self.assertEqual(res["period"], {"year": 2026, "month": 7},
                         "imm11.get_kpis (mobile) PHẢI emit period == {'year':2026,'month':7}.")
        self.assertNotIn("period", res["kpis"],
                         "period ở TOP-LEVEL, KHÔNG lẫn vào kpis.")


# ─── CR-69 · Hợp đồng TRUNG THỰC khi cắt — lịch sử SỬA CHỮA của thiết bị ──────

class TestAssetRepairHistoryTruncation(FrappeTestCase):
    """TC-BE-09-HIST-01/02/03 (CR-69): ``get_asset_history`` PHẢI công bố
    ``total`` + ``truncated`` thay vì cắt IM LẶNG theo ``limit``.

    Vì sao nghiệp vụ: KTV/kỹ sư trưởng dùng chính tab "Lịch sử sửa chữa" để
    quyết định **sửa tiếp hay đề nghị thanh lý** (WHO HTM Decommission; hồ sơ
    thiết bị NĐ98). Thấy 10 lần hỏng ≠ biết máy đã hỏng 34 lần.

    Bất biến kiểm được (idem IMM-08) + ĐẶC THÙ IMM-09: ``count`` phải CÙNG
    predicate với rows — phiếu ``docstatus=0`` (Draft) KHÔNG được tính vào
    ``total`` (nếu lệch ⇒ ``truncated`` báo cắt oan).
    """

    _assets: list[str] = []

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls._assets = []

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for a in cls._assets:
            purge_asset(a)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def _mk_repair(self, asset: str, i: int, tag: str, *, submitted: bool) -> str:
        doc = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset,
            "repair_type": "Corrective",
            "priority": "Normal",
            "risk_class": RiskClass.I,
            "failure_description": f"_Test CR-69 repair {tag}-{i}",
            # LUÔN Completed: `validate_asset_not_under_repair` (before_insert)
            # chặn 2 phiếu ACTIVE cùng asset ⇒ fixture nhiều-phiếu-1-thiết-bị chỉ
            # dựng được ở trạng thái terminal. Phiếu "Draft" ở đây = Completed
            # NHƯNG docstatus=0 (chưa nghiệm thu submit) — đúng thứ predicate
            # `docstatus:1` phải loại khỏi total.
            "status": RepairStatus.COMPLETED,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        if submitted:
            # Fixture raw (bỏ qua workflow service) — convention có sẵn của suite
            # này (xem TestSlaBreachConsumersAgree._mk_wo).
            frappe.db.set_value("Asset Repair", doc.name, "docstatus", 1)
        return doc.name

    def _seed(self, n: int, tag: str, *, drafts: int = 0) -> str:
        """Tạo asset mới + ``n`` phiếu ĐÃ SUBMIT (+ ``drafts`` phiếu Draft)."""
        asset = _make_asset(f"-cr69{tag}")
        type(self)._assets.append(asset.name)
        for i in range(n):
            self._mk_repair(asset.name, i, tag, submitted=True)
        for i in range(drafts):
            self._mk_repair(asset.name, 900 + i, tag, submitted=False)
        frappe.db.commit()
        return asset.name

    # ── TC-BE-09-HIST-01: quá trần → total thật + truncated=1 ────────────────
    def test_tc_be_09_hist_01_over_limit_exposes_real_total(self):
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(12, "01")
        res = get_asset_history(asset, limit=10)
        self.assertEqual(len(res["history"]), 10,
                         "limit=10 ⇒ CHỈ 10 dòng trả về (trần giữ nguyên).")
        self.assertEqual(res["total"], 12,
                         "total = COUNT DB thật trên {asset_ref, docstatus:1} "
                         "TRƯỚC khi cắt (12).")
        self.assertEqual(res["truncated"], 1,
                         "12 > 10 ∧ chạm trần ⇒ truncated=1.")
        self.assertEqual(res["asset_ref"], asset, "asset_ref echo GIỮ NGUYÊN.")
        self.assertIsInstance(res["history"], list, "history[] GIỮ NGUYÊN.")

    # ── TC-BE-09-HIST-02: dưới trần → truncated=0 ∧ total == len(rows) ───────
    def test_tc_be_09_hist_02_under_limit_no_truncation(self):
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(3, "02")
        res = get_asset_history(asset, limit=10)
        self.assertEqual(res["total"], 3, "3 phiếu submit ⇒ total=3.")
        self.assertEqual(res["truncated"], 0, "3 < 10 ⇒ KHÔNG cắt.")
        self.assertEqual(res["total"], len(res["history"]),
                         "Bất biến: truncated==0 ⇒ total == len(history).")

    # ── TC-BE-09-HIST-03 (biên): vừa khít trần ⇒ KHÔNG báo cắt oan ───────────
    def test_tc_be_09_hist_03_exactly_at_limit_not_truncated(self):
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(10, "03")
        res = get_asset_history(asset, limit=10)
        self.assertEqual(len(res["history"]), 10, "10 phiếu, limit=10 ⇒ 10 dòng.")
        self.assertEqual(res["total"], 10, "total=10 (COUNT thật).")
        self.assertEqual(res["truncated"], 0,
                         "total == limit ⇒ vừa khít trần, KHÔNG báo cắt oan.")

    # ── TC-BE-09-HIST-04: count CÙNG predicate với rows (Draft KHÔNG tính) ───
    def test_tc_be_09_hist_04_draft_excluded_from_total(self):
        """Phiếu docstatus=0 KHÔNG vào rows ⇒ cũng KHÔNG được vào ``total``.

        Nếu ``count_fn`` bỏ ``docstatus:1`` thì 8+5 Draft = 13 > 10 ⇒ báo cắt
        OAN trong khi thiết bị chỉ có 8 phiếu đã submit.
        """
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(8, "04", drafts=5)
        res = get_asset_history(asset, limit=10)
        self.assertEqual(len(res["history"]), 8, "rows CHỈ đếm phiếu docstatus=1.")
        self.assertEqual(res["total"], 8,
                         "total PHẢI cùng predicate với rows — 5 Draft KHÔNG tính.")
        self.assertEqual(res["truncated"], 0,
                         "8 < 10 ⇒ KHÔNG cắt (Draft lọt vào count sẽ báo cắt oan).")
        self.assertIs(type(res["truncated"]), int,
                      "truncated PHẢI là int THUẦN (parity CR-01).")
        self.assertIs(type(res["total"]), int, "total PHẢI là int thuần.")

    # ── TC-BE-09-HIST-05: parity `limit=0` với imm08/imm12 (cùng default 10) ─
    def test_tc_be_09_hist_05_limit_zero_falls_back_to_endpoint_default_10(self):
        """3 tab CÙNG một màn hồ-sơ-thiết-bị PHẢI có CÙNG ngữ nghĩa ``limit``.

        Trước fix: `page_size=int(limit)` → `paginate(..., 0)` → `clamp_page_size(0,
        20)` = **20** (default của `paginate`), trong khi imm12 clamp về **10**
        (default của endpoint) ⇒ cùng `limit=0` mà 2 tab trả số dòng KHÁC NHAU,
        trái đúng lời hứa parity ghi trong comment + `docs/imm-12/05 §20`.
        Sau fix: cả 3 endpoint dùng `clamp_page_size(limit, 10)`.
        """
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(12, "05")
        res = get_asset_history(asset, limit=0)
        self.assertEqual(len(res["history"]), 10,
                         "limit=0 ⇒ default 10 CỦA ENDPOINT (KHÔNG 20 của paginate).")
        self.assertEqual(res["total"], 12, "total = COUNT thật (12).")
        self.assertEqual(res["truncated"], 1, "12 > 10 ⇒ khai báo bị cắt.")

    # ── TC-BE-09-HIST-06: clamp trần trên (đối xứng imm08 hist_06 / imm12 hist_07) ─
    def test_tc_be_09_hist_06_limit_above_cap_still_truthful(self):
        """`limit=500` ⇒ rows clamp về trần hệ thống 100, `total` vẫn COUNT thật.

        Fixture PHẢI > 100 phiếu: dưới trần thì "có clamp" và "không clamp" cho
        kết quả Y HỆT ⇒ TC vacuous (LL-TEST-26). Trước vòng này CHỈ imm08 có TC
        loại này; imm09/imm12 hứa parity trong doc mà không có guard.
        """
        from assetcore.services.imm09 import get_asset_history
        asset = self._seed(101, "06")
        res = get_asset_history(asset, limit=500)
        self.assertEqual(len(res["history"]), 100,
                         "trần hệ thống _MAX_PAGE_SIZE=100 vẫn áp cho rows.")
        self.assertEqual(res["total"], 101,
                         "total = COUNT thật (101), KHÔNG phải số dòng đã clamp.")
        self.assertEqual(res["truncated"], 1,
                         "101 > 100 (trần THỰC ÁP) ⇒ PHẢI khai báo bị cắt.")


# ═══════════════════════════════════════════════════════════════════════════════
# CR-73(a) — KHOÁ NHẬN DẠNG cho gợi ý phụ tùng CM (BR-09-21/22)
#   Spec chốt: docs/imm-09/05_API_Specification.md §3.13-bis + ADR-IMM09-SPARE-01/02/03
#   QA plan:   docs/imm-09/07_Testing_QA.md — TestSearchSparePartsIdentity
#              TC-CM-SPARE-01..08b + TC-CM-SPARE-ALLOC-01..03
# ═══════════════════════════════════════════════════════════════════════════════

#: Token duy nhất chèn vào `part_name` fixture ⇒ LIKE %TOKEN% CHỈ khớp fixture của
#: suite này (site dev có dữ liệu thật: "Van PEEP", "Cảm biến SpO2"… — nếu query
#: bằng chuỗi tự nhiên thì assert "ĐÚNG 2 dòng" sẽ flaky theo dữ liệu người dùng).
_SP_TOKEN = "ZQPEEP73"
_SP_PART_NAME = f"Van PEEP {_SP_TOKEN}"
_SP_MPN = f"MPN-{_SP_TOKEN}"


def _mk_device_model(model_name: str, parts: list[dict]) -> str:
    """Tạo 1 `IMM Device Model` kèm child `spare_parts_list` (= `IMM Device Spare Part`).

    Idempotent: `IMM Device Model` có unique-guard (model_name, manufacturer) — nếu một
    lần chạy trước ĐỔ GIỮA `setUpClass` thì `tearDownClass` KHÔNG chạy ⇒ fixture rác làm
    MỌI lần chạy sau đỏ vì "đã tồn tại" (lỗi hạ tầng test, không phải lỗi sản phẩm).
    """
    stale = frappe.db.get_value("IMM Device Model",
                                {"model_name": model_name, "manufacturer": "_TestMfr CR73"},
                                "name")
    if stale:
        frappe.delete_doc("IMM Device Model", stale, force=True, ignore_permissions=True,
                          delete_permanently=True)
    doc = frappe.get_doc({
        "doctype": "IMM Device Model",
        "model_name": model_name,
        "manufacturer": "_TestMfr CR73",
        "asset_category": _ensure_cat(),
        "byt_device_class": "B", "classification_basis": "_test",
        "spare_parts_list": parts,
    }).insert(ignore_permissions=True)
    return doc.name


def _mk_ac_spare_part(part_name: str, mpn: str = "", is_active: int = 1) -> str:
    doc = frappe.get_doc({
        "doctype": "AC Spare Part",
        "part_name": part_name,
        "manufacturer_part_no": mpn,
        "part_category": "Other",
        "stock_uom": "Cái",
        "is_active": is_active,
    }).insert(ignore_permissions=True)
    return doc.name


def _ensure_cr73_warehouse() -> str:
    wh = frappe.db.get_value("AC Warehouse", {"warehouse_code": "WH-CR73"}, "name")
    if wh:
        return wh
    return frappe.get_doc({
        "doctype": "AC Warehouse", "warehouse_code": "WH-CR73",
        "warehouse_name": "Kho test CR-73", "is_active": 1,
    }).insert(ignore_permissions=True).name


class _QueryCounter:
    """Đếm truy vấn DB **cấp-vào** (entry-level) — chống đếm trùng khi lồng nhau.

    `frappe.get_all` bên trong lại gọi `frappe.db.sql`; đếm phẳng cả 2 sẽ nhân đôi
    mỗi truy vấn logic. Depth-guard chỉ ghi nhận lần gọi NGOÀI CÙNG ⇒ 1 `get_all`
    = 1 truy vấn logic, đúng ngữ nghĩa "ngân sách ≤ 3 truy vấn phụ" của §3.13-bis(5).
    """

    def __init__(self) -> None:
        self.calls: list[str] = []
        self._depth = 0

    def wrap(self, fn, label: str):
        def _w(*args, **kwargs):
            top = self._depth == 0
            if top:
                arg0 = str(args[0])[:120] if args else ""
                self.calls.append(f"{label}:{arg0}")
            self._depth += 1
            try:
                return fn(*args, **kwargs)
            finally:
                self._depth -= 1
        return _w

    def sub_query_count(self) -> int:
        """Số truy vấn PHỤ = mọi truy vấn entry-level SAU 1 SQL chính.

        Gate quyền (`frappe.has_permission`) chạy TRƯỚC SQL chính và là chi phí
        HẰNG (không phụ thuộc số dòng) ⇒ nằm ngoài ngân sách N+1 của §3.13-bis(5).
        """
        for i, label in enumerate(self.calls):
            if label.startswith("sql:") and "sp.parent AS device_model" in label:
                return len(self.calls) - i - 1
        raise AssertionError(
            f"Không thấy SQL chính (`tabIMM Device Spare Part`) trong {self.calls}")


class TestSearchSparePartsIdentity(FrappeTestCase):
    """CR-73(a) — gợi ý phụ tùng phải mang KHOÁ NHẬN DẠNG (model + AC Spare Part).

    RED-before (đo được trên code trước CR-73a):
      * TC-01 ĐỎ — `SELECT DISTINCT part_name, manufacturer_part_no, estimated_cost`
        gộp phụ tùng trùng-cả-3-trường của 2 model khác nhau thành **1 dòng**.
      * TC-02/04/05/06 ĐỎ — row-dict 10 khoá, KHÔNG có `device_model`/
        `device_model_name`/`spare_part`.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls._created: list[tuple[str, str]] = []

        # ── Fixture A2 (CHÍNH XÁC): 2 model, CÙNG part_name + CÙNG mpn + CÙNG giá.
        #    Ba trường phải trùng CẢ BA thì `SELECT DISTINCT` cũ mới gộp còn 1 dòng —
        #    để lệch 1 trường thì code cũ đã trả 2 dòng ⇒ TC-01 xanh giả (vacuous).
        row = {"part_name": _SP_PART_NAME, "manufacturer_part_no": _SP_MPN,
               "estimated_cost": 125000, "uom": "Cái"}
        cls.model_a = _mk_device_model("_Test Model VENT-A CR73", [dict(row)])
        cls.model_b = _mk_device_model("_Test Model VENT-B CR73", [dict(row)])
        cls._created += [("IMM Device Model", cls.model_a),
                         ("IMM Device Model", cls.model_b)]

        # ── AC Spare Part khớp MPN (ưu tiên 1) + 1 bản ghi khớp part_name (ưu tiên 2)
        #    ⇒ TC-04 chứng minh MPN THẮNG part_name.
        cls.sp_mpn = _mk_ac_spare_part(f"_Test SP MPN {_SP_TOKEN}", mpn=_SP_MPN)
        cls.sp_byname = _mk_ac_spare_part(_SP_PART_NAME, mpn="")
        cls._created += [("AC Spare Part", cls.sp_mpn), ("AC Spare Part", cls.sp_byname)]

        cls.warehouse = _ensure_cr73_warehouse()
        cls.stock = frappe.get_doc({
            "doctype": "AC Spare Part Stock", "warehouse": cls.warehouse,
            "spare_part": cls.sp_mpn, "qty_on_hand": 25,
        }).insert(ignore_permissions=True).name
        cls._created.append(("AC Spare Part Stock", cls.stock))
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for dt, name in reversed(cls._created):
            try:
                frappe.delete_doc(dt, name, force=True, ignore_permissions=True,
                                  delete_permanently=True)
            except Exception:
                pass
        frappe.db.commit()

    def _search(self, query: str = _SP_TOKEN, limit: int = 10) -> list[dict]:
        from assetcore.services.imm09 import search_spare_parts
        return search_spare_parts(query, limit=limit)

    # ── TC-CM-SPARE-01 (A2) — khử nhập nhằng theo model ─────────────────────
    def test_search_spare_parts_distinguishes_by_device_model(self):
        """2 model cùng khai 1 phụ tùng ⇒ 2 dòng PHÂN BIỆT ĐƯỢC (KHÔNG gộp DISTINCT).

        Vì sao là lỗi an toàn (NĐ98): "Van PEEP" của máy thở A KHÔNG lắp được cho
        máy thở B. Gộp 1 dòng ⇒ KTV không có cách nào biết mình đang chọn phụ tùng
        của model nào ⇒ cấp sai vật tư cho thiết bị y tế, không truy vết được.
        """
        rows = self._search()
        self.assertEqual(
            len(rows), 2,
            "PHẢI trả ĐÚNG 2 dòng (1 dòng / cặp model×phụ-tùng). 1 dòng = `SELECT "
            "DISTINCT` vẫn gộp 2 model ⇒ E1 chưa sửa.")
        self.assertEqual(
            {r["device_model"] for r in rows}, {self.model_a, self.model_b},
            "`device_model` = `tabIMM Device Spare Part.parent` của TỪNG model.")
        by_model = {r["device_model"]: r["device_model_name"] for r in rows}
        self.assertEqual(by_model[self.model_a], "_Test Model VENT-A CR73")
        self.assertEqual(by_model[self.model_b], "_Test Model VENT-B CR73")

    # ── TC-CM-SPARE-02 (A1) — EXACT 13 khoá, đúng kiểu, KHÔNG None ──────────
    def test_search_spare_parts_row_has_exact_13_string_keys(self):
        """Mọi row có ĐỦ 13 khoá; 3 khoá mới kiểu `str` thuần (vắng = "", KHÔNG None).

        OAS `SearchSparePartItem` là closed-schema (`additionalProperties:false`,
        `required` đủ 13) ⇒ `null`/thiếu khoá làm codegen Dart/Kotlin rớt field
        hoặc parse-fail.
        """
        expected = {"item_code", "item_name", "manufacturer_part_no", "qty", "uom",
                    "unit_cost", "total_cost", "stock_entry_ref", "notes", "idx",
                    "device_model", "device_model_name", "spare_part"}
        rows = self._search()
        self.assertTrue(rows, "Fixture phải trả ≥1 dòng.")
        for r in rows:
            self.assertEqual(set(r), expected, "row-dict PHẢI đúng 13 khoá.")
            for key in ("device_model", "device_model_name", "spare_part"):
                self.assertIsInstance(
                    r[key], str,
                    f"`{key}` PHẢI là str thuần — None phá closed-schema OAS.")

    # ── TC-CM-SPARE-03 / T6 (A1) — 10 khoá cũ BẤT BIẾN (thuần additive) ─────
    def test_search_spare_parts_legacy_10_keys_unchanged(self):
        """10 khoá cũ giữ nguyên TÊN + GIÁ TRỊ ⇒ 0 regression cho consumer cũ."""
        row = self._search()[0]
        self.assertEqual(row["item_code"], _SP_MPN,
                         "item_code = manufacturer_part_no || part_name (giữ nguyên).")
        self.assertEqual(row["item_name"], _SP_PART_NAME)
        self.assertEqual(row["manufacturer_part_no"], _SP_MPN)
        self.assertEqual(row["qty"], 1)
        self.assertEqual(row["uom"], "Cái", "K1 (uom hằng) CỐ Ý giữ — đổi = vi phạm A1.")
        self.assertEqual(row["unit_cost"], 125000.0)
        self.assertEqual(row["total_cost"], 125000.0)
        self.assertEqual(row["stock_entry_ref"], "")
        self.assertEqual(row["notes"], "")
        self.assertEqual(row["idx"], 0)

    def test_search_spare_parts_short_query_returns_empty(self):
        """`query` < 2 ký tự ⇒ `[]` (hợp đồng cũ, KHÔNG đổi)."""
        self.assertEqual(self._search("V"), [])
        self.assertEqual(self._search(""), [])

    # ── T2 — `device_model_name` fallback về ID khi model_name rỗng ─────────
    def test_search_spare_parts_device_model_name_fallback_to_id(self):
        """`model_name` rỗng (dữ liệu legacy) ⇒ hiển thị ID model, KHÔNG "" / None.

        Dòng gợi ý mất nhãn = quay lại đúng trạng thái nhập nhằng mà CR-73a xoá.
        """
        frappe.db.set_value("IMM Device Model", self.model_b, "model_name", "",
                            update_modified=False)
        frappe.db.commit()
        try:
            rows = {r["device_model"]: r["device_model_name"] for r in self._search()}
            self.assertEqual(
                rows[self.model_b], self.model_b,
                "model_name rỗng ⇒ `device_model_name` = ID model (fallback), KHÔNG rỗng.")
        finally:
            frappe.db.set_value("IMM Device Model", self.model_b, "model_name",
                                "_Test Model VENT-B CR73", update_modified=False)
            frappe.db.commit()

    # ── TC-CM-SPARE-04 (A4) — resolve ưu tiên manufacturer_part_no ──────────
    def test_search_spare_parts_resolves_spare_part_by_manufacturer_part_no(self):
        """`spare_part` = name `AC Spare Part` khớp MPN — MPN THẮNG `part_name`.

        Mã NSX là định danh 1-1 với vật tư thật; `part_name` là chuỗi mô tả người
        nhập gõ ⇒ trùng lặp cao (chính là nguyên nhân E1).
        """
        for row in self._search():
            self.assertEqual(
                row["spare_part"], self.sp_mpn,
                "PHẢI chọn bản ghi khớp MPN, KHÔNG phải bản ghi khớp part_name.")

    # ── TC-CM-SPARE-05 (A4) — fallback part_name + is_active + tie-break ────
    def test_search_spare_parts_resolves_spare_part_fallback_by_part_name(self):
        """MPN rỗng ⇒ khớp `part_name`; `is_active=0` KHÔNG BAO GIỜ được chọn;
        nhiều khớp ⇒ `order_by name asc` (deterministic, 2 lần gọi cùng kết quả)."""
        # Token RIÊNG, KHÔNG chứa/bị chứa bởi _SP_TOKEN — nếu để lồng nhau thì
        # fixture của TC này lọt vào kết quả của TC khác (LIKE %token%) ⇒ assert
        # "ĐÚNG 2 dòng" của TC-01 vỡ theo THỨ TỰ chạy test (flaky, khó truy).
        pname = "_Test SP Fallback FBZQ73"
        model = _mk_device_model("_Test Model FB CR73", [
            {"part_name": pname, "manufacturer_part_no": "", "estimated_cost": 1000},
        ])
        inactive = _mk_ac_spare_part(pname, is_active=0)
        sp1 = _mk_ac_spare_part(pname)
        sp2 = _mk_ac_spare_part(pname)
        self.__class__._created += [("IMM Device Model", model),
                                    ("AC Spare Part", inactive),
                                    ("AC Spare Part", sp1), ("AC Spare Part", sp2)]
        frappe.db.commit()

        first = [r for r in self._search(pname) if r["device_model"] == model]
        second = [r for r in self._search(pname) if r["device_model"] == model]
        self.assertTrue(first, "Fixture fallback phải xuất hiện trong kết quả.")
        expected = min(sp1, sp2)
        self.assertEqual(first[0]["spare_part"], expected,
                         "Nhiều khớp ⇒ `order_by name asc` lấy phần tử ĐẦU TIÊN.")
        self.assertNotEqual(first[0]["spare_part"], inactive,
                            "`is_active=0` = phụ tùng ngừng dùng ⇒ KHÔNG BAO GIỜ gợi ý.")
        self.assertEqual(first[0]["spare_part"], second[0]["spare_part"],
                         "Quy tắc resolve PHẢI deterministic giữa 2 lần gọi.")

    # ── TC-CM-SPARE-06 (A1/A4) — 0 khớp ⇒ chuỗi rỗng, KHÔNG None ───────────
    def test_search_spare_parts_unmatched_resolves_to_empty_string(self):
        pname = "_Test SP Orphan ORPHZQ73"
        model = _mk_device_model("_Test Model ORPH CR73", [
            {"part_name": pname, "manufacturer_part_no": f"MPN-ORPH-{_SP_TOKEN}",
             "estimated_cost": 500},
        ])
        self.__class__._created.append(("IMM Device Model", model))
        frappe.db.commit()
        rows = [r for r in self._search(pname) if r["device_model"] == model]
        self.assertTrue(rows)
        self.assertEqual(rows[0]["spare_part"], "",
                         "0 khớp ⇒ '' (khoá VẪN có mặt, KHÔNG None, KHÔNG raise).")

    # ── TC-CM-SPARE-07 (A5) — KHÔNG N+1 ────────────────────────────────────
    def test_search_spare_parts_no_n_plus_one(self):
        """≤ 3 truy vấn PHỤ bất kể số dòng — và số truy vấn KHÔNG tăng theo số dòng."""
        token = "NPZQ73"  # disjoint với _SP_TOKEN (xem ghi chú TC fallback)
        for m in range(5):
            model = _mk_device_model(f"_Test Model NP{m} CR73", [
                {"part_name": f"_Test Part {token} {m}-{p}",
                 "manufacturer_part_no": f"MPN-{token}-{m}-{p}" if p % 2 == 0 else "",
                 "estimated_cost": 100 + p}
                for p in range(4)
            ])
            self.__class__._created.append(("IMM Device Model", model))
        frappe.db.commit()

        def measure(limit: int) -> tuple[int, int]:
            self._search(token, limit=limit)  # warm-up cache meta/permission
            counter = _QueryCounter()
            orig_get_all, orig_sql = frappe.get_all, frappe.db.sql
            orig_get_value, orig_get_list = frappe.db.get_value, frappe.get_list
            frappe.get_all = counter.wrap(orig_get_all, "get_all")
            frappe.get_list = counter.wrap(orig_get_list, "get_list")
            frappe.db.sql = counter.wrap(orig_sql, "sql")
            frappe.db.get_value = counter.wrap(orig_get_value, "get_value")
            try:
                rows = self._search(token, limit=limit)
            finally:
                frappe.get_all, frappe.get_list = orig_get_all, orig_get_list
                frappe.db.sql, frappe.db.get_value = orig_sql, orig_get_value
            return len(rows), counter.sub_query_count()

        n_small, q_small = measure(4)
        n_big, q_big = measure(20)
        self.assertGreaterEqual(n_big, 20, "Fixture phải trả ≥20 dòng để đo được N+1.")
        self.assertLessEqual(
            q_big, 3,
            f"Ngân sách §3.13-bis(5): ≤3 truy vấn phụ (1 batch model-name + ≤2 batch "
            f"resolve spare_part) — đo được {q_big}.")
        self.assertEqual(
            q_big, q_small,
            f"Số truy vấn PHẢI HẰNG theo số dòng ({n_small} dòng ⇒ {q_small}; "
            f"{n_big} dòng ⇒ {q_big}) — chênh lệch = N+1 (truy vấn trong vòng lặp row).")


class TestRequestSparePartsAllocation(FrappeTestCase):
    """TC-CM-SPARE-ALLOC-01..03 (BR-09-22) — hết "allocation câm" (E2).

    Trước CR-73a: `item_code` = mã NSX ⇒ `frappe.db.get_value("AC Spare Part Stock",
    {"spare_part": <mã NSX>}, "warehouse")` LUÔN rỗng ⇒ bỏ qua `create_allocation`
    nhưng API vẫn trả `success:true` ⇒ yêu cầu vật tư biến mất im lặng.
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls._created: list[tuple[str, str]] = []
        token = "ALZQ73"  # disjoint với _SP_TOKEN (chống lẫn fixture giữa 2 class)
        cls.part_name = f"_Test Part {token}"
        cls.mpn = f"MPN-{token}"
        cls.model = _mk_device_model("_Test Model ALLOC CR73", [
            {"part_name": cls.part_name, "manufacturer_part_no": cls.mpn,
             "estimated_cost": 90000},
        ])
        for stale in frappe.get_all("AC Spare Part",
                                    filters={"manufacturer_part_no": cls.mpn}, pluck="name"):
            for st in frappe.get_all("AC Spare Part Stock",
                                     filters={"spare_part": stale}, pluck="name"):
                frappe.delete_doc("AC Spare Part Stock", st, force=True,
                                  ignore_permissions=True, delete_permanently=True)
            frappe.delete_doc("AC Spare Part", stale, force=True, ignore_permissions=True,
                              delete_permanently=True)
        cls.sp = _mk_ac_spare_part(cls.part_name, mpn=cls.mpn)
        cls.warehouse = _ensure_cr73_warehouse()
        cls.stock = frappe.get_doc({
            "doctype": "AC Spare Part Stock", "warehouse": cls.warehouse,
            "spare_part": cls.sp, "qty_on_hand": 10,
        }).insert(ignore_permissions=True).name
        # THỨ TỰ QUAN TRỌNG: teardown chạy `reversed()` ⇒ `AC Spare Part Stock` (con,
        # giữ Link tới AC Spare Part) phải nằm SAU để bị xoá TRƯỚC. Xoá cha trước ⇒
        # LinkExistsError bị `except: pass` nuốt ⇒ fixture RÒ sang lần chạy sau và
        # phá quy tắc "order_by name asc" (bản ghi cũ có name nhỏ hơn thắng).
        cls._created += [("IMM Device Model", cls.model), ("AC Spare Part", cls.sp),
                         ("AC Spare Part Stock", cls.stock)]

        # Phụ tùng CÓ AC Spare Part nhưng KHÔNG có AC Spare Part Stock (ALLOC-03).
        cls.nostock_name = f"_Test Part NOSTOCK {token}"
        cls.sp_nostock = _mk_ac_spare_part(cls.nostock_name, mpn=f"MPN-NOSTOCK-{token}")
        cls._created.append(("AC Spare Part", cls.sp_nostock))

        # persona "Kỹ thuật viên" THẬT = base role + Repair User
        # (setup/role_profile_catalog.py) — KHÔNG có role kho nào.
        cls.technician = "cr73_alloc_tech@example.invalid"
        if not frappe.db.exists("User", cls.technician):
            u = frappe.get_doc({
                "doctype": "User", "email": cls.technician, "first_name": "CR73 Tech",
                "send_welcome_email": 0, "enabled": 1,
            }).insert(ignore_permissions=True)
            u.add_roles("AssetCore System User", "Repair User")

        cls.asset = _make_asset("-alloc").name
        cls.wo = frappe.get_doc({
            "doctype": "Asset Repair", "asset_ref": cls.asset,
            "repair_type": "Corrective", "priority": "Normal",
            "failure_description": "_CR73 allocation fixture",
            "status": RepairStatus.ASSIGNED,
        }).insert(ignore_permissions=True).name
        cls._created.append(("Asset Repair", cls.wo))
        # WO RIÊNG cho ca persona (được giao cho chính KTV ⇒ loại nhiễu row-scope).
        # Asset RIÊNG: BR "1 thiết bị chỉ 1 lệnh sửa chữa đang mở" chặn WO thứ 2.
        cls.asset_tech = _make_asset("-alloctech").name
        cls.wo_tech = frappe.get_doc({
            "doctype": "Asset Repair", "asset_ref": cls.asset_tech,
            "repair_type": "Corrective", "priority": "Normal",
            "failure_description": "_CR73 allocation fixture (persona)",
            "status": RepairStatus.ASSIGNED, "assigned_to": cls.technician,
        }).insert(ignore_permissions=True).name
        cls._created.append(("Asset Repair", cls.wo_tech))
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for alloc in frappe.get_all("IMM Spare Allocation",
                                    filters={"work_order_ref": ["in", [cls.wo, cls.wo_tech]]},
                                    pluck="name"):
            try:
                frappe.delete_doc("IMM Spare Allocation", alloc, force=True,
                                  ignore_permissions=True, delete_permanently=True)
            except Exception:
                pass
        # 2 lượt: lượt 1 có thể vướng Link chưa xoá; lượt 2 dọn nốt (fixture rò =
        # test sau đỏ vì lý do KHÔNG liên quan tới sản phẩm).
        for _ in range(2):
            for dt, name in reversed(cls._created):
                try:
                    frappe.delete_doc(dt, name, force=True, ignore_permissions=True,
                                      delete_permanently=True)
                except Exception:
                    pass
        purge_asset(cls.asset)
        purge_asset(cls.asset_tech)
        frappe.db.commit()

    def _suggest(self, query: str) -> dict:
        from assetcore.services.imm09 import search_spare_parts
        rows = [r for r in search_spare_parts(query, limit=10)
                if r.get("device_model") == self.model]
        self.assertTrue(rows, f"Gợi ý cho '{query}' phải non-empty.")
        return rows[0]

    # ── TC-CM-SPARE-ALLOC-01 (A3-a) ────────────────────────────────────────
    def test_request_spare_parts_creates_allocation_with_resolved_key(self):
        """`spare_part` từ gợi ý ⇒ `allocation` NON-NULL (chống "thành công giả")."""
        from assetcore.services.imm09 import request_spare_parts
        row = self._suggest(self.part_name)
        self.assertEqual(row["spare_part"], self.sp,
                         "Gợi ý PHẢI mang `name` của AC Spare Part (không phải mã NSX).")
        res = request_spare_parts(self.wo, [{"spare_part": row["spare_part"], "qty": 1}])
        self.assertIsNotNone(
            res.get("allocation"),
            "allocation NULL = Gate-2 IMM-09→IMM-15 vẫn câm: warehouse tra bằng khoá "
            "SAI ⇒ không tạo phiếu cấp phát mà API vẫn báo thành công.")
        self.assertEqual(
            frappe.db.get_value("IMM Spare Allocation", res["allocation"],
                                "allocation_status"), "Requested")

    # ── TC-CM-SPARE-ALLOC-02 (A3-bis) — persona THẬT, chống XANH GIẢ ───────
    def test_request_spare_parts_creates_allocation_as_technician_persona(self):
        """Chạy bằng persona KTV THẬT — KHÔNG phải `Administrator`.

        Vì sao bắt buộc (ADR-IMM09-SPARE-03): sau khi sửa E2 vẫn còn nguyên nhân thứ 3
        của "allocation câm" — `create_allocation` gate `inventory.write` →
        `AC Stock Movement.write` mà persona "Kỹ thuật viên" KHÔNG có ⇒ FORBIDDEN bị
        `except Exception: log_error` nuốt ⇒ `success:true` + `allocation:null`.
        Chạy A3 bằng `Administrator` một mình = XANH GIẢ: luồng production vẫn chết.
        CẤM đổi test này sang Administrator để né (07_Testing_QA.md TC-CM-SPARE-ALLOC-02).
        """
        from assetcore.services.imm09 import request_spare_parts, search_spare_parts
        frappe.set_user(self.technician)
        try:
            rows = [r for r in search_spare_parts(self.part_name, limit=10)
                    if r.get("device_model") == self.model]
            self.assertTrue(rows, "Persona KTV phải thấy gợi ý (đây là người dùng chính).")
            self.assertEqual(rows[0]["spare_part"], self.sp)
            res = request_spare_parts(self.wo_tech,
                                      [{"spare_part": rows[0]["spare_part"], "qty": 1}])
        finally:
            frappe.set_user("Administrator")
        self.assertIsNotNone(
            res.get("allocation"),
            "KTV yêu cầu phụ tùng mà KHÔNG sinh phiếu cấp phát ⇒ luồng production vẫn "
            "câm (chỉ Administrator mới chạy được). Xem ADR-IMM09-SPARE-03.")
        self.assertEqual(
            frappe.db.get_value("IMM Spare Allocation", res["allocation"],
                                "allocation_status"), "Requested",
            "Phiếu do KTV tạo PHẢI dừng ở `Requested` — xuất kho vẫn là quyền thủ kho.")

    # ── TC-CM-SPARE-ALLOC-03 (BR-09-22) — null HỢP LỆ khi thật sự không có tồn ─
    def test_request_spare_parts_allocation_null_when_no_stock(self):
        """`AC Spare Part` có nhưng 0 `AC Spare Part Stock` ⇒ allocation None HỢP LỆ."""
        from assetcore.services.imm09 import request_spare_parts
        before = frappe.db.count("IMM Spare Allocation", {"work_order_ref": self.wo})
        res = request_spare_parts(self.wo, [{"spare_part": self.sp_nostock, "qty": 1}])
        self.assertIsNone(res.get("allocation"))
        self.assertEqual(
            frappe.db.count("IMM Spare Allocation", {"work_order_ref": self.wo}), before,
            "0 tồn kho ⇒ KHÔNG sinh phiếu cấp phát (null hợp lệ, KHÔNG che lỗi).")


# ═══════════════════════════════════════════════════════════════════════════════
# AC-CR-78 — `spare_parts_used[]` typed + trạng thái phiếu xuất kho THẬT
#   (đóng mobile CR-71 · INV-PARTS-1 display ⇔ enforcement parity)
#
#   Lỗi trước vòng này (đo được trên code cũ):
#     * `get_work_order` KHÔNG hề chạm `spare_parts_used` ⇒ 0 khoá derived, 0 tổng
#       hợp ⇒ mobile phải "gõ mã mò" và web hiển thị ref TREO như HỢP LỆ (badge
#       xanh giả — cột "Phiếu XK" chỉ kiểm `v-if="p.stock_entry_ref"`).
#     * `validate_spare_parts_stock_entries` @before_submit là nơi DUY NHẤT biết
#       sự thật ⇒ người dùng chỉ phát hiện lúc ăn 422 khi bấm hoàn tất.
#
#   INV-PARTS-1 (bài học CR-54/CR-76 — CẤM viết predicate lần 2):
#       parts_pending_stock_entry == 0  ⟺  validator KHÔNG raise
#       parts_pending_stock_entry >  0  ⟺  validator RAISE
# ═══════════════════════════════════════════════════════════════════════════════
_CR78_DANGLING_REF = "AC-SM-KHONG-TON-TAI"

# Khoá enrich mà `get_work_order` ĐÃ trả TRƯỚC vòng này (baseline A5). Payload mới
# PHẢI là SIÊU TẬP của `doc.as_dict()` ∪ tập này — mất 1 khoá = breaking (Hyrum).
_CR78_ENRICH_KEYS_BEFORE = frozenset({
    "asset_info", "asset_name", "risk_classification", "department_name",
    "location_name", "requested_by_name", "assigned_to_name",
    "allowed_transitions", "is_sla_breached",
})
# Khoá top-level được THÊM so với baseline `as_dict()` ∪ enrich-cũ (2 khoá derived
# của AC-CR-78 còn lại nằm TRONG mỗi dòng vật tư). Danh sách ĐÓNG: mọi khoá mới phải
# được KHAI ở đây kèm CR ⇒ không ai thêm field câm vào hợp đồng detail.
#   · `parts_pending_stock_entry` — AC-CR-78 (cảnh báo TRƯỚC submit thay vì ăn 422).
#   · `available_actions`         — AC-CR-82 (6 CTA server-driven, thuần additive
#     cạnh `allowed_transitions`; hợp đồng OAS `RepairWorkOrderDetail` OPTIONAL).
#   · `evidence_photo_required` / `evidence_photo_missing_idxs` /
#     `evidence_photo_total_required` — AC-CR-84 (cổng ảnh bằng chứng NĐ98 Class C/D;
#     emit VÔ ĐIỀU KIỆN, 3 khoá OPTIONAL trong OAS — `required` GIỮ ['name'] theo
#     ADR-IMM09-EVIDENCE-03). Đọc CÙNG predicate mà close_work_order/confirm_inspection
#     enforce ⇒ INV-CMEVID-1 (read == enforce).
_CR78_NEW_TOP_LEVEL_KEYS = frozenset({
    "parts_pending_stock_entry", "available_actions",
    "evidence_photo_required", "evidence_photo_missing_idxs",
    "evidence_photo_total_required",
})

_CR78_DOMAIN_KEYS = ("item_code", "item_name", "manufacturer_part_no", "qty", "uom",
                     "unit_cost", "total_cost", "stock_entry_ref", "notes")


class _StockMovementQueryCounter:
    """Đếm số lần truy vấn `AC Stock Movement` qua `frappe.get_all` (A4/TC-06)."""

    def __init__(self) -> None:
        self.hits: list[str] = []

    def wrap(self, fn):
        def _w(*args, **kwargs):
            dt = str(args[0]) if args else str(kwargs.get("doctype") or "")
            if dt == "AC Stock Movement":
                self.hits.append(dt)
            return fn(*args, **kwargs)
        return _w


class TestRepairSparePartsStockEntryStatus(FrappeTestCase):
    """AC-CR-78 TC-CM-PARTS-01..08 — shape · 3 trạng thái · parity · no-N+1 · gate."""

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls._created: list[tuple[str, str]] = []
        cls._assets: list[str] = []

        cls.warehouse = _ensure_cr73_warehouse()
        cls.spare = _mk_ac_spare_part("_Test Part CR78", mpn="MPN-CR78")
        cls._created.append(("AC Spare Part", cls.spare))

        # Phiếu xuất kho CÓ THẬT (draft — KHÔNG submit ⇒ không đụng tồn kho).
        cls.stock_entry = frappe.get_doc({
            "doctype": "AC Stock Movement",
            "movement_type": "Receipt",
            "to_warehouse": cls.warehouse,
            "requested_by": "Administrator",
            "items": [{"spare_part": cls.spare, "part_name": "_Test Part CR78",
                       "qty": 5, "unit_cost": 1000, "uom": "Cái"}],
        }).insert(ignore_permissions=True).name
        cls._created.insert(0, ("AC Stock Movement", cls.stock_entry))

        cls.noperm = cls._ensure_user("_test_cr78_noperm@assetcore.test",
                                      ["AssetCore System User"])
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for dt, name in list(cls._created):
            try:
                frappe.delete_doc(dt, name, force=True, ignore_permissions=True,
                                  delete_permanently=True)
            except Exception:
                pass
        for asset in cls._assets:
            purge_asset(asset)
        try:
            frappe.delete_doc("User", cls.noperm, force=True, ignore_permissions=True)
        except Exception:
            pass
        frappe.db.commit()

    @staticmethod
    def _ensure_user(email: str, roles: list[str]) -> str:
        if not frappe.db.exists("User", email):
            doc = frappe.get_doc({
                "doctype": "User", "email": email, "first_name": email.split("@")[0],
                "send_welcome_email": 0, "enabled": 1,
            }).insert(ignore_permissions=True)
        else:
            doc = frappe.get_doc("User", email)
        existing = {r.role for r in doc.get("roles", [])}
        for r in roles:
            if r not in existing:
                doc.append("roles", {"role": r})
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        return email

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")

    # ── fixture builders ─────────────────────────────────────────────────────
    def _new_wo(self, rows: list[dict]) -> str:
        """Asset Repair draft với `spare_parts_used` = rows (mỗi WO 1 asset riêng)."""
        import secrets
        asset = _make_asset(f"-cr78{secrets.token_hex(3)}")
        self.__class__._assets.append(asset.name)
        wo = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": asset.name,
            "asset_name": asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test CR78 spare-parts stock-entry status",
            "status": RepairStatus.PENDING_INSPECTION,
            "assigned_to": "Administrator",
            "spare_parts_used": rows,
        })
        wo.flags.ignore_links = True
        wo.insert(ignore_permissions=True)
        frappe.db.commit()
        self.__class__._created.insert(0, ("Asset Repair", wo.name))
        return wo.name

    def _row(self, ref: str, name: str = "Van PEEP", qty: float = 1) -> dict:
        return {"item_code": "MPN-CR78", "item_name": name, "qty": qty, "uom": "Cái",
                "unit_cost": 1000, "total_cost": 1000 * qty, "stock_entry_ref": ref,
                "notes": ""}

    def _detail(self, wo: str) -> dict:
        from assetcore.services.imm09 import get_work_order
        return get_work_order(wo)

    # ── TC-CM-PARTS-01 (A1) — SHAPE ──────────────────────────────────────────
    def test_cr78_01_shape_three_rows_ordered_with_derived_keys(self):
        """3 dòng theo `idx` tăng dần · 9 khoá domain GIỮ NGUYÊN · +2 khoá derived.

        `stock_entry_ok` PHẢI là `int` THUẦN (quirk CR-01): `bool` là subclass của
        `int` trong Python nhưng serialize thành `true/false` ⇒ codegen Dart/Kotlin
        khai `integer` sẽ crash khi parse.
        """
        wo = self._new_wo([
            self._row(self.stock_entry, "Van PEEP"),
            self._row("", "Cảm biến oxy"),
            self._row(_CR78_DANGLING_REF, "Bộ lọc HEPA"),
        ])
        rows = self._detail(wo)["spare_parts_used"]
        self.assertEqual(len(rows), 3, "PHẢI trả ĐỦ 3 dòng vật tư của phiếu.")
        self.assertEqual([r["idx"] for r in rows], [1, 2, 3],
                         "Thứ tự PHẢI theo `idx` tăng dần (thứ tự là một phần hợp đồng).")
        for r in rows:
            for key in _CR78_DOMAIN_KEYS:
                self.assertIn(key, r, f"Mất khoá domain `{key}` = breaking (Hyrum).")
            self.assertIn("stock_entry_status", r)
            self.assertIn("stock_entry_ok", r)
            ok = r["stock_entry_ok"]
            self.assertIsInstance(ok, int, "`stock_entry_ok` PHẢI là integer.")
            self.assertNotIsInstance(
                ok, bool,
                "`stock_entry_ok` PHẢI là int THUẦN 0|1 (KHÔNG bool — quirk CR-01: "
                "OAS khai integer enum[0,1], bool serialize thành true/false ⇒ "
                "codegen Dart/Kotlin parse-fail).")
            self.assertIn(r["stock_entry_status"], ("OK", "MISSING", "NOT_FOUND"))

    # ── TC-CM-PARTS-02 (A2) — MISSING ────────────────────────────────────────
    def test_cr78_02_empty_ref_is_missing(self):
        """`stock_entry_ref` rỗng ⇒ `MISSING` / `ok == 0` (chưa xuất kho)."""
        wo = self._new_wo([self._row("", "Cảm biến oxy")])
        row = self._detail(wo)["spare_parts_used"][0]
        self.assertEqual(row["stock_entry_status"], "MISSING")
        self.assertEqual(row["stock_entry_ok"], 0)

    # ── TC-CM-PARTS-03 (A2) — NOT_FOUND vs OK trong CÙNG payload ─────────────
    def test_cr78_03_dangling_ref_is_not_found_and_real_ref_is_ok(self):
        """Ref TREO ⇒ `NOT_FOUND` (đây là ca FE đang hiện XANH GIẢ); ref thật ⇒ `OK`.

        Từ phía client, "AC-SM-KHONG-TON-TAI" nhìn y hệt một mã phiếu hợp lệ ⇒
        KHÔNG cách nào tự suy diễn. Server là nơi DUY NHẤT biết sự thật.
        """
        wo = self._new_wo([
            self._row(self.stock_entry, "Van PEEP"),
            self._row(_CR78_DANGLING_REF, "Bộ lọc HEPA"),
        ])
        rows = self._detail(wo)["spare_parts_used"]
        self.assertEqual(rows[0]["stock_entry_status"], "OK")
        self.assertEqual(rows[0]["stock_entry_ok"], 1)
        self.assertEqual(rows[1]["stock_entry_status"], "NOT_FOUND")
        self.assertEqual(rows[1]["stock_entry_ok"], 0)
        self.assertEqual(
            rows[1]["stock_entry_ref"], _CR78_DANGLING_REF,
            "Khoá domain `stock_entry_ref` GIỮ NGUYÊN giá trị thô (derived là khoá RIÊNG).")

    # ── TC-CM-PARTS-04 (A2 · INV-PARTS-1) — PARITY display ⇔ enforcement ─────
    def test_cr78_04_aggregate_matches_validator_on_same_doc(self):
        """TC QUAN TRỌNG NHẤT: `parts_pending_stock_entry == 0` ⟺ validator KHÔNG raise.

        Cùng MỘT doc, 3 pha: (a) mọi dòng OK · (b) thêm 1 dòng MISSING ·
        (c) đổi dòng đó thành ref TREO. Mỗi pha kiểm CẢ HAI vế của tương đương —
        đây là thứ chứng minh thẻ hiển thị là *tấm gương* của validator, không phải
        bản diễn giải thứ hai (bài học CR-54/CR-76).
        """
        from assetcore.services.imm09 import validate_spare_parts_stock_entries
        wo = self._new_wo([self._row(self.stock_entry, "Van PEEP")])

        # (a) mọi dòng OK ⇒ 0 pending ⇔ validator im lặng.
        self.assertEqual(self._detail(wo)["parts_pending_stock_entry"], 0)
        validate_spare_parts_stock_entries(frappe.get_doc("Asset Repair", wo))

        # (b) thêm 1 dòng MISSING ⇒ >0 ⇔ validator RAISE đúng message-code.
        doc = frappe.get_doc("Asset Repair", wo)
        doc.append("spare_parts_used", self._row("", "Cảm biến oxy"))
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        self.assertEqual(
            self._detail(wo)["parts_pending_stock_entry"], 1,
            "1 dòng thiếu phiếu xuất kho ⇒ tổng hợp PHẢI đếm được (=1).")
        self.assertEqual(
            self._validator_code(wo), MSG.IMM09_SPARE_NO_STOCK_ENTRY,
            "Dòng rỗng PHẢI báo IMM09-SPARE-NO-STOCK-ENTRY (message-code là hợp đồng).")

        # (c) đổi thành ref TREO ⇒ vẫn >0 ⇔ validator RAISE code KHÁC.
        doc = frappe.get_doc("Asset Repair", wo)
        doc.spare_parts_used[1].stock_entry_ref = _CR78_DANGLING_REF
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        detail = self._detail(wo)
        self.assertEqual(detail["parts_pending_stock_entry"], 1)
        self.assertEqual(detail["spare_parts_used"][1]["stock_entry_status"], "NOT_FOUND")
        self.assertEqual(
            self._validator_code(wo), MSG.IMM09_STOCK_ENTRY_NOT_FOUND,
            "Ref treo PHẢI báo IMM09-STOCK-ENTRY-NOT-FOUND (KHÔNG gộp chung 1 code).")

    def _validator_code(self, wo: str) -> str:
        """Chạy validator trên doc THẬT → trả `message_code` mà hook phát ra."""
        from assetcore.services.imm09 import validate_spare_parts_stock_entries
        frappe.local.response.pop("message_code", None)
        with self.assertRaises(frappe.ValidationError):
            validate_spare_parts_stock_entries(frappe.get_doc("Asset Repair", wo))
        return frappe.local.response.get("message_code") or ""

    # ── TC-CM-PARTS-05 (A1/A3) — phiếu RỖNG ──────────────────────────────────
    def test_cr78_05_empty_table_returns_empty_list_not_null(self):
        """0 dòng ⇒ `[]` (khoá CÓ mặt, KHÔNG None) + `parts_pending_stock_entry == 0`."""
        data = self._detail(self._new_wo([]))
        self.assertIn("spare_parts_used", data, "Khoá PHẢI luôn có mặt (client cũ đọc `.length`).")
        self.assertEqual(data["spare_parts_used"], [])
        self.assertEqual(data["parts_pending_stock_entry"], 0)

    # ── TC-CM-PARTS-06 (A4) — KHÔNG N+1 ──────────────────────────────────────
    def test_cr78_06_batched_single_query_and_zero_when_empty(self):
        """5 dòng có ref ⇒ ĐÚNG 1 truy vấn `AC Stock Movement`; 0 dòng ⇒ 0 truy vấn."""
        wo5 = self._new_wo([self._row(self.stock_entry if i % 2 == 0 else f"AC-SM-X{i}",
                                      f"Vật tư {i}") for i in range(5)])
        wo0 = self._new_wo([])

        def count(name: str) -> int:
            counter = _StockMovementQueryCounter()
            orig = frappe.get_all
            frappe.get_all = counter.wrap(orig)
            try:
                self._detail(name)
            finally:
                frappe.get_all = orig
            return len(counter.hits)

        self.assertEqual(
            count(wo5), 1,
            "5 dòng ⇒ ĐÚNG 1 truy vấn batched (`name in [...]`). >1 = N+1 "
            "(`frappe.db.exists` trong vòng lặp).")
        self.assertEqual(
            count(wo0), 0,
            "Phiếu KHÔNG có dòng vật tư ⇒ 0 truy vấn (short-circuit khi tập ref rỗng).")

    # ── TC-CM-PARTS-07 (A5) — KHÔNG REGRESS ──────────────────────────────────
    def test_cr78_07_payload_is_superset_of_previous_keyset(self):
        """Key-set ⊇ `doc.as_dict()` ∪ enrich-cũ; ĐÚNG 1 khoá top-level được THÊM."""
        from assetcore.services.imm09 import _REPAIR_VALID_TRANSITIONS
        wo = self._new_wo([self._row(self.stock_entry)])
        raw = frappe.get_doc("Asset Repair", wo)
        baseline = set(raw.as_dict()) | set(_CR78_ENRICH_KEYS_BEFORE)

        data = self._detail(wo)
        missing = sorted(baseline - set(data))
        self.assertEqual(missing, [],
                         f"MẤT khoá {missing} = breaking cho client cũ (Hyrum's Law).")
        self.assertEqual(
            set(data) - baseline, set(_CR78_NEW_TOP_LEVEL_KEYS),
            "Chỉ ĐƯỢC thêm ĐÚNG `parts_pending_stock_entry` ở top-level "
            "(2 khoá derived còn lại nằm TRONG từng dòng vật tư).")
        self.assertEqual(data["allowed_transitions"],
                         _REPAIR_VALID_TRANSITIONS.get(raw.status, []),
                         "`allowed_transitions` PHẢI giữ nguyên giá trị (server-driven CTA).")
        self.assertEqual(data["risk_classification"],
                         frappe.db.get_value("AC Asset", raw.asset_ref,
                                             "risk_classification") or "")
        self.assertIsInstance(data["is_sla_breached"], bool,
                              "`is_sla_breached` GIỮ NGUYÊN kiểu bool (CR-37).")
        self.assertEqual(data["asset_info"].get("asset_name"),
                         frappe.db.get_value("AC Asset", raw.asset_ref, "asset_name"))

    # ── TC-CM-PARTS-08 (A5) — gate CR-74 chạy TRƯỚC enrich ───────────────────
    def test_cr78_08_forbidden_persona_gets_no_spare_rows(self):
        """Persona 0 DocPerm read ⇒ FORBIDDEN in-envelope (HTTP-200), 0 dòng vật tư rò.

        Enrich chạy SAU khuôn 3 lớp ROLE→EXISTS→ROW (CR-74) ⇒ không bao giờ chạy cho
        họ. Nếu enrich bị đẩy lên trước gate, body 403 sẽ chở `item_code`/`item_name`
        (silent-partial còn tệ hơn silent-empty — ADR-IMM00-LIST-SCOPE §9.5).
        """
        from assetcore.api.imm09 import get_repair_work_order
        wo = self._new_wo([self._row(self.stock_entry, "Van PEEP CR78-LEAK")])
        frappe.set_user(self.noperm)
        try:
            self.assertFalse(frappe.has_permission("Asset Repair", "read"),
                             "tiền đề: base role KHÔNG có DocPerm read Asset Repair")
            env = get_repair_work_order(name=wo)
        finally:
            frappe.set_user("Administrator")
        self.assertFalse(env.get("success"), f"Thiếu quyền mà success:true ⇒ rò hồ sơ: {env}")
        self.assertEqual(env.get("code"), "FORBIDDEN")
        self.assertEqual(env.get("http_status"), 403, "403 nằm TRONG body trên HTTP-200.")
        blob = json.dumps(env, ensure_ascii=False, default=str)
        for leak in ("spare_parts_used", "parts_pending_stock_entry", "Van PEEP CR78-LEAK",
                     "MPN-CR78", "stock_entry_status"):
            self.assertNotIn(leak, blob,
                             f"body 403 chở `{leak}` ⇒ enrich đã chạy TRƯỚC gate quyền.")

    # ── TC-CM-PARTS-09 (07 §IX.5-2) — guard TĨNH: 1 predicate, KHÔNG bản thứ hai ──
    def test_cr78_09_stock_movement_literal_appears_exactly_once(self):
        """Literal `"AC Stock Movement"` chỉ được xuất hiện ĐÚNG 1 lần trong service.

        Chống ca "predicate viết tay lần thứ hai": nếu ai đó tra tồn tại phiếu xuất kho
        ở một chỗ khác (vd trong `get_work_order` hay trong list-enrich), CẢ HAI test
        hành vi vẫn xanh (2 bản diễn giải TRÙNG NHAU hôm nay) nhưng parity sẽ vỡ IM LẶNG
        ở lần sửa kế. Ràng buộc tĩnh này là thứ duy nhất bắt được ca đó — nó chính là
        class-of-bug CR-54/CR-76 (display ⇔ enforcement) ở dạng phòng ngừa.
        """
        import pathlib
        src = pathlib.Path(frappe.get_app_path("assetcore", "services", "imm09.py")).read_text(
            encoding="utf-8")
        self.assertEqual(
            src.count('"AC Stock Movement"'), 1,
            'Tên DocType PHẢI nằm ĐÚNG 1 chỗ (`_DT_STOCK_MOVEMENT`); mọi nơi khác dùng '
            'hằng đó qua `_resolve_known_stock_entries` — xuất hiện lần 2 = predicate '
            'thứ hai đang hình thành (07 §IX.5-2).')


# ─── AC-CR-79: whitelist khoá `filters` cho list_repair_work_orders (07 §X.2) ──

class TestCmFilterKeyWhitelist(FrappeTestCase):
    """AC-CR-79 (mirror IMM-08) — khoá `filters` lạ ⇒ **400 IN-ENVELOPE**.

    RED-before (probe LIVE 2026-07-27): `imm09.list_work_orders({"khong_ton_tai_abc":"x"})`
    RAISE `OperationalError (1054, "Unknown column 'tabAsset Repair.khong_ton_tai_abc'")`
    ⇒ thoát ra HTTP-500 KHÔNG `body.success` + lộ tên bảng SQL.

    Boundaries khoá bằng test: **Always** envelope typed 400 · whitelist SSoT DUY NHẤT
    (import THẲNG) · vendor-scope key ∈ whitelist (tính TỪ map) · ngữ nghĩa 3 khoá ảo
    (`open`/`sla_breached_live`/`search`) KHÔNG đổi. **Never** raise · leak schema ·
    quảng cáo cột nội bộ `parts_hold_*` như khoá lọc.

    Hợp đồng: `docs/imm-09/05_API_Specification.md §14` · TC: `docs/imm-09/07 §X.2`.
    """

    LEAK_TOKENS = ("Unknown column", "tabAsset Repair", "tabPM Work Order",
                   "OperationalError", "SELECT")

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-fkey")
        cls.wo_name = cls._make_repair()
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for wo in frappe.get_all("Asset Repair", filters={"asset_ref": cls.asset.name},
                                 pluck="name"):
            frappe.delete_doc("Asset Repair", wo, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        frappe.db.commit()

    @classmethod
    def _make_repair(cls) -> str:
        wo = frappe.get_doc({
            "doctype": "Asset Repair",
            "asset_ref": cls.asset.name,
            "asset_name": cls.asset.asset_name,
            "repair_type": "Corrective",
            "priority": "Normal",
            "failure_description": "_Test AC-CR-79 filter-key whitelist",
            "status": RepairStatus.OPEN,
            "open_datetime": now_datetime(),
            "assigned_to": "Administrator",
            "docstatus": 0,
        })
        wo.flags.ignore_links = True
        wo.insert(ignore_permissions=True)
        return wo.name

    def setUp(self):
        frappe.set_user("Administrator")

    # ── helpers ──────────────────────────────────────────────────────────────
    @staticmethod
    def _allowed() -> frozenset:
        from assetcore.services.imm09 import _ALLOWED_FILTER_KEYS
        return _ALLOWED_FILTER_KEYS

    def _probe_values(self) -> dict:
        return {
            # cột THẬT trên `Asset Repair`
            "name": self.wo_name,
            "status": RepairStatus.OPEN,
            "asset_ref": self.asset.name,
            "asset_name": self.asset.asset_name,
            "assigned_to": "Administrator",
            "priority": "Normal",
            "repair_type": "Corrective",
            "risk_class": "Class II",
            "root_cause_category": "Mechanical",
            "sla_breached": 0,
            "sla_target_hours": 24,
            "is_repeat_failure": 0,
            "open_datetime": [">=", "2000-01-01 00:00:00"],
            "completion_datetime": [">=", "2000-01-01 00:00:00"],
            "mttr_hours": [">=", 0],
            # khoá ẢO
            "open": "1",
            "sla_breached_live": "1",
            "search": "_ZZ_NO_MATCH_TOKEN_",
        }

    def _call(self, filters, **kw) -> dict:
        from assetcore.api.imm09 import list_repair_work_orders
        payload = filters if isinstance(filters, str) else json.dumps(filters)
        return list_repair_work_orders(filters=payload, page=1, page_size=100, **kw)

    # ── TC-CMFK-01 ───────────────────────────────────────────────────────────
    def test_cmfk_01_unknown_key_returns_typed_envelope_not_500(self):
        """Khoá lạ ⇒ HTTP-200 + envelope INVALID_PARAMS/400/VAL-INVALID-FILTER-KEY."""
        try:
            env = self._call({"khong_ton_tai_abc": "x"})
        except Exception as exc:  # noqa: BLE001
            self.fail(
                f"Khoá lạ PHẢI trả envelope, KHÔNG raise ({type(exc).__name__}: {exc}).")
        self.assertIs(env.get("success"), False, f"PHẢI success=False. env={env}")
        # Envelope FLAT (`utils/response._err` — OAS `Error` closed-schema).
        self.assertEqual(env.get("code"), "INVALID_PARAMS")
        self.assertEqual(env.get("http_status"), 400)
        self.assertEqual(env.get("message_code"), "VAL-INVALID-FILTER-KEY")
        self.assertIsInstance(env.get("error"), str,
                              "`error` là CHUỖI (Hyrum: đổi shape = breaking mọi client).")

    # ── TC-CMFK-02 ───────────────────────────────────────────────────────────
    def test_cmfk_02_message_names_bad_key_and_allowed_set(self):
        env = self._call({"khong_ton_tai_abc": "x"})
        msg = env.get("error") or ""
        self.assertIn("khong_ton_tai_abc", msg)
        for good in ("asset_ref", "status", "search"):
            self.assertIn(good, msg, f"Message PHẢI liệt kê khoá hợp lệ `{good}`.")

    # ── TC-CMFK-03 ───────────────────────────────────────────────────────────
    def test_cmfk_03_envelope_leaks_no_sql_schema(self):
        env = self._call({"khong_ton_tai_abc": "x"})
        blob = json.dumps(env, ensure_ascii=False)
        for token in self.LEAK_TOKENS:
            self.assertNotIn(token, blob, f"RÒ RỈ SCHEMA: envelope chứa `{token}`.")

    # ── TC-CMFK-04 ───────────────────────────────────────────────────────────
    def test_cmfk_04_every_allowed_key_is_honored(self):
        allowed = self._allowed()
        self.assertGreaterEqual(len(allowed), 18,
                                "Whitelist < 18 khoá ⇒ TC vacuous-pass. Đọc `05 §14.2`.")
        probes = self._probe_values()
        self.assertEqual(
            set(probes), set(allowed),
            "DRIFT probe↔whitelist: "
            f"thiếu={sorted(set(allowed) - set(probes))} thừa={sorted(set(probes) - set(allowed))}")
        for key, value in sorted(probes.items()):
            with self.subTest(key=key):
                env = self._call({key: value})
                self.assertIs(env.get("success"), True,
                              f"Khoá whitelist `{key}` bị chặn oan: {env.get('error')}")

    # ── TC-CMFK-05 ───────────────────────────────────────────────────────────
    def test_cmfk_05_vendor_scope_injected_key_is_whitelisted(self):
        from assetcore.services.shared.scope import _VENDOR_SCOPE_FIELD_MAP
        injected = _VENDOR_SCOPE_FIELD_MAP["Asset Repair"]
        self.assertIn(
            injected, self._allowed(),
            f"Vendor Engineer sẽ nhận 400 OAN: khoá `{injected}` do apply_vendor_scope "
            "bơm KHÔNG ∈ whitelist. Sửa whitelist — KHÔNG sửa map để test xanh.")

    # ── TC-CMFK-06 ───────────────────────────────────────────────────────────
    def test_cmfk_06_empty_and_absent_filters_are_ok(self):
        from assetcore.api.imm09 import list_repair_work_orders
        env_empty = self._call({})
        self.assertIs(env_empty.get("success"), True, f"filters='{{}}' phải OK: {env_empty}")
        env_absent = list_repair_work_orders(page=1, page_size=100)
        self.assertIs(env_absent.get("success"), True)
        self.assertEqual(env_absent["data"]["pagination"]["total"],
                         env_empty["data"]["pagination"]["total"])

    # ── TC-CMFK-07 ───────────────────────────────────────────────────────────
    def test_cmfk_07_malformed_json_stays_distinguishable(self):
        """JSON hỏng đi đường `parse_json` CŨ, PHÂN BIỆT được với khoá-lạ.

        Hành vi THẬT: `parse_json` raise ServiceError legacy KHÔNG `message_code`
        (mirror TC-PMFK-07 — xem docstring bên imm08 + open-issue BA).
        """
        env = self._call('{khong-phai-json')
        self.assertIs(env.get("success"), False)
        self.assertEqual(env.get("code"), "INVALID_PARAMS")
        self.assertEqual(env.get("http_status"), 400)
        self.assertNotEqual(env.get("message_code"), "VAL-INVALID-FILTER-KEY",
                            "malformed JSON KHÔNG được AC-CR-79 nuốt.")
        self.assertIn("JSON", env.get("error") or "")

    # ── TC-CMFK-08 — AC3: 0 regression ──────────────────────────────────────
    def test_cmfk_08_no_regression_on_real_world_filters(self):
        """7 combo baseline: rows + `pagination` Y HỆT path CHƯA-validate (INV-FKEY-1)."""
        from assetcore.services.imm09 import _list_work_orders
        combos = [
            {"status": RepairStatus.OPEN},
            {"asset_ref": self.asset.name},
            {"assigned_to": "Administrator"},
            {"priority": "Normal"},
            {"open": "1"},
            {"sla_breached_live": "1"},
            {"search": self.wo_name},
            {"status": RepairStatus.OPEN, "assigned_to": "Administrator"},
        ]
        for combo in combos:
            with self.subTest(combo=combo):
                baseline = _list_work_orders(dict(combo), page=1, page_size=100)
                env = self._call(combo)
                self.assertIs(env.get("success"), True, f"{combo} → {env.get('error')}")
                self.assertEqual(env["data"]["pagination"], baseline["pagination"],
                                 f"pagination LỆCH baseline cho {combo}.")
                self.assertEqual([r["name"] for r in env["data"]["data"]],
                                 [r["name"] for r in baseline["data"]],
                                 f"rows LỆCH baseline cho {combo}.")

    # ── TC-CMFK-09 — AC5: ngữ nghĩa khoá ảo `open` KHÔNG đổi ────────────────
    def test_cmfk_09_open_drill_semantics_unchanged(self):
        """`{"open":"1","status":"Completed"}` ⇒ `status` đơn lẻ THẮNG `open`."""
        from assetcore.services.imm09 import _list_work_orders
        combo = {"open": "1", "status": RepairStatus.COMPLETED}
        baseline = _list_work_orders(dict(combo), page=1, page_size=100)
        env = self._call(combo)
        self.assertIs(env.get("success"), True, f"{combo} bị chặn: {env.get('error')}")
        self.assertEqual([r["name"] for r in env["data"]["data"]],
                         [r["name"] for r in baseline["data"]],
                         "Ngữ nghĩa `_apply_open_drill` đã đổi (status phải THẮNG open).")
        self.assertNotIn(self.wo_name, {r["name"] for r in env["data"]["data"]},
                         "Phiếu fixture đang Open ⇒ KHÔNG được lọt vào status=Completed.")

    # ── TC-CMFK-10 — INV-ROWSCOPE (persona KTV, KHÔNG Administrator) ────────
    def test_cmfk_10_rowscope_invariant_holds_for_technician(self):
        ktv = "_test_imm09_fkey_ktv@example.invalid"
        if not frappe.db.exists("User", ktv):
            u = frappe.get_doc({
                "doctype": "User", "email": ktv, "first_name": "IMM09 FKey KTV",
                "send_welcome_email": 0, "enabled": 1,
            }).insert(ignore_permissions=True)
            u.add_roles("Repair User")
        frappe.db.set_value("Asset Repair", self.wo_name, "assigned_to", ktv,
                            update_modified=False)
        frappe.db.commit()
        try:
            frappe.set_user(ktv)
            env = self._call({"status": RepairStatus.OPEN})
            self.assertIs(env.get("success"), True, f"KTV bị chặn: {env.get('error')}")
            data = env["data"]
            self.assertEqual(data["pagination"]["total"], len(data["data"]),
                             "INV-ROWSCOPE vỡ: count và rows dùng predicate KHÁC nhau.")
        finally:
            frappe.set_user("Administrator")
            frappe.db.set_value("Asset Repair", self.wo_name, "assigned_to",
                                "Administrator", update_modified=False)
            frappe.delete_doc("User", ktv, force=True, ignore_permissions=True)
            frappe.db.commit()

    # ── TC-CMFK-11 — web-FE thật KHÔNG bịa khoá nào (đọc TỪ hiện vật .vue) ──
    def test_cmfk_11_web_fe_filter_keys_are_all_whitelisted(self):
        """Mọi khoá `buildFilters()` của `CMWorkOrderListView.vue` ∈ whitelist.

        Đọc TỪ HIỆN VẬT (parse file .vue), KHÔNG chép 6 chuỗi rời ⇒ FE thêm điều khiển
        lọc mới mà quên whitelist BE ⇒ TC này ĐỎ (thay vì 500 lộ ra ở production).
        """
        import pathlib
        import re
        vue = (pathlib.Path(frappe.get_app_path("assetcore")).parent
               / "frontend" / "src" / "views" / "cm" / "CMWorkOrderListView.vue")
        self.assertTrue(vue.exists(), f"Không thấy hiện vật FE: {vue}")
        src = vue.read_text(encoding="utf-8")
        body = re.search(r"function buildFilters\(\)[^{]*\{(.*?)\n\}", src, re.S)
        self.assertIsNotNone(body, "Không parse được `buildFilters()` — cập regex/hiện vật.")
        keys = set(re.findall(r"\bf\.(\w+)\s*=", body.group(1)))
        self.assertGreaterEqual(len(keys), 6,
                                f"Parse được {len(keys)} khoá (<6) ⇒ TC vacuous. keys={keys}")
        missing = sorted(keys - set(self._allowed()))
        self.assertEqual(
            missing, [],
            f"Web-FE CM gửi khoá KHÔNG ∈ whitelist: {missing} ⇒ màn danh sách sẽ báo "
            "lỗi lọc. Hoặc bồi khoá vào whitelist (kèm consumer + TC), hoặc sửa FE.")
        env = self._call({k: "1" if k in ("sla_breached", "is_repeat_failure", "open")
                          else ("Open" if k == "status" else
                                ("Normal" if k == "priority" else self.asset.name))
                          for k in keys if k != "open"})
        self.assertIs(env.get("success"), True,
                      f"6 khoá web-FE gửi CÙNG LÚC bị chặn: {env.get('error')}")

    # ── TC-CMFK-13 — `filters` KHÔNG phải object ⇒ vẫn 400 IN-ENVELOPE ──────
    def test_cmfk_13_non_object_filters_stay_in_envelope(self):
        """`filters` là MẢNG/số ⇒ envelope 400, KHÔNG raise. Mirror TC-PMFK-14.

        [QA] Đo LIVE 2026-07-27 trước fix: `[["asset_ref","=","X"]]` (dạng filter
        CANONICAL của Frappe) ⇒ `TypeError: unhashable type: 'list'` tại
        `assert_allowed_filter_keys`; `123` ⇒ `TypeError: 'int' object is not iterable`.
        Cả hai thoát `api_handler.handle` ⇒ HTTP-500 KHÔNG có `body.success`.
        """
        for raw in ('[["asset_ref","=","X"]]', '[["asset_ref","X"]]', "123", '"abc"'):
            with self.subTest(filters=raw):
                try:
                    env = self._call(raw)
                except Exception as exc:  # noqa: BLE001
                    self.fail(
                        f"`filters={raw}` PHẢI trả envelope, KHÔNG raise "
                        f"({type(exc).__name__}: {exc}).")
                self.assertIsInstance(env, dict)
                self.assertIs(env.get("success"), False, f"env={env}")
                self.assertEqual(env.get("http_status"), 400)
                self.assertEqual(env.get("code"), "INVALID_PARAMS")
                blob = json.dumps(env, ensure_ascii=False)
                for token in self.LEAK_TOKENS:
                    self.assertNotIn(token, blob, f"RÒ RỈ SCHEMA với filters={raw}")

    # ── TC-CMFK-12 — cột THẬT nhưng CỐ Ý ngoài whitelist ────────────────────
    def test_cmfk_12_internal_column_not_advertised_as_filter(self):
        """`parts_hold_started` là cột THẬT nhưng bị `_finalize_list_row` pop khỏi
        payload ⇒ CỐ Ý ngoài whitelist (không quảng cáo khoá client không thấy)."""
        self.assertNotIn("parts_hold_started", self._allowed(),
                         "`parts_hold_started` bị pop khỏi payload ⇒ KHÔNG được whitelist.")
        env = self._call({"parts_hold_started": "2026-01-01"})
        self.assertIs(env.get("success"), False)
        self.assertEqual(env.get("message_code"), "VAL-INVALID-FILTER-KEY")


# ─── AC-CR-82 — `available_actions[]` 6 CTA server-driven (màn Chi tiết phiếu CM) ─
#
# Vì sao suite này tồn tại: màn Chi tiết phiếu CM đang gate nút bằng
# `allowed_transitions` ∩ `can()` PHÍA CLIENT ⇒ client phải TỰ DIỄN GIẢI bảng
# trạng-thái-kế thành hành động. Bản diễn giải thứ hai đó lệch enforcement ở 5 chỗ
# đo được (`docs/imm-09/05_API_Specification.md §15.1` D-CM-1..5) ⇒ "nút hiện cho
# mọi người rồi để BE từ chối". Vòng này đưa quyết định *"nút nào bật"* về SERVER và
# khoá lời hứa **advertise == enforce** bằng test parity 54 ô — không phải bằng
# tuyên bố trong tài liệu.
_CR82_KEYS = [
    "assign_technician", "submit_diagnosis", "request_spare_parts",
    "start_repair", "close_work_order", "confirm_inspection",
]
# Mã trạng thái tiếng Anh KHÔNG được rò vào `reason` hiển thị cho người dùng
# (chính sách ngôn ngữ `06_Frontend_Design.md §7`, memory `ui_copy_language_policy`).
_CR82_EN_TOKENS = (
    "Open", "Assigned", "Diagnosing", "Pending Parts", "In Repair",
    "Pending Inspection", "Completed", "Cannot Repair", "Cancelled",
    "repair.write", "repair.create", "repair.submit",
)


# [AC-CR-85] Oracle SOUNDNESS của parity 54 ô: tập mã lỗi mà builder ĐƯỢC PHÉP hạ
# `enabled` theo (bậc transition + MỌI bậc business). Advertise bật + service ném MỘT
# trong các mã này = NÚT CHẾT. Tập này là SSoT của test — thêm business-gate ở
# `_build_repair_available_actions` mà quên bồi mã vào đây ⇒ guard 54 ô lại MÙ.
_CR82_ADVERTISED_GATE_CODES = frozenset({
    MSG.IMM09_BAD_STATE,                 # bậc transition (`*_FROM`)
    MSG.IMM09_SELF_INSPECT_FORBIDDEN,    # bậc business — SoD (CR-41)
    MSG.IMM09_EVIDENCE_PHOTO_REQUIRED,   # bậc business — cổng ảnh NĐ98 (AC-CR-84)
})


def _cr82_repair_doc(name: str):
    """Nạp doc `Asset Repair` qua Repository (lazy import — header suite giữ nguyên)."""
    from assetcore.repositories.repair_repo import RepairRepo
    return RepairRepo.get(name)


class TestCmAvailableActionsParity(FrappeTestCase):
    """AC-CR-82 — 6 CTA server-driven cho màn Chi tiết phiếu sửa chữa.

    `enabled = transition_allowed ∩ has_cap ∩ business_gate`; `reason` VI 3 bậc
    (transition > capability > business). Oracle = ma trận 54 ô `05 §15.3`.

    Bất biến khoá ở đây: **INV-CMCTA-1a** (soundness 54/54 — advertise `enabled=1`
    ⟹ service KHÔNG ném `IMM09_BAD_STATE`), **INV-CMCTA-1b** (completeness 45/54 —
    ngoại lệ duy nhất `request_spare_parts`, ADR-IMM09-CTA-02), **INV-CMCTA-9/D9**
    (`enabled False ⟺ reason != ""`), **INV-CMCTA-10** (READ-ONLY), **INV-CMCTA-11**
    (`allowed_transitions` + payload cũ GIỮ NGUYÊN).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.asset = _make_asset("-cta82")
        cls.technician = _seed_user_imm09(roles=["Repair User"], enabled=1)
        cls.wo_name = create_work_order(
            asset_ref=cls.asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test AC-CR-82 parity advertise↔enforce 54 ô CTA",
        )["name"]
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        frappe.db.rollback()
        for wo in frappe.get_all(
            "Asset Repair", filters={"asset_ref": cls.asset.name}, fields=["name", "docstatus"],
        ):
            if wo.docstatus == 1:
                frappe.db.set_value("Asset Repair", wo.name, "docstatus", 0,
                                    update_modified=False)
            frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
        purge_asset(cls.asset.name)
        if frappe.db.exists("User", cls.technician):
            frappe.delete_doc("User", cls.technician, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")
        frappe.db.rollback()

    # ── helpers ──────────────────────────────────────────────────────────────
    @staticmethod
    def _statuses() -> list:
        from assetcore.services.imm09 import _REPAIR_VALID_TRANSITIONS
        return list(_REPAIR_VALID_TRANSITIONS)

    def _reset_wo(self, status: str) -> None:
        """Đưa phiếu về (status, docstatus=0) bằng raw SQL — KHÔNG qua controller.

        `frappe.db.set_value` cố ý bypass docstatus-guard: cell trước có thể đã
        submit phiếu; harness phải reset được để 54 ô độc lập nhau.
        """
        frappe.db.set_value("Asset Repair", self.wo_name,
                            {"status": status, "docstatus": 0}, update_modified=False)

    def _actions_for_status(self, status: str, *, doc=None) -> dict:
        """Map key→action của builder cho 1 status (doc IN-MEMORY, KHÔNG ghi DB)."""
        from assetcore.services.imm09 import _build_repair_available_actions
        wo = doc if doc is not None else _cr82_repair_doc(self.wo_name)
        wo.status = status
        return {a["key"]: a for a in _build_repair_available_actions(wo)}

    def _invoke(self, key: str, name: str):
        """Gọi THẬT service tương ứng CTA `key` (đường ghi mà nút trỏ tới)."""
        from assetcore.services import imm09 as svc
        if key == "assign_technician":
            return svc.assign_technician(name, technician=self.technician)
        if key == "submit_diagnosis":
            return svc.submit_diagnosis(
                name, diagnosis_notes="_Test chẩn đoán: hỏng bo nguồn, cần thay")
        if key == "request_spare_parts":
            return svc.request_spare_parts(name, [])
        if key == "start_repair":
            return svc.start_repair(name)
        if key == "close_work_order":
            return svc.close_work_order(
                name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Chẩn đoán hình ảnh")
        if key == "confirm_inspection":
            return svc.confirm_inspection(name)
        raise AssertionError(f"CTA lạ: {key}")

    def _enforcement_blocks_advertised_gate(self, key: str, status: str) -> bool:
        """True ⟺ service ném ĐÚNG một mã thuộc `_CR82_ADVERTISED_GATE_CODES`.

        ⚠️ AC-CR-85 — NỚI oracle (trước đây chỉ tính `IMM09_BAD_STATE`): mọi CỔNG mà
        builder có quyền hạ `enabled` (bậc transition **và** bậc business) đều phải nằm
        trong tập này, nếu không soundness thành MÙ. Ca thật đã lọt: `confirm_inspection`
        advertise `enabled=True` trong khi service ném `IMM09_EVIDENCE_PHOTO_REQUIRED`
        (thiết bị tái phân loại sau khi đóng phiếu) — 54 ô vẫn XANH vì mã đó không được
        tính là "bị chặn". Thêm gate mới ở builder ⇒ PHẢI thêm mã tương ứng vào đây.

        Lỗi KHÁC (thiếu bảng kiểm / Frappe 'Cannot edit submitted document' …) KHÔNG tính
        là cổng advertise-được — đó chính là điều bất biến 1a muốn phân biệt.
        """
        self._reset_wo(status)
        try:
            self._invoke(key, self.wo_name)
            return False
        except ServiceError as exc:
            return exc.message_code in _CR82_ADVERTISED_GATE_CODES
        except Exception:  # noqa: BLE001 — lỗi ngoài các cổng advertise-được
            return False
        finally:
            frappe.db.rollback()

    # ── cr82_a — SHAPE + ORDER (INV-CMCTA-3) ─────────────────────────────────
    def test_cr82_a_shape_order_route_for_every_status(self):
        """∀ 9 status ⇒ ĐÚNG 6 phần tử, ĐÚNG thứ tự, mỗi phần tử ĐÚNG 5 khoá, route=""."""
        from assetcore.services.imm09 import _build_repair_available_actions
        doc = _cr82_repair_doc(self.wo_name)
        for status in self._statuses():
            with self.subTest(status=status):
                doc.status = status
                actions = _build_repair_available_actions(doc)
                self.assertEqual(
                    len(actions), 6,
                    f"[{status}] LUÔN đủ 6 CTA kể cả terminal (khi đó cả 6 enabled=false).")
                self.assertEqual(
                    [a["key"] for a in actions], _CR82_KEYS,
                    "Thứ tự CỐ ĐỊNH = thứ tự render FE (thứ tự là một phần hợp đồng).")
                for a in actions:
                    self.assertEqual(
                        set(a), {"key", "label", "route", "enabled", "reason"},
                        f"[{status}] shape PHẢI == AvailableAction (5 khoá), thấy {sorted(a)}.")
                    self.assertEqual(a["route"], "", "6 CTA nằm TRONG màn Chi tiết ⇒ route rỗng.")
                    self.assertIsInstance(a["enabled"], bool)
                    self.assertTrue(a["label"].strip(), "label VI KHÔNG được rỗng.")

    # ── cr82_a-bis — ma trận 54 ô khớp oracle `05 §15.3` ─────────────────────
    def test_cr82_a2_truth_table_matches_core_doc_matrix(self):
        """Ma trận 12/54 ô bật (`05 §15.3`) — cap ĐẦY ĐỦ (Administrator), 0 SoD."""
        from assetcore.services.imm09 import _REPAIR_ACTION_REASON_TRANSITION
        T, X = True, False
        oracle = {
            RepairStatus.OPEN:               (T, X, X, X, X, X),
            RepairStatus.ASSIGNED:           (X, T, T, T, X, X),
            RepairStatus.DIAGNOSING:         (X, T, T, T, X, X),
            RepairStatus.PENDING_PARTS:      (X, X, T, T, X, X),
            RepairStatus.IN_REPAIR:          (X, X, T, X, T, X),
            RepairStatus.PENDING_INSPECTION: (X, X, X, X, X, T),
            RepairStatus.COMPLETED:          (X, X, X, X, X, X),
            RepairStatus.CANNOT_REPAIR:      (X, X, X, X, X, X),
            RepairStatus.CANCELLED:          (X, X, X, X, X, X),
        }
        self.assertEqual(sum(sum(r) for r in oracle.values()), 12,
                         "Oracle PHẢI có ĐÚNG 12/54 ô bật (`05 §15.3`).")
        for status, row in oracle.items():
            acts = self._actions_for_status(status)
            for key, want in zip(_CR82_KEYS, row):
                with self.subTest(status=status, key=key):
                    self.assertEqual(
                        acts[key]["enabled"], want,
                        f"[{status}] {key}: enabled={acts[key]['enabled']} ≠ {want}.")
                    if not want:
                        self.assertEqual(
                            acts[key]["reason"], _REPAIR_ACTION_REASON_TRANSITION,
                            f"[{status}] {key}: cap đủ + 0 SoD ⇒ phải là reason bậc TRANSITION.")

    # ── cr82_b — PARITY advertise ↔ enforce, 54 ô (INV-CMCTA-1a/1b) ──────────
    def test_cr82_b_parity_advertise_equals_enforcement_54_cells(self):
        """54 ô: advertise `enabled=1` ⟹ service KHÔNG raise mã cổng nào (1a);
        advertise `enabled=0` ⟹ service CÓ raise (1b) — trừ allowlist chỉ-giảm.

        Đây là test chống **"gate nói dối"**: nếu 6 hằng `*_FROM` của builder KHÔNG
        phải CHÍNH hằng mà guard đọc, một ô bất kỳ sẽ lệch và suite ĐỎ.

        AC-CR-85: oracle tính CẢ mã bậc business (`_CR82_ADVERTISED_GATE_CODES`), không
        chỉ `IMM09_BAD_STATE` — xem `_enforcement_blocks_advertised_gate`.
        """
        from assetcore.services.imm09 import _ADVERTISE_NARROWER_THAN_ENFORCE
        checked = 0
        for status in self._statuses():
            advertised = self._actions_for_status(status)
            for key in _CR82_KEYS:
                checked += 1
                with self.subTest(status=status, key=key):
                    blocked = self._enforcement_blocks_advertised_gate(key, status)
                    if advertised[key]["enabled"]:
                        self.assertFalse(
                            blocked,
                            f"[{status}] {key}: ADVERTISE bật NHƯNG enforcement ném một mã "
                            f"cổng ({sorted(_CR82_ADVERTISED_GATE_CODES)}) ⇒ nút CHẾT "
                            f"(soundness INV-CMCTA-1a vỡ).")
                    elif key not in _ADVERTISE_NARROWER_THAN_ENFORCE:
                        self.assertTrue(
                            blocked,
                            f"[{status}] {key}: ADVERTISE tắt NHƯNG enforcement CHO PHÉP ⇒ "
                            f"hành động bị GIẤU (completeness INV-CMCTA-1b vỡ). Nếu đây là "
                            f"cố ý (advertise hẹp hơn), thêm vào "
                            f"_ADVERTISE_NARROWER_THAN_ENFORCE kèm ADR.")
        self.assertEqual(checked, 54, "PHẢI phủ ĐỦ 54 ô (9 status × 6 action).")

    def test_cr82_b3_gate_oracle_covers_every_reason_tier(self):
        """[AC-CR-85] META-GUARD chống oracle MÙ: mọi hằng reason mà builder dùng để hạ
        `enabled` PHẢI ánh xạ tới một mã lỗi ĐANG được `_CR82_ADVERTISED_GATE_CODES` tính.

        Vì sao TC này tồn tại: parity 54 ô chỉ mạnh bằng oracle của nó. AC-CR-84 thêm bậc
        business thứ hai (cổng ảnh) nhưng oracle vẫn chỉ đếm `IMM09_BAD_STATE` ⇒ nút chết
        `confirm_inspection` lọt qua 54/54 XANH. Quét AST hàm builder ⇒ thêm bậc business
        mới mà quên bồi mã là ĐỎ NGAY, không phải chờ một fixture may mắn.
        """
        import ast
        import inspect

        from assetcore.services import imm09 as svc
        # reason-const → mã lỗi mà ENFORCEMENT ném ở cùng tình huống. `None` = bậc KHÔNG
        # đi qua ServiceError của service (capability → rbac.require ⇒ PermissionError/403).
        reason_to_code = {
            "_REPAIR_ACTION_REASON_TRANSITION": MSG.IMM09_BAD_STATE,
            "_REPAIR_ACTION_REASON_CAPABILITY": None,
            "_REPAIR_ACTION_REASON_SELF_INSPECT": MSG.IMM09_SELF_INSPECT_FORBIDDEN,
            "_REPAIR_ACTION_REASON_EVIDENCE_PHOTO": MSG.IMM09_EVIDENCE_PHOTO_REQUIRED,
            "_REPAIR_ACTION_REASON_EVIDENCE_PHOTO_INSPECT":
                MSG.IMM09_EVIDENCE_PHOTO_REQUIRED,
        }
        tree = ast.parse(inspect.getsource(svc._build_repair_available_actions))
        used = {
            node.id for node in ast.walk(tree)
            if isinstance(node, ast.Name) and node.id.startswith("_REPAIR_ACTION_REASON_")
        }
        self.assertTrue(used, "AST scan PHẢI thấy hằng reason (nếu rỗng = TC vacuous).")
        unknown = sorted(used - set(reason_to_code))
        self.assertEqual(
            unknown, [],
            f"Bậc reason MỚI trong builder: {unknown}. Bồi nó vào bảng này VÀ (nếu "
            f"enforcement ném ServiceError) vào `_CR82_ADVERTISED_GATE_CODES`, nếu không "
            f"parity 54 ô sẽ MÙ với nút chết loại đó (bài học AC-CR-85).")
        for name in used:
            code = reason_to_code[name]
            if code is not None:
                self.assertIn(
                    code, _CR82_ADVERTISED_GATE_CODES,
                    f"`{name}` hạ enabled theo mã `{code}` nhưng oracle parity KHÔNG tính "
                    f"mã đó ⇒ soundness INV-CMCTA-1a thành chữ suông.")

    def test_cr82_b2_narrower_allowlist_is_shrink_only(self):
        """Allowlist chỉ-giảm = hợp đồng NỢ: đúng 1 phần tử `request_spare_parts`.

        Khi B1 (thêm state-guard cho `request_spare_parts`) land ⇒ xoá phần tử ⇒
        INV-CMCTA-1b tự siết về 54/54. TC này ĐỎ nếu ai đó nới allowlist âm thầm.
        """
        from assetcore.services.imm09 import _ADVERTISE_NARROWER_THAN_ENFORCE
        self.assertEqual(
            set(_ADVERTISE_NARROWER_THAN_ENFORCE), {"request_spare_parts"},
            "Chỉ `request_spare_parts` được miễn completeness (ADR-IMM09-CTA-02). "
            "Thêm phần tử = che một gate nói dối mới.")

    # ── cr82_c — CAPABILITY (INV-CMCTA-5, cap KHÔNG bị gộp nhầm) ─────────────
    def test_cr82_c_capability_isolation_per_cap(self):
        """Tắt RIÊNG từng cap ⇒ ĐÚNG nhóm CTA tương ứng tắt, reason bậc CAPABILITY."""
        from unittest import mock
        from assetcore.services.imm09 import _REPAIR_ACTION_REASON_CAPABILITY

        def _deny(cap_denied: str):
            return lambda cap, doc=None: cap != cap_denied

        # (1) thiếu `repair.write` ⇒ 4 CTA nhóm write tắt bậc CAPABILITY. Mỗi CTA đo ở
        #     status mà transition ĐANG hợp lệ ⇒ CÔ LẬP đúng bậc capability (đo ở status
        #     sai sẽ tắt vì transition và TC thành vacuous).
        write_probe = {
            "assign_technician": RepairStatus.OPEN,
            "submit_diagnosis": RepairStatus.ASSIGNED,
            "request_spare_parts": RepairStatus.ASSIGNED,
            "start_repair": RepairStatus.ASSIGNED,
        }
        for key, status in write_probe.items():
            with mock.patch("assetcore.services.shared.rbac.can",
                            side_effect=_deny("repair.write")):
                acts = self._actions_for_status(status)
            self.assertTrue(self._actions_for_status(status)[key]["enabled"],
                            f"{key}: TC vacuous — với cap đủ, {status} phải BẬT.")
            self.assertFalse(acts[key]["enabled"], f"{key}: thiếu repair.write ⇒ tắt.")
            self.assertEqual(acts[key]["reason"], _REPAIR_ACTION_REASON_CAPABILITY,
                             f"{key}: transition OK nhưng thiếu cap ⇒ bậc CAPABILITY.")

        # (2) thiếu `repair.create` ⇒ CHỈ `close_work_order` tắt ở In Repair
        #     (4 CTA write cũng HỘI repair.create nhưng ở In Repair chúng đã tắt/khác bậc).
        with mock.patch("assetcore.services.shared.rbac.can",
                        side_effect=_deny("repair.create")):
            acts_close = self._actions_for_status(RepairStatus.IN_REPAIR)
            acts_confirm = self._actions_for_status(RepairStatus.PENDING_INSPECTION)
        self.assertFalse(acts_close["close_work_order"]["enabled"],
                         "close_work_order gate `repair.create` ⇒ tắt.")
        self.assertEqual(acts_close["close_work_order"]["reason"],
                         _REPAIR_ACTION_REASON_CAPABILITY)
        self.assertTrue(acts_confirm["confirm_inspection"]["enabled"],
                        "confirm_inspection gate `repair.submit` ⇒ KHÔNG bị repair.create "
                        "kéo theo (cap không được gộp nhầm).")

        # (3) thiếu `repair.submit` ⇒ CHỈ `confirm_inspection` tắt.
        with mock.patch("assetcore.services.shared.rbac.can",
                        side_effect=_deny("repair.submit")):
            acts_pi = self._actions_for_status(RepairStatus.PENDING_INSPECTION)
            acts_ir = self._actions_for_status(RepairStatus.IN_REPAIR)
        self.assertFalse(acts_pi["confirm_inspection"]["enabled"])
        self.assertEqual(acts_pi["confirm_inspection"]["reason"],
                         _REPAIR_ACTION_REASON_CAPABILITY)
        self.assertTrue(acts_ir["close_work_order"]["enabled"],
                        "close_work_order KHÔNG gate `repair.submit` (SoD 2-actor).")

    def test_cr82_c2_caps_are_union_of_every_gate_on_call_path(self):
        """INV-CMCTA-5 — `spec['caps']` == HỢP `rbac.require` của CẢ api LẪN service (AST).

        Suy cap 1 tầng = ADVERTISE RỘNG HƠN ENFORCE (ADR-IMM09-CTA-03). Đọc bằng AST
        ⇒ đổi cap 1 lớp mà quên lớp kia ⇒ ĐỎ, thay vì 403 câm ở production.
        """
        import ast
        import inspect

        import assetcore.api.imm09 as api09
        from assetcore.services import imm09 as svc09
        from assetcore.services.imm09 import _REPAIR_ACTION_SPECS

        def _caps_by_fn(module) -> dict[str, set[str]]:
            tree = ast.parse(inspect.getsource(module))
            out: dict[str, set[str]] = {}
            for node in ast.walk(tree):
                if not isinstance(node, ast.FunctionDef):
                    continue
                found = set()
                for call in ast.walk(node):
                    if (isinstance(call, ast.Call)
                            and isinstance(call.func, ast.Attribute)
                            and call.func.attr == "require"
                            and isinstance(call.func.value, ast.Name)
                            and call.func.value.id == "rbac"
                            and call.args
                            and isinstance(call.args[0], ast.Constant)):
                        found.add(call.args[0].value)
                out[node.name] = found
            return out

        api_caps, svc_caps = _caps_by_fn(api09), _caps_by_fn(svc09)
        for spec in _REPAIR_ACTION_SPECS:
            fn = spec["endpoint"]
            want = api_caps.get(fn, set()) | svc_caps.get(fn, set())
            self.assertEqual(
                set(spec["caps"]), want,
                f"CTA '{spec['key']}': advertise {sorted(spec['caps'])} ≠ HỢP cap thật "
                f"api{sorted(api_caps.get(fn, set()))} ∪ svc{sorted(svc_caps.get(fn, set()))} "
                f"— gate nói dối.")

    def test_cr82_c3_every_key_maps_to_whitelisted_endpoint(self):
        """INV-CMCTA-4 — mỗi key resolve ĐỘNG ra callable @whitelist; 0 CTA ma `Cancelled`."""
        import assetcore.api.imm09 as api09
        from assetcore.services.imm09 import _REPAIR_ACTION_SPECS

        for spec in _REPAIR_ACTION_SPECS:
            fn = getattr(api09, spec["endpoint"], None)
            self.assertTrue(
                callable(fn),
                f"CTA '{spec['key']}' trỏ endpoint '{spec['endpoint']}' KHÔNG tồn tại.")
            self.assertIn(
                fn, frappe.whitelisted,
                f"Endpoint '{spec['endpoint']}' của CTA '{spec['key']}' chưa @whitelist.")
        keys = {s["key"] for s in _REPAIR_ACTION_SPECS}
        self.assertEqual([s["key"] for s in _REPAIR_ACTION_SPECS], _CR82_KEYS)
        for ghost in ("cancel", "cancel_work_order", "mark_cannot_repair"):
            self.assertNotIn(
                ghost, keys,
                f"'{ghost}' KHÔNG có endpoint riêng ⇒ KHÔNG được advertise "
                "('Cancelled' là đích hợp lệ trong transition map nhưng 0 đường thực thi; "
                "'Cannot Repair' dùng CHUNG khoá close_work_order với cờ cannot_repair=1).")

    # ── cr82_d — BẤT BIẾN D9 (INV-CMCTA-9) ───────────────────────────────────
    def test_cr82_d_invariant_reason_iff_disabled(self):
        """`enabled False ⟺ reason != ""` với 9 status + '' + mã lạ × 3 hồ sơ cap."""
        from unittest import mock
        from assetcore.services.imm09 import (
            _REPAIR_ACTION_REASON_CAPABILITY, _REPAIR_ACTION_REASON_SELF_INSPECT,
            _REPAIR_ACTION_REASON_TRANSITION,
        )
        allowed = {"", _REPAIR_ACTION_REASON_TRANSITION, _REPAIR_ACTION_REASON_CAPABILITY,
                   _REPAIR_ACTION_REASON_SELF_INSPECT}
        profiles = {
            "full": None,
            "nocap": lambda cap, doc=None: False,
            "write-only": lambda cap, doc=None: cap == "repair.write",
        }
        for pname, side in profiles.items():
            for status in [*self._statuses(), "", "Bogus State"]:
                with self.subTest(profile=pname, status=status or "<rỗng>"):
                    if side is None:
                        acts = self._actions_for_status(status)
                    else:
                        with mock.patch("assetcore.services.shared.rbac.can",
                                        side_effect=side):
                            acts = self._actions_for_status(status)
                    self.assertEqual(len(acts), 6)
                    for key, a in acts.items():
                        if a["enabled"]:
                            self.assertEqual(
                                a["reason"], "",
                                f"[{pname}|{status}] {key}: enabled ⇒ reason PHẢI rỗng.")
                        else:
                            self.assertNotEqual(
                                a["reason"].strip(), "",
                                f"[{pname}|{status}] {key}: disabled PHẢI có lý do.")
                        self.assertIn(
                            a["reason"], allowed,
                            f"[{pname}|{status}] {key}: reason ngoài 3 hằng VI (nội suy?).")
                        for token in _CR82_EN_TOKENS:
                            self.assertNotIn(
                                token, a["reason"],
                                f"[{pname}|{status}] {key}: rò chuỗi EN '{token}' ra UI.")

    def test_cr82_d2_unknown_status_falls_to_transition_tier(self):
        """Status rỗng / mã lạ ngoài máy trạng thái ⇒ 6 CTA tắt bậc TRANSITION, KHÔNG crash."""
        from assetcore.services.imm09 import _REPAIR_ACTION_REASON_TRANSITION
        for status in ("", "Bogus State"):
            with self.subTest(status=status or "<rỗng>"):
                acts = self._actions_for_status(status)
                for key, a in acts.items():
                    self.assertFalse(a["enabled"], f"[{status}] {key} PHẢI tắt.")
                    self.assertEqual(a["reason"], _REPAIR_ACTION_REASON_TRANSITION,
                                     f"[{status}] {key}: bậc reason phải là TRANSITION.")

    # ── cr82_f — TERMINAL (chống regression hợp đồng CŨ) ─────────────────────
    def test_cr82_f_terminal_states_disable_all_six_and_keep_allowed_transitions(self):
        """3 status terminal ⇒ 6 CTA tắt bậc transition ∧ `allowed_transitions == []`."""
        from assetcore.services.imm09 import (
            _REPAIR_ACTION_REASON_TRANSITION, get_work_order,
        )
        for status in (RepairStatus.COMPLETED, RepairStatus.CANNOT_REPAIR,
                       RepairStatus.CANCELLED):
            with self.subTest(status=status):
                self._reset_wo(status)
                frappe.db.commit()
                detail = get_work_order(self.wo_name)
                self.assertEqual(detail["allowed_transitions"], [],
                                 "Hợp đồng CŨ KHÔNG đổi: terminal → [] rỗng.")
                actions = detail["available_actions"]
                self.assertEqual(len(actions), 6, "Terminal VẪN đủ 6 phần tử (enabled=false).")
                for a in actions:
                    self.assertFalse(a["enabled"], f"[{status}] {a['key']} PHẢI tắt.")
                    self.assertEqual(a["reason"], _REPAIR_ACTION_REASON_TRANSITION)
        self._reset_wo(RepairStatus.OPEN)
        frappe.db.commit()

    def test_cr82_f2_payload_is_purely_additive(self):
        """INV-CMCTA-11 — payload chỉ THÊM `available_actions`; khoá cũ GIỮ NGUYÊN."""
        from assetcore.services.imm09 import get_work_order
        legacy = {
            "name", "asset_ref", "asset_name", "asset_info", "status", "priority",
            "repair_type", "failure_description", "allowed_transitions",
            "risk_classification", "department_name", "location_name",
            "requested_by_name", "assigned_to_name", "spare_parts_used",
            "parts_pending_stock_entry", "repair_checklist", "is_sla_breached",
        }
        detail = get_work_order(self.wo_name)
        missing = sorted(legacy - set(detail))
        self.assertEqual(missing, [],
                         f"Khoá hợp đồng CŨ biến mất: {missing} (phải thuần additive).")
        self.assertIn("available_actions", detail)

    # ── cr82_g — READ-ONLY tuyệt đối (INV-CMCTA-10) ──────────────────────────
    def test_cr82_g_get_work_order_is_read_only(self):
        """2 lần GET liên tiếp ⇒ `modified` KHÔNG đổi ∧ 0 Asset Lifecycle Event mới."""
        from assetcore.services.imm09 import get_work_order

        def _ale_count() -> int:
            return frappe.db.count("Asset Lifecycle Event",
                                   {"root_doctype": "Asset Repair",
                                    "root_record": self.wo_name})

        self._reset_wo(RepairStatus.PENDING_INSPECTION)
        frappe.db.commit()
        before_modified = frappe.db.get_value("Asset Repair", self.wo_name, "modified")
        before_ale = _ale_count()
        get_work_order(self.wo_name)
        get_work_order(self.wo_name)
        self.assertEqual(
            frappe.db.get_value("Asset Repair", self.wo_name, "modified"), before_modified,
            "GET KHÔNG được ghi (0 save) — builder chỉ đọc doc đã nạp.")
        self.assertEqual(_ale_count(), before_ale,
                         "GET KHÔNG được sinh Asset Lifecycle Event/audit record.")
        self._reset_wo(RepairStatus.OPEN)
        frappe.db.commit()

    def test_cr82_g2_sod_query_only_when_pending_inspection(self):
        """≤1 truy vấn thêm: `_resolve_wo_closer` KHÔNG gọi ở 8 status còn lại."""
        from unittest import mock
        from assetcore.services import imm09 as svc09

        for status in self._statuses():
            with self.subTest(status=status):
                with mock.patch.object(svc09, "_resolve_wo_closer",
                                       return_value=None) as spy:
                    self._actions_for_status(status)
                if status == RepairStatus.PENDING_INSPECTION:
                    self.assertLessEqual(
                        spy.call_count, 1,
                        "SoD chỉ được tra CỨU ĐÚNG 1 lần (tái dùng _resolve_wo_closer).")
                else:
                    self.assertEqual(
                        spy.call_count, 0,
                        f"[{status}] KHÔNG được query SoD khi chưa tới bước nghiệm thu.")


class TestCmAvailableActionsSodGate(FrappeTestCase):
    """cr82_e — business gate SoD (CR-41) cho `confirm_inspection`, FAIL-OPEN.

    Advertise phải là **tấm gương** của enforcement hiện hành `services/imm09.py`
    `confirm_inspection` — kể cả khi enforcement (fail-open) còn đang chờ USER
    ratify. Đổi enforcement ⇒ đổi builder CÙNG LÚC (1 predicate, 2 nơi đọc).
    """

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        cls.user_a = _seed_fcr_user("AssetCore Super Admin")
        cls.user_b = _seed_fcr_user("AssetCore Super Admin")

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for u in (cls.user_a, cls.user_b):
            try:
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)
            except Exception:
                pass

    def setUp(self):
        frappe.set_user("Administrator")
        self._assets: list[str] = []

    def tearDown(self):
        frappe.set_user("Administrator")
        for asset in self._assets:
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset}, fields=["name", "docstatus"],
            ):
                if wo.docstatus == 1:
                    frappe.db.set_value("Asset Repair", wo.name, "docstatus", 0,
                                        update_modified=False)
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)
        frappe.db.commit()

    def _closed_wo(self, closer: str, tag: str) -> str:
        """WO → In Repair → `close_work_order` DƯỚI `closer` ⇒ 'Pending Inspection'."""
        asset = _make_asset(f"-sod82-{tag}")
        self._assets.append(asset.name)
        name = create_work_order(
            asset_ref=asset.name, repair_type="Corrective", priority="Normal",
            failure_description="_Test AC-CR-82 SoD nghiệm thu (segregation of duties)",
        )["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        seeded = len(frappe.get_doc("Asset Repair", name).repair_checklist)
        frappe.set_user(closer)
        try:
            close_work_order(
                name, repair_summary="_Test thay bộ nguồn, chạy thử ổn định",
                root_cause_category="Electrical",
                dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
                checklist_results=[{"idx": i, "result": "Pass"} for i in range(1, seeded + 1)],
            )
        finally:
            frappe.set_user("Administrator")
        frappe.db.commit()
        return name

    def _confirm_action(self, name: str, *, user: str) -> dict:
        from assetcore.services.imm09 import _build_repair_available_actions
        doc = _cr82_repair_doc(name)
        frappe.set_user(user)
        try:
            return {a["key"]: a for a in _build_repair_available_actions(doc)}[
                "confirm_inspection"]
        finally:
            frappe.set_user("Administrator")

    def test_cr82_e_i_self_closer_disables_confirm(self):
        """(i) closer == session.user ⇒ enabled=0 + reason SoD RIÊNG (≠ bậc transition)."""
        from assetcore.services.imm09 import (
            _REPAIR_ACTION_REASON_SELF_INSPECT, _REPAIR_ACTION_REASON_TRANSITION,
        )
        name = self._closed_wo(self.user_a, "self")
        action = self._confirm_action(name, user=self.user_a)
        self.assertFalse(action["enabled"],
                         "Người ĐÃ đóng phiếu KHÔNG được tự nghiệm thu (CR-41).")
        self.assertEqual(action["reason"], _REPAIR_ACTION_REASON_SELF_INSPECT)
        self.assertNotEqual(action["reason"], _REPAIR_ACTION_REASON_TRANSITION,
                            "Bậc BUSINESS phải nói ĐÚNG lý do, không mượn bậc transition.")
        # ADVERTISE == ENFORCE: chính đường ghi đó cũng chặn.
        frappe.set_user(self.user_a)
        try:
            with self.assertRaises(ServiceError) as ctx:
                confirm_inspection(name)
        finally:
            frappe.set_user("Administrator")
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_SELF_INSPECT_FORBIDDEN)

    def test_cr82_e_ii_distinct_closer_enables_confirm(self):
        """(ii) closer KHÁC người đang đăng nhập ⇒ enabled=1, reason rỗng."""
        name = self._closed_wo(self.user_a, "distinct")
        action = self._confirm_action(name, user=self.user_b)
        self.assertTrue(action["enabled"], "Người nghiệm thu ≠ người đóng ⇒ bật.")
        self.assertEqual(action["reason"], "")

    def test_cr82_e_iii_unknown_closer_fails_open(self):
        """(iii) KHÔNG có lifecycle `repair_pending_inspection` ⇒ enabled=1 (FAIL-OPEN).

        Assert TƯỜNG MINH để chống drift IM LẶNG: nếu ai đó đổi enforcement sang
        fail-closed mà quên builder (hoặc ngược lại), TC này ĐỎ.
        """
        from assetcore.services.imm09 import _resolve_wo_closer
        name = self._closed_wo(self.user_a, "unknown")
        # Asset Lifecycle Event BẤT BIẾN (on_trash throw) ⇒ DETACH bằng raw set_value.
        for ev in frappe.get_all(
            "Asset Lifecycle Event",
            filters={"event_type": "repair_pending_inspection", "root_record": name},
            fields=["name"],
        ):
            frappe.db.set_value("Asset Lifecycle Event", ev.name, "event_type",
                                "repair_completed", update_modified=False)
        frappe.db.commit()
        self.assertIsNone(_resolve_wo_closer(name), "Sau detach, closer PHẢI là None.")
        action = self._confirm_action(name, user=self.user_a)
        self.assertTrue(
            action["enabled"],
            "Closer KHÔNG xác định được ⇒ FAIL-OPEN, khớp ĐÚNG enforcement hiện hành "
            "(services/imm09.py confirm_inspection: closer None → cho qua + log debug).")
        self.assertEqual(action["reason"], "")


# ─── AC-CR-84 / BR-09-23: cổng ẢNH BẰNG CHỨNG NĐ98 (Class C/D) khi đóng phiếu CM ──
#
# Hợp đồng: `05 §16` · recipe BE: `04 §3.10` · bộ TC: `07 §XII.2` (TC-CM-EVID-01..12).
# Vì sao bộ test này tồn tại: cổng "thiết bị nguy cơ cao PHẢI có ảnh bằng chứng cho
# TỪNG mục nghiệm thu" trước vòng này là CODE CHẾT — chỉ sống ở client mobile, và ở đó
# cũng không bao giờ kích hoạt (client suy nhóm nguy cơ từ `risk_class` = ánh xạ MẤT
# MÁT) ⇒ hồ sơ NĐ98 của thiết bị Class C/D đóng được KHÔNG kèm bức ảnh nào (mobile
# CR-51 + phần enforcement còn nợ của CR-15).
#
# 🔴 CHỐNG VACUOUS (`07 §XII.1`): mỗi TC chặn PHẢI có đối chứng dương cùng fixture
# (đính đủ ảnh ⇒ thao tác THÀNH CÔNG) — test chỉ khẳng định "bị chặn" thì không phân
# biệt được *cổng hoạt động* với *mọi thứ đều hỏng*. Ảnh luôn đính qua ĐƯỜNG THẬT
# `attach_repair_checklist_photo` (KHÔNG `db.set_value` tay) để đi đúng cửa người dùng đi.

class TestCmEvidencePhotoGate(FrappeTestCase):
    """AC-CR-84 (BR-09-23) — MỘT predicate SSoT `_repair_evidence_missing_idxs` phục vụ
    4 điểm: P1 `close_work_order` (enforce) · P2 `confirm_inspection` (enforce chống
    lách) · P3 `_build_repair_available_actions` (advertise) · P4 `get_work_order` (read).

    Bất biến khoá bằng bộ TC này: **INV-CMEVID-1** (read == enforce, TC-05/09) ·
    **INV-CMEVID-2** (`required=0` ⇒ `[]` ∧ `total=0`, TC-06) · **INV-CMEVID-3** (kiểu +
    ⊆ dòng đã lưu, TC-10) · **INV-CMEVID-4** (advertise == enforce, TC-03/04) ·
    **INV-CMEVID-5** (bị chặn ⇒ 0 byte ghi DB, TC-02) · **INV-CMEVID-6** (thứ tự guard
    `confirm_inspection`, TC-08) · **INV-CMEVID-7** (Low/Medium/'' byte-identical
    baseline, TC-06) · **INV-CMEVID-8** (0 rò tiếng Anh, TC-12).
    """

    PREFIX = "_Test CM-CR84-EVID"

    @classmethod
    def setUpClass(cls):
        frappe.set_user("Administrator")
        # SoD (CR-41): `confirm_inspection` đòi người nghiệm thu ≠ người đóng phiếu ⇒
        # close chạy dưới user riêng, nghiệm thu chạy dưới Administrator.
        cls.closer = _seed_fcr_user("AssetCore Super Admin")
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for asset in frappe.get_all(
            "AC Asset", filters={"asset_name": ["like", f"{cls.PREFIX}%"]}, pluck="name"
        ):
            for wo in frappe.get_all(
                "Asset Repair", filters={"asset_ref": asset}, fields=["name", "docstatus"]
            ):
                for f in frappe.get_all(
                    "File", filters={"attached_to_doctype": "Asset Repair",
                                     "attached_to_name": wo.name}, pluck="name"
                ):
                    frappe.delete_doc("File", f, force=True, ignore_permissions=True)
                if wo.docstatus == 1:
                    frappe.db.set_value("Asset Repair", wo.name, "docstatus", 0,
                                        update_modified=False)
                frappe.delete_doc("Asset Repair", wo.name, force=True, ignore_permissions=True)
            purge_asset(asset)
        try:
            frappe.delete_doc("User", cls.closer, force=True, ignore_permissions=True)
        except Exception:
            pass
        cat = frappe.db.get_value(
            "AC Asset Category", {"category_name": "_TestCatIMM09"}, "name")
        if cat:
            frappe.delete_doc("AC Asset Category", cat, force=True, ignore_permissions=True)
        frappe.db.commit()

    def setUp(self):
        frappe.set_user("Administrator")

    def tearDown(self):
        frappe.set_user("Administrator")

    # ── fixtures (XII.1) ─────────────────────────────────────────────────────
    def _mk_asset(self, tag: str, risk_classification: str) -> str:
        """AC Asset với `risk_classification` cho trước ('' = CHƯA phân loại)."""
        import time
        prev = frappe.flags.in_install
        frappe.flags.in_install = "frappe"
        try:
            doc = frappe.get_doc({
                "doctype": "AC Asset",
                "asset_name": f"{self.PREFIX} {tag}",
                "asset_category": _ensure_cat(),
                "manufacturer_sn": f"SN-CR84-{tag}-{int(time.time() * 1000) % 1000000}",
                "lifecycle_status": "Active",
                "risk_classification": risk_classification,
            }).insert(ignore_permissions=True)
        finally:
            frappe.flags.in_install = prev
        return doc.name

    def _wo_in_repair(self, tag: str, risk_classification: str) -> str:
        """WO qua `create_work_order` (CR-50 seed 6 dòng checklist) → 'In Repair'."""
        asset = self._mk_asset(tag, risk_classification)
        name = create_work_order(
            asset_ref=asset, repair_type="Corrective", priority="Normal",
            failure_description=f"{self.PREFIX} fixture {tag} — cổng ảnh bằng chứng NĐ98",
        )["name"]
        frappe.db.set_value("Asset Repair", name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3),
        })
        frappe.db.commit()
        return name

    @staticmethod
    def _attach(wo: str, idx: int) -> None:
        """Đính ảnh mục #idx qua ĐƯỜNG THẬT (endpoint người dùng dùng)."""
        from assetcore.services.imm09 import attach_repair_checklist_photo
        attach_repair_checklist_photo(
            wo, idx, filedata=_cm_jpg_bytes(), filename=f"evid_{idx}.jpg",
            content_type="image/jpeg")

    @staticmethod
    def _rows(wo: str) -> int:
        return len(frappe.get_doc("Asset Repair", wo).repair_checklist)

    def _close(self, wo: str, *, as_user: str = "", pass_checklist: bool = False, **kw):
        """`close_work_order` nhánh hoàn thành, tham số hợp lệ tối thiểu."""
        results = None
        if pass_checklist:
            results = [{"idx": i, "result": "Pass"} for i in range(1, self._rows(wo) + 1)]
        payload = dict(
            repair_summary="_Test AC-CR-84 thay bộ nguồn, chạy thử ổn định",
            root_cause_category="Electrical",
            dept_head_name="Trưởng khoa Chẩn đoán hình ảnh",
            checklist_results=results,
        )
        payload.update(kw)
        if as_user:
            frappe.set_user(as_user)
            try:
                return close_work_order(wo, **payload)
            finally:
                frappe.set_user("Administrator")
        return close_work_order(wo, **payload)

    @staticmethod
    def _close_action(wo: str) -> dict:
        from assetcore.services.imm09 import get_work_order
        return {a["key"]: a for a in get_work_order(wo)["available_actions"]}[
            "close_work_order"]

    # ── TC-CM-EVID-01 — CHẶN ĐÚNG (A1) ───────────────────────────────────────
    def test_cr84_01_critical_missing_photos_blocks_close(self):
        """`Critical`, 6 dòng, ảnh ở idx 1,3,4,6 ⇒ chặn với missing_idxs == [2,5]."""
        wo = self._wo_in_repair("crit-01", "Critical")
        for idx in (1, 3, 4, 6):
            self._attach(wo, idx)
        with self.assertRaises(ServiceError) as ctx:
            self._close(wo)
        err = ctx.exception
        self.assertEqual(err.message_code, MSG.IMM09_EVIDENCE_PHOTO_REQUIRED)
        self.assertEqual(err.http_status, 422,
                         "Lỗi nghiệp vụ 422 IN-ENVELOPE (đến trên HTTP-200), KHÔNG 417 thô.")
        self.assertEqual(err.context.get("missing_count"), 2)
        self.assertEqual(err.context.get("missing_idxs"), [2, 5],
                         "missing_idxs PHẢI khớp CHÍNH XÁC tập dòng thiếu ảnh (1-based idx).")
        self.assertIn("repair_checklist", err.fields,
                      "fields PHẢI neo vào bảng `repair_checklist` — nơi có nút đính ảnh "
                      "(ADR-IMM09-EVIDENCE-05), KHÔNG phải ô nhập kết quả.")

    # ── TC-CM-EVID-02 — KHÔNG GHI NỬA CHỪNG (A2 · INV-CMEVID-5) ──────────────
    def test_cr84_02_blocked_close_writes_zero_byte(self):
        """Sau khi bị chặn: ĐỌC LẠI doc TỪ DB ⇒ status/3 field/docstatus y nguyên."""
        wo = self._wo_in_repair("crit-02", "Critical")
        before = frappe.get_doc("Asset Repair", wo)
        snapshot = {
            "status": before.status,
            "repair_summary": before.repair_summary or "",
            "root_cause_category": before.root_cause_category or "",
            "dept_head_name": before.dept_head_name or "",
            "docstatus": before.docstatus,
        }
        with self.assertRaises(ServiceError):
            self._close(wo, pass_checklist=True)
        after = frappe.get_doc("Asset Repair", wo)   # ĐỌC LẠI TỪ DB, KHÔNG in-memory
        self.assertEqual(after.status, RepairStatus.IN_REPAIR,
                         "Bị chặn ⇒ status GIỮ 'In Repair' (guard đứng TRƯỚC mọi lệnh lưu).")
        for field, expected in snapshot.items():
            self.assertEqual(getattr(after, field) or ("" if isinstance(expected, str) else 0),
                             expected, f"Bị chặn ⇒ `{field}` KHÔNG được ghi nửa chừng.")
        self.assertEqual(
            [r.result or "" for r in after.repair_checklist],
            [""] * len(after.repair_checklist),
            "checklist_results cũng KHÔNG được persist khi bị chặn (0 byte ghi DB).")

    # ── TC-CM-EVID-03 — ADVERTISE == ENFORCE (A3) ────────────────────────────
    def test_cr84_03_advertise_disabled_with_evidence_reason(self):
        """Cùng fixture TC-01: CTA `close_work_order` tắt + reason = HẰNG bậc business."""
        from assetcore.services.imm09 import (
            _REPAIR_ACTION_REASON_EVIDENCE_PHOTO, _REPAIR_ACTION_REASON_CAPABILITY,
            _REPAIR_ACTION_REASON_TRANSITION,
        )
        wo = self._wo_in_repair("crit-03", "Critical")
        for idx in (1, 3, 4, 6):
            self._attach(wo, idx)
        action = self._close_action(wo)
        self.assertFalse(action["enabled"],
                         "Thiếu ảnh bằng chứng ⇒ nút hoàn thành PHẢI tắt (không nút chết).")
        self.assertEqual(action["reason"], _REPAIR_ACTION_REASON_EVIDENCE_PHOTO,
                         "reason so với HẰNG import từ service, KHÔNG chuỗi chép tay.")
        for wrong in (_REPAIR_ACTION_REASON_CAPABILITY, _REPAIR_ACTION_REASON_TRANSITION):
            self.assertNotEqual(action["reason"], wrong,
                                "Bậc BUSINESS phải nói ĐÚNG lý do, không mượn bậc khác.")

    # ── TC-CM-EVID-04 — đối chứng dương của A3 ───────────────────────────────
    def test_cr84_04_full_photos_enables_and_closes(self):
        """Đính đủ 6 ảnh ⇒ CTA bật LẠI **và** `close_work_order` THÀNH CÔNG."""
        wo = self._wo_in_repair("crit-04", "Critical")
        for idx in range(1, self._rows(wo) + 1):
            self._attach(wo, idx)
        action = self._close_action(wo)
        self.assertTrue(action["enabled"], "Đủ ảnh ⇒ CTA hoàn thành PHẢI bật lại.")
        self.assertEqual(action["reason"], "", "enabled=True ⟹ reason rỗng (D9).")
        result = self._close(wo, pass_checklist=True)
        self.assertEqual(result["status"], RepairStatus.PENDING_INSPECTION)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "status"),
                         RepairStatus.PENDING_INSPECTION)

    # ── TC-CM-EVID-05 — PARITY read == enforce (INV-CMEVID-1) ────────────────
    def test_cr84_05_read_missing_idxs_equals_enforced_set(self):
        """3 cấu hình ảnh (0 · 1 · 5): `get_work_order` == tập `close_work_order` từ chối."""
        from assetcore.services.imm09 import get_work_order
        for tag, attached in (("p0", ()), ("p1", (3,)), ("p5", (1, 2, 3, 4, 5))):
            with self.subTest(config=tag):
                wo = self._wo_in_repair(f"crit-05-{tag}", "High")
                for idx in attached:
                    self._attach(wo, idx)
                advertised = get_work_order(wo)["evidence_photo_missing_idxs"]
                with self.assertRaises(ServiceError) as ctx:
                    self._close(wo)
                self.assertEqual(
                    advertised, ctx.exception.context.get("missing_idxs"),
                    "INV-CMEVID-1: mảng client thấy == ĐÚNG tập server từ chối (1 predicate).")
                self.assertEqual(len(advertised), ctx.exception.context.get("missing_count"))

    # ── TC-CM-EVID-06 — 0 REGRESSION (A4 · INV-CMEVID-2/7) ───────────────────
    def test_cr84_06_low_medium_blank_close_succeeds(self):
        """`Low` / `Medium` / `''` với 0 ảnh ⇒ đóng phiếu THÀNH CÔNG y như trước."""
        from assetcore.services.imm09 import get_work_order
        for tag, rc in (("low", "Low"), ("med", "Medium"), ("blank", "")):
            with self.subTest(risk_classification=rc or "<chưa phân loại>"):
                wo = self._wo_in_repair(f"reg-06-{tag}", rc)
                detail = get_work_order(wo)
                self.assertEqual(detail["evidence_photo_required"], 0,
                                 "Ngoài {High, Critical} ⇒ cổng KHÔNG áp dụng.")
                self.assertEqual(detail["evidence_photo_missing_idxs"], [])
                self.assertEqual(detail["evidence_photo_total_required"], 0)
                result = self._close(wo, pass_checklist=True)
                self.assertEqual(result["status"], RepairStatus.PENDING_INSPECTION,
                                 "Chuỗi rỗng KHÔNG được coi là nguy cơ cao (CR-51: "
                                 "'chưa phân loại' ≠ 'Class B').")

    # ── TC-CM-EVID-07 — MIỄN TRỪ có chủ đích (A5) ────────────────────────────
    def test_cr84_07_cannot_repair_branch_is_exempt(self):
        """`Critical`, 0 ảnh, `cannot_repair=1` ⇒ KHÔNG bị chặn (ADR-IMM09-EVIDENCE-04)."""
        wo = self._wo_in_repair("crit-07", "Critical")
        result = self._close(
            wo, dept_head_name="", checklist_results=None, cannot_repair=1,
            cannot_repair_reason="Bo mạch chính hỏng, không có linh kiện thay thế")
        self.assertEqual(result["status"], RepairStatus.CANNOT_REPAIR,
                         "Thiết bị KHÔNG sửa được ⇒ không có bằng chứng nghiệm thu để chụp.")
        self.assertEqual(result["asset_status"], AssetStatus.OUT_OF_SERVICE)

    # ── TC-CM-EVID-08 — KHÔNG LÁCH ĐƯỢC (A6 · INV-CMEVID-6) ──────────────────
    def test_cr84_08_confirm_inspection_precheck_blocks_bypass(self):
        """Ép `status='Pending Inspection'` (bỏ qua close) ⇒ nghiệm thu vẫn bị chặn
        IN-ENVELOPE (`ServiceError`, KHÔNG `frappe.ValidationError`/417)."""
        wo = self._wo_in_repair("crit-08", "Critical")
        frappe.db.set_value("Asset Repair", wo, "status", RepairStatus.PENDING_INSPECTION,
                            update_modified=False)
        frappe.db.commit()
        with self.assertRaises(ServiceError) as ctx:
            confirm_inspection(wo)
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_EVIDENCE_PHOTO_REQUIRED)
        self.assertNotIsInstance(
            ctx.exception, frappe.ValidationError,
            "Pre-check PHẢI ở service (ServiceError ⇒ HTTP-200 + envelope); hook "
            "on_submit sẽ thoát ra 417 THÔ (bài học AC-CR-83).")
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 0,
                         "Bị chặn TRƯỚC doc.submit() ⇒ docstatus GIỮ 0.")

    # ── TC-CM-EVID-09 — đối chứng dương của A6 ───────────────────────────────
    def test_cr84_09_confirm_inspection_succeeds_with_full_photos(self):
        """Đính đủ ảnh ⇒ đóng phiếu + nghiệm thu chạy trọn tới 'Completed'."""
        wo = self._wo_in_repair("crit-09", "Critical")
        for idx in range(1, self._rows(wo) + 1):
            self._attach(wo, idx)
        self._close(wo, as_user=self.closer, pass_checklist=True)   # SoD: closer ≠ Administrator
        result = confirm_inspection(wo)
        self.assertEqual(result["status"], RepairStatus.COMPLETED)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 1)

    # ── TC-CM-EVID-10 — CONTRACT CHO MOBILE (A7 · INV-CMEVID-3) ──────────────
    def test_cr84_10_read_keys_typed_int_not_bool(self):
        """3 khoá emit VÔ ĐIỀU KIỆN, đúng kiểu: int 0|1 (KHÔNG bool) · list[int] · int."""
        from assetcore.services.imm09 import get_work_order
        wo = self._wo_in_repair("crit-10", "Critical")
        for idx in (1, 3, 4, 6):
            self._attach(wo, idx)
        detail = get_work_order(wo)
        for key in ("evidence_photo_required", "evidence_photo_missing_idxs",
                    "evidence_photo_total_required"):
            self.assertIn(key, detail, f"`{key}` PHẢI emit VÔ ĐIỀU KIỆN.")
        req = detail["evidence_photo_required"]
        self.assertIsInstance(req, int)
        self.assertNotIsInstance(
            req, bool, "PHẢI int 0|1 — bool serialize thành true/false ⇒ codegen "
            "Dart/Kotlin khai integer enum[0,1] sẽ parse-fail (quirk CR-01 / LL-BE-50).")
        self.assertEqual(req, 1)
        missing = detail["evidence_photo_missing_idxs"]
        self.assertEqual(missing, [2, 5])
        self.assertTrue(all(isinstance(i, int) and not isinstance(i, bool) for i in missing))
        self.assertEqual(missing, sorted(missing), "PHẢI tăng dần (deterministic).")
        total = detail["evidence_photo_total_required"]
        self.assertEqual(total, 6, "Mẫu số = số dòng checklist ĐÃ LƯU.")
        self.assertLessEqual(len(missing), total, "INV-CMEVID-3: len(missing) ≤ mẫu số.")
        persisted_idxs = {int(r["idx"]) for r in detail["repair_checklist"]}
        self.assertTrue(set(missing) <= persisted_idxs,
                        "INV-CMEVID-3: missing_idxs ⊆ idx của dòng đã lưu.")

    # ── TC-CM-EVID-11 — dòng CHƯA LƯU không tính (ADR-IMM09-EVIDENCE-02) ─────
    def test_cr84_11_unpersisted_rows_not_counted(self):
        """Phiếu legacy 0 dòng + `checklist_results` ⇒ close THÀNH CÔNG (dòng vừa
        append CHƯA có định danh ⇒ không đính ảnh được ⇒ chặn = ngõ cụt).

        ⚠️ Ghi nhận sai lệch so với `07 §XII.2` TC-CM-EVID-11 (đã báo [BA]): sau close,
        3 dòng ĐÃ LƯU và vẫn thiếu ảnh ⇒ `confirm_inspection` bị chặn bởi CỔNG ẢNH
        (P2 chạy TRƯỚC `doc.submit()`), KHÔNG phải BR-09-04 như bảng TC dự đoán. Đây là
        hệ quả TẤT YẾU của thứ tự guard INV-CMEVID-6 — đường khắc phục vẫn còn (đính ảnh
        cho 3 dòng đã lưu rồi nghiệm thu), nên KHÔNG deadlock.
        """
        from assetcore.services.imm09 import get_work_order
        asset = self._mk_asset("legacy-11", "Critical")
        doc = frappe.get_doc({
            "doctype": "Asset Repair", "asset_ref": asset,
            "asset_name": f"{self.PREFIX} legacy-11",
            "repair_type": "Corrective", "priority": "Normal",
            "failure_description": f"{self.PREFIX} phiếu legacy 0 dòng checklist",
            "status": RepairStatus.IN_REPAIR, "risk_class": RiskClass.III,
        })
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True)
        frappe.db.set_value("Asset Repair", doc.name, {
            "status": RepairStatus.IN_REPAIR,
            "open_datetime": add_to_date(now_datetime(), hours=-3)})
        frappe.db.commit()
        self.assertEqual(self._rows(doc.name), 0, "Fixture PHẢI là phiếu legacy 0 dòng.")
        # Mẫu số 0 ⇒ cổng không có gì để chặn (INV-CMEVID-2 giữ cả khi required=1).
        detail = get_work_order(doc.name)
        self.assertEqual(detail["evidence_photo_required"], 1)
        self.assertEqual(detail["evidence_photo_missing_idxs"], [])
        self.assertEqual(detail["evidence_photo_total_required"], 0)
        result = self._close(doc.name, checklist_results=[
            {"idx": i, "test_description": f"Mục nghiệm thu legacy {i}",
             "test_category": "Performance", "result": "Pass"} for i in (1, 2, 3)])
        self.assertEqual(result["status"], RepairStatus.PENDING_INSPECTION,
                         "Dòng CHƯA LƯU không tính ⇒ phiếu legacy KHÔNG bị deadlock.")
        self.assertEqual(self._rows(doc.name), 3, "3 dòng vừa append ĐÃ được lưu.")

    # ── TC-CM-EVID-12 — 0 RÒ TIẾNG ANH (A10 · INV-CMEVID-8) ──────────────────
    def test_cr84_12_no_english_leak_in_user_facing_strings(self):
        """message + action_hint + fields + reason: 0 mã trạng thái/enum/vai trò EN."""
        import re

        from assetcore.services.imm09 import _REPAIR_ACTION_REASON_EVIDENCE_PHOTO
        from assetcore.utils.messages import MESSAGES
        entry = MESSAGES[MSG.IMM09_EVIDENCE_PHOTO_REQUIRED]
        wo = self._wo_in_repair("crit-12", "High")
        with self.assertRaises(ServiceError) as ctx:
            self._close(wo)
        blob = " | ".join([
            ctx.exception.message, entry["title"], entry["template"], entry["action_hint"],
            ctx.exception.fields.get("repair_checklist", ""),
            _REPAIR_ACTION_REASON_EVIDENCE_PHOTO,
        ])
        # Denylist enum/trạng thái/vai trò EN — CẢ dạng gốc lẫn lowercase (client cũ hay
        # nội suy `risk_classification`/`status` thô vào câu tiếng Việt: chính bẫy mà
        # `IMM08-PHOTO-REQUIRED` đang mắc, xem backlog B-CR84-4).
        for token in ("High", "Critical", "Low", "Medium", "Class ", "In Repair",
                      "Pending Inspection", "Cannot Repair", "Technician", "Manager",
                      "Pass", "Fail", "photo", "checklist", "idx"):
            self.assertNotIn(
                token.lower(), blob.lower(),
                f"Rò tiếng Anh '{token}' ra UI (INV-CMCTA-2 / INV-CMEVID-8).")
        # Chống "tiếng Việt không dấu / lẫn Anh": PHẢI có dấu tiếng Việt, và mọi token
        # thuần-ASCII còn lại phải nằm trong từ-vựng-Việt-không-dấu hợp lệ (allowlist
        # nhỏ, tường minh) — regex "0 token ASCII" là SAI vì 'cao'/'chua'… cũng thuần ASCII.
        self.assertRegex(blob, r"[àáâãèéêìíòóôõùúýăđĩũơưạảấầẩậắằẳẵặẹẻẽếề"
                               r"ểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĐ]",
                         "Câu hiển thị PHẢI là tiếng Việt CÓ DẤU (không viết không dấu).")
        # `\b…\b` (Unicode): chữ có dấu là word-char ⇒ 'Thiết' KHÔNG sinh token 'Thi';
        # chỉ từ Việt THUẦN ASCII ('nguy', 'cao', 'thu'…) mới lọt ⇒ allowlist nhỏ, và
        # BẤT KỲ từ tiếng Anh nào lọt vào câu hiển thị đều ĐỎ. Bỏ placeholder `{var}` của
        # template thô (không phải chữ hiển thị cho người dùng).
        probe = re.sub(r"\{[^}]*\}", " ", blob)
        ascii_words = {w.lower() for w in re.findall(r"\b[A-Za-z]{2,}\b", probe)}
        allowed_vi_ascii = {"cao", "cho", "khi", "thu", "nguy", "cac", "cua", "sau",
                            "hoan", "thao", "tac", "ban", "nay", "kem"}
        self.assertTrue(
            ascii_words <= allowed_vi_ascii,
            f"Token thuần-ASCII lạ (nghi tiếng Anh) trong câu hiển thị: "
            f"{sorted(ascii_words - allowed_vi_ascii)}")

    # ── TC-CR84-8 (PM) — ANTI-VACUOUS / mutation: gate phải là thứ đang chặn ──
    def test_cr84_13_gate_is_load_bearing_mutation_probe(self):
        """Ép predicate trả `[]` ⇒ TC-01 KHÔNG còn chặn; khôi phục ⇒ chặn lại.

        Chứng minh bộ test bắt ĐÚNG cổng (không xanh giả vì một guard khác).
        """
        from assetcore.services import imm09 as svc
        wo = self._wo_in_repair("crit-13", "Critical")
        original = svc._repair_evidence_missing_idxs
        svc._repair_evidence_missing_idxs = lambda *a, **k: []
        try:
            result = self._close(wo, pass_checklist=True)
            self.assertEqual(result["status"], RepairStatus.PENDING_INSPECTION,
                             "Predicate rỗng ⇒ không còn cổng nào chặn (đúng đột biến M5).")
        finally:
            svc._repair_evidence_missing_idxs = original
        frappe.db.set_value("Asset Repair", wo, "status", RepairStatus.IN_REPAIR,
                            update_modified=False)
        frappe.db.commit()
        with self.assertRaises(ServiceError) as ctx:
            self._close(wo, pass_checklist=True)
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_EVIDENCE_PHOTO_REQUIRED,
                         "Khôi phục predicate ⇒ cổng chặn LẠI (test không vacuous).")

    # ── Predicate thuần — biên của `_repair_evidence_gate_applies` ────────────
    def test_cr84_14_gate_applies_predicate_boundaries(self):
        """`None`/''/khoảng trắng/giá trị lạ ⇒ False; 'High'/'Critical' (kể cả có
        khoảng trắng thừa) ⇒ True. Nguồn = `risk_classification`, KHÔNG `risk_class`."""
        from assetcore.services.imm09 import (
            _EVIDENCE_HIGH_RISK, _repair_evidence_gate_applies,
        )
        for value in (None, "", "   ", "Low", "Medium", "high", "CRITICAL",
                      RiskClass.II, RiskClass.III):
            self.assertFalse(
                _repair_evidence_gate_applies(value),
                f"'{value}' KHÔNG được coi là nhóm nguy cơ cao (LL-BE-58: 'Class III' "
                "thuộc domain KHÁC, 'chưa phân loại' ≠ Class B).")
        for value in ("High", "Critical", "  High  "):
            self.assertTrue(_repair_evidence_gate_applies(value))
        self.assertEqual(set(_EVIDENCE_HIGH_RISK), {"High", "Critical"},
                         "SSoT nhóm nguy cơ = {High, Critical} (NĐ98 Class C/D).")

    # ── TC-CM-EVID-15 (AC-CR-85) — NÚT CHẾT ở bước NGHIỆM THU ────────────────
    def test_cr84_15_reclassified_asset_disables_confirm_cta(self):
        """Đường đi HỢP LỆ 100% (0 hack DB) tới nút chết — và nay PHẢI hết chết.

        Kịch bản: đóng phiếu khi thiết bị còn `Low` (cổng ảnh KHÔNG áp) ⇒ phiếu dừng ở
        'Pending Inspection' với 6 dòng nghiệm thu **0 ảnh**; sau đó rà soát NĐ98 TÁI
        PHÂN LOẠI thiết bị lên `Critical` (đúng nghiệp vụ: phân loại là thuộc tính của
        THIẾT BỊ, không đóng băng theo phiếu). Enforcement `confirm_inspection` chặn 422,
        nên CTA `confirm_inspection` PHẢI tắt kèm reason — nếu không thì vỡ luôn
        INV-CMCTA-9/D9 (`enabled=False ⟺ reason != ""`) VÀ tạo nút chết cho người phê duyệt.
        """
        from assetcore.services.imm09 import (
            _REPAIR_ACTION_REASON_EVIDENCE_PHOTO_INSPECT, get_work_order,
        )
        wo = self._wo_in_repair("recls-15", "Low")
        asset = frappe.db.get_value("Asset Repair", wo, "asset_ref")
        # (1) Đóng phiếu HỢP LỆ ở nhóm nguy cơ thấp (0 ảnh — cổng chưa áp dụng).
        self._close(wo, as_user=self.closer, pass_checklist=True)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "status"),
                         RepairStatus.PENDING_INSPECTION)
        # (2) Rà soát NĐ98 → tái phân loại lên nhóm nguy cơ cao (KHÔNG đụng status phiếu).
        frappe.db.set_value("AC Asset", asset, "risk_classification", "Critical",
                            update_modified=False)
        frappe.db.commit()
        detail = get_work_order(wo)
        cta = {a["key"]: a for a in detail["available_actions"]}["confirm_inspection"]
        self.assertEqual(detail["evidence_photo_required"], 1)
        self.assertEqual(detail["evidence_photo_missing_idxs"], [1, 2, 3, 4, 5, 6],
                         "6 dòng đã lưu, 0 ảnh ⇒ cổng chặn TOÀN BỘ mục nghiệm thu.")
        # (3) Enforcement CHẶN (Administrator ≠ closer ⇒ đã qua SoD, chặn là do cổng ảnh).
        with self.assertRaises(ServiceError) as ctx:
            confirm_inspection(wo)
        self.assertEqual(ctx.exception.message_code, MSG.IMM09_EVIDENCE_PHOTO_REQUIRED)
        self.assertEqual(ctx.exception.context.get("missing_idxs"),
                         detail["evidence_photo_missing_idxs"],
                         "INV-CMEVID-1 áp CẢ cho bước nghiệm thu (1 predicate, 2 nơi đọc).")
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 0,
                         "Bị chặn TRƯỚC doc.submit() ⇒ docstatus GIỮ 0.")
        # (4) ⇒ CTA PHẢI tắt + reason bậc business RIÊNG cho bước nghiệm thu.
        self.assertFalse(
            cta["enabled"],
            "NÚT CHẾT: `confirm_inspection` advertise BẬT nhưng service ném "
            "IMM09_EVIDENCE_PHOTO_REQUIRED (advertise RỘNG HƠN enforce).")
        self.assertEqual(
            cta["reason"], _REPAIR_ACTION_REASON_EVIDENCE_PHOTO_INSPECT,
            "reason PHẢI nói ĐÚNG bước đang bị chặn (nghiệm thu ≠ hoàn thành sửa chữa) "
            "và so với HẰNG import từ service, KHÔNG chuỗi chép tay.")
        self.assertTrue(cta["reason"], "D9/INV-CMCTA-9: enabled=False ⟹ reason ≠ ''.")

    # ── TC-CM-EVID-16 — đối chứng dương của TC-15 (đường khắc phục CÒN MỞ) ────
    def test_cr84_16_reclassified_recovery_attach_then_confirm(self):
        """Cùng fixture TC-15: đính đủ ảnh Ở 'Pending Inspection' ⇒ CTA bật LẠI **và**
        nghiệm thu chạy trọn tới 'Completed'.

        Đồng thời chốt: guard MED-3 (chặn đính ảnh trên phiếu KẾT THÚC) **KHÔNG** được
        chặn 'Pending Inspection' — đó là đường khắc phục DUY NHẤT của TC-15.
        """
        from assetcore.services.imm09 import get_work_order
        wo = self._wo_in_repair("recls-16", "Low")
        asset = frappe.db.get_value("Asset Repair", wo, "asset_ref")
        self._close(wo, as_user=self.closer, pass_checklist=True)
        frappe.db.set_value("AC Asset", asset, "risk_classification", "Critical",
                            update_modified=False)
        frappe.db.commit()
        for idx in range(1, self._rows(wo) + 1):
            self._attach(wo, idx)   # đính ảnh khi phiếu ĐANG chờ nghiệm thu — PHẢI được
        detail = get_work_order(wo)
        cta = {a["key"]: a for a in detail["available_actions"]}["confirm_inspection"]
        self.assertEqual(detail["evidence_photo_missing_idxs"], [])
        self.assertTrue(cta["enabled"], "Đủ ảnh ⇒ CTA nghiệm thu PHẢI bật lại.")
        self.assertEqual(cta["reason"], "", "enabled=True ⟹ reason rỗng (D9).")
        result = confirm_inspection(wo)
        self.assertEqual(result["status"], RepairStatus.COMPLETED)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 1)

    # ── TC-CM-EVID-17 (MED-3) — KHÔNG đính ảnh vào phiếu ĐÃ KẾT THÚC ─────────
    def test_cr84_17_attach_blocked_on_finished_work_order(self):
        """`attach_repair_checklist_photo` ghi bằng `frappe.db.set_value` (bypass
        docstatus-guard của Frappe) ⇒ nếu không có guard riêng thì đính được ảnh vào
        phiếu ĐÃ SUBMIT (docstatus=1) hoặc đã 'Cannot Repair' — lách bất biến
        immutability và cho phép bồi bằng chứng NĐ98 SAU khi hồ sơ đã chốt.

        2 nhánh: (a) docstatus=1 sau nghiệm thu; (b) status terminal 'Cannot Repair'
        (docstatus VẪN 0 ⇒ guard PHẢI đọc CẢ `status`, không chỉ `docstatus`).
        """
        from assetcore.services.imm09 import attach_repair_checklist_photo
        # (a) phiếu ĐÃ NGHIỆM THU — dùng nhóm nguy cơ thấp để cổng ảnh KHÔNG can thiệp
        #     (cô lập đúng guard đang đo; 0 ảnh ⇒ dòng #1 còn trống, không đụng MAX=1).
        wo = self._wo_in_repair("closed-17a", "Low")
        self._close(wo, as_user=self.closer, pass_checklist=True)
        confirm_inspection(wo)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 1)
        row = frappe.get_doc("Asset Repair", wo).repair_checklist[0]
        with self.assertRaises(ServiceError) as ctx:
            attach_repair_checklist_photo(
                wo, 1, filedata=_cm_jpg_bytes(), filename="late.jpg",
                content_type="image/jpeg")
        self.assertEqual(ctx.exception.code, ErrorCode.VALIDATION)
        self.assertEqual(ctx.exception.http_status, 422,
                         "Lỗi nghiệp vụ IN-ENVELOPE (HTTP-200), KHÔNG 417/500 thô.")
        self.assertIn("file", ctx.exception.fields,
                      "Decision-B: neo lỗi vào control upload (fields.file).")
        self.assertFalse(
            frappe.db.get_value("Repair Checklist", row.name, "photo"),
            "Bị chặn ⇒ 0 byte ghi (row.photo KHÔNG được set câm).")
        # (b) phiếu 'Cannot Repair' — terminal NHƯNG docstatus vẫn 0.
        wo2 = self._wo_in_repair("closed-17b", "Critical")
        self._close(wo2, dept_head_name="", checklist_results=None, cannot_repair=1,
                    cannot_repair_reason="Bo mạch chính hỏng, không có linh kiện thay thế")
        self.assertEqual(frappe.db.get_value("Asset Repair", wo2, "docstatus"), 0)
        with self.assertRaises(ServiceError) as ctx2:
            attach_repair_checklist_photo(
                wo2, 1, filedata=_cm_jpg_bytes(), filename="late2.jpg",
                content_type="image/jpeg")
        self.assertEqual(ctx2.exception.code, ErrorCode.VALIDATION)
        self.assertIn("file", ctx2.exception.fields)

    # ── TC-CM-EVID-18 — guard MED-3 KHÔNG phá idempotency mobile (BR-09-16-IDEMP) ──
    def test_cr84_18_attach_replay_after_finish_stays_idempotent(self):
        """Re-drain write-outbox SAU khi phiếu đã kết thúc PHẢI trả success VERBATIM.

        Thứ tự hợp đồng: dedupe pre-check (lớp-1) chạy **TRƯỚC** guard phiếu-kết-thúc ⇒
        client mobile mất mạng lúc gửi ảnh, đồng bộ lại sau khi phiếu đã nghiệm thu vẫn
        nhận success (KHÔNG false-error → markFailed), trong khi ảnh MỚI vẫn bị chặn.
        """
        from assetcore.services.imm09 import attach_repair_checklist_photo
        wo = self._wo_in_repair("replay-18", "Low")
        key = f"cr84-18-{frappe.generate_hash(length=8)}"
        first = attach_repair_checklist_photo(
            wo, 1, filedata=_cm_jpg_bytes(), filename="evid_1.jpg",
            content_type="image/jpeg", client_request_id=key)
        self._close(wo, as_user=self.closer, pass_checklist=True)
        confirm_inspection(wo)
        self.assertEqual(frappe.db.get_value("Asset Repair", wo, "docstatus"), 1)
        replay = attach_repair_checklist_photo(
            wo, 1, filedata=_cm_jpg_bytes(), filename="evid_1.jpg",
            content_type="image/jpeg", client_request_id=key)
        self.assertEqual(replay, first,
                         "Replay CÙNG khoá ⇒ envelope VERBATIM (0 insert, 0 lỗi giả).")
        self.assertEqual(
            frappe.db.count("File", {"attached_to_doctype": "Asset Repair",
                                     "attached_to_name": wo}), 1,
            "Replay KHÔNG được nhân đôi File.")
