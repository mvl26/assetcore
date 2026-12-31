import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { ApiError, ErrorCode } from '@/api/errors'

enableAutoUnmount(afterEach)
const { get, submit, close } = vi.hoisted(() => ({ get: vi.fn(), submit: vi.fn(), close: vi.fn() }))
vi.mock('@/api/supplierPortal', () => ({ getQuotation: get, submitQuotation: submit, closeQuotation: close }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import QuotationDetailView from '../QuotationDetailView.vue'

const DOC = {
  name: 'HG-1', title: 'Thay bo nguồn', supplier: 'S', supplier_name: 'Công ty A', reply_by: '2027-01-10', status: 'Chờ báo giá',
  total_amount: 0, repair: '', supplier_note: '', quoted_at: '', can_quote: 1, can_close: 0,
  items: [{ row: 'r1', item_name: 'Bo nguồn', qty: 2, uom: 'cái', unit_price: 0, delivery_days: 0 }],
}
async function open() {
  const w = mount(QuotationDetailView, { props: { id: 'HG-1' }, global: { stubs: { RouterLink: true } } })
  await flushPromises()
  return w
}
const state = (w: Awaited<ReturnType<typeof open>>) => w.get('[data-testid="detail-page-shell"]').attributes('data-state')
const btn = (w: Awaited<ReturnType<typeof open>>, t: string) => w.findAll('button').find((b) => b.text() === t)

describe('/quotations/:id — bốn trạng thái và báo giá', () => {
  beforeEach(() => { setActivePinia(createPinia()); [get, submit, close].forEach((f) => f.mockReset()) })

  it('đang tải', async () => {
    get.mockReturnValue(new Promise(() => {}))
    expect(state(await open())).toBe('loading')
  })
  it('không có quyền hoặc không tồn tại ⇒ lỗi, không có nút báo giá', async () => {
    for (const code of [ErrorCode.FORBIDDEN, ErrorCode.NOT_FOUND]) {
      get.mockRejectedValue(new ApiError('Không xem được', code))
      const w = await open()
      expect(state(w)).toBe('error')
      expect(btn(w, 'Gửi báo giá')).toBeUndefined()
    }
  })
  it('nhà cung cấp phải nhập đủ đơn giá mới gửi được', async () => {
    get.mockResolvedValue(DOC)
    expect(btn(await open(), 'Gửi báo giá')!.attributes('disabled')).toBeDefined()
    get.mockResolvedValue({ ...DOC, status: 'Đã báo giá', items: [{ ...DOC.items[0], unit_price: 1_000_000 }] })
    submit.mockResolvedValue(DOC)
    const w = await open()
    expect(btn(w, 'Gửi lại báo giá')!.attributes('disabled')).toBeUndefined()
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(submit.mock.calls[0][1][0]).toMatchObject({ row: 'r1', unit_price: 1_000_000 })
  })
  it('bệnh viện chỉ xem và đóng phiếu', async () => {
    get.mockResolvedValue({ ...DOC, can_quote: 0, can_close: 1 })
    const w = await open()
    expect(state(w)).toBe('content')
    expect(w.findAll('input')).toHaveLength(0)
    expect(btn(w, 'Đóng phiếu, không nhận giá nữa')).toBeDefined()
  })
})
