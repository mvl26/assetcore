# Copyright (c) 2026, AssetCore Team
"""Repositories cho IMM-08 Preventive Maintenance."""

from .base import BaseRepository


class PMScheduleRepo(BaseRepository):
    DOCTYPE = "PM Schedule"


class PMWorkOrderRepo(BaseRepository):
    DOCTYPE = "PM Work Order"


class PMChecklistTemplateRepo(BaseRepository):
    DOCTYPE = "PM Checklist Template"


class PMTaskLogRepo(BaseRepository):
    DOCTYPE = "PM Task Log"


class EMScoringRepo(BaseRepository):
    """P1-E1 — phiếu chấm điểm EM theo model (IMM-08 §P1-E1)."""

    DOCTYPE = "IMM EM Scoring"
