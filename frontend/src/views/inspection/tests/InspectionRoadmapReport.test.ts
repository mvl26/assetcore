// IMM-11 P1-E2 — báo cáo tiến độ lộ trình (I-11): mốc lấy từ server, ngoài cửa sổ.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { resetRouteMock, routerPushSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const progressSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getRoadmapProgress: (...a: unknown[]) => progressSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionRoadmapReport from '@/views/inspection/InspectionRoadmapReport.vue'

const row = (department: string, total: number, passed: number) => ({
  department, total, passed, not_inspected: total - passed, failed: 0, overdue: 0,
  remaining: total - passed, completion_pct: Math.round((passed * 1000) / total) / 10,
})

describe('InspectionRoadmapReport', () => {
  beforeEach(() => {
    resetRouteMock()
    progressSpy.mockReset().mockResolvedValue({
      as_of: '2026-12-15', deadline: '2028-01-01', days_left: 382,
      by_department: [row('Khoa HSTC', 4, 1), row('Khoa Phẫu thuật', 2, 2)],
      total: { ...row('', 6, 3), department: null },
    })
  })

  it('hiện % hoàn thành theo mốc từ cấu hình + bảng theo khoa', async () => {
    const w = mount(InspectionRoadmapReport, { global: { stubs: { PageHeader: true } } })
    await flushPromises()
    expect(w.find('[data-testid="roadmap-summary"]').text()).toContain('50% hoàn thành')
    expect(w.find('[data-testid="roadmap-summary"]').text()).toContain('382 ngày')
    expect(w.findAll('[data-testid="roadmap-row"]')).toHaveLength(2)
    expect(w.find('[data-testid="roadmap-total"]').text()).toContain('6')
  })

  it('bấm khoa ⇒ drill sang danh sách phiếu của khoa', async () => {
    const w = mount(InspectionRoadmapReport, { global: { stubs: { PageHeader: true } } })
    await flushPromises()
    await w.find('[data-testid="roadmap-row"]').trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith({ path: '/inspection', query: { department: 'Khoa HSTC' } })
  })

  it('hiện TÊN khoa (department_name), không lộ mã AC-DEPT-…; drill vẫn theo mã', async () => {
    progressSpy.mockResolvedValue({
      as_of: '2026-12-15', deadline: '2028-01-01', days_left: 382,
      by_department: [{ ...row('AC-DEPT-0007', 3, 1), department_name: 'Khoa Hồi sức tích cực' }],
      total: { ...row('', 3, 1), department: null },
    })
    const w = mount(InspectionRoadmapReport, { global: { stubs: { PageHeader: true } } })
    await flushPromises()
    const r = w.find('[data-testid="roadmap-row"]')
    expect(r.text()).toContain('Khoa Hồi sức tích cực')
    expect(r.text()).not.toContain('AC-DEPT-0007')
    await r.trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith({ path: '/inspection', query: { department: 'AC-DEPT-0007' } })
  })

  it('đã qua mốc ⇒ câu "Lộ trình theo cấu hình đã kết thúc"', async () => {
    progressSpy.mockResolvedValue({
      as_of: '2028-02-01', deadline: '2028-01-01', days_left: -31, by_department: [],
      total: { ...row('', 1, 1), department: null },
    })
    const w = mount(InspectionRoadmapReport, { global: { stubs: { PageHeader: true } } })
    await flushPromises()
    expect(w.find('[data-testid="roadmap-ended"]').text()).toContain('đã kết thúc')
  })
})
