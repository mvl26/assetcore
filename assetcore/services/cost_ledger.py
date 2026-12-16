# Copyright (c) 2026, AssetCore Team
"""IMM-00 / P1-E5 — Sổ chi phí vòng đời (BC-09, ADR-IMM00-E5-01).

``IMM Asset Cost Entry`` là bảng DẪN XUẤT: chỉ module này ghi, từ hook
``on_submit``/``on_cancel`` của chứng từ nguồn (PM Work Order, Asset Repair,
IMM Asset Calibration, IMM Asset Inspection) và lúc mint tài sản (``Mua sắm``).
Cancel chứng từ nguồn ⇒ dòng chuyển ``Cancelled`` (không xoá, không dòng âm).
Ngoại lệ duy nhất: dòng ``Năng lượng, vận hành`` do kế toán nhập tay theo kỳ.

Quy tắc: BR-00-65…70, BR-00-77. Spec: docs/imm-00/02 §P1-E5.3–5.4, 04 §P1-E5.3.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import add_months, cint, flt, getdate, now_datetime, nowdate

from assetcore.repositories.finance_repo import (
    COST_STATUS_ACTIVE,
    COST_STATUS_CANCELLED,
    DT_COST,
    CostEntryRepo,
)
from assetcore.services.shared import legal_config, rbac
from assetcore.services.shared.permissions import rowscoped
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow, nthrow_in_hook

DT_ASSET = "AC Asset"


class CostType:
    """``IMM Asset Cost Entry.cost_type`` — nguyên văn COO §6.3c (đồng bộ Select)."""

    PURCHASE = "Mua sắm"
    INSTALLATION = "Lắp đặt, vận chuyển"
    TRAINING = "Đào tạo"
    PREVENTIVE = "Bảo trì dự phòng"
    REPAIR = "Sửa chữa"
    PARTS = "Phụ tùng, vật tư"
    CALIBRATION = "Hiệu chuẩn"
    INSPECTION = "Kiểm định"
    SERVICE_CONTRACT = "Hợp đồng dịch vụ"
    ENERGY = "Năng lượng, vận hành"
    DISPOSAL = "Xử lý cuối đời"
    PROCEEDS = "Thu từ thanh lý"
    ALL = (PURCHASE, INSTALLATION, TRAINING, PREVENTIVE, REPAIR, PARTS, CALIBRATION,
           INSPECTION, SERVICE_CONTRACT, ENERGY, DISPOSAL, PROCEEDS)
    #: Chi phí vận hành, bảo trì — tử số COSR (04 §P1-E5.3 get_tco).
    OPERATING = (PREVENTIVE, REPAIR, PARTS, CALIBRATION, INSPECTION, SERVICE_CONTRACT)


class CostBearer:
    """Bên chịu chi phí trên chứng từ nguồn (BR-00-69)."""

    HOSPITAL = "Bệnh viện"
    VENDOR = "Nhà cung cấp"
    CONTRACT = "Theo hợp đồng dịch vụ"
    ALL = (HOSPITAL, VENDOR, CONTRACT)


#: Chứng từ nguồn có ô chi phí: trường tài sản, loại chi phí, trường số tiền, trường
#: phụ tùng (tuỳ chọn), trường ngày, miền capability để sửa chi phí.
SOURCE_SPEC: dict[str, dict[str, Any]] = {
    "PM Work Order": {
        "asset": "asset_ref", "cost_type": CostType.PREVENTIVE, "amount": "total_cost",
        "parts": "parts_cost", "date": ("completion_date",), "domain": "pm",
        "inputs": ("labor_cost", "parts_cost", "external_service_cost"),
    },
    "Asset Repair": {
        "asset": "asset_ref", "cost_type": CostType.REPAIR, "amount": "total_repair_cost",
        "parts": "total_parts_cost", "date": ("completion_datetime",), "domain": "repair",
        "inputs": ("labor_cost", "external_service_cost"),
    },
    "IMM Asset Calibration": {
        "asset": "asset", "cost_type": CostType.CALIBRATION, "amount": "calibration_cost",
        "parts": None, "date": ("actual_date", "certificate_date"), "domain": "calibration",
        "inputs": ("calibration_cost",),
    },
    "IMM Asset Inspection": {
        "asset": "asset", "cost_type": CostType.INSPECTION, "amount": "inspection_cost",
        "parts": None, "date": ("inspection_date",), "domain": "inspection",
        "inputs": ("inspection_cost",),
    },
}


# ── Tính tổng trên chứng từ nguồn (hook validate) ────────────────────────────

def compute_source_totals(doc, method: str | None = None) -> None:
    """``validate`` của chứng từ nguồn: tính tổng chỉ đọc + mặc định bên chịu chi phí.

    * PM Work Order: ``total_cost = labor + parts + external``.
    * Asset Repair: ``total_repair_cost = total_parts_cost + labor + external``; bảo hành ⇒
      mặc định ``Nhà cung cấp`` (BR-00-69).
    """
    meta = frappe.get_meta(doc.doctype)
    if doc.doctype == "PM Work Order" and meta.has_field("total_cost"):
        doc.total_cost = _sum(doc, ("labor_cost", "parts_cost", "external_service_cost"))
    elif doc.doctype == "Asset Repair" and meta.has_field("total_repair_cost"):
        doc.total_repair_cost = _sum(doc, ("total_parts_cost", "labor_cost",
                                           "external_service_cost"))
    if meta.has_field("cost_bearer") and not doc.get("cost_bearer"):
        doc.cost_bearer = default_cost_bearer(doc)


def default_cost_bearer(doc) -> str:
    """Bảo hành / thiết bị đặt NCC bảo trì ⇒ ``Nhà cung cấp``; còn lại ``Bệnh viện``."""
    if cint(doc.get("is_warranty_claim")):
        return CostBearer.VENDOR
    from assetcore.services.imm03_placed_maintenance import is_supplier_borne
    if is_supplier_borne(doc):  # P1-E6 QT6 (#24)
        return CostBearer.VENDOR
    return CostBearer.HOSPITAL


def _sum(doc, fields: tuple[str, ...]) -> float:
    return round(sum(flt(doc.get(f)) for f in fields), 2)


# ── Ghi sổ ───────────────────────────────────────────────────────────────────

def record(source_doc, cost_type: str, amount: float, *, asset: str | None = None,
           parts_component: float = 0, posting_date: Any = None,
           cost_bearer: str | None = None, allow_zero: bool = False,
           dedupe: bool = True, note: str = "") -> str | None:
    """Ghi 1 dòng chi phí cho chứng từ nguồn (BR-00-65, 67, 69, 70).

    Bỏ qua (trả ``None``) khi ``amount == 0``, bên chịu ≠ bệnh viện, hoặc dòng
    ``Mua sắm`` của thiết bị bên thứ ba. Idempotent theo (nguồn, ``cost_type``): đã có
    dòng ``Active`` thì trả tên dòng đó.
    """
    amount = round(flt(amount), 2)
    if not amount and not allow_zero:
        # ``allow_zero``: dòng 0 có chủ đích — vd «Mua sắm» = 0 của thiết bị tài trợ (E7 BR-04-44).
        return None
    if cost_bearer and cost_bearer != CostBearer.HOSPITAL:
        return None
    if amount < 0 and cost_type != CostType.PROCEEDS:
        return None
    asset = asset or source_doc.get(SOURCE_SPEC.get(source_doc.doctype, {}).get("asset", "asset"))
    if not asset or not frappe.db.exists(DT_ASSET, asset):
        return None
    if cost_type == CostType.PURCHASE:
        from assetcore.services.imm03_placed import is_third_party
        if is_third_party(asset):
            return None

    if dedupe:
        existing = CostEntryRepo.lock_active(source_doc.doctype, source_doc.name, cost_type)
        if existing:
            return existing

    snap = _asset_snapshot(asset)
    entry = frappe.get_doc({
        "doctype": DT_COST,
        "asset": asset,
        "posting_date": getdate(posting_date or nowdate()),
        "cost_type": cost_type,
        "amount": amount,
        "parts_component": round(flt(parts_component), 2),
        "status": COST_STATUS_ACTIVE,
        "source_doctype": source_doc.doctype,
        "source_name": source_doc.name,
        "is_manual": 0,
        "note": note or "",
        **snap,
    })
    entry.flags.from_cost_ledger = True
    entry.insert(ignore_permissions=True)
    _audit(asset, "cost_entry_recorded", entry.name,
           f"Ghi chi phí «{cost_type}» {amount:,.0f} VND từ {source_doc.doctype} {source_doc.name}")
    return entry.name


def cancel_for_source(source_doctype: str, source_name: str, reason: str = "") -> int:
    """Chứng từ nguồn bị cancel ⇒ mọi dòng ``Active`` chuyển ``Cancelled`` (BR-00-66)."""
    rows = CostEntryRepo.active_for_source(source_doctype, source_name)
    why = reason or f"Huỷ chứng từ nguồn {source_doctype} {source_name}"
    for r in rows:
        frappe.db.set_value(DT_COST, r.name, {
            "status": COST_STATUS_CANCELLED,
            "cancelled_on": now_datetime(),
            "cancel_reason": why,
        })
        _audit(r.asset, "cost_entry_cancelled", r.name,
               f"Huỷ dòng chi phí «{r.cost_type}» {flt(r.amount):,.0f} VND: {why}",
               from_status=COST_STATUS_ACTIVE, to_status=COST_STATUS_CANCELLED)
    return len(rows)


def _asset_snapshot(asset: str) -> dict[str, Any]:
    """Khoa, model, nguồn vốn của tài sản tại ngày ghi (báo cáo theo khoa không lệch)."""
    meta = frappe.get_meta(DT_ASSET)
    fields = ["department", "device_model"]
    if meta.has_field("funding_source"):
        fields.append("funding_source")
    row = frappe.db.get_value(DT_ASSET, asset, fields, as_dict=True) or {}
    return {
        "department": row.get("department") or None,
        "device_model": row.get("device_model") or None,
        "funding_source": row.get("funding_source") or None,
    }


def _audit(asset: str, event_type: str, ref_name: str, summary: str, *,
           from_status: str | None = None, to_status: str | None = None) -> None:
    from assetcore.utils.lifecycle import log_audit_event
    try:
        log_audit_event(asset=asset or "", event_type=event_type, ref_doctype=DT_COST,
                        ref_name=ref_name, change_summary=summary,
                        from_status=from_status, to_status=to_status)
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 cost ledger audit {ref_name}")


# ── Hook chứng từ nguồn ──────────────────────────────────────────────────────

def on_source_submit(doc, method: str | None = None) -> None:
    """``on_submit`` của chứng từ nguồn ⇒ ghi dòng chi phí (best-effort, không chặn submit)."""
    spec = SOURCE_SPEC.get(doc.doctype)
    if not spec or not frappe.get_meta(doc.doctype).has_field(spec["amount"]):
        return
    try:
        compute_source_totals(doc)
        record(
            doc, spec["cost_type"], flt(doc.get(spec["amount"])),
            asset=doc.get(spec["asset"]),
            parts_component=flt(doc.get(spec["parts"])) if spec["parts"] else 0,
            posting_date=_source_date(doc, spec),
            cost_bearer=doc.get("cost_bearer") or default_cost_bearer(doc),
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1-E5 cost ledger {doc.doctype} {doc.name}")


def on_source_cancel(doc, method: str | None = None) -> None:
    """``on_cancel`` của chứng từ nguồn ⇒ huỷ dòng chi phí + bút toán liên quan."""
    cancel_for_source(doc.doctype, doc.name)
    from assetcore.services.accounting import erpnext_adapter
    erpnext_adapter.on_source_cancel(doc.doctype, doc.name)


def _source_date(doc, spec: dict) -> Any:
    for f in spec["date"]:
        if doc.get(f):
            return getdate(doc.get(f))
    return getdate(nowdate())


# ── Controller IMM Asset Cost Entry ──────────────────────────────────────────

def validate_cost_entry(doc) -> None:
    """Chặn tạo/sửa tay dòng do chứng từ sinh (BR-00-65); dòng tay chỉ là năng lượng."""
    if doc.flags.get("from_cost_ledger"):
        return
    if not doc.is_new():
        before = doc.get_doc_before_save()
        if before and not cint(before.is_manual):
            nthrow_in_hook(MSG.COST_SOURCE_IMMUTABLE, name=doc.name,
                           source=f"{before.source_doctype} {before.source_name}")
    if doc.cost_type != CostType.ENERGY:
        nthrow_in_hook(MSG.COST_MANUAL_ONLY_ENERGY)
    if flt(doc.amount) <= 0:
        nthrow_in_hook(MSG.COST_AMOUNT_INVALID, amount=doc.amount)
    if not doc.period_from or not doc.period_to or getdate(doc.period_to) < getdate(doc.period_from):
        nthrow_in_hook(MSG.COST_PERIOD_INVALID)
    doc.is_manual = 1
    # ``status`` khởi đầu ``Active`` = ``default`` của DocType (field read_only) — không gán tay.
    doc.posting_date = doc.posting_date or doc.period_to
    if doc.is_new():
        doc.source_doctype = DT_COST
        for k, v in _asset_snapshot(doc.asset).items():
            doc.set(k, v)


def after_insert_cost_entry(doc) -> None:
    """Dòng nhập tay: ``source_name`` = chính nó (truy vết) + audit."""
    if doc.flags.get("from_cost_ledger"):
        return
    frappe.db.set_value(DT_COST, doc.name, "source_name", doc.name, update_modified=False)
    _audit(doc.asset, "cost_entry_recorded", doc.name,
           f"Nhập tay chi phí «{doc.cost_type}» {flt(doc.amount):,.0f} VND "
           f"kỳ {doc.period_from} → {doc.period_to}")


def on_trash_cost_entry(doc) -> None:
    """Không xoá dòng chi phí (ADR-IMM00-E5-01) — ngoài môi trường test."""
    if frappe.flags.in_test:
        return
    nthrow_in_hook(MSG.COST_SOURCE_IMMUTABLE, name=doc.name,
                   source=f"{doc.source_doctype} {doc.source_name}")


# ── Entrypoint cho API ───────────────────────────────────────────────────────

def record_manual(asset: str, amount: float, period_from: str, period_to: str,
                  note: str = "") -> dict:
    """Kế toán nhập chi phí ``Năng lượng, vận hành`` theo kỳ (BR-00-65)."""
    rbac.require("cost.create_manual")
    # §11.1: chặn khi Hồ sơ bệnh viện chưa đủ (loại hình, chế độ kế toán, cơ quan chủ quản).
    from assetcore.services.hospital_profile import require_complete_profile
    require_complete_profile()
    if not frappe.db.exists(DT_ASSET, asset):
        nthrow(MSG.COST_ASSET_NOT_FOUND, asset=asset)
    doc = frappe.get_doc({
        "doctype": DT_COST, "asset": asset, "cost_type": CostType.ENERGY,
        "amount": flt(amount), "period_from": period_from or None,
        "period_to": period_to or None, "note": note or "",
    })
    doc.insert()
    return {"name": doc.name}


def set_source_costs(doctype: str, name: str, costs: dict) -> dict:
    """Ghi ô chi phí lên phiếu nguồn CHƯA hoàn thành (docstatus 0).

    Phiếu do workflow quản lý ⇒ ghi bằng ``db.set_value`` (không ``save``). Quyền:
    ``<miền>.write`` trên chính phiếu.
    """
    spec = SOURCE_SPEC.get(doctype)
    if not spec or not frappe.get_meta(doctype).has_field(spec["amount"]):
        nthrow(MSG.COST_SOURCE_UNSUPPORTED, doctype=doctype)
    if not frappe.db.exists(doctype, name):
        nthrow(MSG.COST_SOURCE_NOT_FOUND, name=name)
    doc = frappe.get_doc(doctype, name)
    rbac.require(f"{spec['domain']}.write", doc)
    if cint(doc.docstatus) != 0:
        nthrow(MSG.COST_SOURCE_LOCKED, name=name)

    patch: dict[str, Any] = {}
    for f in spec["inputs"]:
        if f in costs:
            val = round(flt(costs.get(f)), 2)
            if val < 0:
                nthrow(MSG.COST_AMOUNT_INVALID, amount=val)
            patch[f] = val
    bearer = costs.get("cost_bearer")
    if bearer:
        if bearer not in CostBearer.ALL:
            nthrow(MSG.COST_SOURCE_UNSUPPORTED, doctype=doctype)
        patch["cost_bearer"] = bearer
    doc.update(patch)
    compute_source_totals(doc)
    out_fields = (*spec["inputs"], spec["amount"], "cost_bearer")
    patch = {f: doc.get(f) for f in dict.fromkeys(out_fields)}
    frappe.db.set_value(doctype, name, patch)
    from assetcore.utils.lifecycle import log_audit_event
    log_audit_event(asset=doc.get(spec["asset"]) or "", event_type="source_cost_updated",
                    ref_doctype=doctype, ref_name=name,
                    change_summary=f"Cập nhật chi phí phiếu: tổng "
                                   f"{flt(doc.get(spec['amount'])):,.0f} VND, "
                                   f"bên chịu {doc.get('cost_bearer')}")
    return {"doctype": doctype, "name": name, **patch, "can_edit_costs": True}


def get_source_costs(doctype: str, name: str) -> dict:
    """Ô chi phí của phiếu nguồn + cờ ``can_edit_costs`` (FE lái nút theo cờ server)."""
    spec = SOURCE_SPEC.get(doctype)
    if not spec or not frappe.get_meta(doctype).has_field(spec["amount"]):
        nthrow(MSG.COST_SOURCE_UNSUPPORTED, doctype=doctype)
    if not frappe.db.exists(doctype, name):
        nthrow(MSG.COST_SOURCE_NOT_FOUND, name=name)
    doc = frappe.get_doc(doctype, name)
    rbac.require(f"{spec['domain']}.read", doc)
    fields = list(dict.fromkeys((*spec["inputs"], spec["amount"], "cost_bearer")))
    data = {f: doc.get(f) for f in fields}
    if spec["parts"] and spec["parts"] not in data:
        data[spec["parts"]] = doc.get(spec["parts"])
    can_edit = cint(doc.docstatus) == 0 and rbac.can(f"{spec['domain']}.write", doc)
    return {"doctype": doctype, "name": name, "total_field": spec["amount"],
            "input_fields": list(spec["inputs"]), **data, "can_edit_costs": bool(can_edit)}


@rowscoped
def list_cost_entries(filters: dict, page: int = 1, page_size: int = 20) -> dict:
    """F-02 — danh sách dòng chi phí (mới nhất trước, BR-00-TL-08).

    ``CostEntryRepo.list`` chạy ``scope="user"`` (``frappe.get_list``) ⇒ persona thiếu
    DocPerm read nhận 403 envelope qua ``@rowscoped`` thay vì PermissionError trần.
    """
    rbac.require("cost.read")
    allowed = ("asset", "device_model", "department", "cost_type", "status")
    flt_: dict[str, Any] = {k: filters[k] for k in allowed if filters.get(k)}
    if "status" not in flt_ and not filters.get("include_cancelled"):
        flt_["status"] = COST_STATUS_ACTIVE
    if filters.get("from_date") and filters.get("to_date"):
        flt_["posting_date"] = ["between", [filters["from_date"], filters["to_date"]]]
    elif filters.get("from_date"):
        flt_["posting_date"] = [">=", filters["from_date"]]
    elif filters.get("to_date"):
        flt_["posting_date"] = ["<=", filters["to_date"]]
    rows, pg = CostEntryRepo.list(
        flt_, page=page, page_size=page_size,
        fields=["name", "asset", "posting_date", "cost_type", "amount", "parts_component",
                "status", "source_doctype", "source_name", "is_manual", "department",
                "device_model", "funding_source", "period_from", "period_to", "note",
                "cancelled_on", "cancel_reason"],
        order_by="posting_date desc, name desc",
    )
    return {"rows": rows, "pagination": pg}


def get_tco(asset: str, from_date: Any = None, to_date: Any = None) -> dict:
    """F-01 — chi phí vòng đời 1 tài sản: tổng theo loại, COSR, so ``tco_5y`` ước tính."""
    rbac.require("cost.read")
    row = frappe.db.get_value(DT_ASSET, asset, ["name", "gross_purchase_amount",
                                                "commissioning_ref"], as_dict=True)
    if not row:
        nthrow(MSG.COST_ASSET_NOT_FOUND, asset=asset)
    by_type = CostEntryRepo.sum_by_type(asset, from_date, to_date)
    gross = flt(row.gross_purchase_amount)
    total = round(sum(by_type.values()), 2)
    operating = sum(v for k, v in by_type.items() if k in CostType.OPERATING)
    estimate = _tco_estimate(row.commissioning_ref)
    return {
        "asset": asset,
        "gross": gross,
        "by_cost_type": by_type,
        "total": total,
        "cosr_pct": round(operating / gross * 100, 2) if gross else None,
        "tco_5y_estimate": estimate,
        "tco_5y_gap": round(total - estimate, 2) if estimate else None,
        "has_entries": bool(by_type),
        "can_create_manual": rbac.can("cost.create_manual"),
    }


def _tco_estimate(commissioning: str | None) -> float | None:
    """TCO 5 năm ước tính: Commissioning → AC Purchase → Decision → Tech Spec → NR."""
    try:
        po = commissioning and frappe.db.get_value("Asset Commissioning", commissioning,
                                                   "po_reference")
        dec = po and frappe.db.get_value("AC Purchase", po, "procurement_decision_ref")
        spec = dec and frappe.db.get_value("IMM Procurement Decision", dec, "spec_ref")
        nr = spec and frappe.db.get_value("IMM Tech Spec", spec, "source_needs_request")
        val = nr and frappe.db.get_value("IMM Needs Request", nr, "tco_5y")
        return flt(val) or None
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E5 tco estimate")
        return None


def _tco_estimates(assets: list[str]) -> dict[str, float]:
    """``tco_5y`` ước tính cho nhiều tài sản — cùng chuỗi với ``_tco_estimate``, truy vấn gộp.

    Tài sản không truy được tới đề xuất nhu cầu có ``tco_5y`` thì không có trong kết quả.
    """
    def hop(doctype: str, keys: set, field: str) -> dict:
        keys = {k for k in keys if k}
        if not keys:
            return {}
        rows = frappe.get_all(doctype, filters={"name": ("in", list(keys))},
                              fields=["name", field])
        return {r.name: r.get(field) for r in rows if r.get(field)}

    if not assets:
        return {}
    try:
        comm = hop(DT_ASSET, set(assets), "commissioning_ref")
        po = hop("Asset Commissioning", set(comm.values()), "po_reference")
        dec = hop("AC Purchase", set(po.values()), "procurement_decision_ref")
        spec = hop("IMM Procurement Decision", set(dec.values()), "spec_ref")
        nr = hop("IMM Tech Spec", set(spec.values()), "source_needs_request")
        tco = hop("IMM Needs Request", set(nr.values()), "tco_5y")
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1 #26 tco estimates")
        return {}
    out = {}
    for a in assets:
        v = tco.get(nr.get(spec.get(dec.get(po.get(comm.get(a))))))
        if flt(v):
            out[a] = flt(v)
    return out


_GROUP_KEYS = {"asset": "asset", "device_model": "device_model", "department": "department"}


def get_tco_report(group_by: str = "asset", from_date: Any = None, to_date: Any = None,
                   department: str | None = None) -> dict:
    """F-04 — báo cáo chi phí vòng đời (BC-09) nhóm theo thiết bị/model/khoa."""
    rbac.require("cost.read")
    key = _GROUP_KEYS.get(group_by)
    if not key:
        nthrow(MSG.COST_REPORT_GROUP_INVALID)
    agg = CostEntryRepo.aggregate(from_date, to_date, department)
    assets = {r.asset for r in agg}
    gross_map = {
        a.name: (flt(a.gross_purchase_amount), a.asset_name)
        for a in frappe.get_all(DT_ASSET, filters={"name": ("in", list(assets) or [""])},
                                fields=["name", "gross_purchase_amount", "asset_name"])
    }
    groups: dict[str, dict[str, Any]] = {}
    for r in agg:
        k = r.get(key) or ""
        g = groups.setdefault(k, {"key": k, "label": k, "assets": {},
                                  "by_cost_type": {}, "total": 0.0})
        if key == "asset":
            g["label"] = gross_map.get(k, (0, k))[1] or k
        g["assets"][r.asset] = g["assets"].get(r.asset, 0.0) + flt(r.total)
        g["by_cost_type"][r.cost_type] = round(g["by_cost_type"].get(r.cost_type, 0) + flt(r.total), 2)
        g["total"] = round(g["total"] + flt(r.total), 2)
    estimates = _tco_estimates(list(assets))
    rows = []
    totals: dict[str, float] = {"gross": 0.0, "total": 0.0, "tco_5y_estimate": 0.0}
    for g in groups.values():
        members = g.pop("assets")
        gross = round(sum(gross_map.get(a, (0, ""))[0] for a in members), 2)
        operating = sum(v for t, v in g["by_cost_type"].items() if t in CostType.OPERATING)
        g["gross"] = gross
        g["cosr_pct"] = round(operating / gross * 100, 2) if gross else None
        # P1 #26: so tco_5y ước tính — chỉ cộng tài sản có ước tính; "thực tế" cũng chỉ tính
        # các tài sản đó (trong nhóm) để chênh lệch không lệch vì tài sản thiếu ước tính.
        est_assets = [a for a in members if a in estimates]
        est = round(sum(estimates[a] for a in est_assets), 2)
        g["asset_count"] = len(members)
        g["tco_5y_asset_count"] = len(est_assets)
        g["tco_5y_estimate"] = est or None
        g["tco_5y_actual"] = round(sum(members[a] for a in est_assets), 2) if est else None
        g["tco_5y_gap"] = round(g["tco_5y_actual"] - est, 2) if est else None
        rows.append(g)
        totals["gross"] += gross
        totals["total"] += g["total"]
        totals["tco_5y_estimate"] += est
        for t, v in g["by_cost_type"].items():
            totals[t] = round(totals.get(t, 0) + v, 2)
    rows.sort(key=lambda x: x["total"], reverse=True)
    return {"group_by": group_by, "cost_types": list(CostType.ALL), "rows": rows,
            "totals": totals}


# ── Scheduler ────────────────────────────────────────────────────────────────

def monthly_repair_cost_alert() -> int:
    """BR-00-77 — chi phí sửa chữa + phụ tùng trong cửa sổ > ngưỡng % nguyên giá ⇒ báo."""
    from assetcore.services.shared.ac_users import ac_user_names
    from assetcore.services.shared.notify_roles import OPS_MANAGER

    today = getdate(nowdate())
    try:
        pct = flt(legal_config.get_parameter("REPAIR_COST_RATIO_ALERT_PCT", today))
        months = cint(legal_config.get_parameter("REPAIR_COST_ALERT_WINDOW_MONTHS", today))
    except Exception:
        frappe.log_error(frappe.get_traceback(), "P1-E5 repair cost alert: thiếu tham số")
        return 0
    since = getdate(add_months(today, -months))
    flagged = [r for r in CostEntryRepo.repair_totals_since(since, (CostType.REPAIR, CostType.PARTS))
               if flt(r.gross) > 0 and flt(r.total) > flt(r.gross) * pct / 100]
    if not flagged:
        return 0
    users = sorted(set().union(*(ac_user_names(role=r) for r in (*OPS_MANAGER, "Norm Manager"))))
    from assetcore.services import notifications
    for r in flagged:
        ratio = flt(r.total) / flt(r.gross) * 100
        subject = f"Chi phí sửa chữa thiết bị {r.asset} vượt {pct:g}% nguyên giá"
        message = (f"Thiết bị {r.asset_name or r.asset}: chi phí sửa chữa {months} tháng gần nhất "
                   f"{flt(r.total):,.0f} VND = {ratio:.1f}% nguyên giá. Cân nhắc lập hồ sơ thanh lý.")
        try:
            if users:
                notifications._dispatch(users, subject, message, frappe.get_doc(DT_ASSET, r.asset))
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"P1-E5 repair cost alert {r.asset}")
        from assetcore.utils.lifecycle import log_audit_event
        log_audit_event(asset=r.asset, event_type="repair_cost_alert", ref_doctype=DT_ASSET,
                        ref_name=r.asset, change_summary=message)
    return len(flagged)


# ── Mint tài sản (IMM-04) ────────────────────────────────────────────────────

def record_purchase(asset: str, commissioning_doc) -> str | None:
    """BR-00-70: dòng ``Mua sắm`` = nguyên giá, nguồn = ``Asset Commissioning``."""
    gross = flt(frappe.db.get_value(DT_ASSET, asset, "gross_purchase_amount"))
    date = frappe.db.get_value(DT_ASSET, asset, "commissioning_date") or nowdate()
    return record(commissioning_doc, CostType.PURCHASE, gross, asset=asset, posting_date=date)


#: Ô chi phí bệnh viện chi ngoài giá mua trên ``Asset Commissioning`` (P1 #26).
COMMISSIONING_EXTRA_COSTS: tuple[tuple[str, str], ...] = (
    ("installation_cost", CostType.INSTALLATION),
    ("training_cost", CostType.TRAINING),
)


def record_commissioning_extras(asset: str, commissioning_doc) -> list[str]:
    """Dòng ``Lắp đặt, vận chuyển`` + ``Đào tạo`` từ nghiệm thu (bỏ ô trống/0).

    Nguồn = ``Asset Commissioning`` ⇒ huỷ nghiệm thu thì huỷ theo (``on_commissioning_cancel``).
    """
    meta = frappe.get_meta(commissioning_doc.doctype)
    date = frappe.db.get_value(DT_ASSET, asset, "commissioning_date") or nowdate()
    out = []
    for field, cost_type in COMMISSIONING_EXTRA_COSTS:
        if not meta.has_field(field):
            continue
        name = record(commissioning_doc, cost_type, flt(commissioning_doc.get(field)),
                      asset=asset, posting_date=date)
        if name:
            out.append(name)
    return out


def on_commissioning_cancel(doc, method: str | None = None) -> None:
    """``on_cancel`` của ``Asset Commissioning`` ⇒ huỷ các dòng chi phí lấy nguồn từ nó."""
    cancel_for_source(doc.doctype, doc.name)


# ── Hợp đồng dịch vụ (P1 #26) ────────────────────────────────────────────────

DT_SERVICE_CONTRACT = "Service Contract"


def service_contract_allocation(doc) -> dict[str, float]:
    """Chia đều ``contract_value`` cho các tài sản trong ``covered_assets``.

    Phần lẻ do làm tròn dồn vào tài sản cuối để tổng khớp giá trị hợp đồng. Hợp đồng không
    có giá trị hoặc không có tài sản ⇒ rỗng.
    """
    assets = list(dict.fromkeys(r.get("asset") for r in (doc.get("covered_assets") or [])
                                if r.get("asset")))
    value = round(flt(doc.get("contract_value")), 2)
    if not assets or value <= 0:
        return {}
    share = round(value / len(assets), 2)
    alloc = {a: share for a in assets}
    alloc[assets[-1]] = round(value - share * (len(assets) - 1), 2)
    return alloc


def sync_service_contract_costs(doc, method: str | None = None) -> int:
    """``on_update`` của ``Service Contract`` ⇒ sổ chi phí khớp phân bổ hiện tại.

    Phân bổ không đổi ⇒ không làm gì. Đổi giá trị / danh sách tài sản ⇒ huỷ dòng cũ, ghi lại
    (lịch sử huỷ vẫn còn trong sổ). Ngày ghi = ngày bắt đầu hợp đồng (hoặc ngày ký).
    """
    try:
        want = service_contract_allocation(doc)
        have = {r.asset: round(flt(r.amount), 2)
                for r in CostEntryRepo.active_for_source(doc.doctype, doc.name)}
        if want == have:
            return 0
        if have:
            cancel_for_source(doc.doctype, doc.name,
                              f"Cập nhật phân bổ hợp đồng dịch vụ {doc.name}")
        date = doc.get("contract_start") or doc.get("sign_date") or nowdate()
        n = 0
        for asset, amount in want.items():
            if record(doc, CostType.SERVICE_CONTRACT, amount, asset=asset, posting_date=date,
                      dedupe=False, note=f"Phân bổ đều hợp đồng {doc.name}"):
                n += 1
        return n
    except Exception:
        frappe.log_error(frappe.get_traceback(), f"P1 #26 service contract cost {doc.name}")
        return 0

