# Copyright (c) 2026, AssetCore Team
"""Tier 3 — truy cập dữ liệu ĐỊNH MỨC TT 10/2026 (P1-E5, IMM-01/02).

Các truy vấn đếm "hiện có" / "đang mua" là logic miền cấp toàn viện (không phải danh
sách của người dùng) ⇒ đọc bằng ``frappe.get_all`` (scope "internal", xem
``repositories/base.py``). Endpoint đọc danh sách cho người dùng đi qua
``frappe.get_list`` ở ``list_norms``/``list_types`` (áp DocPerm).

Spec: docs/imm-01/04_Backend_Design.md §P1-E5.4.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import frappe

DT_TYPE = "IMM Equipment Type"
DT_NORM = "IMM Equipment Norm"
DT_LINE = "IMM Equipment Norm Line"
DT_NR = "IMM Needs Request"
DT_TS = "IMM Tech Spec"
DT_PD = "IMM Procurement Decision"
DT_PI = "IMM Procurement Item"
DT_ASSET = "AC Asset"
DT_MODEL = "IMM Device Model"
DT_CATEGORY = "AC Asset Category"
DT_PURCHASE = "AC Purchase"
DT_COMMISSIONING = "Asset Commissioning"
DT_AUDIT = "IMM Audit Trail"


def has_field(doctype: str, fieldname: str) -> bool:
    """Meta có field không — để resolver chạy được cả trước/sau khi E1/E6b thêm field."""
    return bool(frappe.get_meta(doctype).has_field(fieldname))


class NormRepo:
    """Đọc dòng định mức hiệu lực + dữ liệu đếm."""

    # ── Dòng định mức ────────────────────────────────────────────────────────
    @staticmethod
    def effective_lines(equipment_type: str, department: str | None, on_date: date,
                        states: tuple[str, ...]) -> list[dict]:
        """Dòng (khoa ``department`` + toàn viện) của bản đã ban hành, còn hiệu lực."""
        dept_clause = "IFNULL(l.department, '') = ''"
        params: list[Any] = [equipment_type, on_date, on_date, *states]
        if department:
            dept_clause = "(l.department = %s OR IFNULL(l.department, '') = '')"
            params.insert(1, department)
        placeholders = ", ".join(["%s"] * len(states))
        return frappe.db.sql(
            f"""SELECT l.name AS norm_line, l.parent AS norm_ref, n.decision_no,
                       l.equipment_type, IFNULL(l.department, '') AS department,
                       l.max_quantity, l.max_unit_price, n.valid_from, n.valid_to
                FROM `tab{DT_LINE}` l
                JOIN `tab{DT_NORM}` n ON n.name = l.parent AND l.parenttype = '{DT_NORM}'
                WHERE l.equipment_type = %s AND {dept_clause}
                  AND n.docstatus = 1
                  AND n.valid_from <= %s
                  AND (n.valid_to IS NULL OR n.valid_to >= %s)
                  AND n.workflow_state IN ({placeholders})
                ORDER BY n.valid_from DESC, n.name ASC""",
            tuple(params), as_dict=True,
        )

    @staticmethod
    def all_effective_lines(on_date: date, states: tuple[str, ...], *,
                            equipment_type: str | None = None,
                            department: str | None = None) -> list[dict]:
        """Mọi dòng hiệu lực (cho báo cáo hiện trạng)."""
        placeholders = ", ".join(["%s"] * len(states))
        cond, params = [], [on_date, on_date, *states]
        if equipment_type:
            cond.append("l.equipment_type = %s")
            params.append(equipment_type)
        if department:
            cond.append("l.department = %s")
            params.append(department)
        extra = (" AND " + " AND ".join(cond)) if cond else ""
        return frappe.db.sql(
            f"""SELECT l.name AS norm_line, l.parent AS norm_ref, n.decision_no,
                       l.equipment_type, IFNULL(l.department, '') AS department,
                       l.max_quantity, l.max_unit_price, l.basis_note
                FROM `tab{DT_LINE}` l
                JOIN `tab{DT_NORM}` n ON n.name = l.parent AND l.parenttype = '{DT_NORM}'
                WHERE n.docstatus = 1 AND n.valid_from <= %s
                  AND (n.valid_to IS NULL OR n.valid_to >= %s)
                  AND n.workflow_state IN ({placeholders}){extra}
                ORDER BY l.equipment_type, l.department""",
            tuple(params), as_dict=True,
        )

    @staticmethod
    def norms_in_states(states: tuple[str, ...], *, exclude: str | None = None) -> list[dict]:
        flt: dict[str, Any] = {"docstatus": 1, "workflow_state": ["in", list(states)]}
        if exclude:
            flt["name"] = ["!=", exclude]
        return frappe.get_all(DT_NORM, filters=flt,
                              fields=["name", "decision_no", "valid_from", "valid_to",
                                      "workflow_state"])

    @staticmethod
    def lines_of(norm_names: list[str]) -> list[dict]:
        if not norm_names:
            return []
        return frappe.get_all(DT_LINE, filters={"parent": ["in", norm_names],
                                                "parenttype": DT_NORM},
                              fields=["name", "parent", "equipment_type", "department",
                                      "max_quantity", "max_unit_price"])

    # ── Chủng loại ───────────────────────────────────────────────────────────
    @staticmethod
    def model_types(models: list[str]) -> dict[str, str]:
        """{model: equipment_type} — rỗng khi ``IMM Device Model`` chưa có field (E1)."""
        models = [m for m in set(models) if m]
        if not models or not has_field(DT_MODEL, "equipment_type"):
            return {}
        return {r.name: r.equipment_type for r in frappe.get_all(
            DT_MODEL, filters={"name": ["in", models]}, fields=["name", "equipment_type"])
            if r.equipment_type}

    @staticmethod
    def model_categories(models: list[str]) -> dict[str, str]:
        models = [m for m in set(models) if m]
        if not models:
            return {}
        return {r.name: r.asset_category for r in frappe.get_all(
            DT_MODEL, filters={"name": ["in", models]}, fields=["name", "asset_category"])}

    @staticmethod
    def category_types(categories: list[str]) -> dict[str, str]:
        cats = [c for c in set(categories) if c]
        if not cats:
            return {}
        return {r.name: r.default_equipment_type for r in frappe.get_all(
            DT_CATEGORY, filters={"name": ["in", cats]},
            fields=["name", "default_equipment_type"]) if r.default_equipment_type}

    @staticmethod
    def categories_of_type(equipment_type: str) -> list[str]:
        return frappe.get_all(DT_CATEGORY, filters={"default_equipment_type": equipment_type},
                              pluck="name")

    @staticmethod
    def models_of_type(equipment_type: str) -> list[str]:
        if not has_field(DT_MODEL, "equipment_type"):
            return []
        return frappe.get_all(DT_MODEL, filters={"equipment_type": equipment_type}, pluck="name")

    # ── Tài sản hiện có ──────────────────────────────────────────────────────
    @staticmethod
    def candidate_assets(categories: list[str], models: list[str],
                         department: str | None) -> list[dict]:
        """Tài sản chưa thanh lý thuộc các category/model ứng viên của một chủng loại."""
        if not categories and not models:
            return []
        fields = ["name", "device_model", "asset_category", "department"]
        if has_field(DT_ASSET, "ownership"):
            fields.append("ownership")
        or_filters = []
        if categories:
            or_filters.append([DT_ASSET, "asset_category", "in", categories])
        if models:
            or_filters.append([DT_ASSET, "device_model", "in", models])
        flt = [[DT_ASSET, "lifecycle_status", "!=", "Decommissioned"],
               [DT_ASSET, "docstatus", "<", 2]]
        if department:
            flt.append([DT_ASSET, "department", "=", department])
        return frappe.get_all(DT_ASSET, filters=flt, or_filters=or_filters, fields=fields)

    # ── Đang mua ─────────────────────────────────────────────────────────────
    @staticmethod
    def submitted_decisions() -> list[dict]:
        return frappe.get_all(DT_PD, filters={"docstatus": 1},
                              fields=["name", "spec_ref", "quantity"])

    @staticmethod
    def decision_items(decisions: list[str]) -> list[dict]:
        if not decisions:
            return []
        return frappe.get_all(DT_PI, filters={"parent": ["in", decisions],
                                              "parenttype": DT_PD},
                              fields=["parent", "device_model", "quantity"])

    @staticmethod
    def specs(spec_names: list[str]) -> dict[str, dict]:
        names = [s for s in set(spec_names) if s]
        if not names:
            return {}
        return {r.name: r for r in frappe.get_all(
            DT_TS, filters={"name": ["in", names]},
            fields=["name", "source_needs_request", "device_model_ref", "device_category",
                    "quantity"])}

    @staticmethod
    def nr_departments(nr_names: list[str]) -> dict[str, str]:
        names = [n for n in set(nr_names) if n]
        if not names:
            return {}
        return {r.name: r.requesting_department for r in frappe.get_all(
            DT_NR, filters={"name": ["in", names]}, fields=["name", "requesting_department"])}

    @staticmethod
    def minted_assets_by_decision(decisions: list[str]) -> dict[str, list[dict]]:
        """Tài sản đã nghiệm thu từ Decision: Decision ← AC Purchase ← Commissioning ← Asset."""
        if not decisions:
            return {}
        purchases = frappe.get_all(DT_PURCHASE,
                                   filters={"procurement_decision_ref": ["in", decisions]},
                                   fields=["name", "procurement_decision_ref"])
        if not purchases:
            return {}
        po_to_pd = {p.name: p.procurement_decision_ref for p in purchases}
        comms = frappe.get_all(DT_COMMISSIONING,
                               filters={"po_reference": ["in", list(po_to_pd)]},
                               fields=["name", "po_reference"])
        if not comms:
            return {}
        comm_to_pd = {c.name: po_to_pd[c.po_reference] for c in comms}
        assets = frappe.get_all(DT_ASSET,
                                filters={"commissioning_ref": ["in", list(comm_to_pd)]},
                                fields=["name", "commissioning_ref", "device_model",
                                        "asset_category"])
        out: dict[str, list[dict]] = {}
        for a in assets:
            out.setdefault(comm_to_pd[a.commissioning_ref], []).append(a)
        return out

    @staticmethod
    def nrs_in_decisions() -> set[str]:
        """NR đã đi vào một Decision chưa huỷ (qua Tech Spec nguồn)."""
        rows = frappe.db.sql(
            f"""SELECT DISTINCT ts.source_needs_request
                FROM `tab{DT_PD}` pd
                JOIN `tab{DT_TS}` ts ON ts.name = pd.spec_ref
                WHERE pd.docstatus < 2 AND IFNULL(ts.source_needs_request, '') != ''""")
        return {r[0] for r in rows}

    @staticmethod
    def approved_nrs(equipment_type: str, department: str | None,
                     exclude: str | None) -> list[dict]:
        flt: dict[str, Any] = {"docstatus": 1, "workflow_state": "Approved",
                               "equipment_type": equipment_type}
        if department:
            flt["requesting_department"] = department
        if exclude:
            flt["name"] = ["!=", exclude]
        return frappe.get_all(DT_NR, filters=flt, fields=["name", "quantity"])

    # ── Tech Spec / benchmark ────────────────────────────────────────────────
    @staticmethod
    def benchmark_prices(benchmark: str) -> list[float]:
        if not benchmark:
            return []
        return [float(p) for p in frappe.get_all(
            "Benchmark Candidate", filters={"parent": benchmark},
            pluck="price_estimate") if p]

    # ── Audit dedup ──────────────────────────────────────────────────────────
    @staticmethod
    def audit_exists(event_type: str, ref_doctype: str, ref_name: str) -> bool:
        return bool(frappe.db.exists(DT_AUDIT, {"event_type": event_type,
                                                "ref_doctype": ref_doctype,
                                                "ref_name": ref_name}))

    @staticmethod
    def type_usage(type_codes: list[str]) -> dict[str, dict]:
        """{type: {model_count, asset_count}} cho danh sách chủng loại."""
        out = {t: {"model_count": 0, "asset_count": 0} for t in type_codes}
        if not type_codes:
            return out
        if has_field(DT_MODEL, "equipment_type"):
            for r in frappe.db.sql(
                    f"""SELECT equipment_type, COUNT(*) FROM `tab{DT_MODEL}`
                        WHERE equipment_type IN %s GROUP BY equipment_type""",
                    (tuple(type_codes),)):
                out[r[0]]["model_count"] = r[1]
        for r in frappe.db.sql(
                f"""SELECT c.default_equipment_type, COUNT(a.name)
                    FROM `tab{DT_ASSET}` a JOIN `tab{DT_CATEGORY}` c ON c.name = a.asset_category
                    WHERE c.default_equipment_type IN %s AND a.lifecycle_status != 'Decommissioned'
                    GROUP BY c.default_equipment_type""", (tuple(type_codes),)):
            out[r[0]]["asset_count"] = r[1]
        return out
