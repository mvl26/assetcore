# Copyright (c) 2026, AssetCore Team
"""Repository — hạn mức duyệt chi và phiếu xin duyệt chi sửa chữa (IMM-09)."""
from __future__ import annotations

from .base import BaseRepository


class ApprovalLimitRepo(BaseRepository):
    DOCTYPE = "IMM Approval Limit"


class RepairCostApprovalRepo(BaseRepository):
    DOCTYPE = "IMM Repair Cost Approval"
