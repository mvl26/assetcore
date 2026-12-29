import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'

enableAutoUnmount(afterEach)
const { list, can } = vi.hoisted(() => ({ list: vi.fn(), can: vi.fn() }))
vi.mock('@/api/supplierPortal', () => ({ listQuotations: list, createQuotation: vi.fn() }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import QuotationListView from '../QuotationListView.vue'

const page = (items: unknown[]) => ({ items, pagination: { page: 1, page_size: 20, total: items.length, total_pages: 1 } })
const ROW = { name: 'HG-1', title: 'Thay bo nguồn', supplier: 'S1', supplier_name: 'Công ty A', reply_by: '2026-01-01', status: 'Chờ báo giá', total_amount: 0, late: 1 }
async function open() {
  const w = mount(QuotationListView, { global: { stubs: { SmartSelect: true, RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } } })
  await flushPromises()
  return w
}
const state = (w: Awaited<ReturnType<typeof open>>) => w.get('[data-testid="list-page-shell"]').attributes('data-state')

describe('/quotations — bốn trạng thái', () => {
  beforeEach(() => { list.mockReset(); can.mockReset().mockReturnValue(true) })

  it('đang tải', async () => {
    list.mockReturnValue(new Promise(() => {}))
    expect(state(await open())).toBe('loading')
  })
  it('lỗi rồi thử lại được', async () => {
    list.mockRejectedValueOnce(new Error('Lỗi máy chủ')).mockResolvedValue(page([ROW]))
    const w = await open()
    expect(state(w)).toBe('error')
    await w.findAll('button').find((b) => b.text() === 'Thử lại')!.trigger('click')
    await flushPromises()
    expect(state(w)).toBe('content')
  })
  it('rỗng; người không có quyền không thấy nút tạo', async () => {
    can.mockReturnValue(false)
    list.mockResolvedValue(page([]))
    const w = await open()
    expect(state(w)).toBe('empty')
    expect(w.text()).not.toContain('Hỏi giá mới')
  })
  it('có dữ liệu: tên nhà cung cấp, báo quá hạn bằng chữ', async () => {
    list.mockResolvedValue(page([ROW]))
    const w = await open()
    expect(w.text()).toContain('Công ty A')
    expect(w.text()).toContain('đã quá hạn')
    expect(w.get('a[href="/quotations/HG-1"]').text()).toBe('Thay bo nguồn')
  })
})
