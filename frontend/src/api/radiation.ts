// Copyright (c) 2026, AssetCore Team
// API — nhân viên bức xạ, liều kế (mirror `assetcore.api.radiation`).
import { frappeGet, frappePost } from './helpers'

const BASE = '/api/method/assetcore.api.radiation'

export interface RadIssue { level: 'danger' | 'warning'; text: string }
export interface RadLimits { year_limit: number; year_warn: number; health_months: number }
export interface RadWorkerRow {
  name: string; full_name: string; department_name: string; job_title: string | null; dosimeter_no: string
  status: string; year_dose: number; issues: RadIssue[]
}
export interface RadDose { year: number; quarter: number; dose_msv: number; reading_date: string }
export interface RadWorker extends RadWorkerRow {
  user: string; department: string; certificate_no: string; certificate_expiry: string
  last_health_check: string; apron_checked_on: string
  doses: RadDose[]; year: number; limits: RadLimits; can_edit: number
}

export function listRadWorkers(include_left = 0): Promise<{ items: RadWorkerRow[]; limits: RadLimits; year: number }> {
  return frappeGet(`${BASE}.list_workers`, { include_left })
}
export function getRadWorker(name: string): Promise<RadWorker> {
  return frappeGet(`${BASE}.get_worker`, { name })
}
export function saveRadWorker(payload: Record<string, unknown>): Promise<{ name: string }> {
  return frappePost(`${BASE}.save_worker`, { payload: JSON.stringify(payload) })
}
export function recordRadDose(p: {
  name: string; year: number; quarter: number; dose_msv: number; reading_date: string
}): Promise<RadWorker> {
  return frappePost(`${BASE}.record_dose`, p)
}
