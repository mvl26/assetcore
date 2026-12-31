# Copyright (c) 2026, AssetCore Team
"""Trang «Hôm nay» — gom việc đang chờ CHÍNH người đăng nhập, xuyên mọi phân hệ.

Nguyên tắc (docs/architecture/FE_Persona_Dashboards.md §10):
- «Việc của tôi» suy từ Workflow Transition: phiếu đang ở trạng thái mà ít nhất một
  bước kế tiếp cho phép role của tôi. KHÔNG viết cứng tên role ở đây.
- Phiếu đã giao đích danh người khác không hiện với người thừa hành; người có quyền
  quản lý (cap submit) vẫn thấy để đôn đốc.
- Đọc qua ``frappe.get_list`` ⇒ DocPerm + User Permission luôn áp; nguồn thiếu quyền
  bị bỏ qua im lặng.
- Chỉ ĐỌC. Hành động vẫn nằm ở màn chi tiết, do máy chủ quyết định.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import frappe
from frappe.utils import add_days, cint, date_diff, getdate, nowdate

from assetcore.services.shared import rbac
from assetcore.setup.role_profile_catalog import BASE_ROLE

_ADMIN_ROLES = frozenset({"Administrator", "System Manager", "AssetCore Super Admin"})
# Role nền ai cũng có ⇒ không phải bằng chứng «đến lượt tôi».
_GENERIC_ROLES = frozenset({BASE_ROLE, "All", "Guest", "Desk User"})
_CLINICAL_PROFILE = "Trưởng khoa lâm sàng"
_DT_ASSET = "AC Asset"
_LIMIT_PER_SOURCE = 50
_HORIZON_DAYS = 7


@dataclass(frozen=True)
class Source:
    """Một loại phiếu góp việc vào trang «Hôm nay»."""

    doctype: str
    group: str
    route: str
    # trạng thái → câu nói rõ việc phải làm
    steps: dict[str, str]
    state_field: str = "workflow_state"
    asset_field: str = ""
    title_field: str = ""
    due_field: str = ""
    due_by_state: dict[str, str] = field(default_factory=dict)
    assignee_field: str = ""
    dept_field: str = ""
    urgent: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Chỉ nhắc khi hạn nằm trong cửa sổ này (lịch định kỳ lập trước cả năm).
    horizon: bool = False
    # Quyền thấy cả việc đã giao người khác.
    manage_cap: str = ""
    # DocType không có Workflow: cap quyết định ai phải làm.
    cap: str = ""


GROUPS: dict[str, str] = {
    "daily": "Đầu ca", "repair": "Sửa chữa", "incident": "Sự cố", "pm": "Bảo trì",
    "calibration": "Hiệu chuẩn", "inspection": "Kiểm định", "recall": "Thu hồi",
    "stock": "Phụ tùng", "commissioning": "Nghiệm thu", "transfer": "Điều chuyển",
    "needs": "Nhu cầu, mua sắm", "donation": "Tài trợ", "placed": "Máy đặt, mượn",
    "document": "Hồ sơ", "training": "Đào tạo", "stocktake": "Kiểm kê",
    "disposal": "Thanh lý", "quality": "Khắc phục, phòng ngừa",
}

SOURCES: tuple[Source, ...] = (
    Source("Asset Repair", "repair", "/cm/work-orders/{name}", {
        "Open": "Giao người sửa", "Assigned": "Bắt đầu chẩn đoán",
        "Diagnosing": "Ghi kết quả chẩn đoán", "Pending Parts": "Theo dõi phụ tùng",
        "In Repair": "Sửa và kiểm tra lại", "Pending Inspection": "Nghiệm thu sau sửa",
    }, state_field="status", asset_field="asset_ref", assignee_field="assigned_to",
        urgent={"priority": ("Emergency", "Urgent")}, manage_cap="repair.submit"),
    Source("Incident Report", "incident", "/incidents/{name}", {
        "Open": "Tiếp nhận báo hỏng", "Acknowledged": "Bắt đầu xử lý",
        "In Progress": "Xử lý sự cố", "Resolved": "Kiểm tra rồi đóng",
        "RCA Required": "Phân tích nguyên nhân gốc",
    }, asset_field="asset", assignee_field="assigned_to", due_field="resolution_due_at",
        urgent={"severity": ("Critical", "High")}, manage_cap="incident.close"),
    Source("PM Work Order", "pm", "/pm/work-orders/{name}", {
        "Open": "Bảo trì theo lịch", "In Progress": "Làm nốt bảng kiểm",
        "Pending–Device Busy": "Hẹn lại, máy đang bận", "Overdue": "Bảo trì đã trễ",
        "Halted–Major Failure": "Xử lý lỗi nặng phát hiện khi bảo trì",
    }, asset_field="asset_ref", assignee_field="assigned_to", due_field="due_date",
        horizon=True, manage_cap="pm.submit"),
    Source("IMM Asset Calibration", "calibration", "/calibration/{name}", {
        "Scheduled": "Hiệu chuẩn theo lịch", "In Progress": "Nhập kết quả đo",
        "Sent to Lab": "Chờ phòng thử nghiệm trả máy",
        "Certificate Received": "Duyệt giấy chứng nhận",
    }, asset_field="asset", assignee_field="technician", due_field="scheduled_date",
        horizon=True, manage_cap="calibration.submit"),
    Source("IMM Asset Inspection", "inspection", "/inspection/{name}", {
        "Planned": "Hẹn đơn vị kiểm định", "Scheduled": "Đưa máy đi kiểm định",
        "Performed": "Đối chiếu kết quả", "Rejected": "Nhập lại kết quả",
    }, asset_field="asset", due_field="planned_date", horizon=True),
    Source("IMM Recall Notice", "recall", "/recalls/{name}", {
        "Draft": "Soạn thông báo thu hồi", "Under Review": "Duyệt thông báo thu hồi",
        "Active": "Xử lý máy bị thu hồi", "Reporting": "Gửi báo cáo kết quả",
    }, title_field="title", due_field="action_deadline",
        due_by_state={"Reporting": "report_due_date"}, urgent={"severity": ("Class I",)}),
    Source("IMM Spare Allocation", "stock", "/cm/work-orders/{work_order_ref}", {
        "Requested": "Duyệt cấp phụ tùng", "Approved": "Soạn phụ tùng",
        "Picked": "Giao phụ tùng cho kỹ sư",
    }, asset_field="asset", due_field="required_date"),
    Source("Asset Commissioning", "commissioning", "/commissioning/{name}", {
        "Draft": "Hoàn thiện phiếu nghiệm thu", "Pending Doc Verify": "Kiểm giấy tờ",
        "To Be Installed": "Hẹn lắp đặt", "Installing": "Lắp đặt",
        "Identification": "Ghi số máy, dán nhãn", "Initial Inspection": "Kiểm tra ban đầu",
        "Non Conformance": "Xử lý điểm không đạt", "Clinical Hold": "Gỡ lý do tạm giữ",
        "Re Inspection": "Kiểm tra lại",
    }, title_field="asset_description", due_field="expected_installation_date",
        dept_field="clinical_dept"),
    Source("Asset Transfer", "transfer", "/asset-transfers/{name}", {
        "Pending Approval": "Duyệt điều chuyển", "Approved": "Xác nhận đã nhận máy",
    }, state_field="status", asset_field="asset", due_field="transfer_date",
        dept_field="to_department", cap="commissioning.submit"),
    Source("IMM Needs Request", "needs", "/needs-requests/{name}", {
        "Draft": "Hoàn thiện đề nghị mua", "Submitted": "Xem xét đề nghị mua",
        "Reviewing": "Chấm điểm ưu tiên", "Prioritized": "Lập dự toán",
        "Budgeted": "Trình duyệt", "Pending Approval": "Duyệt đề nghị mua",
    }, dept_field="requesting_department"),
    Source("IMM Tech Spec", "needs", "/tech-specs/{name}", {
        "Draft": "Soạn thông số kỹ thuật", "Reviewing": "Rà soát thông số",
        "Benchmarked": "Đánh giá rủi ro", "Risk Assessed": "Trình duyệt thông số",
        "Pending Approval": "Duyệt thông số kỹ thuật",
    }),
    Source("IMM Procurement Decision", "needs", "/procurement-decisions/{name}", {
        "Draft": "Chọn cách mua", "Method Selected": "Đàm phán",
        "Negotiation": "Đề nghị trúng thầu", "Award Recommended": "Trình duyệt kết quả",
        "Pending Approval": "Duyệt kết quả mua sắm", "Awarded": "Ký hợp đồng",
        "Contract Signed": "Phát hành đơn hàng",
    }),
    Source("IMM Donation Offer", "donation", "/donations/{name}", {
        "Received": "Tiếp nhận đề nghị tài trợ", "Technical Assessment": "Đánh giá kỹ thuật",
        "Committee Review": "Họp hội đồng", "Pending Decision": "Quyết định nhận hay từ chối",
        "Accepted": "Nhận máy về viện", "Received in Hospital": "Hoàn tất hồ sơ tài trợ",
    }, dept_field="receiving_department"),
    Source("IMM Placed Equipment Agreement", "placed", "/procurement/placed-agreements/{name}", {
        "Draft": "Hoàn thiện hợp đồng đặt máy", "Pending Approval": "Duyệt hợp đồng đặt máy",
        "Expiring": "Gia hạn hoặc trả máy", "Expired": "Trả máy đã hết hạn",
    }, due_field="end_date", dept_field="department"),
    Source("Asset Document", "document", "/documents/view/{name}", {
        "Draft": "Hoàn thiện tài liệu", "Pending Review": "Duyệt tài liệu",
        "Rejected": "Sửa tài liệu bị trả",
    }, asset_field="asset_ref"),
    Source("IMM Training Session", "training", "/imm06/sessions/{name}", {
        "Planned": "Chốt buổi đào tạo", "Confirmed": "Tổ chức buổi đào tạo",
        "In Progress": "Chấm kết quả học viên", "Completed": "Xác nhận kết quả",
        "Verified": "Đóng buổi đào tạo",
    }, due_field="session_date", horizon=True),
    Source("IMM Asset Stocktake", "stocktake", "/stocktakes/{name}", {
        "Draft": "Duyệt kế hoạch kiểm kê", "Approved": "Bắt đầu kiểm kê",
        "In Progress": "Quét máy tại khoa", "Reconciling": "Đối chiếu chênh lệch",
    }, title_field="title", due_field="end_date"),
    Source("IMM Asset Loss Case", "stocktake", "/asset-loss-cases/{name}", {
        "Draft": "Mở điều tra máy mất", "Investigating": "Kết luận điều tra",
        "Submitted to Authority": "Theo dõi quyết định", "Decided": "Ghi giảm tài sản",
    }, asset_field="asset", due_field="investigation_deadline",
        due_by_state={"Decided": "writeoff_deadline"}),
    Source("Asset Decommission", "disposal", "/decommissions/{name}", {
        "Draft": "Hoàn thiện hồ sơ thanh lý", "Technical Assessment": "Đánh giá kỹ thuật",
        "Committee Review": "Họp hội đồng thanh lý", "Proposal Submitted": "Ra quyết định",
        "Awaiting Superior Decision": "Theo dõi quyết định cấp trên",
        "Decided": "Duyệt thực hiện", "Approved": "Bắt đầu thực hiện",
        "Executing": "Thực hiện thanh lý", "Radiation Clearance": "Xác nhận an toàn bức xạ",
        "Executed": "Ghi giảm tài sản", "Written Off": "Hoàn tất hồ sơ",
    }, asset_field="asset", due_field="decision_due_date",
        due_by_state={"Approved": "execution_due_date", "Executing": "execution_due_date",
                      "Executed": "writeoff_due_date"}, dept_field="department"),
    Source("IMM CAPA Record", "quality", "/capas/{name}", {
        "Open": "Bắt đầu điều tra", "Investigating": "Kết luận nguyên nhân",
        "Action Plan": "Chốt kế hoạch khắc phục", "Implementation": "Thực hiện khắc phục",
        "Verification": "Kiểm tra hiệu quả", "Re-opened": "Điều tra lại",
    }, asset_field="asset", assignee_field="responsible", due_field="due_date",
        urgent={"severity": ("Critical",)}, manage_cap="capa.close"),
)


def _my_states(src: Source, roles: set[str], is_admin: bool) -> list[str]:
    """Các trạng thái của ``src`` mà người dùng có bước kế tiếp để làm."""
    if src.cap:
        return list(src.steps) if rbac.can(src.cap) else []
    if is_admin:
        return list(src.steps)
    workflow = frappe.db.get_value(
        "Workflow", {"document_type": src.doctype, "is_active": 1}, "name")
    if not workflow:
        return []
    mine = {t.state for t in frappe.get_all(
        "Workflow Transition", filters={"parent": workflow, "parenttype": "Workflow"},
        fields=["state", "allowed"]) if t.allowed in roles}
    return [s for s in src.steps if s in mine]


def _fetch(src: Source, states: list[str], me: str) -> tuple[list[dict], bool]:
    """Đọc phiếu của một nguồn (đã qua DocPerm). Trả (rows, có bị cắt không)."""
    meta = frappe.get_meta(src.doctype)
    wanted = {"name", "creation", src.state_field, src.asset_field, src.title_field,
              src.due_field, src.assignee_field, src.dept_field,
              *src.due_by_state.values(), *src.urgent}
    if "{work_order_ref}" in src.route:
        wanted.add("work_order_ref")
    fields = [f for f in wanted if f and (f in ("name", "creation") or meta.has_field(f))]
    filters: list[list] = [[src.state_field, "in", states]]
    if meta.is_submittable:
        filters.append(["docstatus", "!=", 2])
    if src.horizon and src.due_field:
        filters.append([src.due_field, "<=", add_days(nowdate(), _HORIZON_DAYS)])
    or_filters = None
    if src.assignee_field and not (src.manage_cap and rbac.can(src.manage_cap)):
        or_filters = [[src.assignee_field, "=", me], [src.assignee_field, "is", "not set"]]
    rows = frappe.get_list(
        src.doctype, fields=fields, filters=filters, or_filters=or_filters,
        order_by=f"{src.due_field or 'creation'} asc", limit_page_length=_LIMIT_PER_SOURCE + 1)
    return rows[:_LIMIT_PER_SOURCE], len(rows) > _LIMIT_PER_SOURCE


def _item(src: Source, row: dict, me: str) -> dict:
    """Chuẩn hoá một phiếu thành một việc."""
    state = row.get(src.state_field) or ""
    due = row.get(src.due_by_state.get(state, "")) or row.get(src.due_field) or None
    late = max(0, date_diff(nowdate(), due)) if due else 0
    return {
        "doctype": src.doctype,
        "name": row["name"],
        "group": src.group,
        "action": src.steps.get(state, ""),
        "title": row.get(src.title_field) or "",
        "asset": row.get(src.asset_field) or "",
        "asset_name": "",
        "department": row.get(src.dept_field) or "",
        "department_name": "",
        "due": str(getdate(due)) if due else "",
        "late_days": late,
        "urgent": cint(any(row.get(f) in values for f, values in src.urgent.items())),
        "assigned_to_me": cint(bool(src.assignee_field) and row.get(src.assignee_field) == me),
        "since": str(row.get("creation") or ""),
        "route": src.route.format(name=row["name"], work_order_ref=row.get("work_order_ref") or ""),
    }


def _enrich(items: list[dict]) -> None:
    """Gắn tên máy, tên khoa theo lô (không N+1)."""
    assets = {i["asset"] for i in items if i["asset"]}
    info = {a.name: a for a in frappe.get_all(
        _DT_ASSET, filters={"name": ["in", list(assets)]},
        fields=["name", "asset_name", "department"])} if assets else {}
    for i in items:
        a = info.get(i["asset"])
        if a:
            i["asset_name"] = a.asset_name or ""
            i["department"] = i["department"] or a.department or ""
    depts = {i["department"] for i in items if i["department"]}
    names = {d.name: d.department_name for d in frappe.get_all(
        "AC Department", filters={"name": ["in", list(depts)]},
        fields=["name", "department_name"])} if depts else {}
    for i in items:
        i["department_name"] = names.get(i["department"]) or ""


def _extra(name: str, group: str, action: str, title: str, route: str, **more) -> dict:
    """Một việc không đến từ SOURCES, cùng khuôn với ``_item``."""
    return {"doctype": "", "name": name, "group": group, "action": action, "title": title, "asset": "",
            "asset_name": "", "department": "", "department_name": "", "due": "", "late_days": 0,
            "urgent": 0, "assigned_to_me": 0, "since": "", "route": route, **more}


def _low_stock_item() -> dict | None:
    """Một việc gộp cho thủ kho: số phụ tùng dưới mức tối thiểu."""
    if not rbac.can("inventory.write"):
        return None
    from assetcore.services.imm15 import get_dashboard_stats

    count = cint(get_dashboard_stats().get("low_stock_alerts"))
    if not count:
        return None
    return _extra("low-stock", "stock", "Đặt mua bổ sung", f"{count} phụ tùng dưới mức tối thiểu",
                  "/spare-parts?low_stock=1", doctype="AC Spare Part", urgent=1)


def _repair_cost_items() -> list[dict]:
    """Phiếu xin duyệt chi nằm trong hạn mức của người đăng nhập."""
    if not rbac.can("repair_cost.read"):
        return []
    from assetcore.services.repair_cost import WAITING, list_requests

    return [_extra(r["name"], "repair", "Duyệt chi sửa chữa", r["asset_name"], "/repair-cost-approvals",
                   asset=r["asset"], asset_name=r["asset_name"], since=str(r["creation"]))
            for r in list_requests(WAITING, 1, _LIMIT_PER_SOURCE)["items"] if r["can_decide"]]


def _daily_check_item(dept: str) -> dict | None:
    """Một việc gộp cho khoa: số máy chưa kiểm tra trong ca này."""
    if not dept or not rbac.can("daily_check.create"):
        return None
    from assetcore.services.daily_check import get_shift_board

    board = get_shift_board()
    left = len(board["items"]) - board["done"]
    if left <= 0:
        return None
    return _extra("daily-check", "daily", "Kiểm tra máy đầu ca", f"{left} máy chưa kiểm tra, {board['shift'].lower()}",
                  "/daily-checks", due=nowdate())


def get_my_day() -> dict:
    """Việc đang chờ người đăng nhập, sắp theo gấp → trễ → hạn gần → chờ lâu.

    Returns:
        ``{date, items, total, late, urgent, truncated, needs_department, groups}``; ``groups`` chỉ gồm
        nhóm có việc, theo thứ tự ``GROUPS``. ``truncated`` = 1 khi một nguồn vượt trần.
    """
    me = frappe.session.user
    all_roles = set(frappe.get_roles(me))
    is_admin = bool(all_roles & _ADMIN_ROLES)
    roles = all_roles - _GENERIC_ROLES

    items: list[dict] = []
    truncated = False
    for src in SOURCES:
        if not frappe.has_permission(src.doctype, "read"):
            continue
        states = _my_states(src, roles, is_admin)
        if not states:
            continue
        rows, cut = _fetch(src, states, me)
        truncated = truncated or cut
        items.extend(_item(src, r, me) for r in rows)
    _enrich(items)

    # Trưởng khoa chỉ thấy việc của khoa mình; chưa gắn khoa ⇒ không đoán, trả rỗng.
    needs_department = 0
    if not is_admin and frappe.db.get_value("User", me, "role_profile_name") == _CLINICAL_PROFILE:
        from assetcore.services.shared.ac_users import user_department

        dept = user_department(me)
        needs_department = cint(not dept)
        items = [i for i in items if dept and i["department"] == dept]
        check = _daily_check_item(dept)
        if check:
            items.append(check)
    else:
        items.extend(_repair_cost_items())

    low = _low_stock_item()
    if low:
        items.append(low)

    items.sort(key=lambda i: (-i["urgent"], -i["late_days"], i["due"] or "9999", i["since"]))
    counts: dict[str, int] = {}
    for i in items:
        counts[i["group"]] = counts.get(i["group"], 0) + 1
    return {
        "date": nowdate(),
        "items": items,
        "total": len(items),
        "late": sum(1 for i in items if i["late_days"]),
        "urgent": sum(i["urgent"] for i in items),
        "truncated": cint(truncated),
        "needs_department": needs_department,
        "groups": [{"key": k, "label": v, "count": counts[k]} for k, v in GROUPS.items() if k in counts],
    }
