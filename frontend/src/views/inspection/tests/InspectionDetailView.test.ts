// IMM-11 P1-E2 — chi tiết phiếu kiểm định: nút từ allowed_transitions, lỗi theo ô
// (BR-11-31), hộp xác nhận Không đạt, lý do trả lại, huỷ kết quả.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock } from '@/test/vueRouterMock'
import { ApiError } from '@/api/errors'

enableAutoUnmount(afterEach)

const getSpy = vi.fn()
const transitionSpy = vi.fn()
const cancelSpy = vi.fn()
const confirmSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getInspection: (...a: unknown[]) => getSpy(...a),
  transitionInspection: (...a: unknown[]) => transitionSpy(...a),
  cancelInspection: (...a: unknown[]) => cancelSpy(...a),
}))
vi.mock('@/composables/useModal', () => ({ useModal: () => ({ confirm: confirmSpy }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionDetailView from '@/views/inspection/InspectionDetailView.vue'

function detail(over: Record<string, unknown> = {}) {
  return {
    name: 'INSP-2026-00002', asset: 'AC-ASSET-2026-00009', asset_name: 'Máy thở B',
    regulation: 'TT05-D5-01', device_type_name: 'Máy thở', inspection_type: 'Định kỳ',
    workflow_state: 'Performed', docstatus: 0, result: 'Đạt', inspection_date: '2026-12-10',
    inspection_org: 'SUP-1', certificate_no: null, certificate_file: null, valid_until: '2027-12-10',
    legal_reference: 'TT 05/2022/TT-BYT Đ5', findings: [], can_cancel_submitted: false, can_edit: true,
    allowed_transitions: [{ action: 'Xác nhận', next_state: 'Verified' }, { action: 'Trả lại', next_state: 'Rejected' }],
    ...over,
  }
}

const stubs = { PageHeader: true, FileUploadField: true, SmartSelect: true }

async function mountView() {
  const w = mount(InspectionDetailView, { props: { id: 'INSP-2026-00002' }, global: { stubs } })
  await flushPromises()
  return w
}

describe('InspectionDetailView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    getSpy.mockReset().mockResolvedValue(detail())
    transitionSpy.mockReset().mockResolvedValue({ name: 'INSP-2026-00002', workflow_state: 'Verified', docstatus: 1, holds: [] })
    cancelSpy.mockReset().mockResolvedValue({})
    confirmSpy.mockReset().mockResolvedValue(true)
  })

  it('P1 #9 — loại thiết bị chưa cấu hình chu kỳ ⇒ báo rõ, không gợi ý hạn', async () => {
    getSpy.mockResolvedValue(detail({ cycle_configured: false, valid_until_suggested: null }))
    const w = await mountView()
    expect(w.find('[data-testid="no-cycle-hint"]').text()).toContain('chưa cấu hình chu kỳ')
    expect(w.text()).not.toContain('Gợi ý theo chu kỳ')
  })

  it('P1 #9 — đã có chu kỳ ⇒ hiện gợi ý, không hiện cảnh báo', async () => {
    getSpy.mockResolvedValue(detail({ cycle_configured: true, valid_until_suggested: '2027-12-10' }))
    const w = await mountView()
    expect(w.text()).toContain('Gợi ý theo chu kỳ')
    expect(w.find('[data-testid="no-cycle-hint"]').exists()).toBe(false)
  })

  it('nút workflow lấy đúng từ allowed_transitions', async () => {
    const w = await mountView()
    const btns = w.find('[data-testid="workflow-actions"]').findAll('button').map((b) => b.text())
    expect(btns).toEqual(expect.arrayContaining(['Xác nhận', 'Trả lại']))
    expect(w.find('[data-testid="btn-cancel-submitted"]').exists()).toBe(false)
    expect(w.find('[data-testid="state-badge"]').text()).toBe('Đã có kết quả')
  })

  it('Đạt thiếu giấy chứng nhận ⇒ lỗi server hiện cạnh đúng ô (BR-11-31)', async () => {
    transitionSpy.mockRejectedValue(new ApiError('Kết quả Đạt phải có số và file giấy chứng nhận.', {
      code: 'VALIDATION', httpStatus: 200,
      fields: { certificate_no: 'Bắt buộc khi Đạt: Số giấy chứng nhận', certificate_file: 'Bắt buộc khi Đạt: File giấy chứng nhận' },
      messageCode: 'IMM11-INSP-CERT-REQUIRED',
    }))
    const w = await mountView()
    await w.find('[data-testid="action-Xác nhận"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="err-certificate_no"]').text()).toContain('Bắt buộc khi Đạt')
    expect(w.find('[data-testid="err-certificate_file"]').exists()).toBe(true)
    expect(w.find('[data-testid="form-error"]').text()).toContain('giấy chứng nhận')
  })

  it('Xác nhận kết quả Không đạt ⇒ hỏi xác nhận; huỷ thì không gọi server', async () => {
    getSpy.mockResolvedValue(detail({ result: 'Không đạt' }))
    confirmSpy.mockResolvedValue(false)
    const w = await mountView()
    await w.find('[data-testid="action-Xác nhận"]').trigger('click')
    await flushPromises()
    expect(confirmSpy).toHaveBeenCalledOnce()
    expect(confirmSpy.mock.calls[0][0].body).toContain('Ngừng sử dụng')
    expect(transitionSpy).not.toHaveBeenCalled()
  })

  it('Trả lại ⇒ bắt nhập lý do ≥ 5 ký tự rồi gửi rejection_reason', async () => {
    const w = await mountView()
    await w.find('[data-testid="action-Trả lại"]').trigger('click')
    expect(w.find('[data-testid="reason-box"]').exists()).toBe(true)
    await w.find('#reason').setValue('abc')
    await w.find('[data-testid="btn-reason-ok"]').trigger('click')
    expect(transitionSpy).not.toHaveBeenCalled()
    await w.find('#reason').setValue('Sai số giấy chứng nhận')
    await w.find('[data-testid="btn-reason-ok"]').trigger('click')
    await flushPromises()
    expect(transitionSpy).toHaveBeenCalledWith('INSP-2026-00002', 'Trả lại', { rejection_reason: 'Sai số giấy chứng nhận' })
  })

  it('bản đã xác nhận ⇒ chỉ hiện "Huỷ kết quả" khi server cho phép', async () => {
    getSpy.mockResolvedValue(detail({ docstatus: 1, workflow_state: 'Verified', can_edit: false,
      allowed_transitions: [], can_cancel_submitted: true }))
    const w = await mountView()
    expect(w.find('[data-testid="btn-save"]').exists()).toBe(false)
    await w.find('[data-testid="btn-cancel-submitted"]').trigger('click')
    await w.find('#reason').setValue('Nhập nhầm giấy chứng nhận')
    await w.find('[data-testid="btn-reason-ok"]').trigger('click')
    await flushPromises()
    expect(cancelSpy).toHaveBeenCalledWith('INSP-2026-00002', 'Nhập nhầm giấy chứng nhận')
  })

  it('không tìm thấy / không có quyền ⇒ hiện câu server', async () => {
    getSpy.mockRejectedValue(new Error('Bạn không có quyền xem phiếu kiểm định này.'))
    const w = await mountView()
    expect(w.find('[data-testid="detail-load-error"]').text()).toContain('không có quyền')
  })
})
