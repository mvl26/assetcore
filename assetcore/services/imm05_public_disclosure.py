# Copyright (c) 2026, AssetCore Team
"""IMM-05 / P1 #17 — công khai tài sản công theo NĐ 186/2025/NĐ-CP Đ104–Đ105.

Ba phần, mỗi phần một ``IMM Report Template`` có phiên bản (như BC-15 — Nhà nước đổi mẫu thì
thêm phiên bản, không sửa code):

* ``PUBLIC_DISCLOSURE_FORMATION`` — tình hình **hình thành** trong kỳ: tài sản đưa vào sử dụng
  theo nguồn hình thành (mua sắm, nhận tài trợ/viện trợ, điều chuyển đến…). Nguồn: sổ tài sản
  ``AC Asset`` (``asset_origin``, ``funding_source``) + hồ sơ tài trợ ``IMM Donation Offer``.
* ``PUBLIC_DISCLOSURE_USAGE`` — tình hình **quản lý, sử dụng** tại cuối kỳ, tổng theo loại tài
  sản: số lượng, nguyên giá, hao mòn lũy kế (sổ hao mòn đã chạy), giá trị còn lại, tình trạng.
* ``PUBLIC_DISCLOSURE_DISPOSAL`` — tình hình **xử lý** trong kỳ: ``Asset Decommission`` đã duyệt
  (thanh lý, điều chuyển, tiêu hủy, bán…) + ``IMM Asset Loss Case`` đã ghi giảm (mất).

Số hiệu mẫu và bộ cột theo NĐ 186 / TT 120 **chưa được kế toán xác nhận** ⇒ mẫu khởi tạo ghi
``form_no = "Chờ xác nhận"``; báo cáo trả cờ ``form_confirmed`` để màn hình nhắc. Phạm vi tài sản,
kỳ báo cáo và quyền đọc dùng chung với BC-15 (``imm05_public_asset``).
"""
from __future__ import annotations

import frappe
from frappe.utils import flt, getdate

from assetcore.services import imm05_public_asset as bc15
from assetcore.services import imm05_stocktake as stk

DT_DONATION = "IMM Donation Offer"

FORMATION = "PUBLIC_DISCLOSURE_FORMATION"
USAGE = "PUBLIC_DISCLOSURE_USAGE"
DISPOSAL = "PUBLIC_DISCLOSURE_DISPOSAL"
SECTIONS: tuple[tuple[str, str], ...] = (
    ("formation", FORMATION), ("usage", USAGE), ("disposal", DISPOSAL))
#: ``form_no`` của mẫu khởi tạo khi số hiệu mẫu chưa được xác nhận.
FORM_PENDING = "Chờ xác nhận"

_IN_USE = {"Đang sử dụng"}
_BROKEN = {"Hỏng, đang sửa chữa"}


def _public_assets(p_to) -> list[dict]:
    """Tài sản công (loại bên thứ ba / đánh dấu không phải tài sản công) — như BC-15."""
    optional = bc15._optional_fields()
    fields = ["name", "asset_name", "asset_code", "asset_category", "department",
              "lifecycle_status", "gross_purchase_amount", "accumulated_depreciation",
              "in_service_date", "commissioning_date", "purchase_date"] + optional
    if frappe.get_meta(bc15.DT_ASSET).has_field("donation_offer"):
        fields.append("donation_offer")
    rows = frappe.get_all(bc15.DT_ASSET, filters=[[bc15.DT_ASSET, "docstatus", "<", 2]],
                          fields=fields, order_by="asset_category asc, name asc",
                          limit_page_length=0)
    return [a for a in rows if bc15._is_public(a, optional)
            and bc15._in_service(a) and getdate(bc15._in_service(a)) <= p_to]


def _template(code: str, p_to) -> dict:
    tpl = stk.resolve_template(code, None, p_to)
    return {"name": tpl.name, "report_name": tpl.report_name, "form_no": tpl.form_no or "",
            "version": tpl.version, "columns": stk.template_columns(tpl.name),
            "form_confirmed": bool(tpl.form_no) and tpl.form_no != FORM_PENDING}


def _formation(assets: list[dict], p_from, p_to, cats: dict) -> list[dict]:
    donors = {}
    offers = {a.get("donation_offer") for a in assets if a.get("donation_offer")}
    if offers:
        donors = {d.name: d for d in frappe.get_all(
            DT_DONATION, filters={"name": ("in", list(offers))},
            fields=["name", "donor_name", "decision_no", "decision_date"])}
    rows = []
    for a in assets:
        start = getdate(bc15._in_service(a))
        if not p_from <= start <= p_to:
            continue
        d = donors.get(a.get("donation_offer"))
        rows.append({
            "asset_code": a.asset_code or a.name, "asset": a.name, "asset_name": a.asset_name,
            "asset_category": cats.get(a.asset_category) or "",
            "asset_origin": a.get("asset_origin") or bc15.DEFAULT_ORIGIN,
            "funding_source": a.get("funding_source") or "", "formed_on": str(start),
            "original_cost": flt(a.gross_purchase_amount),
            "source_ref": (f"{d.donor_name} — QĐ {d.decision_no}" if d and d.decision_no
                           else (d.donor_name if d else "")),
            "note": "",
        })
    return rows


def _usage(assets: list[dict], p_from, p_to, cats: dict) -> list[dict]:
    gone = bc15._decommission_dates([a.name for a in assets])
    live = [a for a in assets if not (gone.get(a.name) and getdate(gone[a.name]) <= p_to)]
    wear = bc15._wear_until([a.name for a in live], p_to)
    out: dict[str, dict] = {}
    for a in live:
        cost = flt(a.gross_purchase_amount)
        acc = wear.get(a.name, flt(a.accumulated_depreciation))
        cond = bc15._CONDITION.get(a.lifecycle_status, a.lifecycle_status or "")
        g = out.setdefault(a.asset_category or "", {
            "asset_category": cats.get(a.asset_category) or "", "qty": 0, "original_cost": 0.0,
            "accumulated_wear": 0.0, "residual_value": 0.0, "in_use_qty": 0,
            "broken_qty": 0, "not_in_use_qty": 0, "note": ""})
        g["qty"] += 1
        g["original_cost"] += cost
        g["accumulated_wear"] += acc
        g["residual_value"] += max(cost - acc, 0)
        key = "in_use_qty" if cond in _IN_USE else "broken_qty" if cond in _BROKEN else "not_in_use_qty"
        g[key] += 1
    return sorted(out.values(), key=lambda g: g["asset_category"])


def _disposal(p_from, p_to) -> list[dict]:
    rows = []
    for d in frappe.get_all(
            bc15.DT_DECOM, filters={"docstatus": 1},
            fields=["name", "asset", "asset_name_snapshot", "disposal_type", "decision_no",
                    "decision_date", "execution_done_date", "decommissioned_on",
                    "original_cost", "net_book_value", "proceeds_amount", "disposal_cost",
                    "proceeds_handling"], limit_page_length=0):
        on = d.execution_done_date or d.decommissioned_on or d.decision_date
        if not on or not p_from <= getdate(on) <= p_to:
            continue
        rows.append({"asset": d.asset, "asset_name": d.asset_name_snapshot or "",
                     "disposal_form": d.disposal_type or "", "decision_no": d.decision_no or "",
                     "decision_date": str(d.decision_date or ""), "disposed_on": str(getdate(on)),
                     "original_cost": flt(d.original_cost), "residual_value": flt(d.net_book_value),
                     "proceeds_amount": flt(d.proceeds_amount),
                     "disposal_cost": flt(d.disposal_cost),
                     "proceeds_handling": d.proceeds_handling or "", "note": d.name})
    for c in frappe.get_all(
            bc15.DT_LOSS, filters={"docstatus": 1, "book_writeoff_date": ("between", [p_from, p_to])},
            fields=["name", "asset", "asset_name", "decision_no", "decision_date",
                    "book_writeoff_date", "book_value", "book_residual_value",
                    "compensation_amount"], limit_page_length=0):
        rows.append({"asset": c.asset, "asset_name": c.asset_name or "",
                     "disposal_form": "Tài sản bị mất", "decision_no": c.decision_no or "",
                     "decision_date": str(c.decision_date or ""),
                     "disposed_on": str(c.book_writeoff_date), "original_cost": flt(c.book_value),
                     "residual_value": flt(c.book_residual_value),
                     "proceeds_amount": flt(c.compensation_amount), "disposal_cost": 0.0,
                     "proceeds_handling": "", "note": c.name})
    codes = dict(frappe.get_all(bc15.DT_ASSET, filters={"name": ("in", [r["asset"] for r in rows])},
                                fields=["name", "asset_code"], as_list=True)) if rows else {}
    for r in rows:
        r["asset_code"] = codes.get(r["asset"]) or r["asset"]
    return sorted(rows, key=lambda r: (r["disposed_on"], r["asset_code"]))


def _totals(rows: list[dict]) -> dict[str, float]:
    keys = {k for r in rows for k, v in r.items() if isinstance(v, (int, float)) and k != "stt"}
    return {k: sum(flt(r.get(k)) for r in rows) for k in sorted(keys)}


def build_disclosure(period_from: str | None = None, period_to: str | None = None) -> dict:
    """Ba phần công khai (hình thành · sử dụng · xử lý) theo cột của mẫu đang hiệu lực."""
    bc15._require_read()
    bc15._require_public()
    p_from, p_to = bc15._period(period_from, period_to)
    assets = _public_assets(p_to)
    cats = stk.Repo.names("AC Asset Category", {a.asset_category for a in assets},
                          "category_name")
    data = {"formation": _formation(assets, p_from, p_to, cats),
            "usage": _usage(assets, p_from, p_to, cats),
            "disposal": _disposal(p_from, p_to)}
    sections = {}
    for key, code in SECTIONS:
        rows = data[key]
        for i, r in enumerate(rows, start=1):
            r["stt"] = i
        sections[key] = {"template": _template(code, p_to), "rows": rows,
                         "totals": _totals(rows), "count": len(rows)}
    return {"period_from": str(p_from), "period_to": str(p_to), "sections": sections,
            "legal_basis": "NĐ 186/2025/NĐ-CP Đ104–Đ105",
            "excluded_note": "Không gồm thiết bị đặt, mượn, thuê của bên thứ ba (BR-03-15)."}


_SHEETS = {"formation": "Hinh thanh", "usage": "Su dung", "disposal": "Xu ly"}


def export_disclosure(period_from: str | None = None,
                      period_to: str | None = None) -> tuple[str, bytes]:
    """.xlsx — mỗi phần một sheet, tiêu đề = tên mẫu + số hiệu/phiên bản, cột theo mẫu."""
    import io

    from openpyxl import Workbook

    rep = build_disclosure(period_from, period_to)
    wb = Workbook()
    wb.remove(wb.active)
    for key, _code in SECTIONS:
        sec = rep["sections"][key]
        tpl, cols = sec["template"], sec["template"]["columns"]
        ws = wb.create_sheet(_SHEETS[key])
        form = tpl["form_no"] if tpl["form_confirmed"] else f"Số hiệu mẫu: {FORM_PENDING}"
        head = [[f"{tpl['report_name']} ({form}; phiên bản {tpl['version']})"],
                [f"Kỳ {rep['period_from']} – {rep['period_to']} · {rep['legal_basis']}"],
                [c["label"] for c in cols]]
        body = [[r.get(c["key"], "") for c in cols] for r in sec["rows"]]
        total = [sec["totals"].get(c["key"], "") for c in cols]
        if cols:
            total[0] = "Tổng cộng"
        for row in stk.xlsx_safe(head + body + [total]):
            ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    return f"cong-khai-tai-san-cong-{rep['period_to'][:4]}.xlsx", buf.getvalue()
