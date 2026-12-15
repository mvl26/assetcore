# Copyright (c) 2026, AssetCore Team
"""Repository — IMM-10 thu hồi (P1-E8): ``IMM Recall Notice`` + ``IMM Recall Asset Action``.

Chỉ đọc/ghi DB, không luật nghiệp vụ (luật ở ``services/recall.py``).
"""
from __future__ import annotations

import frappe

from .base import BaseRepository

DT_NOTICE = "IMM Recall Notice"
DT_ACTION = "IMM Recall Asset Action"
DT_MODEL_ROW = "IMM Recall Affected Model"
DT_ASSET = "AC Asset"

#: Trường tài sản dùng để đối chiếu (BR-10-09) + ghi vào dòng xử lý.
ASSET_MATCH_FIELDS = ("name", "asset_name", "device_model", "manufacturer_sn", "lot_no",
                      "manufacturing_date", "software_version", "lifecycle_status",
                      "department", "location")


class RecallNoticeRepo(BaseRepository):
    DOCTYPE = DT_NOTICE

    @staticmethod
    def affected_models(notice: str) -> list[str]:
        """Model bị ảnh hưởng (bảng con) — giữ thứ tự nhập, bỏ trùng."""
        rows = frappe.get_all(DT_MODEL_ROW, filters={"parent": notice, "parenttype": DT_NOTICE},
                              pluck="device_model", order_by="idx asc")
        return list(dict.fromkeys(r for r in rows if r))

    @staticmethod
    def notices_for_model(model: str, states: tuple[str, ...]) -> list[str]:
        """Thông báo ở ``states`` có ``model`` trong bảng model bị ảnh hưởng."""
        if not model:
            return []
        parents = frappe.get_all(DT_MODEL_ROW, filters={"device_model": model,
                                                        "parenttype": DT_NOTICE},
                                 pluck="parent", distinct=True)
        if not parents:
            return []
        return frappe.get_all(DT_NOTICE, filters={"name": ("in", parents),
                                                  "workflow_state": ("in", list(states))},
                              pluck="name", order_by="published_date desc, name desc")


class RecallActionRepo(BaseRepository):
    DOCTYPE = DT_ACTION

    @staticmethod
    def for_notice(notice: str, fields: list[str] | None = None) -> list[dict]:
        return frappe.get_all(DT_ACTION, filters={"recall_notice": notice},
                              fields=fields or ["name", "asset", "action_status"],
                              order_by="creation asc")

    @staticmethod
    def existing_assets(notice: str) -> dict[str, dict]:
        """``{asset: {name, action_status}}`` các dòng đã có của thông báo."""
        return {r.asset: r for r in frappe.get_all(
            DT_ACTION, filters={"recall_notice": notice},
            fields=["name", "asset", "action_status"])}

    @staticmethod
    def count_by_status(notice: str) -> dict[str, int]:
        rows = frappe.db.sql(
            "SELECT action_status, COUNT(*) FROM `tabIMM Recall Asset Action`"
            " WHERE recall_notice = %s GROUP BY action_status", (notice,))
        return {s: int(c) for s, c in rows}

    @staticmethod
    def open_for_asset(asset: str, open_states: tuple[str, ...]) -> list[dict]:
        return frappe.get_all(DT_ACTION, filters={"asset": asset,
                                                  "action_status": ("in", list(open_states))},
                              fields=["name", "recall_notice", "action_status", "is_blocked"])

    @staticmethod
    def linked_repairs() -> set[str]:
        return {r for r in frappe.get_all(DT_ACTION, filters={"linked_repair": ("is", "set")},
                                          pluck="linked_repair") if r}


class RecallAssetRepo:
    """Đọc ``AC Asset`` cho đối chiếu thu hồi."""

    @staticmethod
    def candidates(models: list[str]) -> list[dict]:
        """Tài sản thuộc các model, trừ ``Decommissioned`` (BR-10-11)."""
        if not models:
            return []
        return frappe.get_all(DT_ASSET, filters={
            "device_model": ("in", models), "lifecycle_status": ("!=", "Decommissioned"),
        }, fields=list(ASSET_MATCH_FIELDS), order_by="name asc", limit_page_length=0)

    @staticmethod
    def get(asset: str) -> dict | None:
        return frappe.db.get_value(DT_ASSET, asset, list(ASSET_MATCH_FIELDS), as_dict=True)

    @staticmethod
    def serial_owners(serials: list[str]) -> set[str]:
        """Serial (chuẩn hoá chữ hoa) có trong sổ tài sản — để liệt kê serial không tìm thấy."""
        if not serials:
            return set()
        rows = frappe.db.sql(
            "SELECT UPPER(TRIM(manufacturer_sn)) FROM `tabAC Asset`"
            " WHERE UPPER(TRIM(manufacturer_sn)) IN %(s)s", {"s": tuple(serials)})
        return {r[0] for r in rows if r[0]}
