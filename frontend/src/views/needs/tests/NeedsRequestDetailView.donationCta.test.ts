// Copyright (c) 2026, AssetCore Team
//
// P1-E7 G-E7-06 — NeedsRequestDetailView: nút «Tạo đề nghị tài trợ» mở form đề nghị tài trợ với
// `?from_needs_request=<mã>` (BE điền sẵn khoa, model, số lượng). Hiện khi có `donation.create`
// và phiếu đã rời Draft, chưa bị bác.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

const push = vi.fn()
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: 'NR-2026-00001' } }),
  useRouter: () => ({ push, back: vi.fn() }),
}))
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({ run: vi.fn(async (fn: () => unknown) => fn()) }),
}))
const caps = new Set<string>()
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    can: (c: string) => caps.has(c),
    hasRole: () => false, hasAnyRole: () => false, isSystemAdmin: false,
    user: { name: 'donation@test.local' },
  }),
}))

const getNeedsRequest = vi.fn()
vi.mock('@/api/imm01', () => ({
  getNeedsRequest: (...a: unknown[]) => getNeedsRequest(...a),
  getAllowedTransitions: vi.fn().mockResolvedValue({ workflow_state: 'Approved', transitions: [] }),
  rollIntoPlan: vi.fn(), listNeedsRequests: vi.fn(), createNeedsRequest: vi.fn(),
  updateNeedsRequest: vi.fn(), scoreNeedsRequest: vi.fn(), submitBudgetEstimate: vi.fn(),
  transitionWorkflow: vi.fn(), approveNeedsRequest: vi.fn(), rejectNeedsRequest: vi.fn(),
  listProcurementPlans: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 }),
  getDashboardKpis: vi.fn(),
}))

import NeedsRequestDetailView from '@/views/needs/NeedsRequestDetailView.vue'

const stubs = {
  PageHeader: true, CurrencyInput: true, StatusBadge: true,
  BaseModal: true, SkeletonLoader: true, ApproverSelect: true,
}

async function render(state: string) {
  getNeedsRequest.mockResolvedValue({
    name: 'NR-2026-00001', request_type: 'New', requesting_department: 'AC-DEPT-1',
    quantity: 2, target_year: 2027, clinical_justification: 'Lý do lâm sàng test.',
    workflow_state: state, scoring_rows: [], budget_lines: [], allowed_transitions: [],
  })
  const w = mount(NeedsRequestDetailView, { props: { id: 'NR-2026-00001' }, global: { stubs } })
  await flushPromises()
  return w
}
const cta = (w: Awaited<ReturnType<typeof render>>) => w.find('[data-testid="cta-create-donation"]')

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  caps.clear()
})

describe('NeedsRequestDetailView — nút «Tạo đề nghị tài trợ»', () => {
  it('có donation.create + phiếu Approved ⇒ hiện; bấm ⇒ mở form với from_needs_request', async () => {
    caps.add('donation.create')
    const w = await render('Approved')
    expect(cta(w).exists()).toBe(true)
    await cta(w).trigger('click')
    expect(push).toHaveBeenCalledWith({
      name: 'DonationOfferCreate', query: { from_needs_request: 'NR-2026-00001' },
    })
  })

  it('không có donation.create ⇒ ẩn', async () => {
    const w = await render('Approved')
    expect(cta(w).exists()).toBe(false)
  })

  it.each(['Draft', 'Rejected'])('phiếu %s ⇒ ẩn (chưa trình hoặc đã bị bác)', async (state) => {
    caps.add('donation.create')
    const w = await render(state)
    expect(cta(w).exists()).toBe(false)
  })
})
