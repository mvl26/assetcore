// P1-E8 (#23) — widget "Thu hồi đang mở" trên dashboard Trưởng phòng VT-TTBYT.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'

const getOpenRecallsWidget = vi.fn()
vi.mock('@/api/imm10', () => ({ getOpenRecallsWidget: () => getOpenRecallsWidget() }))

import OpenRecallsCard from '@/components/dashboard/OpenRecallsCard.vue'

const mountCard = () => mount(OpenRecallsCard, { global: { stubs: { RouterLink: RouterLinkStub } } })

describe('OpenRecallsCard (P1-E8 #23)', () => {
  beforeEach(() => getOpenRecallsWidget.mockReset())

  it('hiện tổng + dòng thông báo, nhãn trạng thái tiếng Việt, link chi tiết', async () => {
    getOpenRecallsWidget.mockResolvedValue({
      items: [{
        name: 'RCL-2026-0001', title: 'Thu hồi bơm tiêm điện', workflow_state: 'Under Review',
        required_action: null, action_deadline: '2026-12-31', report_due_date: null,
        matched_count: 5, closed_count: 2, open_count: 3, overdue_count: 1,
      }],
      totals: { notices: 1, under_review: 1, open_actions: 3, overdue_actions: 1, blocked_assets: 2 },
    })
    const w = mountCard()
    await flushPromises()
    const totals = w.get('[data-testid="open-recalls-totals"]').text()
    expect(totals).toContain('3')
    expect(totals).toContain('Đang khoá sử dụng')
    expect(w.text()).toContain('Thu hồi bơm tiêm điện')
    expect(w.text()).toContain('Còn 3/5 thiết bị')
    expect(w.text()).toContain('1 quá hạn')
    expect(w.text()).toContain('Chờ duyệt phạm vi')
    expect(w.text()).not.toContain('Under Review')
    const links = w.findAllComponents(RouterLinkStub).map((l) => l.props('to'))
    expect(links).toContain('/recalls')
    expect(links).toContain('/recalls/RCL-2026-0001')
  })

  it('không có thông báo → câu trống, không crash', async () => {
    getOpenRecallsWidget.mockResolvedValue({
      items: [], totals: { notices: 0, under_review: 0, open_actions: 0, overdue_actions: 0, blocked_assets: 0 },
    })
    const w = mountCard()
    await flushPromises()
    expect(w.text()).toContain('Không có thông báo thu hồi đang mở')
  })

  it('lỗi API → thông báo lỗi + Thử lại gọi lại', async () => {
    getOpenRecallsWidget.mockRejectedValueOnce(new Error('boom')).mockResolvedValue({
      items: [], totals: { notices: 0, under_review: 0, open_actions: 0, overdue_actions: 0, blocked_assets: 0 },
    })
    const w = mountCard()
    await flushPromises()
    expect(w.text()).toContain('Không tải được')
    await w.get('button').trigger('click')
    await flushPromises()
    expect(getOpenRecallsWidget).toHaveBeenCalledTimes(2)
    expect(w.text()).toContain('Không có thông báo thu hồi đang mở')
  })
})
