"""P1-E1 — chuyển phân loại TBYT sang loại A–D theo NĐ 98/2021 (BR-05-30, ADR-IMM05-09).

Chạy SAU khi DocType JSON đã sync (``[post_model_sync]``):

1. KHÔNG ghi giá trị vào ``byt_device_class`` — Class I–III (quốc tế) không quy đổi tự
   động được sang A–D; kỹ sư nhập lại theo hồ sơ số lưu hành.
2. ``Asset Commissioning.risk_class`` giờ là trường suy từ model (A–D): bản ghi đang là
   ``Radiation`` → ``''`` (thông tin bức xạ đã nằm ở ``is_radiation_device``); nhãn cũ
   ``Class I/II/III`` cũng → ``''`` (không còn là lựa chọn hợp lệ, không quy đổi).
3. Ghi log số model còn thiếu ``byt_device_class`` để kỹ sư nhập lại.

Idempotent: chạy lại không đổi dữ liệu (số bản ghi xoá nhãn lần 2 = 0).
"""
from __future__ import annotations

import frappe

_LEGACY_CLASSES = ("Class I", "Class II", "Class III")


def run() -> dict:
    """Thực thi patch, trả số liệu để log/test (TC-IMM05-E1-09)."""
    radiation = legacy = 0
    if frappe.db.table_exists("Asset Commissioning"):
        radiation = len(frappe.db.sql(
            "SELECT name FROM `tabAsset Commissioning` WHERE risk_class = 'Radiation'"))
        if radiation:
            frappe.db.sql(
                "UPDATE `tabAsset Commissioning` SET risk_class = '' WHERE risk_class = 'Radiation'")
        legacy = len(frappe.db.sql(
            "SELECT name FROM `tabAsset Commissioning` WHERE risk_class IN %s", (_LEGACY_CLASSES,)))
        if legacy:
            frappe.db.sql(
                "UPDATE `tabAsset Commissioning` SET risk_class = '' WHERE risk_class IN %s",
                (_LEGACY_CLASSES,))
    missing = 0
    if frappe.db.table_exists("IMM Device Model") and frappe.db.has_column(
        "IMM Device Model", "byt_device_class"
    ):
        missing = frappe.db.count("IMM Device Model", {"byt_device_class": ["in", ["", None]]})
    return {"radiation_cleared": radiation, "legacy_class_cleared": legacy,
            "models_missing_class": missing}


def execute() -> None:
    """Entry point Frappe patch."""
    out = run()
    print(
        "[P1-E1] risk_class Radiation→'': {radiation_cleared}; Class I–III→'': "
        "{legacy_class_cleared}; model thiếu byt_device_class (cần kỹ sư nhập lại): "
        "{models_missing_class}".format(**out)
    )
