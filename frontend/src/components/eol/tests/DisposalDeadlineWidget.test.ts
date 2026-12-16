// TDD (FE) — P1-E4 #20 RP-E4-02: widget hạn xử lý hồ sơ.
//
// Khoá: số liệu lấy nguyên từ BE; mốc quá hạn > 0 được tô cảnh báo; có quá hạn ⇒ nút
// «Xem hồ sơ quá hạn» phát sự kiện cho danh sách lọc; lỗi ⇒ thông báo + thử lại.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => { try { return await fn() } catch { return null } },
    loading: ref(false),
    lastError: ref(null),
  }),
}))

const getDisposalDeadlineWidget = vi.fn()
vi.mock('@/api/imm14', () => ({
  getDisposalDeadlineWidget: () => getDisposalDeadlineWidget(),
}))

import DisposalDeadlineWidget from '@/components/eol/DisposalDeadlineWidget.vue'

beforeEach(() => getDisposalDeadlineWidget.mockReset())

describe('DisposalDeadlineWidget', () => {
  it('a) hiển thị số mở + quá hạn từng mốc; mốc > 0 tô cảnh báo', async () => {
    getDisposalDeadlineWidget.mockResolvedValue({
      open_total: 7, by_state: { Decided: 3 }, overdue: { decision: 2, execution: 0, writeoff: 1 },
    })
    const w = mount(DisposalDeadlineWidget)
    await flushPromises()
    expect(w.find('[data-testid="deadline-open"]').text()).toContain('7')
    expect(w.find('[data-testid="deadline-decision"]').text()).toContain('Quá hạn quyết định: 2')
    expect(w.find('[data-testid="deadline-decision"]').classes()).toContain('text-red-700')
    expect(w.find('[data-testid="deadline-execution"]').classes()).not.toContain('text-red-700')
  })

  it('b) có quá hạn ⇒ nút xem phát sự kiện show-overdue', async () => {
    getDisposalDeadlineWidget.mockResolvedValue({
      open_total: 1, by_state: {}, overdue: { decision: 0, execution: 1, writeoff: 0 },
    })
    const w = mount(DisposalDeadlineWidget)
    await flushPromises()
    await w.find('[data-testid="deadline-show-overdue"]').trigger('click')
    expect(w.emitted('show-overdue')).toHaveLength(1)
  })

  it('c) không quá hạn ⇒ không có nút xem', async () => {
    getDisposalDeadlineWidget.mockResolvedValue({
      open_total: 2, by_state: {}, overdue: { decision: 0, execution: 0, writeoff: 0 },
    })
    const w = mount(DisposalDeadlineWidget)
    await flushPromises()
    expect(w.find('[data-testid="deadline-show-overdue"]').exists()).toBe(false)
  })

  it('d) lỗi ⇒ thông báo, thử lại gọi lại BE', async () => {
    getDisposalDeadlineWidget.mockRejectedValueOnce(new Error('x'))
    const w = mount(DisposalDeadlineWidget)
    await flushPromises()
    expect(w.find('[data-testid="deadline-error"]').exists()).toBe(true)
    getDisposalDeadlineWidget.mockResolvedValueOnce({
      open_total: 0, by_state: {}, overdue: { decision: 0, execution: 0, writeoff: 0 },
    })
    await w.find('[data-testid="deadline-error"] button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="deadline-open"]').exists()).toBe(true)
  })
})
