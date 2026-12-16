# Copyright (c) 2026, AssetCore Team
"""IMM-05 §P1-E3 / BC-15 — báo cáo kê khai, tình hình quản lý, sử dụng tài sản công.

Nghiệp vụ: docs/imm-05/02_Analysis_Design.md §P1-E3 (BR-05-BC15-01…08).
Căn cứ: NĐ 186/2025/NĐ-CP Đ104–Đ106; TT 120/2025/TT-BTC (mẫu biểu); TT 141/2025/TT-BTC
Phụ lục 1 (hao mòn). Cột báo cáo đọc từ ``IMM Report Template`` mã ``BC15_PUBLIC_ASSET``
(COO §11.3) — Nhà nước đổi mẫu thì thêm phiên bản, không sửa code.

Trường ``is_public_asset``/``asset_origin``/``national_db_code``/``funding_source`` của
``AC Asset`` do E5 bổ sung: service chỉ đọc khi cột đã tồn tại (``has_field``).

Đây là bản BC-15 DUY NHẤT (PO chốt 16/12/2026): bản ``finance.get_public_asset_declaration``
của E5 đã bỏ, route ``/finance/public-asset-declaration`` chuyển hướng về đây. Cột nguồn vốn
(``funding_source``), nguồn hình thành (``asset_origin``), mã CSDL quốc gia
(``national_db_code``) lấy từ trường E5; tổng hợp theo nguồn vốn ở ``by_funding_source``.
Số hiệu mẫu TT 120/2025 chưa được kế toán xác nhận ⇒ ``form_no`` của mẫu vẫn là mã nội bộ.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint, flt, getdate, nowdate

from assetcore.services import imm05_stocktake as stk
from assetcore.services.shared import rbac
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

DT_ASSET = "AC Asset"
DT_DEP = "AC Asset Depreciation Schedule"
DT_DECOM = "Asset Decommission"
DT_LOSS = "IMM Asset Loss Case"
REPORT_CODE = "BC15_PUBLIC_ASSET"
DEFAULT_ORIGIN = "Mua sắm"

_OPTIONAL = ("is_public_asset", "asset_origin", "national_db_code", "funding_source",
             "ownership")
_CONDITION = {
    "Active": "Đang sử dụng", "Under Maintenance": "Đang sử dụng", "Calibrating": "Đang sử dụng",
    "Under Repair": "Hỏng, đang sửa chữa", "Out of Service": "Không sử dụng",
    "Commissioned": "Chưa sử dụng", "Draft": "Chưa sử dụng",
    "Decommissioned": "Đã xử lý",
}


def _can_read() -> bool:
    """Kiểm kê (``stocktake.read``) HOẶC kế toán chi phí (``cost.read`` — DocPerm IMM Asset
    Cost Entry của Asset Accountant). Gate theo capability, không so tên role."""
    return rbac.can("stocktake.read") or rbac.can("cost.read")


def _require_read() -> None:
    if not _can_read():
        frappe.throw(frappe._("Không đủ quyền: stocktake.read / cost.read"), frappe.PermissionError)


def _period(period_from: str | None, period_to: str | None):
    today = getdate(nowdate())
    p_to = getdate(period_to) if period_to else getdate(f"{today.year - 1}-12-31")
    p_from = getdate(period_from) if period_from else getdate(f"{p_to.year}-01-01")
    if p_from > p_to:
        nthrow(MSG.IMM05_BC15_PERIOD_INVALID, period_from=p_from.strftime("%d/%m/%Y"),
               period_to=p_to.strftime("%d/%m/%Y"))
    return p_from, p_to


def _require_public() -> None:
    """BR-05-BC15-01 — chỉ đơn vị công lập (``public_asset_rules_apply``); §11.1 hồ sơ đủ."""
    from assetcore.services.hospital_profile import public_asset_rules_apply, require_complete_profile

    require_complete_profile()
    if not public_asset_rules_apply():
        nthrow(MSG.IMM05_BC15_NOT_PUBLIC)


def _optional_fields() -> list[str]:
    meta = frappe.get_meta(DT_ASSET)
    return [f for f in _OPTIONAL if meta.has_field(f)]


def _in_service(a) -> Any:
    return a.get("in_service_date") or a.get("commissioning_date") or a.get("purchase_date")


def _is_public(a, optional: list[str]) -> bool:
    """BR-05-BC15-02 — loại tài sản bên thứ ba và tài sản đánh dấu không phải tài sản công."""
    from assetcore.services.imm03_placed import is_third_party

    if is_third_party(a):
        return False
    if "is_public_asset" in optional and a.get("is_public_asset") is not None:
        return bool(cint(a.get("is_public_asset")))
    return True


def _wear_until(assets: list[str], p_to) -> dict[str, float]:
    """Hao mòn lũy kế tới cuối kỳ từ sổ hao mòn đã chạy (BR-05-BC15-04)."""
    if not assets:
        return {}
    rows = frappe.db.sql(
        f"""SELECT parent, SUM(depreciation_amount) FROM `tab{DT_DEP}`
            WHERE parent IN %s AND scheduled_date <= %s AND status = 'Executed'
            GROUP BY parent""", (tuple(assets), p_to))
    return {r[0]: flt(r[1]) for r in rows}


def _disposal_form(asset: str) -> str:
    if frappe.db.exists(DT_LOSS, {"asset": asset, "workflow_state": "Written Off"}):
        return "Tài sản bị mất"
    method = frappe.db.get_value(DT_DECOM, {"asset": asset, "docstatus": 1}, "disposal_method")
    if method:
        return f"Thanh lý — {method}"
    return "Giảm khác"


def build_report(period_from: str | None = None, period_to: str | None = None,
                 department: str | None = None, category: str | None = None,
                 funding_source: str | None = None, asset_origin: str | None = None) -> dict:
    """R-01 — danh sách tài sản công + biến động tăng/giảm trong kỳ + tổng theo nguồn vốn."""
    _require_read()
    _require_public()
    p_from, p_to = _period(period_from, period_to)
    tpl = stk.resolve_template(REPORT_CODE, None, p_to)
    columns = stk.template_columns(tpl.name)
    optional = _optional_fields()
    fields = ["name", "asset_name", "asset_code", "asset_category", "department",
              "lifecycle_status", "gross_purchase_amount", "accumulated_depreciation",
              "current_book_value", "in_service_date", "commissioning_date", "purchase_date",
              "docstatus", "modified"] + optional
    filters: list = [[DT_ASSET, "docstatus", "<", 2]]
    if department:
        filters.append([DT_ASSET, "department", "=", department])
    if category:
        filters.append([DT_ASSET, "asset_category", "=", category])
    if funding_source and "funding_source" in optional:
        filters.append([DT_ASSET, "funding_source", "=", funding_source])
    if asset_origin and "asset_origin" in optional:
        filters.append([DT_ASSET, "asset_origin", "=", asset_origin])
    assets = [a for a in frappe.get_all(DT_ASSET, filters=filters, fields=fields,
                                        order_by="asset_category asc, name asc",
                                        limit_page_length=0) if _is_public(a, optional)]
    decom = _decommission_dates([a.name for a in assets])
    wear = _wear_until([a.name for a in assets], p_to)
    deps = stk.Repo.names("AC Department", {a.department for a in assets}, "department_name")
    cats = stk.Repo.names("AC Asset Category", {a.asset_category for a in assets},
                          "category_name")
    rows, increases, decreases = [], [], []
    for a in assets:
        start = _in_service(a)
        if not start or getdate(start) > p_to:
            continue
        gone = decom.get(a.name)
        if gone and getdate(gone) < p_from:
            continue  # đã giảm trước kỳ
        cost = flt(a.gross_purchase_amount)
        acc = wear.get(a.name, flt(a.accumulated_depreciation))
        origin = a.get("asset_origin") or DEFAULT_ORIGIN
        row = {
            "asset_code": a.asset_code or a.name, "asset": a.name,
            "national_db_code": a.get("national_db_code") or "",
            "asset_name": a.asset_name, "asset_category": cats.get(a.asset_category) or "",
            "department": deps.get(a.department) or a.department or "",
            "in_service_year": getdate(start).year,
            "funding_source": a.get("funding_source") or "", "asset_origin": origin,
            "original_cost": cost, "accumulated_wear": acc, "residual_value": max(cost - acc, 0),
            "condition": _CONDITION.get(a.lifecycle_status, a.lifecycle_status or ""),
            "note": "",
        }
        if p_from <= getdate(start) <= p_to:
            increases.append({**row, "date": str(getdate(start)), "reason": origin})
        if gone and p_from <= getdate(gone) <= p_to:
            decreases.append({**row, "date": str(getdate(gone)), "reason": _disposal_form(a.name)})
            row["note"] = "Đã giảm trong kỳ"
        rows.append(row)
    for i, r in enumerate(rows, start=1):
        r["stt"] = i
    totals = {k: sum(flt(r[k]) for r in rows) for k in ("original_cost", "accumulated_wear",
                                                       "residual_value")}
    return {
        "period_from": str(p_from), "period_to": str(p_to),
        "template": {"name": tpl.name, "report_name": tpl.report_name, "form_no": tpl.form_no,
                     "version": tpl.version},
        "columns": columns, "rows": rows, "totals": totals, "count": len(rows),
        "increases": _group(increases), "decreases": _group(decreases),
        "increase_rows": increases, "decrease_rows": decreases,
        "by_funding_source": _by_funding_source(rows),
        "deadline": _deadline(p_to),
        "filter_options": _filter_options(optional),
        "excluded_note": "Không gồm thiết bị đặt, mượn, thuê của bên thứ ba (BR-03-15).",
    }


def _by_funding_source(rows: list[dict]) -> list[dict]:
    """Tổng nguyên giá / hao mòn / còn lại theo nguồn vốn (``""`` = chưa ghi nguồn vốn)."""
    out: dict[str, dict] = {}
    for r in rows:
        key = r.get("funding_source") or ""
        g = out.setdefault(key, {"funding_source": key, "count": 0, "original_cost": 0.0,
                                 "accumulated_wear": 0.0, "residual_value": 0.0})
        g["count"] += 1
        for k in ("original_cost", "accumulated_wear", "residual_value"):
            g[k] += flt(r[k])
    return sorted(out.values(), key=lambda g: (g["funding_source"] == "", g["funding_source"]))


def _filter_options(optional: list[str]) -> dict[str, list[str]]:
    """Giá trị lọc nguồn vốn / nguồn hình thành đọc từ Select của ``AC Asset`` (SSoT JSON)."""
    meta = frappe.get_meta(DT_ASSET)
    return {f: [o for o in (meta.get_field(f).options or "").split("\n") if o]
            for f in ("funding_source", "asset_origin") if f in optional}


def _deadline(p_to) -> str | None:
    """Hạn nộp kỳ này theo ``IMM Hospital Profile.report_deadlines`` (mã ``REPORT_CODE``);
    ``None`` khi chưa khai (Q6 — hạn do kế toán/cơ quan chủ quản xác nhận)."""
    from frappe.utils import add_days

    from assetcore.repositories.config_repo import HospitalProfileRepo
    from assetcore.services.report_deadline import next_due_date

    for row in HospitalProfileRepo.report_deadlines():
        if (row.get("report_code") or "").upper() == REPORT_CODE and cint(row.get("is_active")):
            due = next_due_date(row, getdate(add_days(p_to, 1)))
            if due:
                return str(due)
    return None


def _group(items: list[dict]) -> list[dict]:
    out: dict[str, dict] = {}
    for r in items:
        g = out.setdefault(r["reason"], {"reason": r["reason"], "count": 0, "original_cost": 0.0})
        g["count"] += 1
        g["original_cost"] += flt(r["original_cost"])
    return sorted(out.values(), key=lambda g: g["reason"])


def _decommission_dates(assets: list[str]) -> dict[str, Any]:
    """Ngày tài sản vào Decommissioned (sự kiện vòng đời gần nhất)."""
    if not assets:
        return {}
    rows = frappe.db.sql(
        """SELECT asset, MAX(timestamp) FROM `tabAsset Lifecycle Event`
           WHERE asset IN %s AND to_status = 'Decommissioned' GROUP BY asset""",
        (tuple(assets),))
    return {r[0]: r[1] for r in rows if r[1]}


def export_report(period_from: str | None = None, period_to: str | None = None,
                  department: str | None = None, category: str | None = None,
                  funding_source: str | None = None,
                  asset_origin: str | None = None) -> tuple[str, bytes]:
    """R-02 — .xlsx đúng thứ tự cột của mẫu (sheet «Danh sách», «Biến động»)."""
    from frappe.utils.xlsxutils import make_xlsx
    from openpyxl import load_workbook

    from assetcore.services.imm05_stocktake import xlsx_safe

    rep = build_report(period_from, period_to, department, category, funding_source, asset_origin)
    cols = rep["columns"]
    data = [[c["label"] for c in cols]]
    for r in rep["rows"]:
        data.append([r.get(c["key"], "") for c in cols])
    total_row = [rep["totals"].get(c["key"], "") for c in cols]
    if cols:
        total_row[0] = "Tổng cộng"
    data.append(total_row)
    first = make_xlsx(xlsx_safe(data), "Danh sach")
    moves = [["Loại biến động", "Ngày", "Mã tài sản", "Tên tài sản", "Lý do / hình thức",
              "Nguyên giá"]]
    for kind, items in (("Tăng", rep["increase_rows"]), ("Giảm", rep["decrease_rows"])):
        for r in items:
            moves.append([kind, r["date"], r["asset_code"], r["asset_name"], r["reason"],
                          r["original_cost"]])
    second = make_xlsx(xlsx_safe(moves), "Bien dong")
    wb = load_workbook(first)
    src = load_workbook(second).active
    ws = wb.create_sheet("Bien dong")
    for row in src.iter_rows(values_only=True):
        ws.append(list(row))
    ws_fs = wb.create_sheet("Theo nguon von")
    for row in xlsx_safe([["Nguồn vốn", "Số lượng", "Nguyên giá", "Hao mòn lũy kế", "Giá trị còn lại"]]
                         + [[g["funding_source"] or "Chưa ghi nguồn vốn", g["count"], g["original_cost"],
                             g["accumulated_wear"], g["residual_value"]]
                            for g in rep["by_funding_source"]]):
        ws_fs.append(list(row))
    import io

    buf = io.BytesIO()
    wb.save(buf)
    return f"bc15-ke-khai-tai-san-cong-{rep['period_to'][:4]}.xlsx", buf.getvalue()
