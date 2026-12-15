# Copyright (c) 2026, AssetCore Team
"""AC Asset Service Hold — khoá ngừng hoạt động theo nguồn (BR-00-59).

Controller CỐ Ý không có nghiệp vụ: mọi việc đặt/gỡ khoá đi qua
``assetcore.services.asset_hold`` (ghi audit + đồng bộ ``AC Asset.out_of_service_reason``).
"""
from __future__ import annotations

from frappe.model.document import Document


class ACAssetServiceHold(Document):
    """Một nguồn đang (hoặc đã từng) giữ thiết bị ở trạng thái Ngừng hoạt động."""
