// Copyright (c) 2026, AssetCore Team
// API calls — IMM-01 Đánh giá nhu cầu & dự toán (Wave 2)

import { frappeGet, frappePost } from './helpers'
import type {
  NeedsRequestDoc, NeedsRequestListResponse, NeedsRequestFilters,
  NeedsPriorityScoringRow, BudgetEstimateLineRow,
  ProcurementPlanListItem, DemandForecastItem, DashboardKpis, FundingSource,
  NormEvaluation, EquipmentType, EquipmentTypeListResponse, EquipmentNormDoc,
  EquipmentNormListResponse, EquipmentNormPayload, NormStatusReport, NormState,
} from '@/types/imm01'

const BASE = '/api/method/assetcore.api.imm01'

// ─── Needs Request ────────────────────────────────────────────────────────────

export function listNeedsRequests(
  filters: NeedsRequestFilters = {},
  page = 1,
  page_size = 20,
  order_by = 'request_date desc',
): Promise<NeedsRequestListResponse> {
  return frappeGet(`${BASE}.list_needs_requests`, {
    filters: JSON.stringify(filters), page, page_size, order_by,
  })
}

export function getNeedsRequest(name: string): Promise<NeedsRequestDoc> {
  return frappeGet(`${BASE}.get_needs_request`, { name })
}

export interface AllowedTransitions {
  workflow_state: string
  transitions: { action: string; next_state: string }[]
}

export function getAllowedTransitions(name: string): Promise<AllowedTransitions> {
  return frappeGet(`${BASE}.get_allowed_transitions`, { name })
}

export function createNeedsRequest(payload: Partial<NeedsRequestDoc>): Promise<{
  name: string; workflow_state: string
}> {
  return frappePost(`${BASE}.create_needs_request`, { payload: JSON.stringify(payload) })
}

export function updateNeedsRequest(name: string, payload: Partial<NeedsRequestDoc>): Promise<{
  name: string; workflow_state: string
}> {
  return frappePost(`${BASE}.update_needs_request`, { name, payload: JSON.stringify(payload) })
}

export function submitNeedsRequest(name: string): Promise<{ name: string; workflow_state: string }> {
  return frappePost(`${BASE}.submit_needs_request`, { name })
}

export function transitionWorkflow(name: string, action: string): Promise<{
  name: string; workflow_state: string; docstatus: number
}> {
  return frappePost(`${BASE}.transition_workflow`, { name, action })
}

export function scoreNeedsRequest(
  name: string, scoring_rows: NeedsPriorityScoringRow[],
): Promise<{ weighted_score: number; priority_class: string }> {
  return frappePost(`${BASE}.score_needs_request`, {
    name, scoring_rows: JSON.stringify(scoring_rows),
  })
}

export function submitBudgetEstimate(
  name: string,
  budget_lines: BudgetEstimateLineRow[],
  funding_source?: FundingSource,
  funding_evidence?: string,
): Promise<{ total_capex: number; total_opex_5y: number; tco_5y: number }> {
  return frappePost(`${BASE}.submit_budget_estimate`, {
    name, budget_lines: JSON.stringify(budget_lines),
    funding_source, funding_evidence,
  })
}

export function approveNeedsRequest(name: string, board_approver: string, remarks = ''): Promise<{
  name: string; workflow_state: string
}> {
  return frappePost(`${BASE}.approve_needs_request`, { name, board_approver, remarks })
}

export function rejectNeedsRequest(name: string, rejection_reason: string): Promise<{
  name: string; workflow_state: string
}> {
  return frappePost(`${BASE}.reject_needs_request`, { name, rejection_reason })
}

// ─── Procurement Plan ─────────────────────────────────────────────────────────

export function listProcurementPlans(filters: Record<string, unknown> = {}, page = 1, page_size = 20):
    Promise<{ items: ProcurementPlanListItem[]; total: number; page: number; page_size: number }> {
  return frappeGet(`${BASE}.list_procurement_plans`, {
    filters: JSON.stringify(filters), page, page_size,
  })
}

export interface ProcurementPlanDetail extends Record<string, unknown> {
  /** Action workflow user hiện tại được phép (server-driven CTA gating, GATE-8). */
  allowed_transitions?: string[]
}

export function getProcurementPlan(name: string): Promise<ProcurementPlanDetail> {
  return frappeGet(`${BASE}.get_procurement_plan`, { name })
}

export function rollIntoPlan(plan_year: number, plan_period: string, needs_requests: string[]): Promise<{ name: string }> {
  return frappePost(`${BASE}.roll_into_plan`, {
    plan_year, plan_period, needs_requests: JSON.stringify(needs_requests),
  })
}

export function createProcurementPlan(
  plan_year: number, plan_period: string, budget_envelope: number,
  needs_requests: string[],
): Promise<{ name: string }> {
  return frappePost(`${BASE}.create_procurement_plan`, {
    plan_year, plan_period, budget_envelope, needs_requests: JSON.stringify(needs_requests),
  })
}

export function approvePlan(name: string): Promise<{ name: string; workflow_state: string }> {
  return frappePost(`${BASE}.approve_plan`, { name })
}

export function activatePlan(name: string): Promise<{ name: string; workflow_state: string }> {
  return frappePost(`${BASE}.activate_plan`, { name })
}

export function closePlan(name: string): Promise<{ name: string; workflow_state: string }> {
  return frappePost(`${BASE}.close_plan`, { name })
}

export function setBudgetEnvelope(name: string, budget_envelope: number): Promise<Record<string, unknown>> {
  return frappePost(`${BASE}.set_budget_envelope`, { name, budget_envelope })
}

export function removeFromPlan(plan_name: string, needs_request: string): Promise<{ name: string }> {
  return frappePost(`${BASE}.remove_from_plan`, { plan_name, needs_request })
}

// ─── Demand Forecast & Dashboard ──────────────────────────────────────────────

export function getDemandForecast(forecast_year: number, device_category?: string):
    Promise<{ items: DemandForecastItem[] }> {
  return frappeGet(`${BASE}.get_demand_forecast`, { forecast_year, device_category })
}

export function getDashboardKpis(period?: string): Promise<DashboardKpis> {
  return frappeGet(`${BASE}.dashboard_kpis`, { period })
}

// ─── P1-E5 — Tiêu chuẩn định mức TT 10/2026/TT-BYT (05 §P1-E5 N-01…N-09) ──────

export function listEquipmentTypes(
  params: { q?: string; is_active?: '' | '0' | '1'; page?: number; page_size?: number } = {},
): Promise<EquipmentTypeListResponse> {
  return frappeGet(`${BASE}.list_equipment_types`, { page: 1, page_size: 20, ...params })
}

export function saveEquipmentType(payload: Partial<EquipmentType>): Promise<EquipmentType> {
  return frappePost(`${BASE}.save_equipment_type`, { payload: JSON.stringify(payload) })
}

export function listNorms(
  params: { status?: NormState | ''; valid_on?: string; page?: number; page_size?: number } = {},
): Promise<EquipmentNormListResponse> {
  return frappeGet(`${BASE}.list_norms`, { page: 1, page_size: 20, ...params })
}

export function getNorm(name: string): Promise<EquipmentNormDoc> {
  return frappeGet(`${BASE}.get_norm`, { name })
}

export function createNorm(payload: EquipmentNormPayload): Promise<EquipmentNormDoc> {
  return frappePost(`${BASE}.create_norm`, { payload: JSON.stringify(payload) })
}

export function updateNorm(name: string, payload: EquipmentNormPayload): Promise<EquipmentNormDoc> {
  return frappePost(`${BASE}.update_norm`, { name, payload: JSON.stringify(payload) })
}

export function transitionNorm(name: string, action: string): Promise<{
  name: string; workflow_state: NormState; docstatus: number
}> {
  return frappePost(`${BASE}.transition_norm`, { name, action })
}

export interface NormEvaluateParams {
  needs_request?: string
  equipment_type?: string
  department?: string
  quantity?: number
  device_model?: string
  device_category?: string
}

export function evaluateNeedsRequest(params: NormEvaluateParams): Promise<NormEvaluation> {
  return frappeGet(`${BASE}.evaluate_needs_request`, { ...params })
}

export function getNormStatusReport(
  params: { equipment_type?: string; department?: string; on_date?: string } = {},
): Promise<NormStatusReport> {
  return frappeGet(`${BASE}.get_norm_status_report`, { ...params })
}

/** URL tải tệp .xlsx công khai (N-09) — mở bằng trình duyệt, cookie phiên tự gửi. */
export function normPublicExportUrl(norm: string): string {
  return `${BASE}.export_norm_public?norm=${encodeURIComponent(norm)}`
}
