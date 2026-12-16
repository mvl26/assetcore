// Copyright (c) 2026, AssetCore Team
// API — IMM-04 §P1-E7 Tiếp nhận thiết bị tài trợ (mirror `assetcore.api.donation`).
// Hợp đồng: docs/imm-04/05_API_Specification.md §P1-E7. Gate capability `donation.*` ở BE.

import { frappeGet, frappePost } from './helpers'
import type {
  DonationAnswer, DonationAnswerResult, DonationListFilters, DonationListResult,
  DonationAnnualReport, DonationOfferDoc, DonationPrint, DonationPrintTemplate, DonationRulesPreview,
} from '@/types/donation'

const BASE = '/api/method/assetcore.api.donation'

export function listDonationOffers(
  filters: DonationListFilters = {}, page = 1, page_size = 20,
): Promise<DonationListResult> {
  return frappeGet(`${BASE}.list_donation_offers`, {
    filters: JSON.stringify(filters), page, page_size,
  })
}

export function getDonationOffer(name: string): Promise<DonationOfferDoc> {
  return frappeGet(`${BASE}.get_donation_offer`, { name })
}

export function createDonationOffer(
  payload: Record<string, unknown>, from_needs_request = '',
): Promise<DonationOfferDoc> {
  return frappePost(`${BASE}.create_donation_offer`, {
    payload: JSON.stringify(payload), from_needs_request,
  })
}

export function updateDonationOffer(
  name: string, payload: Record<string, unknown>,
): Promise<DonationOfferDoc> {
  return frappePost(`${BASE}.update_donation_offer`, { name, payload: JSON.stringify(payload) })
}

export function answerDonationCriteria(
  name: string, answers: DonationAnswer[],
): Promise<DonationAnswerResult> {
  return frappePost(`${BASE}.answer_donation_criteria`, { name, answers: JSON.stringify(answers) })
}

export function transitionDonationOffer(
  name: string, action: string, values: Record<string, unknown> = {},
): Promise<DonationOfferDoc> {
  return frappePost(`${BASE}.transition_donation_offer`, {
    name, action, values: JSON.stringify(values),
  })
}

export function cancelDonationOffer(name: string, reason: string): Promise<DonationOfferDoc> {
  return frappePost(`${BASE}.cancel_donation_offer`, { name, reason })
}

export function getDonationPrint(
  name: string, template: DonationPrintTemplate = 'assessment_sheet',
): Promise<DonationPrint> {
  return frappeGet(`${BASE}.get_donation_print`, { name, template })
}

/**
 * Xem trước định mức, thẩm quyền, phân bổ giá trị (BR-04-36/37/39) — KHÔNG ghi.
 * Dùng `payload` (không truyền `name`) để xem phân bổ theo giá trị đang nhập trong hộp thoại.
 */
export function previewDonationRules(
  args: { name?: string; payload?: Record<string, unknown> },
): Promise<DonationRulesPreview> {
  return frappeGet(`${BASE}.preview_donation_rules`, {
    name: args.name ?? '', payload: args.payload ? JSON.stringify(args.payload) : '',
  })
}

/** Báo cáo tài trợ theo năm (RP-E7-01) — gom theo bên tặng; `year` 0 ⇒ năm hiện tại. */
export function getAnnualDonationReport(year: number): Promise<DonationAnnualReport> {
  return frappeGet(`${BASE}.get_annual_donation_report`, { year })
}
