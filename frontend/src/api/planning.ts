// Copyright (c) 2026, AssetCore Team
// API — kế hoạch thay máy, ngân sách năm (mirror `assetcore.api.planning`).
import { frappeGet, frappePost } from './helpers'

const BASE = '/api/method/assetcore.api.planning'

export interface ReplacementCandidate {
  asset: string; asset_name: string; department_name: string; price: number
  age_years: number | null; life_years: number | null; repair_ratio: number; repairs: number
  repair_cost: number; reasons: string[]; score: number
}
export interface PlanItem {
  asset: string; asset_name: string; reasons: string; score: number; estimated_cost: number; needs_request: string
}
export interface ReplacementPlan {
  year: number; status: 'Nháp' | 'Đã duyệt'; items: PlanItem[]; total_cost: number
  approved_by_name: string; can_edit: number; can_approve: number; can_create_needs: number
}
export interface BudgetLine {
  category: string; planned: number; note: string; spent: number; prev_planned: number; prev_spent: number
}
export interface AnnualBudget {
  year: number; status: 'Nháp' | 'Đã gửi' | 'Đã duyệt'; exists: number; lines: BudgetLine[]
  total: number; spent: number; prev_total: number; prev_spent: number; quarters: number[]
  return_reason: string; submitted_by_name: string; decided_by_name: string
  can_edit: number; can_submit: number; can_decide: number
}

export function listReplacementCandidates(): Promise<{
  items: ReplacementCandidate[]; total: number; assets: number; missing_age: number; ratio_pct: number
}> {
  return frappeGet(`${BASE}.list_replacement_candidates`)
}
export function getReplacementPlan(year: number): Promise<ReplacementPlan> {
  return frappeGet(`${BASE}.get_replacement_plan`, { year })
}
export function saveReplacementPlan(year: number, items: Partial<PlanItem>[]): Promise<ReplacementPlan> {
  return frappePost(`${BASE}.save_replacement_plan`, { year, items: JSON.stringify(items) })
}
export function approveReplacementPlan(year: number): Promise<ReplacementPlan> {
  return frappePost(`${BASE}.approve_replacement_plan`, { year })
}
export function createReplacementRequest(year: number, asset: string): Promise<{ name: string; created: number }> {
  return frappePost(`${BASE}.create_replacement_request`, { year, asset })
}
export function getAnnualBudget(year: number): Promise<AnnualBudget> {
  return frappeGet(`${BASE}.get_annual_budget`, { year })
}
export function saveAnnualBudget(year: number, lines: Pick<BudgetLine, 'category' | 'planned' | 'note'>[]): Promise<AnnualBudget> {
  return frappePost(`${BASE}.save_annual_budget`, { year, lines: JSON.stringify(lines) })
}
export function submitAnnualBudget(year: number): Promise<AnnualBudget> {
  return frappePost(`${BASE}.submit_annual_budget`, { year })
}
export function decideAnnualBudget(year: number, approve: 0 | 1, reason = ''): Promise<AnnualBudget> {
  return frappePost(`${BASE}.decide_annual_budget`, { year, approve, reason })
}
