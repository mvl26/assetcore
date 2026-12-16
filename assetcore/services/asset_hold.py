# Copyright (c) 2026, AssetCore Team
"""Khoá ngừng hoạt động NHIỀU NGUỒN cho AC Asset (BR-00-59).

Vấn đề cũ: nguồn đang giữ thiết bị ở "Out of Service" được SUY RA từ ``root_doctype`` của
lifecycle event gần nhất (``imm11._oos_hold_source``). Khi hai nguồn cùng khoá (vd hiệu
chuẩn hỏng + sự cố, sau này cả kiểm định E2 và thu hồi E8), nguồn đến sau đè nguồn trước:
hệ thống không biết ai còn giữ khoá, và nguồn nào gỡ trước thì thiết bị trở lại hoạt động
dù nguồn kia chưa gỡ.

Mô hình: mỗi nguồn khoá = 1 bản ghi ``AC Asset Service Hold`` (asset, source_doctype,
source_name, reason, is_active + truy vết đặt/gỡ). Bất biến:

  * Thiết bị CHỈ trở lại Active khi MỌI khoá đã gỡ (cổng nằm ở
    ``imm00.transition_asset_status`` — đường ghi trạng thái duy nhất của AC Asset).
  * ``AC Asset.out_of_service_reason`` là rollup CHỈ ĐỌC các khoá đang hiệu lực.
  * Không xoá khoá — gỡ = ``is_active=0`` + người/giờ gỡ (lịch sử là bằng chứng audit).
  * Mọi lần đặt/gỡ ghi ``IMM Audit Trail`` qua ``log_audit_event`` (chuỗi hash).

Gỡ khoá theo 2 cách:
  1. **Tường minh** — nguồn tự gỡ (``release_holds``), vd hiệu chuẩn lại đạt.
  2. **Đối soát** (``reconcile_holds``) — nguồn VẬN HÀNH (sự cố / sửa chữa / phiếu PM) đã
     đóng thì khoá của nó hết hiệu lực. Nguồn quản trị (hiệu chuẩn, khoá tay, và các nguồn
     pháp lý sau này) KHÔNG tự gỡ theo trạng thái — phải gỡ tường minh.

Module này KHÔNG có endpoint ``@frappe.whitelist`` — chỉ service nội bộ gọi.
"""
from __future__ import annotations

from typing import Callable

import frappe
from frappe.utils import now_datetime

from assetcore.services.shared.constants import HoldReason
from assetcore.utils.lifecycle import log_audit_event

DOCTYPE = "AC Asset Service Hold"
_DT_ASSET = "AC Asset"
_AUDIT_EVENT = "State Change"

#: Nhãn VI của nguồn khoá — dùng cho out_of_service_reason và ghi chú lifecycle.
SOURCE_LABELS: dict[str, str] = {
    "Incident Report": "Sự cố (IMM-12)",
    "Asset Repair": "Sửa chữa (IMM-09)",
    "PM Work Order": "Bảo trì (IMM-08)",
    "IMM Asset Calibration": "Hiệu chuẩn (IMM-11)",
    "AC Asset": "Khoá thủ công",
    # P1-E2 (ADR-IMM11-14): nguồn QUẢN TRỊ/pháp lý — KHÔNG thêm vào _OPERATIONAL_SOURCE_OPEN.
    "IMM Asset Inspection": "Kiểm định (IMM-11)",
    # P1-E8 (BR-10-12/13): nguồn QUẢN TRỊ — chỉ gỡ khi dòng thu hồi đã khắc phục/không bị ảnh hưởng.
    "IMM Recall Asset Action": "Thu hồi (IMM-10)",
    # P1-E4 (BR-14-26): nguồn QUẢN TRỊ — "Chờ xử lý"; KHÔNG thêm vào _OPERATIONAL_SOURCE_OPEN.
    "Asset Decommission": "Chờ xử lý tài sản (IMM-14)",
}

# Phiếu PM / sửa chữa được coi là đã giải quyết khi ở các trạng thái này. "Cannot Repair"
# CỐ Ý không có trong danh sách: thiết bị không sửa được thì khoá phải còn nguyên.
_PM_RESOLVED = ("Completed", "Cancelled")
_REPAIR_RESOLVED = ("Completed", "Cancelled")


def source_label(source_doctype: str) -> str:
    """Nhãn VI cho loại nguồn khoá (fallback: chính tên doctype)."""
    return SOURCE_LABELS.get(source_doctype or "", source_doctype or "Không rõ")


def resolve_reason_code(source_doctype: str, reason_code: str | None = None) -> str:
    """Lý do có cấu trúc (§10.1, #30): giá trị truyền vào nếu hợp lệ, không thì theo nguồn.

    Nguồn lạ (doctype tương lai chưa có trong ``HoldReason.BY_SOURCE``) ⇒ ``Other`` — không
    bao giờ để trống, để báo cáo đếm theo lý do luôn đủ.
    """
    if reason_code in HoldReason.ALL:
        return reason_code
    return HoldReason.BY_SOURCE.get(source_doctype or "", HoldReason.OTHER)


def reason_code_label(reason_code: str | None) -> str:
    """Nhãn VI của lý do có cấu trúc (rỗng ⇒ "Khác")."""
    return HoldReason.LABELS.get(reason_code or "", HoldReason.LABELS[HoldReason.OTHER])


# ─── Đọc ─────────────────────────────────────────────────────────────────────

def active_holds(asset: str) -> list[dict]:
    """Các khoá đang hiệu lực của thiết bị, cũ nhất trước."""
    if not asset:
        return []
    return frappe.get_all(
        DOCTYPE,
        filters={"asset": asset, "is_active": 1},
        fields=["name", "source_doctype", "source_name", "reason_code", "reason", "placed_at",
                "placed_by"],
        order_by="placed_at asc, creation asc",
    )


def list_holds(asset: str, *, include_released: bool = True, limit: int = 50) -> list[dict]:
    """Khoá của thiết bị cho màn chi tiết tài sản: đang hiệu lực trước, rồi lịch sử mới nhất.

    Mỗi dòng kèm nhãn VI của nguồn và lý do. Chỉ đọc; quyền đọc tài sản do endpoint gọi
    kiểm (``api.imm00.get_asset``).
    """
    if not asset:
        return []
    filters: dict = {"asset": asset}
    if not include_released:
        filters["is_active"] = 1
    rows = frappe.get_all(
        DOCTYPE,
        filters=filters,
        fields=["name", "is_active", "source_doctype", "source_name", "reason_code", "reason",
                "placed_at", "placed_by", "released_at", "released_by", "release_note"],
        order_by="is_active desc, placed_at desc, creation desc",
        limit_page_length=limit,
    )
    for r in rows:
        r["is_active"] = int(r.get("is_active") or 0)
        r["reason_code"] = r.get("reason_code") or resolve_reason_code(r.get("source_doctype"))
        r["reason_label"] = reason_code_label(r["reason_code"])
        r["source_label"] = source_label(r.get("source_doctype"))
    return rows


def has_active_hold(asset: str, source_doctype: str | None = None) -> bool:
    filters: dict = {"asset": asset, "is_active": 1}
    if source_doctype:
        filters["source_doctype"] = source_doctype
    return bool(frappe.db.exists(DOCTYPE, filters))


def format_reason(holds: list[dict]) -> str:
    """Chuỗi rollup cho ``out_of_service_reason`` — 1 dòng / khoá."""
    lines = []
    for h in holds:
        line = f"{source_label(h['source_doctype'])}: {h['source_name']}"
        if h.get("reason"):
            line += f" — {h['reason']}"
        lines.append(line)
    return "\n".join(lines)


def blocking_text(holds: list[dict]) -> str:
    """Danh sách khoá cho câu thông báo chặn (một dòng, ngăn bằng «; »): bỏ dấu câu cuối
    của từng lý do để câu bao ngoài không thành «..» (C10)."""
    return "; ".join(line.rstrip(" .;") for line in format_reason(holds).split("\n"))


def sync_out_of_service_reason(asset: str) -> str:
    """Tính lại ``AC Asset.out_of_service_reason`` từ các khoá đang hiệu lực."""
    text = format_reason(active_holds(asset))
    if (frappe.db.get_value(_DT_ASSET, asset, "out_of_service_reason") or "") != text:
        frappe.db.set_value(_DT_ASSET, asset, "out_of_service_reason", text, update_modified=False)
    return text


# ─── Ghi ─────────────────────────────────────────────────────────────────────

def place_hold(
    asset: str,
    source_doctype: str,
    source_name: str,
    *,
    reason: str = "",
    reason_code: str | None = None,
    actor: str | None = None,
) -> str:
    """Đặt khoá ngừng hoạt động của 1 nguồn. Idempotent theo (asset, nguồn).

    ``reason_code`` (``HoldReason``): bỏ trống ⇒ suy từ loại nguồn (``resolve_reason_code``).

    Returns: tên bản ghi khoá (khoá đã có ⇒ trả khoá cũ, không ghi audit lặp).
    """
    existing = frappe.db.get_value(DOCTYPE, {
        "asset": asset, "source_doctype": source_doctype,
        "source_name": source_name, "is_active": 1,
    }, "name")
    if existing:
        return existing

    actor = actor or frappe.session.user
    doc = frappe.get_doc({
        "doctype": DOCTYPE,
        "naming_series": "ASH-.YYYY.-.######",
        "asset": asset,
        "source_doctype": source_doctype,
        "source_name": source_name,
        "reason_code": resolve_reason_code(source_doctype, reason_code),
        "reason": (reason or "")[:1000],
        "is_active": 1,
        "placed_at": now_datetime(),
        "placed_by": actor,
    })
    doc.flags.ignore_links = True  # nguồn có thể là doctype tương lai (E2/E8) chưa cài
    doc.insert(ignore_permissions=True)
    log_audit_event(
        asset=asset, event_type=_AUDIT_EVENT, actor=actor,
        ref_doctype=DOCTYPE, ref_name=doc.name,
        change_summary=(
            f"Đặt khoá ngừng hoạt động — {source_label(source_doctype)}: {source_name}. "
            f"{reason or ''}"
        ).strip(),
    )
    sync_out_of_service_reason(asset)
    return doc.name


def _release(rows: list[str], asset: str, *, actor: str, note: str) -> int:
    ts = now_datetime()
    for name in rows:
        src = frappe.db.get_value(DOCTYPE, name, ["source_doctype", "source_name"], as_dict=True)
        frappe.db.set_value(DOCTYPE, name, {
            "is_active": 0,
            "released_at": ts,
            "released_by": actor,
            "release_note": (note or "")[:1000],
        })
        log_audit_event(
            asset=asset, event_type=_AUDIT_EVENT, actor=actor,
            ref_doctype=DOCTYPE, ref_name=name,
            change_summary=(
                f"Gỡ khoá ngừng hoạt động — {source_label(src.source_doctype)}: "
                f"{src.source_name}. {note or ''}"
            ).strip(),
        )
    if rows:
        sync_out_of_service_reason(asset)
    return len(rows)


def release_holds(
    asset: str,
    source_doctype: str,
    source_name: str | None = None,
    *,
    actor: str | None = None,
    note: str = "",
) -> int:
    """Gỡ khoá của một nguồn (``source_name=None`` ⇒ mọi khoá cùng loại nguồn).

    Returns: số khoá đã gỡ.
    """
    filters: dict = {"asset": asset, "source_doctype": source_doctype, "is_active": 1}
    if source_name:
        filters["source_name"] = source_name
    rows = frappe.get_all(DOCTYPE, filters=filters, pluck="name")
    return _release(rows, asset, actor=actor or frappe.session.user, note=note)


def release_all_holds(asset: str, *, actor: str | None = None, note: str = "") -> int:
    """Gỡ MỌI khoá (vd thiết bị thanh lý — khoá không còn ý nghĩa vận hành)."""
    rows = frappe.get_all(DOCTYPE, filters={"asset": asset, "is_active": 1}, pluck="name")
    return _release(rows, asset, actor=actor or frappe.session.user, note=note)


# ─── Đối soát nguồn vận hành ─────────────────────────────────────────────────

def _incident_open(name: str) -> bool:
    from assetcore.services.imm12 import INCIDENT_OPEN_STATES  # noqa: PLC0415
    return frappe.db.get_value("Incident Report", name, "status") in INCIDENT_OPEN_STATES


def _repair_open(name: str) -> bool:
    return frappe.db.get_value("Asset Repair", name, "status") not in _REPAIR_RESOLVED


def _pm_open(name: str) -> bool:
    return frappe.db.get_value("PM Work Order", name, "status") not in _PM_RESOLVED


#: Nguồn VẬN HÀNH: khoá tự hết hiệu lực khi phiếu nguồn đã đóng/huỷ. Nguồn không có
#: trong bảng này (hiệu chuẩn, khoá tay, nguồn pháp lý) chỉ gỡ được tường minh.
_OPERATIONAL_SOURCE_OPEN: dict[str, Callable[[str], bool]] = {
    "Incident Report": _incident_open,
    "Asset Repair": _repair_open,
    "PM Work Order": _pm_open,
}


def stale_holds(asset: str) -> list[str]:
    """Khoá của nguồn vận hành đã đóng (hoặc phiếu nguồn không còn tồn tại). Chỉ đọc."""
    stale: list[str] = []
    for h in active_holds(asset):
        is_open = _OPERATIONAL_SOURCE_OPEN.get(h["source_doctype"])
        if is_open is None:
            continue
        if not frappe.db.exists(h["source_doctype"], h["source_name"]) or not is_open(h["source_name"]):
            stale.append(h["name"])
    return stale


def blocking_holds(asset: str, *, except_source: tuple[str, str] | None = None) -> list[dict]:
    """Khoá vẫn còn giữ thiết bị nếu nguồn ``except_source`` gỡ khoá của mình. Chỉ đọc."""
    stale = set(stale_holds(asset))
    return [
        h for h in active_holds(asset)
        if h["name"] not in stale
        and (h["source_doctype"], h["source_name"]) != except_source
    ]


def reconcile_holds(asset: str, *, actor: str | None = None) -> int:
    """Gỡ khoá của nguồn vận hành đã đóng. Returns: số khoá đã gỡ."""
    return _release(stale_holds(asset), asset, actor=actor or frappe.session.user,
                    note="Tự gỡ: phiếu nguồn đã đóng")
