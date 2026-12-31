# Copyright (c) 2026, AssetCore Team
"""IMM-00 — kênh Zalo của thông báo (PF-06).

Tắt mặc định. Chỉ gửi cho người có trong danh sách «đồng ý nhận tin» và chỉ với loại
phiếu được chọn. Gửi ở hàng đợi nền; lỗi Zalo không ảnh hưởng chuông và email.
Mẫu tin của bệnh viện phải có ba biến: ``noi_dung``, ``ma_phieu``, ``thoi_gian``.
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §8.
"""
from __future__ import annotations

import frappe
from frappe.utils import add_to_date, cint, get_datetime, now_datetime, strip_html

from assetcore.repositories.zalo_repo import ZaloSettingsRepo
from assetcore.services.shared.records import names_of, need
from assetcore.utils import zalo as client
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow

#: Loại phiếu có thể bật gửi Zalo.
EVENT_LABELS = {
    "Incident Report": "Báo hỏng", "Asset Repair": "Phiếu sửa chữa", "PM Work Order": "Bảo trì định kỳ",
    "AC Asset": "Hiệu chuẩn sắp đến hạn", "IMM Repair Cost Approval": "Xin duyệt chi",
    "IMM Quotation Request": "Hỏi giá nhà cung cấp",
}
_SECRETS = ("secret_key", "access_token", "refresh_token")
_REFRESH_BEFORE_MIN = 10


def get_settings() -> dict:
    """Cấu hình, KHÔNG bao giờ trả khóa hay mã; chỉ cho biết đã nhập hay chưa."""
    need(ZaloSettingsRepo.DOCTYPE, "read")
    doc = ZaloSettingsRepo.get()
    names = names_of("User", "full_name", [r.user for r in doc.recipients])
    chosen = {e.document_type for e in doc.events}
    return {
        "enabled": cint(doc.enabled), "app_id": doc.app_id or "", "template_id": doc.template_id or "",
        "has": {f: cint(bool(doc.get_password(f, raise_exception=False))) for f in _SECRETS},
        "events": [{"document_type": k, "label": v, "on": cint(k in chosen)} for k, v in EVENT_LABELS.items()],
        "recipients": [{"user": r.user, "full_name": names.get(r.user, r.user), "phone": r.phone}
                       for r in doc.recipients],
        "last_error": doc.last_error or "",
    }


def save_settings(payload: dict) -> dict:
    """Lưu cấu hình. Ô khóa, mã để trống ⇒ giữ giá trị cũ."""
    need(ZaloSettingsRepo.DOCTYPE, "write")
    doc = ZaloSettingsRepo.get()
    recipients, seen = [], set()
    for r in payload.get("recipients") or []:
        phone = client.normalize_phone(r.get("phone"))
        if not r.get("user") or not phone or r["user"] in seen:
            nthrow(MSG.ZALO_RECIPIENT_INVALID)
        seen.add(r["user"])
        recipients.append({"user": r["user"], "phone": phone})
    doc.enabled = cint(payload.get("enabled"))
    doc.app_id = (payload.get("app_id") or "").strip()
    doc.template_id = (payload.get("template_id") or "").strip()
    for f in _SECRETS:
        if (payload.get(f) or "").strip():
            doc.set(f, payload[f].strip())
            doc.token_expires_at = None
    doc.set("events", [{"document_type": d} for d in payload.get("events") or [] if d in EVENT_LABELS])
    doc.set("recipients", recipients)
    if doc.enabled and not (doc.app_id and doc.template_id and all(doc.get(f) for f in _SECRETS)):
        nthrow(MSG.ZALO_CONFIG_INCOMPLETE)
    doc.save()
    log_audit_event(asset="", event_type="zalo_settings_changed", ref_doctype=doc.doctype, ref_name=doc.name,
                    change_summary=f"Zalo {'bật' if doc.enabled else 'tắt'}, {len(recipients)} người nhận")
    return get_settings()


def send_test() -> dict:
    """Gửi một tin thử cho chính người đang đăng nhập."""
    need(ZaloSettingsRepo.DOCTYPE, "write")
    doc = ZaloSettingsRepo.get()
    phone = next((r.phone for r in doc.recipients if r.user == frappe.session.user), "")
    if not phone:
        nthrow(MSG.ZALO_TEST_NO_PHONE)
    try:
        _send_one(doc, phone, "Tin thử từ AssetCore", "THU")
    except client.ZaloError as exc:
        nthrow(MSG.ZALO_SEND_FAILED, reason=str(exc))
    return {"sent": 1}


def dispatch(users: list[str], subject: str, doctype: str | None, name: str | None) -> None:
    """Kênh Zalo của ``notifications._dispatch``: xếp hàng gửi, không bao giờ ném lỗi."""
    try:
        if not ZaloSettingsRepo.is_enabled() or doctype not in EVENT_LABELS:
            return
        frappe.enqueue("assetcore.services.zalo.send_job", queue="short", enqueue_after_commit=True,
                       users=users, subject=strip_html(subject or "")[:200], doctype=doctype, name=name or "")
    except Exception:
        frappe.log_error(title="Zalo: không xếp được hàng gửi", message=frappe.get_traceback())


def send_job(users: list[str], subject: str, doctype: str, name: str) -> int:
    """Việc nền: gửi cho những người đã đồng ý nhận. Trả số tin gửi được."""
    doc = ZaloSettingsRepo.get()
    if not cint(doc.enabled) or doctype not in {e.document_type for e in doc.events}:
        return 0
    phones = [r.phone for r in doc.recipients if r.user in set(users)]
    sent = 0
    for phone in phones:
        try:
            _send_one(doc, phone, subject, name)
            sent += 1
        except client.ZaloError as exc:
            ZaloSettingsRepo.set_error(str(exc))
            frappe.log_error(title="Zalo: gửi không được", message=str(exc))
    return sent


def _send_one(doc, phone: str, subject: str, ref: str) -> None:
    client.send_template(_access_token(doc), phone, doc.template_id,
                         {"noi_dung": subject[:100], "ma_phieu": ref[:30],
                          "thoi_gian": now_datetime().strftime("%H:%M %d/%m/%Y")},
                         tracking_id=frappe.generate_hash(length=16))


def _access_token(doc) -> str:
    """Mã truy cập còn hạn. Khóa tệp để hai việc nền không cùng đổi một mã làm mới."""
    from frappe.utils.synchronization import filelock

    with filelock("assetcore_zalo_token", timeout=30):
        # Đọc lại: việc nền khác có thể vừa đổi mã. (``get_single_value`` trả năm 1 khi trống.)
        exp = ZaloSettingsRepo.get().token_expires_at
        if not exp or get_datetime(exp) > add_to_date(now_datetime(), minutes=_REFRESH_BEFORE_MIN):
            return doc.get_password("access_token")
        body = client.refresh_access_token(doc.app_id, doc.get_password("secret_key"),
                                           doc.get_password("refresh_token"))
        ZaloSettingsRepo.save_tokens(body["access_token"], body["refresh_token"],
                                     add_to_date(now_datetime(), seconds=cint(body.get("expires_in")) or 3600))
        return body["access_token"]
