// IMM-10 P1-E8 — /recalls: nạp danh sách, nhãn VI trạng thái, bộ lọc, mở chi tiết.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, setRouteQuery, routerPushSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const listSpy = vi.fn()
const canSpy = vi.fn(() => true)
vi.mock('@/api/imm10', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  listRecallNotices: (...a: unknown[]) => listSpy(...a),
}))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: canSpy }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import RecallNoticeListView from '@/views/compliance/RecallNoticeListView.vue'

const ROWS = [
  { name: 'RCL-2026-00001', title: 'Thu hồi bơm truyền dịch X', source: 'Manufacturer', notice_type: 'Thu hồi',
    required_action: 'Cách ly chờ khắc phục', workflow_state: 'Active', status: 'Active',
    published_date: '2026-12-01', action_deadline: '2027-01-15', report_due_date: null,
    matched_count: 12, closed_count: 7, open_count: 5, device_model: 'MDL-1', modified: '' },
]
const ok = (items: unknown[]) => ({ items, pagination: { page: 1, page_size: 20, total: items.length } })

async function mountView() {
  const w = mount(RecallNoticeListView, { global: { stubs: { PageHeader: false } } })
  await flushPromises()
  return w
}

describe('RecallNoticeListView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    listSpy.mockReset().mockResolvedValue(ok(ROWS))
    canSpy.mockReset().mockReturnValue(true)
  })

  it('hiển thị dòng với nhãn trạng thái tiếng Việt, không lọt slug', async () => {
    const w = await mountView()
    const rows = w.findAll('[data-testid="recall-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('Đang hiệu lực')
    expect(rows[0].text()).not.toContain('Active')
    expect(rows[0].text()).toContain('Nhà sản xuất')
    expect(rows[0].text()).toContain('5 mở')
  })

  it('drill bằng query ⇒ gửi bộ lọc workflow_state', async () => {
    setRouteQuery({ workflow_state: 'Under Review' })
    await mountView()
    expect(listSpy.mock.calls[0][0]).toMatchObject({ workflow_state: 'Under Review' })
  })

  it('bấm dòng ⇒ mở chi tiết', async () => {
    const w = await mountView()
    await w.find('[data-testid="recall-row"]').trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith('/recalls/RCL-2026-00001')
  })

  it('không có recall.create ⇒ ẩn nút nhập thông báo', async () => {
    canSpy.mockReturnValue(false)
    const w = await mountView()
    expect(w.find('[data-testid="btn-create"]').exists()).toBe(false)
  })

  it('rỗng ⇒ câu hướng dẫn', async () => {
    listSpy.mockResolvedValue(ok([]))
    const w = await mountView()
    expect(w.text()).toContain('Chưa có thông báo thu hồi')
  })
})

describe('RecallNoticeListView — trạng thái loại trừ (ListPageShell)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    listSpy.mockReset()
    canSpy.mockReset().mockReturnValue(true)
  })

  it('đang tải ⇒ loading, chưa có bảng', async () => {
    listSpy.mockReturnValue(new Promise(() => {}))
    const w = await mountView()
    expect(w.find('[data-testid="list-page-shell"]').attributes('data-state')).toBe('loading')
    expect(w.find('[data-testid="list-content"]').exists()).toBe(false)
  })

  it('lỗi ⇒ error, «Thử lại» nạp lại thành content', async () => {
    listSpy.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValue(ok(ROWS))
    const w = await mountView()
    expect(w.find('[data-testid="list-page-shell"]').attributes('data-state')).toBe('error')
    const retry = w.findAll('button').find((b) => b.text().includes('Thử lại'))
    await retry!.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="list-page-shell"]').attributes('data-state')).toBe('content')
  })
})
