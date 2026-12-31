# Copyright (c) 2026, AssetCore Team
"""Các bước chung của thao tác trên phiếu: kiểm quyền, lấy phiếu, đổi trạng thái.

Dùng cho các nghiệp vụ nhỏ của đợt 5 (kiểm tra đầu ca, liều kế, ngân
sách năm, hạn mức duyệt chi, hỏi giá). Quyền luôn đọc từ DocPerm, không so tên role.
Phiếu có duyệt thì đổi trạng thái qua ``move`` (quy trình trong
``fixtures/imm_ops_approval_workflow.json``), không gán tay.
"""
from __future__ import annotations

from typing import Any

import frappe
from frappe.utils import cint

from assetcore.services.shared.state import action_for, transition_to
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

PAGE_MAX = 100


def need(doctype: str, ptype: str, doc: Any = None) -> None:
    """Chặn khi người đăng nhập không có quyền ``ptype`` trên ``doctype`` (hoặc ``doc``)."""
    if not frappe.has_permission(doctype, ptype, doc=doc):
        nthrow(MSG.OPS_FORBIDDEN)


def load(repo, name: str, label: str, ptype: str = "read"):
    """Lấy phiếu kèm kiểm quyền; không có ⇒ lỗi 404 nêu ``label``."""
    need(repo.DOCTYPE, ptype)
    doc = repo.get(name)
    if not doc:
        nthrow(MSG.OPS_NOT_FOUND, label=label, name=name)
    need(repo.DOCTYPE, ptype, doc)
    return doc


def bad_state(label: str, state: str) -> None:
    """Thao tác không hợp với trạng thái hiện tại của phiếu."""
    nthrow(MSG.OPS_BAD_STATE, label=label, state=state)


def move(repo, doc, target: str, **values: Any):
    """Ghi ``values`` rồi đưa phiếu sang trạng thái ``target`` theo quy trình duyệt.

    Tra đường đi TRƯỚC khi ghi: người dùng không được chuyển thì phiếu giữ nguyên, không
    lưu dở dang. ``apply_workflow`` nạp lại bản ghi từ CSDL nên phải lưu trước.
    """
    if action_for(doc, target):
        doc.update(values)
        repo.save(doc)
    return transition_to(doc, target)


def page(page_no: Any, size: Any) -> tuple[int, int]:
    """Chuẩn hoá tham số phân trang, chặn trần 100 dòng."""
    return max(1, cint(page_no) or 1), max(1, min(cint(size) or 20, PAGE_MAX))


def names_of(doctype: str, field: str, ids) -> dict[str, str]:
    """``{mã: tên hiển thị}`` cho một loạt mã (không N+1)."""
    ids = [i for i in set(ids) if i]
    if not ids:
        return {}
    return {r.name: r.get(field) or r.name for r in frappe.get_all(
        doctype, filters={"name": ["in", ids]}, fields=["name", field], limit_page_length=0)}
