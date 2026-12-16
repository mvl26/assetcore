// Copyright (c) 2026, AssetCore Team
// Pinia store — IMM-03 Vendor Eval / AVL / Decision

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as api from '@/api/imm03'
import type {
  EvalListItem, EvalDoc, AvlListItem, DecisionListItem, DecisionDoc, DashboardKpis,
  ProcurementItem, Tt57GroupingReport,
} from '@/types/imm03'
import { ApiError, toApiError } from '@/api/errors'

export const useImm03Store = defineStore('imm03', () => {
  // Eval
  const evaluations = ref<EvalListItem[]>([])
  const currentEval = ref<EvalDoc | null>(null)
  // AVL
  const avlEntries = ref<AvlListItem[]>([])
  // Decision
  const decisions = ref<DecisionListItem[]>([])
  const decisionTotal = ref(0)  // INV card==drill: tổng khớp tile (không bị page_size cắt)
  const currentDecision = ref<DecisionDoc | null>(null)
  // Common
  const loading = ref(false)
  const error = ref<string | null>(null)
  // ApiError đã hydrate của transition gần nhất — view dùng notify.fromError (render
  // title + action_hint + severity từ registry, KHÔNG echo traceback). Tách khỏi
  // `error` (banner list-fetch) để 1 lỗi transition = 1 toast, không double.
  const lastApiError = ref<ApiError | null>(null)
  const kpis = ref<DashboardKpis | null>(null)
  // Filter AVL gần nhất — refetch sau transition giữ đúng ngữ cảnh đang xem.
  let _avlFilters: Record<string, unknown> = {}

  function clearError() { error.value = null }
  function _setError(e: unknown) {
    error.value = e instanceof ApiError ? e.message : (e instanceof Error ? e.message : String(e))
  }

  async function fetchEvaluations(filters: Record<string, unknown> = {}, page = 1, page_size = 20) {
    loading.value = true; error.value = null
    try {
      const res = await api.listEvaluations(filters, page, page_size)
      evaluations.value = res.items
    } catch (e) { _setError(e) } finally { loading.value = false }
  }

  async function fetchEvaluation(name: string) {
    loading.value = true; error.value = null
    try { currentEval.value = await api.getEvaluation(name) }
    catch (e) { _setError(e); throw e }
    finally { loading.value = false }
  }

  async function fetchAvl(filters: Record<string, unknown> = {}) {
    _avlFilters = filters
    loading.value = true; error.value = null
    try { avlEntries.value = (await api.listAvl(filters)).items }
    catch (e) { _setError(e) }
    finally { loading.value = false }
  }

  // Transition AVL (server-driven CTA). Trả boolean success; lỗi → lastApiError để
  // view notify.fromError. Refetch giữ filter hiện tại (allowed_transitions cập nhật
  // theo state mới). KHÔNG set `error` string → tránh double (banner + toast).
  async function _avlTransition(fn: () => Promise<unknown>): Promise<boolean> {
    lastApiError.value = null
    try {
      await fn()
      await fetchAvl(_avlFilters)
      return true
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return false
    }
  }

  // Phê duyệt (Draft→Approved) VÀ Phục hồi (Conditional/Suspended→Approved) đều qua
  // approve_avl — approver = frappe.session.user (BE), FE KHÔNG gửi approver.
  function approveAvlEntry(name: string) { return _avlTransition(() => api.approveAvl(name)) }
  function suspendAvlEntry(name: string, suspension_reason: string) {
    return _avlTransition(() => api.suspendAvl(name, suspension_reason))
  }
  // Cấp có điều kiện (Draft→Conditional) VÀ Hạ xuống có điều kiện (Approved→Conditional)
  // đều qua set_avl_conditional — BE phân nhánh theo state + guard role. condition_notes
  // bắt buộc (mirror suspension_reason), FE đã chặn rỗng trước khi gọi.
  function setAvlConditional(name: string, condition_notes: string) {
    return _avlTransition(() => api.setAvlConditional(name, condition_notes))
  }

  async function fetchDecisions(filters: Record<string, unknown> = {}) {
    loading.value = true; error.value = null
    try {
      // page_size=100 để số dòng hiển thị bám sát `total` (INV card==drill);
      // total luôn là SoT cho count hiển thị, không phải decisions.length.
      const res = await api.listDecisions(filters, 1, 100)
      decisions.value = res.items
      decisionTotal.value = res.total
    }
    catch (e) { _setError(e) }
    finally { loading.value = false }
  }

  async function fetchDecision(name: string) {
    loading.value = true; error.value = null
    try { currentDecision.value = await api.getDecision(name) }
    catch (e) { _setError(e); throw e }
    finally { loading.value = false }
  }

  // Ghi dòng hàng hoá TT 57. Thành công → refetch để `items` + `allowed_transitions`
  // khớp server; lỗi → lastApiError cho view notify.fromError (không set `error`).
  async function saveDecisionItems(name: string, items: ProcurementItem[]): Promise<boolean> {
    lastApiError.value = null
    try {
      await api.saveDecisionItems(name, items)
      currentDecision.value = await api.getDecision(name)
      return true
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return false
    }
  }

  // P1 #25 — báo cáo phân nhóm TT 57 theo gói thầu.
  const tt57Report = ref<Tt57GroupingReport | null>(null)
  async function fetchTt57Report(params: { plan_ref?: string; from_date?: string; to_date?: string }): Promise<void> {
    loading.value = true; error.value = null; lastApiError.value = null
    try { tt57Report.value = await api.getTt57GroupingReport(params) }
    catch (e: unknown) { lastApiError.value = toApiError(e); _setError(e) }
    finally { loading.value = false }
  }

  async function fetchKpis() {
    try { kpis.value = await api.getDashboardKpis() } catch (e) { _setError(e) }
  }

  return {
    evaluations, currentEval, avlEntries, decisions, decisionTotal, currentDecision,
    loading, error, lastApiError, kpis, tt57Report,
    clearError, fetchTt57Report,
    fetchEvaluations, fetchEvaluation,
    fetchAvl, fetchDecisions, fetchDecision, fetchKpis, saveDecisionItems,
    approveAvlEntry, suspendAvlEntry, setAvlConditional,
  }
})

// ─── P1-E6b — Hợp đồng đặt, mượn, thuê thiết bị (docs/imm-03/06 §P1-E6b) ─────────
// Store riêng (cùng file theo quy ước api/stores IMM-coded) — tách state khỏi Vendor/Decision.

import type {
  PlacedAgreementListItem, PlacedAgreementDoc, PlacedEquipmentReportRow, PlacedHandoverValue,
} from '@/types/imm03'

export const usePlacedAgreementStore = defineStore('imm03-placed', () => {
  const items = ref<PlacedAgreementListItem[]>([])
  const total = ref(0)
  const current = ref<PlacedAgreementDoc | null>(null)
  const reportRows = ref<PlacedEquipmentReportRow[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  function _setError(e: unknown) {
    error.value = e instanceof Error ? e.message : String(e)
  }

  async function fetchList(filters: Record<string, unknown> = {}, page = 1, page_size = 20) {
    loading.value = true; error.value = null
    try {
      const res = await api.listPlacedAgreements(filters, page, page_size)
      items.value = res.items
      total.value = res.pagination.total
    } catch (e: unknown) { _setError(e) } finally { loading.value = false }
  }

  /** Nạp chi tiết — lỗi giữ ApiError (view phân loại 403/404 qua useDetailAccess). */
  async function fetchOne(name: string): Promise<PlacedAgreementDoc | null> {
    loading.value = true; error.value = null; lastApiError.value = null
    try {
      current.value = await api.getPlacedAgreement(name)
      return current.value
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      _setError(e)
      return null
    } finally { loading.value = false }
  }

  async function fetchReport(filters: { supplier?: string; department?: string; status?: string } = {}) {
    loading.value = true; error.value = null
    try { reportRows.value = (await api.getPlacedEquipmentReport(filters)).rows }
    catch (e: unknown) { _setError(e) }
    finally { loading.value = false }
  }

  /** Bọc hành động ghi: lỗi → lastApiError (view notify.fromError), trả null. */
  async function _act<T>(fn: () => Promise<T>, refetch?: string): Promise<T | null> {
    saving.value = true; lastApiError.value = null
    try {
      const out = await fn()
      if (refetch) current.value = await api.getPlacedAgreement(refetch)
      return out
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    } finally { saving.value = false }
  }

  async function create(payload: Record<string, unknown>, fromDecision = '') {
    const doc = await _act(() => api.createPlacedAgreement(payload, fromDecision))
    if (doc) current.value = doc
    return doc
  }

  async function update(name: string, payload: Record<string, unknown>) {
    const doc = await _act(() => api.updatePlacedAgreement(name, payload))
    if (doc) current.value = doc
    return doc
  }

  function transition(name: string, action: string, reason = '') {
    return _act(() => api.transitionPlacedAgreement(name, action, reason), name)
  }

  function attachAsset(name: string, asset: string, receivedDate = '') {
    return _act(() => api.attachAssetToAgreement(name, asset, receivedDate), name)
  }

  function recordVolume(name: string, period: string, used: number, note = '') {
    return _act(() => api.recordAgreementVolume(name, period, used, note), name)
  }

  function transferToHospital(name: string, date: string, minutes: string,
                              values: PlacedHandoverValue[], confirmed: boolean) {
    return _act(() => api.transferAgreementToHospital(name, date, minutes, values, confirmed), name)
  }

  function confirmHandover(name: string, values: PlacedHandoverValue[]) {
    return _act(() => api.confirmAgreementHandover(name, values), name)
  }

  return {
    items, total, current, reportRows, loading, saving, error, lastApiError,
    fetchList, fetchOne, fetchReport, create, update, transition, attachAsset,
    recordVolume, transferToHospital, confirmHandover,
  }
})
