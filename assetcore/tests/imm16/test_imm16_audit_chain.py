# Copyright (c) 2026, AssetCore Team
"""IMM-16 / Đợt 0 P1 — chuỗi audit có khoá + hash v2 (BR-16-AUD-01…05).

Khoá các hành vi:
  * BR-16-AUD-01 — hai lần ghi liên tiếp nối đúng chuỗi (prev_hash = hash trước).
  * BR-16-AUD-02 — bản ghi mới mang ``hash_version = 2``; hash v2 phủ đủ trường
    nghiệp vụ (ref_doctype/ref_name/from/to/ip) ⇒ sửa một trường bất kỳ là lộ.
  * BR-16-AUD-03 — bản ghi v1 cũ (hash_version 0/1) vẫn verify được, và v2 nối
    tiếp sau v1 không làm gãy chuỗi.
  * BR-16-AUD-04 — ghi audit giữ named lock MariaDB theo chuỗi tới hết
    transaction: kết nối khác không lấy được khoá; commit/rollback nhả khoá.
  * BR-16-AUD-05 — sự kiện không gắn tài sản (``asset=""``) đi chung chuỗi rỗng.

Run:
    bench --site <site> run-tests --app assetcore \
        --module assetcore.tests.imm16.test_imm16_audit_chain
"""
from __future__ import annotations

import frappe
from frappe.tests.utils import FrappeTestCase

from assetcore.tests.imm00.test_imm00 import (
    _insert_asset_bypass_workflow,
    _purge_asset,
    _purge_category,
)
from assetcore.utils import lifecycle as lc

_CAT = "Thiết bị thử chuỗi audit v2"
_ASSET = "Máy thử chuỗi audit v2 — KTYS"


def _mk_asset(category: str):
    return _insert_asset_bypass_workflow({
        "doctype": "AC Asset",
        "asset_name": _ASSET,
        "asset_category": category,
        "manufacturer_sn": "AUDIT-CHAIN-V2-001",
        "byt_device_class": "B", "classification_basis": "_test",
        "risk_classification": "Medium",
        "purchase_date": "2023-01-10",
        "lifecycle_status": "Active",
    })


def _insert_legacy_v1(asset: str, summary: str, ts: str) -> str:
    """Chèn 1 dòng kiểu cũ (v1, hash_version trống) bằng SQL thô — như dữ liệu có sẵn."""
    prev = lc._latest_prev_hash(asset, for_update=False)
    rec = {"asset": asset, "event_type": "System", "timestamp": frappe.utils.get_datetime(ts),
           "actor": "Administrator", "change_summary": summary}
    h = lc._compute_hash_v1(rec, prev)
    name = f"IMM-AUD-LEGACY-{frappe.generate_hash(length=8)}"
    frappe.db.sql(
        """INSERT INTO `tabIMM Audit Trail`
           (name, creation, modified, owner, modified_by, naming_series, asset,
            event_type, timestamp, actor, change_summary, hash_sha256, prev_hash)
           VALUES (%s, %s, %s, 'Administrator', 'Administrator', 'IMM-AUD-.YYYY.-.#######',
                   %s, 'System', %s, 'Administrator', %s, %s, %s)""",
        (name, ts, ts, asset, ts, summary, h, prev or None),
    )
    return name


class TestAuditChainV2(FrappeTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        for a in frappe.get_all("AC Asset", filters={"asset_name": _ASSET}, pluck="name"):
            _purge_asset(a)
        _purge_category(_CAT)
        cat = frappe.get_doc({"doctype": "AC Asset Category",
                              "category_name": _CAT}).insert(ignore_permissions=True)
        cls.asset = _mk_asset(cat.name).name
        frappe.db.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        _purge_asset(cls.asset)
        _purge_category(_CAT)
        frappe.db.commit()
        super().tearDownClass()

    def setUp(self) -> None:
        frappe.db.sql("DELETE FROM `tabIMM Audit Trail` WHERE asset=%s", (self.asset,))

    def tearDown(self) -> None:
        frappe.db.rollback()

    # ── BR-16-AUD-01/02 ──────────────────────────────────────────────────────
    def test_two_consecutive_writes_link_and_are_v2(self) -> None:
        a = lc.log_audit_event(asset=self.asset, event_type="System",
                               actor="Administrator", change_summary="một")
        b = lc.log_audit_event(asset=self.asset, event_type="State Change",
                               actor="Administrator", ref_doctype="AC Asset",
                               ref_name=self.asset, from_status="Active",
                               to_status="Out of Service", change_summary="hai")
        ra = frappe.db.get_value("IMM Audit Trail", a, ["hash_sha256", "prev_hash",
                                                        "hash_version"], as_dict=True)
        rb = frappe.db.get_value("IMM Audit Trail", b, ["hash_sha256", "prev_hash",
                                                        "hash_version"], as_dict=True)
        self.assertFalse(ra.prev_hash)
        self.assertEqual(rb.prev_hash, ra.hash_sha256)
        self.assertEqual((ra.hash_version, rb.hash_version), (2, 2))
        res = lc.verify_audit_chain(self.asset)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["versions"], {"v1": 0, "v2": 2})

    def test_v2_detects_tampering_of_fields_v1_ignored(self) -> None:
        lc.log_audit_event(asset=self.asset, event_type="System", actor="Administrator",
                           change_summary="gốc")
        b = lc.log_audit_event(asset=self.asset, event_type="Transfer",
                               actor="Administrator", ref_doctype="Asset Transfer",
                               ref_name="AT-0001", change_summary="chuyển khoa")
        self.assertTrue(lc.verify_audit_chain(self.asset)["valid"])
        # ref_name KHÔNG nằm trong hash v1 — v2 phải bắt được.
        frappe.db.sql("UPDATE `tabIMM Audit Trail` SET ref_name='AT-9999' WHERE name=%s", (b,))
        res = lc.verify_audit_chain(self.asset)
        self.assertFalse(res["valid"])
        self.assertEqual(res["broken_at"], b)

    def test_sanitized_summary_still_verifies(self) -> None:
        """Frappe làm sạch HTML trước khi lưu — hash phải tính trên giá trị đã lưu."""
        lc.log_audit_event(asset=self.asset, event_type="System", actor="Administrator",
                           change_summary="ngưỡng <b>đậm</b> & 5 > 3 <script>x</script>")
        self.assertTrue(lc.verify_audit_chain(self.asset)["valid"])

    # ── BR-16-AUD-03 ─────────────────────────────────────────────────────────
    def test_legacy_v1_rows_verify_and_v2_continues_chain(self) -> None:
        _insert_legacy_v1(self.asset, "cũ 1", "2026-01-01 08:00:00")
        last_v1 = _insert_legacy_v1(self.asset, "cũ 2", "2026-01-01 09:00:00")
        res = lc.verify_audit_chain(self.asset)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["versions"], {"v1": 2, "v2": 0})

        new = lc.log_audit_event(asset=self.asset, event_type="System",
                                 actor="Administrator", change_summary="mới")
        v1_hash = frappe.db.get_value("IMM Audit Trail", last_v1, "hash_sha256")
        self.assertEqual(frappe.db.get_value("IMM Audit Trail", new, "prev_hash"), v1_hash)
        res = lc.verify_audit_chain(self.asset)
        self.assertTrue(res["valid"], res)
        self.assertEqual(res["versions"], {"v1": 2, "v2": 1})

    def test_legacy_v1_tamper_still_detected(self) -> None:
        first = _insert_legacy_v1(self.asset, "cũ 1", "2026-01-01 08:00:00")
        _insert_legacy_v1(self.asset, "cũ 2", "2026-01-01 09:00:00")
        frappe.db.sql("UPDATE `tabIMM Audit Trail` SET change_summary='sửa' WHERE name=%s",
                      (first,))
        res = lc.verify_audit_chain(self.asset)
        self.assertFalse(res["valid"])
        self.assertEqual(res["broken_at"], first)

    # ── BR-16-AUD-04 ─────────────────────────────────────────────────────────
    def test_lock_is_held_until_transaction_end(self) -> None:
        lock = lc._chain_lock_name(self.asset)
        lc.log_audit_event(asset=self.asset, event_type="System", actor="Administrator")
        me = frappe.db.sql("SELECT CONNECTION_ID()")[0][0]
        self.assertEqual(frappe.db.sql("SELECT IS_USED_LOCK(%s)", (lock,))[0][0], me)
        # Kết nối thứ hai không lấy được khoá ⇒ ghi đua bị tuần tự hoá.
        other = frappe.database.get_db(
            host=frappe.conf.db_host, port=frappe.conf.db_port,
            user=frappe.conf.db_user or frappe.conf.db_name, password=frappe.conf.db_password,
            cur_db_name=frappe.conf.db_name,
        )
        try:
            self.assertEqual(other.sql("SELECT GET_LOCK(%s, 0)", (lock,))[0][0], 0)
            frappe.db.rollback()
            self.assertIsNone(frappe.db.sql("SELECT IS_USED_LOCK(%s)", (lock,))[0][0])
            self.assertEqual(other.sql("SELECT GET_LOCK(%s, 0)", (lock,))[0][0], 1)
            other.sql("SELECT RELEASE_LOCK(%s)", (lock,))
        finally:
            other.close()

    def test_commit_releases_lock(self) -> None:
        lock = lc._chain_lock_name("")
        lc._acquire_chain_lock("")
        lc._acquire_chain_lock("")  # gọi lại trong cùng transaction: không lỗi, không đếm chồng
        self.assertIsNotNone(frappe.db.sql("SELECT IS_USED_LOCK(%s)", (lock,))[0][0])
        frappe.db.commit()
        self.assertIsNone(frappe.db.sql("SELECT IS_USED_LOCK(%s)", (lock,))[0][0])
        self.assertFalse(getattr(frappe.local, "imm_audit_chain_locks", set()))

    # ── BR-16-AUD-05 ─────────────────────────────────────────────────────────
    def test_assetless_events_chain_together(self) -> None:
        a = lc.log_audit_event(asset="", event_type="System", actor="Administrator",
                               ref_doctype="IMM Procurement Decision", ref_name="PD-X")
        b = lc.log_audit_event(asset="", event_type="System", actor="Administrator",
                               ref_doctype="IMM Procurement Decision", ref_name="PD-Y")
        ha = frappe.db.get_value("IMM Audit Trail", a, "hash_sha256")
        self.assertEqual(frappe.db.get_value("IMM Audit Trail", b, "prev_hash"), ha)

    def test_unknown_event_type_is_rejected_not_silent(self) -> None:
        with self.assertRaises(frappe.ValidationError):
            lc.log_audit_event(asset=self.asset, event_type="no_such_slug",
                               actor="Administrator")
