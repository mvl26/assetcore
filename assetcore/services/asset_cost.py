"""Điểm vào ghi chi phí vòng đời cho phân hệ khác — tên mà E7 (tài trợ) gọi.

``services/donation.py::record_donation_costs`` (P1-E7, BR-04-44) gọi::

    asset_cost.record(asset_doc, "Mua sắm", 0, allow_zero=True)
    asset_cost.record(asset_doc, <loại chi phí tài trợ>, số tiền / số chiếc)

Module này là lớp mỏng trên ``services/cost_ledger`` (SSoT sổ chi phí, P1-E5): đổi loại
chi phí của hồ sơ tài trợ (``IMM Donation Cost.cost_type``) sang loại của sổ (COO §6.3c).
"""
from __future__ import annotations

from typing import Any

from assetcore.services.cost_ledger import CostType
from assetcore.services.cost_ledger import record as _record

#: ``IMM Donation Cost.cost_type`` (E7) → ``IMM Asset Cost Entry.cost_type`` (COO §6.3c).
#: «Khác» của chi phí tiếp nhận tài trợ là chi phí đưa thiết bị vào dùng ⇒ gộp «Lắp đặt, vận chuyển».
DONATION_COST_TYPE_MAP: dict[str, str] = {
    "Vận chuyển": CostType.INSTALLATION,
    "Lắp đặt": CostType.INSTALLATION,
    "Đào tạo": CostType.TRAINING,
    "Khác": CostType.INSTALLATION,
}


def record(asset_doc, cost_type: str, amount: float, *, allow_zero: bool = False,
           posting_date: Any = None) -> str | None:
    """Ghi 1 dòng chi phí cho tài sản ``asset_doc`` (nguồn = chính tài sản).

    * ``Mua sắm`` (thường = 0 với thiết bị tài trợ): idempotent theo (tài sản, loại).
    * Chi phí tài trợ: mỗi khoản 1 dòng (nhiều khoản có thể cùng gộp một loại sổ), ghi chú
      giữ loại gốc. Trả tên dòng, hoặc ``None`` khi bỏ qua.
    """
    ledger_type = DONATION_COST_TYPE_MAP.get(cost_type, cost_type)
    if ledger_type not in CostType.ALL:
        return None
    is_purchase = ledger_type == CostType.PURCHASE
    return _record(
        asset_doc, ledger_type, amount, asset=asset_doc.name,
        posting_date=posting_date or asset_doc.get("commissioning_date"),
        allow_zero=allow_zero, dedupe=is_purchase,
        note="" if is_purchase else f"Chi phí tiếp nhận tài trợ: {cost_type}",
    )
