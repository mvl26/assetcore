# Copyright (c) 2026, AssetCore Team
"""Gọi máy chủ Zalo: gửi tin theo mẫu (ZNS) và làm mới mã truy cập.

UNVERIFIED: địa chỉ và tên tham số viết theo hiểu biết chung về Zalo Notification
Service, CHƯA đối chiếu được tài liệu chính thức và CHƯA gửi thử bằng tài khoản thật.
Phải thử bằng tài khoản của bệnh viện trước khi bật. Tính năng tắt mặc định.
"""
from __future__ import annotations

import re
from typing import Any

import requests

SEND_URL = "https://business.openapi.zalo.me/message/template"
TOKEN_URL = "https://oauth.zaloapp.com/v4/oa/access_token"
TIMEOUT_S = 10


class ZaloError(Exception):
    """Zalo từ chối hoặc không trả lời."""


def normalize_phone(phone: str) -> str:
    """``0912 345 678`` → ``84912345678``; sai dạng ⇒ chuỗi rỗng."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):
        digits = "84" + digits[1:]
    return digits if re.fullmatch(r"84\d{9}", digits) else ""


def _post(url: str, **kwargs: Any) -> dict:
    try:
        res = requests.post(url, timeout=TIMEOUT_S, **kwargs)
        body = res.json()
    except (requests.RequestException, ValueError) as exc:
        # Không đưa nội dung ngoại lệ ra ngoài: có thể chứa mã truy cập.
        raise ZaloError(f"Không gọi được Zalo ({type(exc).__name__})") from None
    if body.get("error"):
        raise ZaloError(f"Zalo báo lỗi {body.get('error')}: {body.get('message') or body.get('error_name') or ''}")
    return body


def refresh_access_token(app_id: str, secret_key: str, refresh_token: str) -> dict:
    """Đổi mã làm mới lấy cặp mã mới (mã làm mới cũ hết dùng được ngay)."""
    body = _post(TOKEN_URL, headers={"secret_key": secret_key},
                 data={"app_id": app_id, "refresh_token": refresh_token, "grant_type": "refresh_token"})
    if not body.get("access_token") or not body.get("refresh_token"):
        raise ZaloError("Zalo không trả mã truy cập mới")
    return body


def send_template(access_token: str, phone: str, template_id: str, data: dict, tracking_id: str) -> None:
    """Gửi một tin theo mẫu đã được Zalo duyệt."""
    _post(SEND_URL, headers={"access_token": access_token},
          json={"phone": phone, "template_id": template_id, "template_data": data, "tracking_id": tracking_id})
