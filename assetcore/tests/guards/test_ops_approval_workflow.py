# Copyright (c) 2026, AssetCore Team
"""Hợp đồng bốn quy trình duyệt của đợt 5: fixture ⇄ DocType ⇄ hằng trạng thái trong service."""
from __future__ import annotations

import json
import os
import unittest

from assetcore.services import annual_budget, repair_cost, replacement, supplier_portal
from assetcore.tests._helpers.paths import DOCTYPE_DIR, FIXTURES_DIR

_ADMIN = {"AssetCore Super Admin", "System Manager"}
_FIXTURE = os.path.join(FIXTURES_DIR, "imm_ops_approval_workflow.json")
_SPECS = {
    "imm_annual_budget": {annual_budget.DRAFT, annual_budget.SENT, annual_budget.APPROVED},
    "imm_replacement_plan": {replacement.DRAFT, replacement.APPROVED},
    "imm_repair_cost_approval": {repair_cost.WAITING, repair_cost.APPROVED, repair_cost.REJECTED},
    "imm_quotation_request": {supplier_portal.WAITING, supplier_portal.QUOTED, supplier_portal.CLOSED},
}


def _read(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class TestOpsApprovalWorkflow(unittest.TestCase):
    """Đọc đĩa, không cần CSDL."""

    def setUp(self) -> None:
        self.docs = _read(_FIXTURE)
        self.flows = {d["document_type"]: d for d in self.docs if d["doctype"] == "Workflow"}
        self.assertEqual(len(self.flows), len(_SPECS))

    def _pairs(self):
        for folder, states in _SPECS.items():
            dt = _read(os.path.join(DOCTYPE_DIR, folder, f"{folder}.json"))
            yield self.flows[dt["name"]], dt, states

    def test_states_match_doctype_and_service(self) -> None:
        for wf, dt, states in self._pairs():
            field = next(f for f in dt["fields"] if f["fieldname"] == wf["workflow_state_field"])
            listed = [s["state"] for s in wf["states"]]
            self.assertEqual(set(listed), states, wf["name"])
            self.assertEqual(listed, field["options"].split("\n"), wf["name"])
            self.assertEqual(listed[0], field["default"], wf["name"])

    def test_every_edge_has_admin_and_business_role(self) -> None:
        for wf, _dt, _states in self._pairs():
            edges: dict[tuple, set] = {}
            for t in wf["transitions"]:
                edges.setdefault((t["state"], t["action"], t["next_state"]), set()).add(t["allowed"])
            for edge, roles in edges.items():
                self.assertLessEqual(_ADMIN, roles, edge)
                self.assertTrue(roles - _ADMIN, edge)

    def test_transition_roles_can_write(self) -> None:
        """Riêng nhà cung cấp chỉ có quyền đọc: service kiểm phạm vi rồi ghi hộ."""
        for wf, dt, _states in self._pairs():
            writers = {p["role"] for p in dt["permissions"] if p.get("write")}
            roles = {t["allowed"] for t in wf["transitions"]} - {"System Manager", "Vendor Engineer"}
            self.assertLessEqual(roles, writers, wf["name"])

    def test_states_and_actions_have_master_records(self) -> None:
        have = {(d["doctype"], d["name"]) for d in self.docs}
        for wf in self.flows.values():
            for s in wf["states"]:
                self.assertIn(("Workflow State", s["state"]), have)
            for t in wf["transitions"]:
                self.assertIn(("Workflow Action Master", t["action"]), have)
