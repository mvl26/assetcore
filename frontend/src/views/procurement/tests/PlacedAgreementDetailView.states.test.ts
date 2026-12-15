// P1-E6b (IMM-03) — /procurement/placed-agreements/:id: 4 trạng thái LOẠI TRỪ qua DetailPageShell
// (docs/ui-ux/03 §13.6) + nút workflow theo `allowed_transitions` / cờ `can_*` của server
// (GATE-8) + màn soạn mới vào thẳng nội dung.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { PlacedAgreementDoc } from '@/types/imm03'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  current: null as PlacedAgreementDoc | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchOne: vi.fn(),
  create: vi.fn(), update: vi.fn(), transition: vi.fn(),
  attachAsset: vi.fn(), recordVolume: vi.fn(), transferToHospital: vi.fn(),
})
vi.mock('@/stores/imm03', () => ({ usePlacedAgreementStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import PlacedAgreementDetailView from '@/views/procurement/PlacedAgreementDetailView.vue'

const DOC: PlacedAgreementDoc = {
  name: 'PEA-2026-0001', docstatus: 1, workflow_state: 'Active', status: 'Active',
  agreement_type: 'Đặt máy theo hợp đồng hóa chất, vật tư', supplier: 'SUP-0001',
  supplier_name: 'Công ty Hoá chất A', contract_no: 'HĐ-12/2026', start_date: '2026-01-01',
  end_date: '2028-01-01', assets: [{ name: 'r1', idx: 1, asset: 'ACC-ASS-0001',
    asset_name: 'Máy xét nghiệm sinh hoá', line_status: 'Đang sử dụng' }],
  linked_consumables: [], volume_log: [],
  allowed_transitions: [{ action: 'Gia hạn', next_state: 'Renewed' }, { action: 'Chấm dứt', next_state: 'Terminated' }],
  can_edit: 0, can_attach_asset: 1, can_record_volume: 1, can_transfer_to_hospital: 0,
  warnings: [], days_to_end: 380, renewed_to: null,
  volume_summary: { committed_volume: 0, used_volume: 0, elapsed_ratio: 0.5, expected_volume: 0, deviation_pct: null },
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  SmartSelect: true, FileUploadField: true, DateInput: true, BaseModal: true,
  PlacedTransferToHospitalDialog: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

function fail(err: ApiError) {
  return async () => {
    fakeStore.current = null
    fakeStore.lastApiError = err
    return null
  }
}
async function mountView(props: Record<string, unknown> = { id: 'PEA-2026-0001' }) {
  const w = mount(PlacedAgreementDetailView, { props, global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="detail-page-shell"]').attributes('data-state')
const buttons = (w: ReturnType<typeof mount>) => w.findAll('button').map(b => b.text().trim())

describe('/procurement/placed-agreements/:id — 4 trạng thái loại trừ', () => {
  beforeEach(() => {
    fakeStore.current = null
    fakeStore.lastApiError = null
    fakeStore.fetchOne.mockReset().mockImplementation(async () => {
      fakeStore.current = { ...DOC }
      return fakeStore.current
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 ô nhập', async () => {
    fakeStore.fetchOne.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('input')).toHaveLength(0)
  })

  it('(b1) 404 ⇒ lỗi, KHÔNG nút thao tác', async () => {
    fakeStore.fetchOne.mockImplementation(fail(new ApiError('Không tìm thấy', { code: ErrorCode.NOT_FOUND, httpStatus: 404 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="detail-load-error"]').exists()).toBe(true)
    expect(buttons(w)).not.toContain('Gia hạn')
  })

  it('(b2) 403 ⇒ lỗi', async () => {
    fakeStore.fetchOne.mockImplementation(fail(new ApiError('Không đủ quyền', { code: ErrorCode.FORBIDDEN, httpStatus: 403 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
  })

  it('(b3) lỗi khác ⇒ «Thử lại» nạp lại thật rồi về nội dung', async () => {
    fakeStore.fetchOne.mockImplementationOnce(fail(new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    await w.findAll('button').find(b => b.text().includes('Thử lại'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchOne).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) nội dung: tiêu đề theo số hợp đồng, nhãn trạng thái tiếng Việt, nút theo server', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.find('h1').text()).toContain('HĐ-12/2026')
    expect(w.text()).toContain('Đang hiệu lực')
    expect(w.text()).not.toContain('Active')
    const b = buttons(w)
    expect(b).toContain('Gia hạn')
    expect(b).toContain('Chấm dứt')
    expect(b).not.toContain('Lưu')                      // can_edit = 0
    expect(b).not.toContain('Chuyển giao cho bệnh viện') // can_transfer_to_hospital = 0
  })

  it('(c2) cờ can_transfer_to_hospital = 1 ⇒ hiện nút chuyển giao', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, can_transfer_to_hospital: 1 }
      return fakeStore.current
    })
    const w = await mountView()
    expect(buttons(w)).toContain('Chuyển giao cho bệnh viện')
  })

  it('(c3) kế toán: can_confirm_handover = 1 ⇒ nút xác nhận; chưa xác nhận ⇒ cảnh báo', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, can_transfer_to_hospital: 1, can_confirm_handover: 1, accountant_confirmation: null }
      return fakeStore.current
    })
    const w = await mountView()
    expect(buttons(w)).toContain('Kế toán xác nhận chuyển giao')
    expect(w.find('[data-testid="pea-accountant-confirmation"]').text()).toContain('Chưa có xác nhận')
  })

  it('(c4) đã có xác nhận kế toán ⇒ hiện tên người xác nhận, ẩn nút xác nhận', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, can_transfer_to_hospital: 1, can_confirm_handover: 0,
        accountant_confirmation: { by: 'kt@bv.vn', by_name: 'Nguyễn Kế Toán', on: '2026-12-01 09:00:00' } }
      return fakeStore.current
    })
    const w = await mountView()
    expect(buttons(w)).not.toContain('Kế toán xác nhận chuyển giao')
    expect(w.find('[data-testid="pea-accountant-confirmation"]').text()).toContain('Nguyễn Kế Toán')
  })

  it('(d) soạn mới ⇒ vào thẳng nội dung, không gọi nạp bản ghi, có nút Lưu', async () => {
    const w = await mountView({})
    expect(state(w)).toBe('content')
    expect(fakeStore.fetchOne).not.toHaveBeenCalled()
    expect(buttons(w)).toContain('Lưu')
  })
})
