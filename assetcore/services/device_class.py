# Copyright (c) 2026, AssetCore Team
"""IMM-05 / P1-E1 (NT-05) — phân loại TTBYT A/B/C/D theo NĐ 98/2021/NĐ-CP Đ4–Đ7.

Nghiệp vụ (docs/imm-05/02_Analysis_Design.md §P1-E1):

- BR-05-26: ``IMM Device Model.byt_device_class`` bắt buộc, chỉ A/B/C/D.
- BR-05-27: ``AC Asset.byt_device_class`` chỉ đọc, luôn theo model.
- BR-05-32: ``classification_basis`` bắt buộc mọi loại; ``classification_doc`` bắt buộc C/D.
- BR-05-33: đổi loại trên model ⇒ ``IMM Audit Trail`` (cũ → mới) + tài sản nhận loại mới.
- BR-05-34: báo cáo danh mục thiết bị theo loại.
- ADR-IMM05-08: ``risk_classification`` (trục SLA nội bộ) suy từ loại A–D qua MỘT bảng
  :data:`BytDeviceClass.RISK_BY_CLASS`; bức xạ KHÔNG nâng mức rủi ro.

Controller ``imm_device_model.py`` chỉ uỷ quyền về đây (3-tier).
"""
from __future__ import annotations

import frappe
from frappe.utils import nowdate

from assetcore.services.shared.constants import BytDeviceClass
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow_in_hook

_DT_MODEL = "IMM Device Model"
_DT_ASSET = "AC Asset"
_DT_DOCUMENT = "Asset Document"

#: Nhận diện tài liệu "Giấy phép lưu hành" trong ``Asset Document.doc_type_detail``.
_REGISTRATION_DOC_PATTERN = "%lưu hành%"
_DOC_ACTIVE_STATE = "Active"


def risk_for_class(byt_class: str | None) -> str:
    """Mức rủi ro nội bộ (trục SLA) suy từ loại A–D; rỗng nếu chưa phân loại."""
    return BytDeviceClass.RISK_BY_CLASS.get((byt_class or "").strip(), "")


def validate_device_model(doc) -> None:
    """Hook ``validate`` của ``IMM Device Model`` — BR-05-26, BR-05-32, ADR-IMM05-08.

    Chạy TRƯỚC kiểm tra ``reqd`` của Frappe ⇒ người dùng nhận thông điệp nêu NĐ98 thay
    cho câu "thiếu giá trị" chung chung.
    """
    cls = (doc.get("byt_device_class") or "").strip()
    if not cls:
        nthrow_in_hook(MSG.IMM05_DEVICE_CLASS_REQUIRED, model=doc.get("model_name") or doc.name or "")
    if cls not in BytDeviceClass.ALL:
        nthrow_in_hook(MSG.IMM05_DEVICE_CLASS_INVALID, value=cls)
    if not (doc.get("classification_basis") or "").strip():
        nthrow_in_hook(MSG.IMM05_CLASSIFICATION_BASIS_REQUIRED, cls=cls)
    if cls in BytDeviceClass.HIGH and not (doc.get("classification_doc") or "").strip():
        nthrow_in_hook(MSG.IMM05_CLASSIFICATION_DOC_REQUIRED, cls=cls)
    doc.risk_classification = risk_for_class(cls)


def on_device_model_update(doc) -> None:
    """Hook ``on_update`` — BR-05-27, BR-05-33.

    Đổi loại trên model đã có ⇒ ghi audit (cũ → mới) và cập nhật mọi tài sản của model
    (``byt_device_class`` + ``risk_classification``). Model mới tạo: chưa có tài sản,
    không ghi audit phân loại.
    """
    before = doc.get_doc_before_save()
    if not before:
        return
    old_cls = before.get("byt_device_class") or ""
    new_cls = doc.get("byt_device_class") or ""
    if old_cls == new_cls:
        return
    from assetcore.utils.lifecycle import log_audit_event

    log_audit_event(
        asset="",
        event_type="System",
        ref_doctype=_DT_MODEL,
        ref_name=doc.name,
        from_status=old_cls,
        to_status=new_cls,
        change_summary=(
            f"Đổi loại TTBYT (NĐ98) của model {doc.name}: {old_cls or '—'} → {new_cls}"
        ),
    )
    sync_assets_of_model(doc.name, new_cls)


def sync_assets_of_model(device_model: str, byt_class: str) -> int:
    """Ghi lại loại + mức rủi ro cho mọi tài sản của model; trả số dòng đã đổi.

    Ghi thẳng cột (không qua controller AC Asset): đây là trường dẫn xuất từ model,
    không phải thao tác nghiệp vụ trên tài sản.
    """
    risk = risk_for_class(byt_class)
    frappe.db.sql(
        "UPDATE `tabAC Asset` SET byt_device_class = %s, risk_classification = %s"
        " WHERE device_model = %s AND (IFNULL(byt_device_class, '') != %s"
        " OR IFNULL(risk_classification, '') != %s)",
        (byt_class, risk, device_model, byt_class, risk),
    )
    return frappe.db.sql("SELECT ROW_COUNT()")[0][0] or 0


def _registration_from_documents(models: list[str]) -> dict[str, dict]:
    """Số lưu hành còn hiệu lực từ ``Asset Document`` (nguồn chính, OQ-E1-03)."""
    if not models:
        return {}
    rows = frappe.get_all(
        _DT_DOCUMENT,
        filters={
            "model_ref": ["in", models],
            "doc_type_detail": ["like", _REGISTRATION_DOC_PATTERN],
            "workflow_state": _DOC_ACTIVE_STATE,
        },
        or_filters=[["expiry_date", "is", "not set"], ["expiry_date", ">=", nowdate()]],
        fields=["model_ref", "doc_number", "expiry_date"],
        order_by="expiry_date desc",
        ignore_permissions=True,
    )
    out: dict[str, dict] = {}
    for r in rows:
        out.setdefault(r.model_ref, {"registration_no": r.doc_number or "",
                                     "registration_expiry": r.expiry_date})
    return out


def get_device_class_register(filters: dict | None = None) -> dict:
    """BR-05-34 — "Danh mục thiết bị theo loại A/B/C/D".

    Một dòng / (loại × khoa × model): số lượng tài sản, số lưu hành, hạn số lưu hành và
    nguồn (``Asset Document`` → ``Device Model`` → rỗng). Đếm qua ``frappe.get_list``
    dưới quyền người gọi (row-scope áp dụng như danh sách tài sản).

    Filter nhận: ``byt_device_class``, ``department``, ``device_model`` (str | list).
    """
    filters = dict(filters or {})
    asset_filters: dict = {"device_model": ["is", "set"]}
    if filters.get("byt_device_class"):
        asset_filters["byt_device_class"] = filters["byt_device_class"]
    if filters.get("department"):
        asset_filters["department"] = filters["department"]
    if filters.get("device_model"):
        dm = filters["device_model"]
        asset_filters["device_model"] = ["in", dm] if isinstance(dm, (list, tuple)) else dm

    assets = frappe.get_list(
        _DT_ASSET,
        filters=asset_filters,
        fields=["device_model", "department", "byt_device_class"],
        limit_page_length=0,
    )
    groups: dict[tuple, int] = {}
    for a in assets:
        key = (a.byt_device_class or "", a.department or "", a.device_model)
        groups[key] = groups.get(key, 0) + 1

    models = sorted({k[2] for k in groups})
    model_info = {
        m.name: m for m in frappe.get_all(
            _DT_MODEL, filters={"name": ["in", models]},
            fields=["name", "model_name", "manufacturer", "registration_no", "registration_expiry"],
            ignore_permissions=True,
        )
    } if models else {}
    doc_reg = _registration_from_documents(models)
    depts = sorted({k[1] for k in groups if k[1]})
    dept_names = dict(frappe.get_all(
        "AC Department", filters={"name": ["in", depts]},
        fields=["name", "department_name"], as_list=True, ignore_permissions=True,
    )) if depts else {}

    rows: list[dict] = []
    totals: dict[str, int] = {}
    for (cls, dept, model), count in sorted(groups.items()):
        info = model_info.get(model) or frappe._dict()
        if model in doc_reg:
            reg = doc_reg[model]
            source = "Asset Document"
        elif info.get("registration_no"):
            reg = {"registration_no": info.registration_no,
                   "registration_expiry": info.registration_expiry}
            source = "Device Model"
        else:
            reg = {"registration_no": "", "registration_expiry": None}
            source = ""
        rows.append({
            "byt_device_class": cls,
            "department": dept,
            "department_name": dept_names.get(dept) or dept,
            "device_model": model,
            "model_name": info.get("model_name") or model,
            "manufacturer": info.get("manufacturer") or "",
            "asset_count": count,
            "registration_no": reg["registration_no"],
            "registration_expiry": str(reg["registration_expiry"]) if reg["registration_expiry"] else "",
            "registration_source": source,
        })
        totals[cls] = totals.get(cls, 0) + count
    return {"rows": rows, "totals": totals, "total_assets": sum(totals.values())}
