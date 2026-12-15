# Copyright (c) 2026, AssetCore Team
"""Controller ``IMM Recall Asset Action`` — 1 dòng xử lý cho 1 thiết bị bị thu hồi (P1-E8).

ADR-IMM10-02: DocType riêng (không phải bảng con) để phân quyền theo khoa / nhà cung cấp.
Mọi luật ở ``services/recall.py``.
"""

from frappe.model.document import Document


class IMMRecallAssetAction(Document):
	def validate(self):
		"""Khoá duy nhất (thông báo, thiết bị), bằng chứng, sự cố (BR-10-11/13/22/23)."""
		from assetcore.services import recall

		recall.validate_action(self)

	def on_update(self):
		"""Audit đổi trạng thái + cập nhật số đếm trên thông báo."""
		from assetcore.services import recall

		recall.on_action_update(self)
