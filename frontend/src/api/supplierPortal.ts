// Copyright (c) 2026, AssetCore Team
// API — hỏi giá, cổng nhà cung cấp (mirror `assetcore.api.supplier_portal`).
import { frappeGet, frappePost } from './helpers'
import type { PaginationMeta } from '@/types/common'

const BASE = '/api/method/assetcore.api.supplier_portal'

export interface QuotationRow {
  name: string; title: string; supplier: string; supplier_name: string; reply_by: string
  status: 'Chờ báo giá' | 'Đã báo giá' | 'Đã đóng'; total_amount: number; late: number
}
export interface QuotationItem {
  row: string; item_name: string; qty: number; uom: string; unit_price: number; delivery_days: number
}
export interface Quotation extends Omit<QuotationRow, 'late'> {
  repair: string; items: QuotationItem[]; supplier_note: string; quoted_at: string; can_quote: number; can_close: number
}
export interface PortalJob {
  kind: 'repair' | 'pm'; name: string; asset_name: string; status: string; urgent: number
  due: string; late: number; detail: string; route: string
}
export interface SupplierPortal {
  linked: number; supplier_names: string[]; jobs: PortalJob[]; quotations: QuotationRow[]
  contracts: { name: string; contract_code: string | null; contract_title: string | null; contract_start: string | null
    contract_end: string | null; sla_response_hours: number | null; ended: number }[]
  scorecard: { period_year: number; period_quarter: string | number; overall_score: number } | null
}

export function getSupplierPortal(): Promise<SupplierPortal> {
  return frappeGet(`${BASE}.get_portal`)
}
export function listQuotations(status = '', page = 1, page_size = 20): Promise<{ items: QuotationRow[]; pagination: PaginationMeta }> {
  return frappeGet(`${BASE}.list_quotations`, { status, page, page_size })
}
export function getQuotation(name: string): Promise<Quotation> {
  return frappeGet(`${BASE}.get_quotation`, { name })
}
export function createQuotation(payload: Record<string, unknown>): Promise<{ name: string }> {
  return frappePost(`${BASE}.create_quotation`, { payload: JSON.stringify(payload) })
}
export function submitQuotation(
  name: string, items: Pick<QuotationItem, 'row' | 'unit_price' | 'delivery_days'>[], note: string,
): Promise<Quotation> {
  return frappePost(`${BASE}.submit_quotation`, { name, items: JSON.stringify(items), note })
}
export function closeQuotation(name: string): Promise<Quotation> {
  return frappePost(`${BASE}.close_quotation`, { name })
}
