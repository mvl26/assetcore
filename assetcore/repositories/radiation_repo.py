# Copyright (c) 2026, AssetCore Team
"""Repository — nhân viên bức xạ và liều kế (IMM-06)."""
from __future__ import annotations

import frappe

from .base import BaseRepository

DT_WORKER = "IMM Radiation Worker"
DT_DOSE = "IMM Radiation Dose"


class RadiationWorkerRepo(BaseRepository):
    DOCTYPE = DT_WORKER

    @staticmethod
    def visible(filters: dict) -> list[dict]:
        """Mọi hồ sơ người đăng nhập được xem (không phân trang: xếp theo mức cần xử lý)."""
        return frappe.get_list(DT_WORKER, filters=filters, order_by="full_name asc", limit_page_length=0,
                               fields=["name", "full_name", "department", "job_title", "dosimeter_no",
                                       "status", "certificate_expiry", "last_health_check"])

    @staticmethod
    def year_doses(year: int, workers: list[str]) -> dict[str, float]:
        """``{nhân viên: tổng liều trong năm}``."""
        if not workers:
            return {}
        return {w: float(t or 0) for w, t in frappe.db.sql(
            f"SELECT parent, SUM(dose_msv) FROM `tab{DT_DOSE}` WHERE parenttype = %(dt)s"
            " AND dose_year = %(y)s AND parent IN %(w)s GROUP BY parent",
            {"dt": DT_WORKER, "y": year, "w": tuple(workers)})}
