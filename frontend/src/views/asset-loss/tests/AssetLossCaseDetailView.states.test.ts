// P1-E3 (IMM-05 L-02…L-04) — /asset-loss-cases/:id: 4 trạng thái LOẠI TRỪ qua DetailPageShell +
// nút workflow theo `allowed_transitions` + sửa theo `can_edit` + cảnh báo quá hạn điều tra +
// sau quyết định (docstatus 1) chỉ gửi ngày ghi giảm sổ / tệp quyết định.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { LossCaseDoc } from '@/types/imm05'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  currentLoss: null as LossCaseDoc | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchLoss: vi.fn(), updateLoss: vi.fn(), transitionLoss: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import AssetLossCaseDetailView from '@/views/asset-loss/AssetLossCaseDetailView.vue'

const DOC: LossCaseDoc = {
  name: 'ALC-2026-0001', asset: 'AC-ASSET-0009', asset_name: 'Máy đo SpO2', department: 'DEP-1',
  department_name: 'Khoa Cấp cứu', source_stocktake: 'STK-2026-0001', stocktake_title: 'Kiểm kê 2026',
  source_line: 'L-1', discovered_date: '2026-12-01', investigation_deadline: '2026-12-10', writeoff_deadline: null,
  book_value: 12000000, book_accumulated_wear: 2000000, book_residual_value: 10000000, cause: 'Chưa rõ',
  responsible_persons: [{ person_name: 'Trần Thị B', position: 'Điều dưỡng trưởng', liability_amount: 1000000 }],
  compensation_amount: 1000000, proposal_form_file: null, authority_level: 'Đơn vị tự quyết', found_note: null,
  decision_no: null, decision_date: null, decision_file: null, book_writeoff_date: null,
  workflow_state: 'Investigating', status: 'Investigating', docstatus: 0,
  allowed_transitions: [{ action: 'Trình cấp có thẩm quyền', next_state: 'Submitted to Authority' },
    { action: 'Đã tìm thấy', next_state: 'Found' }],
  can_edit: 1, days_to_deadline: -3,
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  FileUploadField: true, DateInput: true, CurrencyInput: true, BaseModal: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

function fail(err: ApiError) {
  return async () => {
    fakeStore.currentLoss = null
    fakeStore.lastApiError = err
    return null
  }
}
async function mountView() {
  const w = mount(AssetLossCaseDetailView, { props: { id: 'ALC-2026-0001' }, global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="detail-page-shell"]').attributes('data-state')
const buttons = (w: ReturnType<typeof mount>) => w.findAll('button').map(b => b.text().trim())

describe('/asset-loss-cases/:id — 4 trạng thái + nút do server lái', () => {
  beforeEach(() => {
    fakeStore.currentLoss = null
    fakeStore.lastApiError = null
    fakeStore.updateLoss.mockReset().mockResolvedValue({ name: 'ALC-2026-0001', workflow_state: 'Investigating' })
    fakeStore.fetchLoss.mockReset().mockImplementation(async () => {
      fakeStore.currentLoss = { ...DOC }
      return fakeStore.currentLoss
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 ô nhập', async () => {
    fakeStore.fetchLoss.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('textarea')).toHaveLength(0)
  })

  it('(b) 403 ⇒ lỗi, KHÔNG nút thao tác', async () => {
    fakeStore.fetchLoss.mockImplementation(fail(new ApiError('Không đủ quyền', { code: ErrorCode.FORBIDDEN, httpStatus: 403 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(buttons(w)).not.toContain('Trình cấp có thẩm quyền')
  })

  it('(b2) lỗi khác ⇒ «Thử lại» nạp lại thật rồi về nội dung', async () => {
    fakeStore.fetchLoss.mockImplementationOnce(fail(new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })))
    const w = await mountView()
    await w.findAll('button').find(b => b.text().includes('Thử lại'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchLoss).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) nội dung: tên thiết bị, giá trị sổ, người chịu trách nhiệm, nhãn tiếng Việt, quá hạn, nút theo server', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.find('h1').text()).toContain('Máy đo SpO2')
    expect(w.text()).toContain('Đang điều tra')
    expect(w.text()).not.toContain('Investigating')
    expect(w.find('[data-testid="alc-overdue"]').text()).toContain('Quá hạn điều tra 3 ngày')
    expect((w.find('input[aria-label="Họ tên người 1"]').element as HTMLInputElement).value).toBe('Trần Thị B')
    const b = buttons(w)
    expect(b).toContain('Lưu')
    expect(b).toContain('Trình cấp có thẩm quyền')
    expect(b).toContain('Đã tìm thấy')
    expect(b).not.toContain('Ghi giảm sổ')
  })

  it('(c2) can_edit = 0 ⇒ ẩn «Lưu», ô nhập khoá', async () => {
    fakeStore.fetchLoss.mockImplementation(async () => {
      fakeStore.currentLoss = { ...DOC, can_edit: 0, allowed_transitions: [] }
      return fakeStore.currentLoss
    })
    const w = await mountView()
    expect(buttons(w)).not.toContain('Lưu')
    expect(w.find('#alc-cause').attributes('disabled')).toBeDefined()
  })

  it('(d) sau quyết định (docstatus 1) ⇒ «Lưu» chỉ gửi ngày ghi giảm sổ + tệp quyết định', async () => {
    fakeStore.fetchLoss.mockImplementation(async () => {
      fakeStore.currentLoss = { ...DOC, docstatus: 1, workflow_state: 'Decided', status: 'Decided',
        decision_no: 'QĐ-1', decision_date: '2026-12-12', book_writeoff_date: '2026-12-20',
        allowed_transitions: [{ action: 'Ghi giảm sổ', next_state: 'Written Off' }], days_to_deadline: null }
      return fakeStore.currentLoss
    })
    const w = await mountView()
    expect(w.text()).toContain('Đã có quyết định')
    await w.findAll('button').find(b => b.text().trim() === 'Lưu')!.trigger('click')
    await flushPromises()
    expect(fakeStore.updateLoss).toHaveBeenCalledWith('ALC-2026-0001', { book_writeoff_date: '2026-12-20', decision_file: null })
  })
})
