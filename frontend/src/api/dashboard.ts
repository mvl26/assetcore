// Copyright (c) 2026, AssetCore Team
//
// Dashboard API client — persona-scoped dashboards (Phase 2).
// Spec: docs/architecture/FE_Persona_Dashboards.md
// Mirrors BE: assetcore.api.dashboard.get_persona_dashboard
import { frappeGet } from './helpers'
import type { PersonaCode } from '@/constants/personas'

const BASE = '/api/method/assetcore.api.dashboard'

/** Drill-down descriptor (Core Doc §9.1) — route + query để click-through tới
 * list view đã pre-apply filter. null/undefined = card tĩnh (không drill được). */
export interface DrillTarget {
  route: string
  query: Record<string, string>
}

/** KPI card chuẩn hoá — khớp BE _kpi(). tone drive màu nền card. */
export interface PersonaKpi {
  key: string
  label_vi: string
  value: number | string | null
  foot_vi: string
  tone: 'primary' | 'info' | 'ok' | 'warn' | 'danger'
  /** Core Doc §9.1 — optional drill-down target. */
  drill?: DrillTarget | null
}

/** Payload mỗi persona — sections shape khác nhau theo persona (Core Doc §5). */
export interface PersonaDashboard {
  persona: string
  generated_at: string
  kpis: PersonaKpi[]
  sections: Record<string, unknown>
}

/** Một việc đang chờ người đăng nhập — khớp BE services/today._item. */
export interface DayTask {
  doctype: string
  name: string
  group: string
  /** Câu nói rõ việc phải làm, máy chủ dựng sẵn. */
  action: string
  title: string
  asset: string
  asset_name: string
  department: string
  department_name: string
  due: string
  late_days: number
  urgent: number
  assigned_to_me: number
  since: string
  route: string
}

export interface MyDay {
  date: string
  items: DayTask[]
  total: number
  late: number
  urgent: number
  /** 1 = một loại phiếu vượt trần, danh sách chưa đủ. */
  truncated: number
  /** 1 = trưởng khoa chưa được gắn khoa nên chưa biết việc của khoa nào. */
  needs_department: number
  groups: { key: string; label: string; count: number }[]
}

/** Việc đang chờ chính người đăng nhập (không tham số, máy chủ lọc theo phiên). */
export function getMyDay(): Promise<MyDay> {
  return frappeGet(`${BASE}.get_my_day`)
}

/** GET get_persona_dashboard?persona=<code>. frappeGet đã unwrap envelope → trả T trực tiếp. */
export function getPersonaDashboard(persona: PersonaCode | string): Promise<PersonaDashboard> {
  return frappeGet(`${BASE}.get_persona_dashboard`, { persona })
}

/** Type guard helper — đọc một section dạng mảng row (an toàn, không dùng `any`). */
export function sectionRows(
  sections: Record<string, unknown> | undefined,
  key: string,
): Record<string, unknown>[] {
  const v = sections?.[key]
  return Array.isArray(v) ? (v as Record<string, unknown>[]) : []
}

/** Đọc một section dạng object (vd maintenance_kpi). */
export function sectionObject(
  sections: Record<string, unknown> | undefined,
  key: string,
): Record<string, unknown> {
  const v = sections?.[key]
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {}
}
