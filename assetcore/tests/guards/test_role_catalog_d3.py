# Copyright (c) 2026, AssetCore Team
"""Guard danh mục role theo quyết định D3 (P1, Đợt 0) — không cần DB.

D3 (docs/PLAN_trien_khai_16_yeu_cau_P1.md): GIỮ quy ước role theo miền
``<Domain> Manager/User``. Thêm 6 cặp miền ``Inspection``, ``Stocktake``,
``Disposal``, ``Norm``, ``Donation``, ``Recall`` + 2 role chuyên trách
``Radiation Safety Officer`` và ``Asset Accountant``. "Biomed Engineer",
"HTM Manager", "Department Head" là **Role Profile** gộp role miền, KHÔNG là role.
Bảng ánh xạ: docs/imm-00/02_Analysis_Design.md §I.4a.

Bất biến khoá ở đây:
  * Danh mục role BE (constants) = fixture role.json = FE roles.ts.
  * Miền P1 chưa có DocType nghiệp vụ ⇒ capability CHỈ khai báo
    (``rbac.PLANNED_DOMAIN_PRIMARY``), KHÔNG vào ``CAPABILITY_MAP`` (cap-set
    version mobile đóng băng). Khi DocType của miền đã cấp DocPerm cho
    ``<Domain> Manager`` ⇒ guard ĐỎ, buộc chuyển sang ``_DOMAIN_PRIMARY``.
  * Persona BA → Role Profile hiện có (không đẻ profile mới).

Run: bench --site <site> run-tests --module assetcore.tests.guards.test_role_catalog_d3
"""
from __future__ import annotations

import json
import os
import re
import unittest

from assetcore.services.shared import rbac
from assetcore.services.shared.constants import DOMAIN_META, ROLE_METADATA, Roles
from assetcore.setup.role_profile_catalog import (
    BA_ACTOR_ROLE_PROFILES,
    roles_for_profile,
)
from assetcore.tests._helpers.paths import (
    DOCTYPE_DIR,
    FIXTURES_DIR,
    FRONTEND_SRC,
    require_file,
)

P1_DOMAINS = ("Inspection", "Stocktake", "Disposal", "Norm", "Donation", "Recall")
#: Miền P1 đã có DocType + DocPerm thật ⇒ đã chuyển PLANNED → _DOMAIN_PRIMARY (CHỈ THÊM).
#: Inspection: P1-E2 (IMM Asset Inspection, docs/imm-11 §P1-E2).
#: Norm: P1-E5 (IMM Equipment Norm, docs/imm-01 §P1-E5).
#: Recall: P1-E8 (IMM Recall Asset Action, docs/imm-10 §P1-E8). Stocktake: P1-E3. Donation: P1-E7.
PROMOTED_P1_DOMAINS = ("Inspection", "Norm", "Recall", "Stocktake", "Donation")
PLANNED_P1_DOMAINS = tuple(d for d in P1_DOMAINS if d not in PROMOTED_P1_DOMAINS)
SPECIALISTS = ("Radiation Safety Officer", "Asset Accountant")


def _snake(doctype: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", doctype.lower()).strip("_")


class TestRoleCatalogD3(unittest.TestCase):
    """D3 — role miền mới + role chuyên trách, đồng bộ BE/fixture/FE."""

    def test_p1_domain_pairs_exist(self):
        for d in P1_DOMAINS:
            self.assertIn(d, Roles.DOMAINS)
            self.assertIn(f"{d} Manager", Roles.DOMAIN_ROLES)
            self.assertIn(f"{d} User", Roles.DOMAIN_ROLES)
            self.assertIn(d, DOMAIN_META, f"Thiếu nhãn/mã IMM cho miền {d}")

    def test_specialist_roles_exist_and_are_not_domain_pairs(self):
        self.assertEqual(Roles.SPECIALIST_ROLES, SPECIALISTS)
        for r in SPECIALISTS:
            self.assertIn(r, Roles.ALL)
            self.assertNotIn(r, Roles.DOMAIN_ROLES)

    def test_persona_names_are_not_roles(self):
        """Biomed Engineer / HTM Manager / Department Head KHÔNG là role (D3)."""
        for name in ("Biomed Engineer", "HTM Manager", "Department Head",
                     "IMM Biomed Engineer", "IMM HTM Manager", "IMM Department Head",
                     "Stocktake Member", "IMM Stocktake Member"):
            self.assertNotIn(name, Roles.ALL)

    def test_total_role_count(self):
        # 4 hệ thống + 19 miền × 2 + 2 chuyên trách
        self.assertEqual(len(Roles.DOMAINS), 19)
        self.assertEqual(len(Roles.ALL), 4 + 38 + 2)
        self.assertEqual(len(set(Roles.ALL)), len(Roles.ALL))

    def test_every_role_has_metadata_and_rank(self):
        for r in Roles.ALL:
            self.assertIn(r, ROLE_METADATA, f"{r} thiếu ROLE_METADATA")
            self.assertIn(r, Roles.ROLE_RANK, f"{r} thiếu ROLE_RANK")

    def test_fixture_role_json_matches_constants(self):
        p = require_file(os.path.join(FIXTURES_DIR, "role.json"), "role.json")
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        names = [r["name"] for r in data]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(names), set(Roles.ALL))
        for row in data:
            self.assertEqual(row["role_name"], row["name"])
            self.assertEqual(row.get("desk_access"), 1)

    def test_fe_roles_ts_mirrors_backend(self):
        p = require_file(os.path.join(FRONTEND_SRC, "constants", "roles.ts"), "roles.ts")
        with open(p, encoding="utf-8") as fh:
            src = fh.read()
        m = re.search(r"export const DOMAINS = \[(.*?)\] as const", src, re.S)
        self.assertIsNotNone(m, "roles.ts không còn khai DOMAINS")
        fe_domains = tuple(re.findall(r"'([^']+)'", m.group(1)))
        self.assertEqual(fe_domains, Roles.DOMAINS)
        m2 = re.search(r"export const SPECIALIST_ROLES = \[(.*?)\] as const", src, re.S)
        self.assertIsNotNone(m2, "roles.ts thiếu SPECIALIST_ROLES")
        self.assertEqual(tuple(re.findall(r"'([^']+)'", m2.group(1))), SPECIALISTS)


class TestPlannedCapabilitiesD3(unittest.TestCase):
    """Capability miền P1: chỉ khai báo cho tới khi có DocType + DocPerm thật."""

    def test_planned_domains_cover_p1(self):
        self.assertEqual(set(rbac.PLANNED_DOMAIN_PRIMARY), set(PLANNED_P1_DOMAINS))

    def test_promoted_domains_in_capability_map(self):
        """Miền đã chuyển: có trong _DOMAIN_PRIMARY + đủ cap theo _PTYPES, rời PLANNED."""
        for d in PROMOTED_P1_DOMAINS:
            self.assertIn(d, rbac._DOMAIN_PRIMARY)
            self.assertNotIn(d, rbac.PLANNED_DOMAIN_PRIMARY)
            for pt in rbac._PTYPES:
                self.assertIn(f"{d.lower()}.{pt}", rbac.CAPABILITY_MAP)
        self.assertEqual(set(rbac.PROMOTED_P1_DOMAINS), set(PROMOTED_P1_DOMAINS))

    def test_planned_caps_not_in_capability_map(self):
        prefixes = {k.split(".", 1)[0] for k in rbac.CAPABILITY_MAP}
        for d in PLANNED_P1_DOMAINS:
            self.assertNotIn(d.lower(), prefixes,
                             f"Cap '{d.lower()}.*' vào CAPABILITY_MAP khi chưa có DocPerm thật")
            self.assertNotIn(d, rbac._DOMAIN_PRIMARY)

    def test_planned_capability_names(self):
        caps = rbac.planned_capabilities()
        self.assertEqual(len(caps), len(PLANNED_P1_DOMAINS) * len(rbac._PTYPES))
        self.assertIn("disposal.read", caps)
        self.assertIn("disposal.submit", caps)
        self.assertEqual(caps["disposal.read"],
                         (rbac.PLANNED_DOMAIN_PRIMARY["Disposal"], "read"))
        self.assertTrue(set(caps).isdisjoint(rbac.CAPABILITY_MAP))

    def test_planned_doctype_with_real_docperm_must_be_promoted(self):
        """DocType dự kiến đã cấp DocPerm cho ``<Domain> Manager`` ⇒ chuyển sang _DOMAIN_PRIMARY."""
        stale = []
        for dom, dt in rbac.PLANNED_DOMAIN_PRIMARY.items():
            path = os.path.join(DOCTYPE_DIR, _snake(dt), f"{_snake(dt)}.json")
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as fh:
                perms = json.load(fh).get("permissions") or []
            if any(p.get("role") == f"{dom} Manager" for p in perms):
                stale.append(f"{dom} → {dt}")
        self.assertEqual(stale, [], "Chuyển các miền này từ PLANNED_DOMAIN_PRIMARY sang "
                         "_DOMAIN_PRIMARY (và cập nhật cap-set version mobile).")


class TestPersonaRoleProfilesD3(unittest.TestCase):
    """Persona BA → Role Profile hiện có (bảng IMM-00 02 §I.4a)."""

    def test_persona_map_points_to_existing_profiles(self):
        self.assertEqual(set(BA_ACTOR_ROLE_PROFILES),
                         {"Biomed Engineer", "HTM Manager", "Department Head"})
        for profiles in BA_ACTOR_ROLE_PROFILES.values():
            for prof in profiles:
                roles_for_profile(prof)  # KeyError nếu profile không tồn tại

    def _roles_of(self, persona: str) -> set[str]:
        out: set[str] = set()
        for prof in BA_ACTOR_ROLE_PROFILES[persona]:
            out |= set(roles_for_profile(prof))
        return out

    def test_htm_manager_gets_all_p1_manager_roles(self):
        roles = self._roles_of("HTM Manager")
        for d in P1_DOMAINS:
            self.assertIn(f"{d} Manager", roles)

    def test_biomed_engineer_roles(self):
        roles = self._roles_of("Biomed Engineer")
        for d in ("Inspection", "Stocktake", "Disposal", "Donation", "Recall"):
            self.assertIn(f"{d} User", roles)
        self.assertIn("PM User", roles)

    def test_department_head_roles(self):
        roles = self._roles_of("Department Head")
        for d in ("Stocktake", "Disposal", "Recall"):
            self.assertIn(f"{d} User", roles)

    def test_specialists_are_not_locked_into_a_profile(self):
        """RSO / Kế toán tài sản gán trực tiếp — không profile nào khoá sẵn."""
        for prof in {p for ps in BA_ACTOR_ROLE_PROFILES.values() for p in ps}:
            for r in SPECIALISTS:
                self.assertNotIn(r, roles_for_profile(prof))


if __name__ == "__main__":
    unittest.main()
