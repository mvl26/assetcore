# Copyright (c) 2026, AssetCore Team
"""IMM-10 REST API — Cảnh báo Recall/FSCA khi quét thiết bị (UC-028, mobile Đợt-2).

Tier 1 — parse HTTP input → gọi services.imm10 → _ok / _err envelope.
Contract-truth FROZEN = Spec mobile `docs/features/47-canh-bao-recall-fsca.md` §3b.

Convention:
  GET → frappe.whitelist(allow_guest=False)
  Response envelope: {success, data} | {success: false, error, code}
  Lỗi nghiệp vụ (NOT_FOUND / FORBIDDEN-vendor) trên HTTP-200 Decision-B;
  429 (rate-limit) + 403 capability (rbac.require) raise thật — parity imm00.
"""
from __future__ import annotations

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit          # precedent api/imm00.py:14

from assetcore.services import imm10 as svc
from assetcore.services.imm00 import resolve_qr_token as _svc_resolve_qr_token
from assetcore.services.shared import ErrorCode, ServiceError
from assetcore.services.shared import rbac
from assetcore.services.shared.scope import assert_vendor_can_access
from assetcore.utils.response import _ok, _err

_DT_ASSET = "AC Asset"

# 404 leak-safe — parity message `api/imm00.py:271` (KHÔNG phân biệt token-sai vs
# asset-không-tồn-tại vs cả-hai-rỗng; KHÔNG import constant private chéo module).
_ERR_ASSET_NOT_FOUND = "Asset không tồn tại"

# Spec 47 §3b — ngưỡng rate-limit endpoint ĐỌC `check_asset_recall`: 30 req/60s/IP.
# Hằng RIÊNG (KHÔNG tái dùng AC_QR_RESOLVE_RATE_LIMIT của imm00 — TÁCH BIỆT ngữ
# nghĩa kể cả trùng giá trị 30): recall-check fire SONG SONG scan-info trên màn
# kết quả quét (D2 §3c) → cùng tần suất quét-rack, cùng họ deep-link bán-công-khai
# (token in trên nhãn). Bucket RIÊNG: frappe rate_limiter cache key gồm
# `frappe.form_dict.cmd` ⟹ counter TÁCH BIỆT resolve/scan_info — 1 endpoint vượt
# ngưỡng KHÔNG khoá endpoint khác. Decorator bọc NGOÀI thân hàm → 429 raise TRƯỚC
# `rbac.require` ⇒ vượt ngưỡng = 0 byte payload build, no-leak (đếm MỌI call, kể
# cả 404/403 → chống enumeration). KHÔNG-HTTP context (test/CLI) bypass có chủ
# đích (`if not frappe.request: return fn` — frappe/rate_limiter.py:134).
AC_RECALL_CHECK_RATE_LIMIT = 30


@frappe.whitelist()
@rate_limit(limit=AC_RECALL_CHECK_RATE_LIMIT, seconds=60, ip_based=True)  # 429 TRƯỚC rbac.require — parity BR-00-29
def check_asset_recall(token: str = "", asset: str = ""):
    """GET — kiểm tra thiết bị có nằm trong recall/FSCA `Active` không (read-only).

    Mobile banner đỏ ở màn kết quả quét + màn chi tiết thiết bị (Spec 47 §2).
    Params: ``token`` (deep-link QR — ƯU TIÊN khi có cả hai) HOẶC ``asset``
    (name PK). Cả hai rỗng → 404 Decision-B.

    Bảo mật — thứ tự parity `imm00.get_asset_scan_info` (Spec §3b FROZEN):
      0. ``@rate_limit(AC_RECALL_CHECK_RATE_LIMIT/60s/IP)`` — 429 TRƯỚC
         ``rbac.require``, bucket RIÊNG theo ``cmd``, no-leak.
      1. ``rbac.require("asset.read")`` — cap CÓ SẴN (DocPerm AC Asset read),
         KHÔNG cap/DocType mới. Thiếu cap → ``frappe.PermissionError`` (403).
      2. Resolve định danh: ưu tiên ``token`` qua ``resolve_qr_token`` (import
         từ ``services.imm00`` — KHÔNG duplicate, kế thừa strip/normalize SSoT),
         fallback ``asset`` + ``frappe.db.exists``.
      3. token sai / asset ∄ / cả hai rỗng → 404 leak-safe (HTTP-200 Decision-B,
         ``code: NOT_FOUND`` — KHÔNG phân biệt nhánh, KHÔNG full-scan).
      4. IDOR/vendor isolation: ``assert_vendor_can_access`` (tái dùng, KHÔNG
         re-implement) → vendor ngoài scope → envelope ``FORBIDDEN``, KHÔNG leak.
      5. Read-only → KHÔNG ghi audit/ALE (chống spam chain mỗi lần quét).
    """
    # 1. RBAC gate — capability asset.read (tái dùng). PermissionError → 403.
    rbac.require("asset.read")
    # 2. Resolve định danh asset: ưu tiên token (deep-link QR), fallback asset-name.
    #    Chuẩn hoá parity get_asset_scan_info: token do _svc_resolve_qr_token strip
    #    SSoT; asset-name strip 2 đầu TRƯỚC exists (rỗng-sau-strip → guard 404,
    #    KHÔNG query — chống full-scan).
    token = token if isinstance(token, str) else ""
    asset = asset.strip() if isinstance(asset, str) else ""
    asset_name = None
    if token:
        resolved = _svc_resolve_qr_token(token)
        if resolved:
            asset_name = resolved.get("name")
    elif asset and svc.asset_exists(asset):
        asset_name = asset
    # 3. 404 leak-safe — KHÔNG phân biệt "token sai" vs "asset không tồn tại".
    if not asset_name:
        return _err(_(_ERR_ASSET_NOT_FOUND), 404)
    # 4. IDOR guard — vendor không được giao việc trên asset → FORBIDDEN, no-leak.
    try:
        assert_vendor_can_access(_DT_ASSET, asset_name)
    except ServiceError as e:
        return _err(e.message, e.code)
    # 5. Read-only — KHÔNG audit/ALE. Build payload qua service; lỗi bất ngờ →
    #    INTERNAL sạch (log server-side, KHÔNG leak traceback — LL-BE-42).
    try:
        return _ok(svc.check_asset_recall(asset_name))
    except ServiceError as e:
        return _err(e.message, e.code)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "IMM-10 check_asset_recall")
        return _err(_("Lỗi hệ thống, vui lòng thử lại sau."), ErrorCode.INTERNAL)


# ─── P1-E8 — Thu hồi đến từng thiết bị (docs/imm-10/05 §P1-E8.1) ──────────────
# Chỉ validate + uỷ quyền xuống services/recall.py (không chạm DB). Envelope chuẩn
# qua shared ``handle``; lỗi nghiệp vụ raise ``nthrow(MSG.IMM10_RECALL_*)``.
from assetcore.services import recall as recall_svc  # noqa: E402 — khối E8 thêm sau
from assetcore.utils.api_handler import handle, parse_json  # noqa: E402


def _json_or_err(raw: str, field: str):
    """parse_json ở ranh giới API; lỗi ⇒ envelope (không raise)."""
    try:
        return parse_json(raw, default={}, field_name=field), None
    except ServiceError as e:
        return None, _err(e.message, e.code, http_status=e.http_status)


@frappe.whitelist()
def list_recall_notices(filters: str = "", page: int = 1, page_size: int = 20) -> dict:
    """GET — danh sách thông báo thu hồi (lọc workflow_state/notice_type/source/model)."""
    rbac.require("recall.read")
    f, err = _json_or_err(filters, "filters")
    if err:
        return err
    return handle(recall_svc.list_notices, f, page=int(page or 1), page_size=int(page_size or 20))


@frappe.whitelist()
def get_recall_notice(name: str) -> dict:
    """GET — chi tiết + số đếm + allowed_actions + dòng xử lý người dùng được xem."""
    rbac.require("recall.read")
    return handle(recall_svc.get_notice, name)


@frappe.whitelist(methods=["POST"])
def create_recall_notice(data: str = "") -> dict:
    """POST — tạo thông báo (Draft); nhận ``affected_models[]``, ``serial_list``."""
    rbac.require("recall.create")
    d, err = _json_or_err(data, "data")
    if err:
        return err
    return handle(recall_svc.create_notice, d)


@frappe.whitelist(methods=["POST"])
def update_recall_notice(name: str, data: str = "") -> dict:
    """POST — sửa thông báo (phạm vi chỉ sửa ở Draft/Under Review)."""
    rbac.require("recall.write")
    d, err = _json_or_err(data, "data")
    if err:
        return err
    return handle(recall_svc.update_notice, name, d)


@frappe.whitelist(methods=["POST"])
def import_recall_serials(name: str, file_url: str) -> dict:
    """POST — nạp CSV serial (cột đầu) từ tệp đã tải lên vào ``serial_list``."""
    rbac.require("recall.write")
    return handle(recall_svc.import_serials, name, str(file_url or ""))


@frappe.whitelist(methods=["POST"])
def run_recall_match(name: str) -> dict:
    """POST — "Đối chiếu thiết bị" (BR-10-09/10/11); trả ``{matched, created, skipped}``."""
    rbac.require("recall.write")
    return handle(recall_svc.run_match, name)


@frappe.whitelist(methods=["POST"])
def transition_recall_notice(name: str, action: str, data: str = "") -> dict:
    """POST — action ∈ {submit, return, activate, not_applicable, start_reporting, close}."""
    rbac.require("recall.read")
    d, err = _json_or_err(data, "data")
    if err:
        return err
    return handle(recall_svc.transition_notice, name, str(action or ""), d)


@frappe.whitelist()
def list_recall_actions(filters: str = "", page: int = 1, page_size: int = 50) -> dict:
    """GET — dòng xử lý (trưởng khoa: khoa mình; Vendor: tài sản được giao)."""
    rbac.require("recall.read")
    f, err = _json_or_err(filters, "filters")
    if err:
        return err
    return handle(recall_svc.list_actions, f, page=int(page or 1),
                  page_size=int(page_size or 50))


@frappe.whitelist(methods=["POST"])
def add_recall_action(recall_notice: str, asset: str) -> dict:
    """POST — thêm tay 1 thiết bị (``match_basis = Thêm tay``)."""
    rbac.require("recall.create")
    return handle(recall_svc.add_action, recall_notice, asset)


@frappe.whitelist(methods=["POST"])
def update_recall_action(name: str, data: str = "") -> dict:
    """POST — đổi ``action_status``; ghi việc đã làm, bằng chứng, phiếu sửa, sự cố."""
    rbac.require("recall.write")
    d, err = _json_or_err(data, "data")
    if err:
        return err
    return handle(recall_svc.update_action, name, d)


@frappe.whitelist(methods=["POST"])
def block_recall_action(name: str, reason: str = "") -> dict:
    """POST — Recall Manager khoá tay 1 dòng khi hành động không tự khoá (BR-10-24)."""
    rbac.require("recall.write")
    return handle(recall_svc.block_action, name, str(reason or ""))


@frappe.whitelist()
def get_recall_result_report(name: str) -> dict:
    """GET — "Báo cáo kết quả thực hiện thu hồi" (+ serial không tìm thấy, BR-10-26)."""
    rbac.require("recall.read")
    return handle(recall_svc.get_result_report, name)


@frappe.whitelist()
def get_recall_print(name: str, report_code: str, department: str = "") -> dict:
    """GET — #19 bản in E8 qua mẫu chung: ``RECALL_AFFECTED_BY_DEPT`` (danh sách thiết bị bị
    ảnh hưởng theo khoa) | ``RECALL_RESULT`` (báo cáo kết quả). Trả html + cột/dòng xuất tệp."""
    rbac.require("recall.read")
    return handle(recall_svc.get_recall_print, name, str(report_code or ""),
                  department=department or None)


@frappe.whitelist()
def get_open_recalls_widget() -> dict:
    """GET — widget "Thông báo thu hồi đang mở" (dashboard Trưởng phòng VT-TTBYT)."""
    rbac.require("recall.read")
    return handle(recall_svc.get_open_recalls_widget)
