// Copyright (c) 2026, AssetCore Team
// IMM-11 P1-E2 — /inspection: 4 trạng thái danh sách (ListPageShell) + «Thử lại».
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, routerPushSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const listSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  listInspections: (...a: unknown[]) => listSpy(...a),
}))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionListView from '@/views/inspection/InspectionListView.vue'

const ROWS = [
  { name: 'INSP-2026-00001', asset: 'AC-ASSET-2026-00001', asset_name: 'Máy thở A', department: 'Khoa HSTC',
    regulation: 'TT05-D5-01', device_type_name: 'Máy thở', inspection_type: 'Định kỳ',
    workflow_state: 'Verified', docstatus: 1, planned_date: '2026-12-01', inspection_date: '2026-12-10',
    result: 'Đạt', valid_until: '2027-12-10', inspection_org: 'TT Kiểm định 1', is_overdue_plan: false },
]
const ok = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 })

async function mountView() {
  const w = mount(InspectionListView, { global: { stubs: { PageHeader: true } } })
  await flushPromises()
  return w
}
const state = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.findAll('button').filter((b) => (b.attributes('aria-label') ?? b.text()).trim() === 'Thử lại')

describe('/inspection — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    listSpy.mockReset().mockResolvedValue(ok(ROWS))
  })

  it('(a) đang tải ⇒ khung xương, 0 dòng', async () => {
    listSpy.mockReturnValue(new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('[data-testid="inspection-row"]')).toHaveLength(0)
    expect(retry(w)).toHaveLength(0)
  })

  it('(b) lỗi ⇒ trạng thái error + đúng 1 «Thử lại», không có câu rỗng', async () => {
    listSpy.mockRejectedValue(new Error('Máy chủ trả về 500.'))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.text()).not.toContain('Chưa có phiếu kiểm định')
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng thật ⇒ câu rỗng tiếng Việt', async () => {
    listSpy.mockResolvedValue(ok([]))
    const w = await mountView()
    expect(state(w)).toBe('empty')
    expect(w.find('[data-testid="ui-empty-title"]').text()).toBe('Chưa có phiếu kiểm định')
  })

  it('(d) có dữ liệu ⇒ đúng N dòng, nhãn trạng thái tiếng Việt', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.findAll('[data-testid="inspection-row"]')).toHaveLength(ROWS.length)
    expect(w.text()).toContain('Đã xác nhận')
    expect(w.text()).not.toContain('Verified')
  })

  it('(e) «Thử lại» gọi lại hàm nạp ⇒ error → content', async () => {
    listSpy.mockRejectedValueOnce(new Error('Mất kết nối.'))
    const w = await mountView()
    await retry(w)[0].trigger('click')
    await flushPromises()
    expect(listSpy).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(f) bấm dòng ⇒ mở chi tiết', async () => {
    const w = await mountView()
    await w.findAll('[data-testid="inspection-row"]')[0].trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith('/inspection/INSP-2026-00001')
  })
})
