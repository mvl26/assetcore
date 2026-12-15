// IMM-11 P1-E2 — báo cáo kế hoạch kiểm định năm (I-10).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { resetRouteMock } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const planSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getInspectionPlan: (...a: unknown[]) => planSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionPlanReport from '@/views/inspection/InspectionPlanReport.vue'

const stubs = { PageHeader: true, SmartSelect: true }

describe('InspectionPlanReport', () => {
  beforeEach(() => {
    resetRouteMock()
    planSpy.mockReset().mockResolvedValue({
      year: 2027,
      items: [{ asset: 'AC-1', asset_name: 'Máy thở A', department: 'Khoa HSTC', regulation: 'TT05-D5-01',
        device_type_name: 'Máy thở', due_date: '2027-03-01', inspection_status: 'Đạt',
        planned_org: 'SUP-1', estimated_cost: 2500000, open_inspection: null }],
      cost_by_department: [{ department: 'Khoa HSTC', estimated_cost: 2500000 }],
      total_estimated_cost: 2500000,
    })
  })

  it('nạp năm kế tiếp mặc định và hiện tổng chi phí', async () => {
    const w = mount(InspectionPlanReport, { global: { stubs } })
    await flushPromises()
    expect(planSpy.mock.calls[0][0]).toBe(new Date().getFullYear() + 1)
    expect(w.findAll('[data-testid="plan-row"]')).toHaveLength(1)
    expect(w.find('[data-testid="plan-total"]').text()).not.toBe('')
  })

  it('đổi năm rồi Xem ⇒ gọi lại với năm mới', async () => {
    const w = mount(InspectionPlanReport, { global: { stubs } })
    await flushPromises()
    await w.find('#year').setValue('2028')
    await w.find('[data-testid="btn-view"]').trigger('click')
    await flushPromises()
    expect(planSpy.mock.calls.at(-1)?.[0]).toBe(2028)
  })

  it('không có thiết bị đến hạn ⇒ câu rỗng', async () => {
    planSpy.mockResolvedValue({ year: 2027, items: [], cost_by_department: [], total_estimated_cost: 0 })
    const w = mount(InspectionPlanReport, { global: { stubs } })
    await flushPromises()
    expect(w.find('[data-testid="plan-empty"]').exists()).toBe(true)
  })
})
