// IMM-10 P1-E8 — /recalls/my-department: chỉ gửi bộ lọc, server lọc theo khoa.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const listSpy = vi.fn()
vi.mock('@/api/imm10', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  listRecallActions: (...a: unknown[]) => listSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import RecallDepartmentActionsView from '@/views/compliance/RecallDepartmentActionsView.vue'

const ROW = {
  name: 'RAA-2026-00001', recall_notice: 'RCL-2026-00001', asset: 'AC-ASSET-2026-00012',
  asset_name: 'Bơm truyền dịch', match_basis: 'Serial', department: 'D1', department_name: 'Hồi sức',
  action_status: 'Đã cách ly', is_blocked: 1, action_deadline: '2027-01-15', deadline_status: 'Quá hạn',
  is_open: true, needs_manual_check: false, notice_title: 'Thu hồi bơm X',
  required_action: 'Cách ly chờ khắc phục', notice_state: 'Active',
}

async function mountView() {
  const w = mount(RecallDepartmentActionsView, { global: { stubs: { PageHeader: true, RecallActionEditor: true } } })
  await flushPromises()
  return w
}

describe('RecallDepartmentActionsView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    listSpy.mockReset().mockResolvedValue({ items: [ROW], pagination: { page: 1, page_size: 50, total: 1 } })
  })

  it('mặc định chỉ thiết bị còn mở của thông báo đang hiệu lực', async () => {
    await mountView()
    expect(listSpy.mock.calls[0][0]).toEqual({ live_only: 1, open_only: 1 })
  })

  it('hiện thiết bị, nhãn tạm ngừng, hạn quá hạn', async () => {
    const w = await mountView()
    const text = w.find('[data-testid="dept-action-row"]').text()
    expect(text).toContain('Tạm ngừng sử dụng')
    expect(text).toContain('Quá hạn')
    expect(text).toContain('Thu hồi bơm X')
  })

  it('bỏ "chỉ còn mở" ⇒ gửi lại không có open_only', async () => {
    const w = await mountView()
    await w.find('[data-testid="chk-open-only"]').setValue(false)
    await flushPromises()
    expect(listSpy.mock.calls.at(-1)?.[0]).toEqual({ live_only: 1 })
  })
})
