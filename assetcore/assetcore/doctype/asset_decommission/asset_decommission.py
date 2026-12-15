# Copyright (c) 2026, AssetCore Team and contributors
# For license information, please see license.txt
"""Asset Decommission — controller (IMM-14, P1-E4 workflow pháp lý).

Mọi business logic ở service layer `assetcore.services.imm14` /
`assetcore.services.imm14_disposal` (CLAUDE.md §15). Controller chỉ delegate hook → service.
"""
from frappe.model.document import Document


class AssetDecommission(Document):
    """Hồ sơ xử lý tài sản (thanh lý, tiêu hủy, bán, điều chuyển, chuyển giao nguồn bức xạ)."""

    def before_insert(self) -> None:
        """BR-14-09/14/21/36: thủ tục, giá trị, cờ bức xạ, chặn trùng/terminal."""
        from assetcore.services import imm14
        imm14.before_insert_decommission(self)

    def validate(self) -> None:
        """Trường suy ra + điều kiện vào trạng thái mới (BR-14-10…40)."""
        from assetcore.services import imm14
        imm14.validate_decommission(self)

    def before_update_after_submit(self) -> None:
        """Điều kiện vào trạng thái mới sau submit (Executing → … → Completed)."""
        from assetcore.services import imm14
        imm14.before_update_after_submit_decommission(self)

    def on_update(self) -> None:
        """Audit + side effect khi workflow_state đổi (trước submit, và lúc submit)."""
        from assetcore.services import imm14
        imm14.on_decommission_workflow_change(self)

    def on_update_after_submit(self) -> None:
        """Audit + side effect khi workflow_state đổi sau submit."""
        from assetcore.services import imm14
        imm14.on_decommission_workflow_change(self)

    def on_submit(self, method=None) -> None:
        """Submit (Decided / Approved / Rejected): KHÔNG đổi trạng thái tài sản (BR-14-27)."""
        from assetcore.services import imm14
        imm14.on_decommission_submit(self, method)

    def on_cancel(self, method=None) -> None:
        """BR-14-30b: gỡ khoá, hoàn trạng thái tài sản, audit."""
        from assetcore.services import imm14
        imm14.on_decommission_cancel(self, method)

    def on_trash(self) -> None:
        """BR-14-31: không xoá hồ sơ đã rời nháp / có quyết định."""
        from assetcore.services import imm14
        imm14.on_trash_decommission(self)
