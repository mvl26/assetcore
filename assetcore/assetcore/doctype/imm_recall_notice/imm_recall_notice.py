# Copyright (c) 2026, AssetCore Team
"""Controller ``IMM Recall Notice`` — IMM-10 thu hồi/FSN (P1-E8, docs/imm-10 §P1-E8).

Trạng thái do Workflow ``IMM-10 Recall Workflow`` điều khiển trên ``workflow_state``;
``status`` (Draft/Active/Closed) chỉ là trường tổng hợp cho API mobile (ADR-IMM10-03).
Controller chỉ uỷ quyền xuống ``services/recall.py`` (CLAUDE.md §15).
"""

from frappe.model.document import Document


class IMMRecallNotice(Document):
	def validate(self):
		"""Chuẩn hoá phạm vi + chặn chuyển trạng thái sai điều kiện (BR-10-09/16/21/25)."""
		from assetcore.services import recall

		recall.validate_notice(self)

	def on_update(self):
		"""Audit + tác dụng phụ khi đổi ``workflow_state`` (khoá thiết bị, thông báo)."""
		from assetcore.services import recall

		recall.on_notice_update(self)

	def on_trash(self):
		"""Chỉ xoá được thông báo nháp chưa có dòng xử lý."""
		from assetcore.services import recall

		recall.on_notice_trash(self)
