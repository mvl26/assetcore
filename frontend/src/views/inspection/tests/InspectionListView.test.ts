// IMM-11 P1-E2 — /inspection: nạp danh sách, nhãn VI trạng thái, drill-down query, lỗi.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, setRouteQuery, routerPushSpy } from '@/test/vueRouterMock'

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
    workflow_state: 'Performed', docstatus: 0, planned_date: '2026-12-01', inspection_date: '2026-12-10',
    result: 'Không đạt', valid_until: null, inspection_org: 'TT Kiểm định 1', is_overdue_plan: false },
]
const ok = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 })

async function mountView() {
  const w = mount(InspectionListView, { global: { stubs: { PageHeader: true } } })
  await flushPromises()
  return w
}

describe('InspectionListView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    listSpy.mockReset().mockResolvedValue(ok(ROWS))
  })

  it('hiển thị dòng với nhãn trạng thái tiếng Việt, không lọt slug', async () => {
    const w = await mountView()
    const rows = w.findAll('[data-testid="inspection-row"]')
    expect(rows).toHaveLength(1)
    expect(rows[0].text()).toContain('Đã có kết quả')
    expect(rows[0].text()).not.toContain('Performed')
    expect(rows[0].text()).toContain('Không đạt')
  })

  it('drill từ dashboard bằng query ⇒ gửi bộ lọc tương ứng', async () => {
    setRouteQuery({ result: 'Không đạt', status: 'overdue' })
    await mountView()
    const [filters, scope] = listSpy.mock.calls[0]
    expect(filters).toMatchObject({ result: 'Không đạt', status: 'overdue' })
    expect(scope).toBe('all')
  })

  it('tab "Phiếu của tôi" ⇒ scope=mine', async () => {
    const w = await mountView()
    await w.find('[data-testid="tab-mine"]').trigger('click')
    await flushPromises()
    expect(listSpy.mock.calls.at(-1)?.[1]).toBe('mine')
  })

  it('bấm dòng ⇒ mở chi tiết', async () => {
    const w = await mountView()
    await w.find('[data-testid="inspection-row"]').trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith('/inspection/INSP-2026-00001')
  })

  it('rỗng ⇒ câu hướng dẫn lập kế hoạch', async () => {
    listSpy.mockResolvedValue(ok([]))
    const w = await mountView()
    expect(w.text()).toContain('Chưa có phiếu kiểm định')
  })

  it('lỗi ⇒ trạng thái error (không giả dạng rỗng)', async () => {
    listSpy.mockRejectedValue(new Error('Máy chủ trả về 500.'))
    const w = await mountView()
    expect(w.find('[data-testid="list-page-shell"]').attributes('data-state')).toBe('error')
  })
})
