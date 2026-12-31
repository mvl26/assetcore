// Copyright (c) 2026, AssetCore Team
// API — kiểm tra máy đầu ca (mirror `assetcore.api.daily_check`).
import { frappeGet, frappePost } from './helpers'
import type { PaginationMeta } from '@/types/common'

const BASE = '/api/method/assetcore.api.daily_check'

export interface ShiftItem {
  asset: string; asset_name: string; location_name: string; department_name: string
  checks: string[]; check: string; result: '' | 'Đạt' | 'Không đạt'; run_hours: number; incident_report: string
}
export interface ShiftBoard {
  date: string; shift: string; shifts: string[]; configured: number; needs_department: number
  items: ShiftItem[]; done: number; failed: number
}
export interface CheckAnswer { label: string; passed: 0 | 1; note: string }
export interface CheckLog {
  name: string; asset: string; asset_name: string; check_date: string; shift: string
  result: string; run_hours: number; checked_by_name: string; incident_report: string | null
}
export interface CheckTemplate {
  name: string; template_name: string; asset_category: string; category_name: string; is_active: number; checks: string[]
}

export function getShiftBoard(check_date = '', shift = ''): Promise<ShiftBoard> {
  return frappeGet(`${BASE}.get_shift_board`, { check_date, shift })
}
export function listChecks(asset = '', page = 1, page_size = 20): Promise<{ items: CheckLog[]; pagination: PaginationMeta }> {
  return frappeGet(`${BASE}.list_checks`, { asset, page, page_size })
}
export function listCheckTemplates(): Promise<CheckTemplate[]> {
  return frappeGet(`${BASE}.list_templates`)
}
export function recordCheck(p: {
  asset: string; items: CheckAnswer[]; check_date: string; shift: string; run_hours: number; note: string
}): Promise<{ name: string; result: string }> {
  return frappePost(`${BASE}.record_check`, { ...p, items: JSON.stringify(p.items) })
}
export function linkCheckIncident(name: string, incident: string): Promise<{ name: string }> {
  return frappePost(`${BASE}.link_incident`, { name, incident })
}
export function saveCheckTemplate(payload: Partial<CheckTemplate>): Promise<{ name: string }> {
  return frappePost(`${BASE}.save_template`, { payload: JSON.stringify(payload) })
}
