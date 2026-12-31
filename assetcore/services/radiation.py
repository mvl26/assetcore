# Copyright (c) 2026, AssetCore Team
"""IMM-06 — nhân viên bức xạ, liều kế, khám sức khỏe (G4-11).

Ngưỡng (giới hạn năm, mức cảnh báo nội bộ, chu kỳ khám) đọc từ ``IMM Legal Parameter``,
không viết cứng. Dữ liệu sức khỏe cá nhân ⇒ chỉ vai trò có DocPerm mới đọc được.
Spec: docs/architecture/SPEC_nghiep_vu_moi_dot_5.md §3.
"""
from __future__ import annotations

import frappe
from frappe.utils import add_months, cint, date_diff, flt, getdate, nowdate

from assetcore.repositories.radiation_repo import RadiationWorkerRepo
from assetcore.services.shared import legal_config
from assetcore.services.shared.records import load, names_of, need
from assetcore.utils.lifecycle import log_audit_event
from assetcore.utils.messages import MSG
from assetcore.utils.notify import nthrow_in_hook

LABEL = "nhân viên bức xạ"
WORKING = "Đang làm"
_CERT_SOON_DAYS = 60
_EDITABLE = ("full_name", "user", "department", "job_title", "dosimeter_no", "status",
             "certificate_no", "certificate_expiry", "last_health_check", "apron_checked_on")


def limits() -> dict[str, float]:
    """Ngưỡng đang hiệu lực."""
    return {
        "year_limit": legal_config.get_parameter("RADIATION_DOSE_LIMIT_YEAR_MSV", cast=float),
        "year_warn": legal_config.get_parameter("RADIATION_DOSE_WARN_YEAR_MSV", cast=float),
        "health_months": legal_config.get_parameter("RADIATION_HEALTH_CHECK_MONTHS", cast=int),
    }


def validate_worker(doc) -> None:
    """Một quý chỉ có một lần đọc liều; không nhập quý chưa tới."""
    seen, today = set(), getdate(nowdate())
    now_q = (today.year, (today.month - 1) // 3 + 1)
    for d in doc.doses:
        key = (cint(d.dose_year), cint(d.quarter))
        if key in seen or flt(d.dose_msv) < 0 or key > now_q or key[0] < 1950:
            nthrow_in_hook(MSG.IMM06_DOSE_INVALID, quarter=d.quarter, year=d.dose_year)
        seen.add(key)


def assess(row: dict, year_dose: float, lim: dict, today=None) -> list[dict]:
    """Các điểm cần xử lý của một người. ``level``: ``danger`` hoặc ``warning``."""
    today = getdate(today or nowdate())
    out: list[dict] = []
    if year_dose > lim["year_limit"]:
        out.append({"level": "danger", "text": "Vượt giới hạn liều năm"})
    elif year_dose > lim["year_warn"]:
        out.append({"level": "warning", "text": "Liều cao hơn mức nội bộ"})
    last = row.get("last_health_check")
    if not last:
        out.append({"level": "warning", "text": "Chưa ghi ngày khám sức khỏe"})
    elif getdate(add_months(last, cint(lim["health_months"]))) < today:
        out.append({"level": "danger", "text": "Quá hạn khám sức khỏe"})
    cert = row.get("certificate_expiry")
    if not cert:
        out.append({"level": "warning", "text": "Chưa ghi hạn chứng chỉ"})
    elif getdate(cert) < today:
        out.append({"level": "danger", "text": "Chứng chỉ đã hết hạn"})
    elif date_diff(cert, today) <= _CERT_SOON_DAYS:
        out.append({"level": "warning", "text": "Chứng chỉ sắp hết hạn"})
    return out


def list_workers(include_left: int = 0) -> dict:
    """Danh sách nhân viên bức xạ, người cần xử lý đứng trước."""
    need(RadiationWorkerRepo.DOCTYPE, "read")
    lim, year = limits(), getdate(nowdate()).year
    rows = RadiationWorkerRepo.visible({} if cint(include_left) else {"status": WORKING})
    doses = RadiationWorkerRepo.year_doses(year, [r.name for r in rows])
    depts = names_of("AC Department", "department_name", [r.department for r in rows])
    for r in rows:
        r["year_dose"] = round(doses.get(r.name, 0), 3)
        r["department_name"] = depts.get(r.department, "")
        r["issues"] = assess(r, r["year_dose"], lim)
    rows.sort(key=lambda r: (-sum(2 if i["level"] == "danger" else 1 for i in r["issues"]), r.full_name))
    return {"items": rows, "limits": lim, "year": year}


def get_worker(name: str) -> dict:
    """Hồ sơ một người kèm liều từng quý."""
    doc = load(RadiationWorkerRepo, name, LABEL)
    lim, year = limits(), getdate(nowdate()).year
    doses = sorted(({"year": cint(d.dose_year), "quarter": cint(d.quarter), "dose_msv": flt(d.dose_msv),
                     "reading_date": str(d.reading_date or "")} for d in doc.doses),
                   key=lambda d: (d["year"], d["quarter"]))
    year_dose = round(sum(d["dose_msv"] for d in doses if d["year"] == year), 3)
    out = {f: str(doc.get(f)) if doc.get(f) else "" for f in ("name", *_EDITABLE)}
    out.update(department_name=names_of("AC Department", "department_name", [doc.department]).get(doc.department, ""),
               doses=doses, year_dose=year_dose, year=year, limits=lim, issues=assess(out, year_dose, lim),
               can_edit=cint(frappe.has_permission(doc.doctype, "write", doc=doc)))
    return out


def save_worker(payload: dict) -> dict:
    """Thêm hoặc sửa hồ sơ."""
    name = payload.get("name")
    if name:
        doc = load(RadiationWorkerRepo, name, LABEL, "write")
    else:
        need(RadiationWorkerRepo.DOCTYPE, "create")
        doc = frappe.new_doc(RadiationWorkerRepo.DOCTYPE)
    for f in _EDITABLE:
        if f in payload:
            doc.set(f, payload[f] or None)
    RadiationWorkerRepo.save(doc)
    log_audit_event(asset="", event_type="radiation_worker_saved", ref_doctype=doc.doctype,
                    ref_name=doc.name, change_summary=f"Lưu hồ sơ nhân viên bức xạ {doc.dosimeter_no}")
    return {"name": doc.name}


def record_dose(name: str, year: int, quarter: int, dose_msv: float, reading_date: str = "") -> dict:
    """Ghi liều một quý; nhập lại cùng quý ⇒ sửa số cũ, nhật ký giữ cả hai số."""
    doc = load(RadiationWorkerRepo, name, LABEL, "write")
    row = next((d for d in doc.doses if cint(d.dose_year) == cint(year) and cint(d.quarter) == cint(quarter)), None)
    old = flt(row.dose_msv) if row else None
    if not row:
        row = doc.append("doses", {"dose_year": cint(year), "quarter": str(cint(quarter))})
    row.dose_msv, row.reading_date, row.recorded_by = flt(dose_msv), reading_date or nowdate(), frappe.session.user
    RadiationWorkerRepo.save(doc)
    log_audit_event(asset="", event_type="radiation_dose_recorded", ref_doctype=doc.doctype, ref_name=doc.name,
                    from_status="" if old is None else str(old), to_status=str(flt(dose_msv)),
                    change_summary=f"Liều quý {quarter}/{year}: {flt(dose_msv)} mSv"
                                   + ("" if old is None else f" (trước đó {old} mSv)"))
    return get_worker(name)
