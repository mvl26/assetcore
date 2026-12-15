# Copyright (c) 2026, AssetCore Team
"""Lifecycle event + audit trail helpers (chuỗi SHA-256 có khoá, hash v2).

Chuỗi audit (``IMM Audit Trail``) — xem docs/imm-16/04_Backend_Design.md §AUD:

* **Một chuỗi cho mỗi tài sản**; sự kiện không gắn tài sản (``asset=""``) đi
  chung một chuỗi rỗng. Thứ tự chuỗi = ``timestamp, creation, name``.
* **Khoá (BR-16-AUD-04).** Trước khi đọc ``prev_hash``, giữ named lock MariaDB
  ``GET_LOCK`` theo chuỗi tới hết transaction (nhả ở ``after_commit`` /
  ``after_rollback``), rồi đọc bản ghi cuối bằng locking read (``FOR UPDATE``)
  để thấy dữ liệu đã commit mới nhất dù isolation là REPEATABLE-READ. Hai
  request ghi cùng chuỗi vì vậy được tuần tự hoá — không còn 2 bản ghi trùng
  ``prev_hash``.
* **Hash v2 (BR-16-AUD-02).** Phủ mọi trường nghiệp vụ được lưu (asset,
  event_type, timestamp µs, actor, ref_doctype, ref_name, from/to_status,
  change_summary, ip_address, prev_hash), tính trên giá trị SAU khi Frappe làm
  sạch HTML. Ghi ``hash_version = 2``.
* **Tương thích ngược (BR-16-AUD-03).** Bản ghi có ``hash_version`` 0/1/NULL
  được verify bằng công thức v1 cũ; v2 nối tiếp ngay sau v1.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

import frappe
from frappe.utils import get_datetime, now_datetime

from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

_DT_AUDIT = "IMM Audit Trail"
HASH_VERSION = 2
_LOCK_TIMEOUT_S = 10
_LOCKS_ATTR = "imm_audit_chain_locks"

_V2_FIELDS = (
    "asset", "event_type", "actor", "ref_doctype", "ref_name",
    "from_status", "to_status", "change_summary", "ip_address",
)


# ─── Hash ────────────────────────────────────────────────────────────────────

def _compute_hash_v1(record: dict, prev_hash: str) -> str:
    """Hash v1 (bản ghi trước Đợt 0 P1) — GIỮ NGUYÊN để verify dữ liệu cũ."""
    payload = {
        "asset": record.get("asset"),
        "event_type": record.get("event_type"),
        "timestamp": str(record.get("timestamp")),
        "actor": record.get("actor"),
        "change_summary": record.get("change_summary") or "",
        "prev_hash": prev_hash or "",
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


# Tên cũ — giữ cho mã/test bên ngoài còn import.
_compute_hash = _compute_hash_v1


def _ts_canonical(value: datetime | str | None) -> str:
    """Chuẩn hoá timestamp về ``YYYY-MM-DD HH:MM:SS.ffffff`` (độ phân giải DB)."""
    if not value:
        return ""
    return get_datetime(value).strftime("%Y-%m-%d %H:%M:%S.%f")


def _compute_hash_v2(record: dict, prev_hash: str) -> str:
    """Hash v2 — phủ đủ trường nghiệp vụ; None và "" coi như nhau."""
    payload = {f: (record.get(f) or "") for f in _V2_FIELDS}
    payload["timestamp"] = _ts_canonical(record.get("timestamp"))
    payload["prev_hash"] = prev_hash or ""
    payload["hash_version"] = HASH_VERSION
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _expected_hash(row: dict, prev_hash: str) -> str:
    if int(row.get("hash_version") or 0) >= 2:
        return _compute_hash_v2(row, prev_hash)
    return _compute_hash_v1(row, prev_hash)


# ─── Khoá chuỗi ──────────────────────────────────────────────────────────────

def _chain_lock_name(chain_key: str) -> str:
    """Tên named lock (≤ 64 ký tự), tách theo database để nhiều site không đụng nhau."""
    digest = hashlib.sha1(f"{frappe.conf.db_name}|{chain_key or ''}".encode()).hexdigest()
    return f"imm_audit:{digest}"


def _held_locks() -> set[str]:
    held = getattr(frappe.local, _LOCKS_ATTR, None)
    if held is None:
        held = set()
        setattr(frappe.local, _LOCKS_ATTR, held)
    return held


def _release_chain_locks() -> None:
    """Nhả mọi khoá chuỗi đang giữ — gắn vào after_commit / after_rollback."""
    held = _held_locks()
    for name in list(held):
        try:
            frappe.db.sql("SELECT RELEASE_LOCK(%s)", (name,))
        except Exception:  # kết nối đã đóng ⇒ MariaDB tự nhả
            pass
    held.clear()


def _acquire_chain_lock(chain_key: str) -> None:
    """Giữ named lock của chuỗi tới hết transaction hiện tại (idempotent)."""
    name = _chain_lock_name(chain_key)
    held = _held_locks()
    if name in held:
        return
    got = frappe.db.sql("SELECT GET_LOCK(%s, %s)", (name, _LOCK_TIMEOUT_S))[0][0]
    if got != 1:
        nthrow(MSG.IMM16_AUDIT_CHAIN_BUSY, asset=chain_key or "—")
    if not held:
        frappe.db.after_commit.add(_release_chain_locks)
        frappe.db.after_rollback.add(_release_chain_locks)
    held.add(name)


def _chain_where(chain_key: str) -> tuple[str, tuple]:
    if chain_key:
        return "asset = %s", (chain_key,)
    return "(asset IS NULL OR asset = '')", ()


def _latest_prev_hash(asset: str, *, for_update: bool = True) -> str:
    """Hash bản ghi cuối của chuỗi. ``for_update`` = locking read (bản commit mới nhất)."""
    where, params = _chain_where(asset or "")
    lock = " FOR UPDATE" if for_update else ""
    row = frappe.db.sql(
        f"""
        SELECT hash_sha256 FROM `tabIMM Audit Trail`
        WHERE {where} ORDER BY timestamp DESC, creation DESC, name DESC LIMIT 1{lock}
        """,
        params,
        as_dict=True,
    )
    return row[0].hash_sha256 if row else ""


# ─── Ghi ─────────────────────────────────────────────────────────────────────

def log_audit_event(
    asset: str,
    event_type: str,
    actor: str | None = None,
    ref_doctype: str | None = None,
    ref_name: str | None = None,
    change_summary: str = "",
    from_status: str | None = None,
    to_status: str | None = None,
) -> str:
    """Ghi 1 dòng ``IMM Audit Trail`` nối vào chuỗi của ``asset`` (hash v2, có khoá).

    ``asset`` chỉ nhận mã ``AC Asset``; record không gắn tài sản truyền ``""`` và
    để ``ref_doctype``/``ref_name`` mang truy vết. ``event_type`` phải thuộc
    Select options (guard ``tests/guards/test_audit_event_type_options``).
    Trả về ``name`` của dòng audit.
    """
    chain_key = asset or ""
    actor = actor or frappe.session.user
    _acquire_chain_lock(chain_key)
    prev_hash = _latest_prev_hash(chain_key)
    doc = frappe.get_doc({
        "doctype": _DT_AUDIT,
        "asset": chain_key,
        "event_type": event_type,
        "timestamp": now_datetime(),
        "actor": actor,
        "ref_doctype": ref_doctype,
        "ref_name": ref_name,
        "change_summary": change_summary,
        "from_status": from_status,
        "to_status": to_status,
        "ip_address": getattr(frappe.local, "request_ip", None),
        "prev_hash": prev_hash or None,
        "hash_version": HASH_VERSION,
    })
    # Frappe làm sạch HTML trong insert(); làm trước để hash khớp giá trị được lưu.
    doc._sanitize_content()
    doc.hash_sha256 = _compute_hash_v2(doc.as_dict(), prev_hash)
    doc.insert(ignore_permissions=True)
    return doc.name


def create_lifecycle_event(
    asset: str,
    event_type: str,
    actor: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    root_doctype: str | None = None,
    root_record: str | None = None,
    notes: str = "",
) -> str:
    """Ghi 1 dòng ``Asset Lifecycle Event`` (append-only)."""
    doc = frappe.get_doc({
        "doctype": "Asset Lifecycle Event",
        "asset": asset,
        "event_type": event_type,
        "timestamp": now_datetime(),
        "actor": actor or frappe.session.user,
        "from_status": from_status,
        "to_status": to_status,
        "root_doctype": root_doctype,
        "root_record": root_record,
        "notes": notes,
    }).insert(ignore_permissions=True)
    return doc.name


# ─── Verify ──────────────────────────────────────────────────────────────────

def verify_audit_chain(asset: str) -> dict:
    """Kiểm toàn chuỗi của ``asset`` (``""`` = chuỗi sự kiện không gắn tài sản).

    Mỗi dòng được tính lại theo đúng phiên bản hash của nó (v1/v2) và phải trỏ
    ``prev_hash`` về hash dòng trước. Trả ``{"valid", "count", "versions"}``; khi
    gãy thêm ``broken_at`` (name), ``index`` và ``reason``
    (``hash_mismatch`` | ``prev_hash_mismatch``).
    """
    where, params = _chain_where(asset or "")
    rows = frappe.db.sql(
        f"""
        SELECT name, asset, event_type, timestamp, actor, ref_doctype, ref_name,
               from_status, to_status, change_summary, ip_address,
               hash_sha256, prev_hash, hash_version
        FROM `tabIMM Audit Trail`
        WHERE {where} ORDER BY timestamp ASC, creation ASC, name ASC
        """,
        params,
        as_dict=True,
    )
    versions = {"v1": 0, "v2": 0}
    prev = ""
    for idx, r in enumerate(rows):
        is_v2 = int(r.hash_version or 0) >= 2
        versions["v2" if is_v2 else "v1"] += 1
        reason = None
        expected = _expected_hash(r, prev)
        if expected != r.hash_sha256:
            reason = "hash_mismatch"
        elif (is_v2 or prev) and (r.prev_hash or "") != prev:
            reason = "prev_hash_mismatch"
        if reason:
            return {"valid": False, "broken_at": r.name, "index": idx,
                    "reason": reason, "count": len(rows), "versions": versions}
        prev = r.hash_sha256
    return {"valid": True, "count": len(rows), "versions": versions}
