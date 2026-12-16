# Copyright (c) 2026, AssetCore Team
"""Ghim ``IMM Hospital Profile`` (Single dùng chung của site) cho test — cô lập khỏi cấu hình site.

Hồ sơ bệnh viện do QTV khai trên UI (chế độ kế toán TT 24/2024 ⇒ hao mòn TT 141/2025,
``norm_check_enabled`` ⇒ định mức TT 10/2026 chặn đề xuất...). Test đo luật KHÁC
(khấu hao cổ điển theo Category, quy trình IMM-01...) không được đỏ/xanh theo cấu hình
đó. Helper ghim các trường cần thiết về giá trị test chỉ định, rồi trả lại ĐÚNG trạng
thái cũ (kể cả "chưa từng lưu" — không có dòng ``tabSingles``, vì ``_build`` của
``services.hospital_profile`` suy mặc định khác nhau giữa "trống" và "chưa lưu").

Ghi/khôi phục thẳng ``tabSingles`` (không đi qua ``set_single_value``) để không đổi
``modified`` của hồ sơ thật. Luôn COMMIT rồi mới xoá cache Redis: cache hồ sơ dùng
chung với process khác (web server) — xoá trước khi commit thì process đó có thể nạp
lại giá trị cũ (TTL 1 giờ) và test vẫn thấy cấu hình site (xem commit 0114272).

Dùng::

    def setUpModule():
        pin_hospital_profile(LEGACY_DEPRECIATION, cleanup=unittest.addModuleCleanup)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pin_hospital_profile(LEGACY_DEPRECIATION, cleanup=cls.addClassCleanup)
"""
from __future__ import annotations

from typing import Any, Callable

import frappe

_PROFILE = "IMM Hospital Profile"
_HP_CACHE = "ac_hospital_profile"

LEGACY_DEPRECIATION: dict[str, Any] = {
    # Không phải TT 24/2024 ⇒ ``depreciation_tt141.is_tt141_regime()`` False ⇒ lịch khấu
    # hao theo cấu hình Category/asset (đường mà các test khấu hao cổ điển đo).
    "accounting_regime": "",
    "wear_posting_frequency": "Tháng",
    "pause_wear_when_out_of_service": 1,
    "erpnext_posting_enabled": 0,
}
"""Chế độ khấu hao cổ điển — như hồ sơ chưa khai chế độ kế toán."""

NORM_CHECK_OFF: dict[str, Any] = {"norm_check_enabled": 0}
"""Định mức TT 10/2026 chỉ cảnh báo, không chặn (kiểm định mức: tests/imm01/test_imm01_norm.py)."""

Snapshot = dict[str, Any]


def _flush() -> None:
    frappe.db.commit()
    frappe.db.value_cache.pop(_PROFILE, None)
    frappe.cache.delete_value(_HP_CACHE)
    frappe.clear_document_cache(_PROFILE, _PROFILE)


def _write_rows(values: dict[str, Any]) -> None:
    """Ghi thẳng ``tabSingles``; giá trị ``None`` ⇒ không có dòng (trạng thái "chưa lưu")."""
    fields = list(values)
    frappe.db.sql(
        "DELETE FROM `tabSingles` WHERE doctype=%s AND field IN %s", (_PROFILE, tuple(fields))
    )
    for field, value in values.items():
        if value is None:
            continue
        frappe.db.sql(
            "INSERT INTO `tabSingles` (doctype, field, value) VALUES (%s, %s, %s)",
            (_PROFILE, field, value),
        )


def snapshot_hospital_profile(fields: list[str]) -> Snapshot:
    """Giá trị thô hiện tại của ``fields`` (``None`` = chưa có dòng ``tabSingles``)."""
    rows = dict(frappe.db.sql(
        "SELECT field, value FROM `tabSingles` WHERE doctype=%s AND field IN %s",
        (_PROFILE, tuple(fields)),
    ))
    return {f: rows.get(f) for f in fields}


def restore_hospital_profile(snapshot: Snapshot) -> None:
    """Trả hồ sơ về đúng ``snapshot`` (commit + xoá cache)."""
    _write_rows(snapshot)
    _flush()


def pin_hospital_profile(values: dict[str, Any],
                         *, cleanup: Callable[..., None] | None = None) -> Snapshot:
    """Ghim ``values`` lên hồ sơ bệnh viện (commit + xoá cache), trả snapshot giá trị cũ.

    ``cleanup``: hàm đăng ký dọn (``cls.addClassCleanup`` / ``unittest.addModuleCleanup``
    / ``self.addCleanup``) — được gọi với ``restore_hospital_profile(snapshot)`` để luôn
    khôi phục, kể cả khi ``setUpClass``/``setUpModule`` lỗi giữa chừng.
    """
    snap = snapshot_hospital_profile(list(values))
    if cleanup is not None:
        cleanup(restore_hospital_profile, snap)
    _write_rows({k: (None if v is None else str(v)) for k, v in values.items()})
    _flush()
    return snap
