"""§11.1 — các đường E5 phần 2 chặn khi Hồ sơ bệnh viện chưa đủ (việc #5 bản đối chiếu P1).

Đường được chặn: nhập chi phí tay (BC-09), tạo/sửa luật hao mòn, đổi luật hao mòn của tài
sản (TT 141), lưu ánh xạ tài khoản (§11.2), báo cáo BC-15. Các hook tự động (ghi sổ chi phí
khi submit phiếu PM/sửa chữa) KHÔNG chặn — không làm đứng việc vận hành.

Run: bench --site <site> run-tests --module assetcore.tests.finance.test_finance_profile_gate
"""
from __future__ import annotations

from assetcore.services import cost_ledger, depreciation_tt141, imm05_public_asset
from assetcore.services.accounting import erpnext_adapter
from assetcore.services.shared.errors import ServiceError
from assetcore.tests._helpers.e5_finance import FinanceTestBase
from assetcore.tests._helpers.e5_norm import set_profile
from assetcore.utils.messages import MSG


class TestFinanceProfileGate(FinanceTestBase):
    def _assert_blocked(self, fn, *args) -> None:
        with self.assertRaises(ServiceError) as cm:
            fn(*args)
        self.assertEqual(cm.exception.message_code, MSG.IMM00_HOSPITAL_PROFILE_INCOMPLETE)

    def setUp(self) -> None:
        super().setUp()
        set_profile(public=True, complete=False)

    def test_manual_cost_entry_blocked(self):
        self._assert_blocked(cost_ledger.record_manual, "ASSET-X", 1000, "2027-01-01",
                             "2027-01-31", "")

    def test_save_wear_rule_blocked(self):
        self._assert_blocked(depreciation_tt141.save_wear_rate_rule, {"rule_code": "X"})

    def test_change_asset_wear_rule_blocked(self):
        self._assert_blocked(depreciation_tt141.change_asset_wear_rule, "ASSET-X", "R", "lý do")

    def test_save_accounting_mapping_blocked(self):
        self._assert_blocked(erpnext_adapter.save_mapping, {"asset_category": "X"})

    def test_bc15_blocked(self):
        self._assert_blocked(imm05_public_asset.build_report)

    def test_complete_profile_passes_gate(self):
        set_profile(public=True, complete=True)
        with self.assertRaises(ServiceError) as cm:
            cost_ledger.record_manual("ASSET-KHONG-CO", 1000, "2027-01-01", "2027-01-31", "")
        self.assertEqual(cm.exception.message_code, MSG.COST_ASSET_NOT_FOUND)
