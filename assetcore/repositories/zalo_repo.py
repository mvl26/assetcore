# Copyright (c) 2026, AssetCore Team
"""Repository — cấu hình Zalo (IMM-00)."""
from __future__ import annotations

import frappe

DT_ZALO = "IMM Zalo Settings"


class ZaloSettingsRepo:
    DOCTYPE = DT_ZALO

    @staticmethod
    def get():
        return frappe.get_single(DT_ZALO)

    @staticmethod
    def is_enabled() -> bool:
        return bool(int(frappe.db.get_single_value(DT_ZALO, "enabled") or 0))

    @staticmethod
    def save_tokens(access: str, refresh: str, expires_at) -> None:
        """Lưu cặp mã mới NGAY: mã làm mới cũ đã hết dùng được."""
        from frappe.utils.password import set_encrypted_password

        set_encrypted_password(DT_ZALO, DT_ZALO, access, "access_token")
        set_encrypted_password(DT_ZALO, DT_ZALO, refresh, "refresh_token")
        frappe.db.set_single_value(DT_ZALO, "token_expires_at", expires_at)
        frappe.db.commit()

    @staticmethod
    def set_error(text: str) -> None:
        frappe.db.set_single_value(DT_ZALO, "last_error", text[:500])
