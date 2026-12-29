import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

enableAutoUnmount(afterEach)
const h = vi.hoisted(() => ({ board: vi.fn(), record: vi.fn(), push: vi.fn(), can: vi.fn() }))
vi.mock('@/api/dailyCheck', () => ({
  getShiftBoard: h.board, recordCheck: h.record, saveCheckTemplate: vi.fn(), listCheckTemplates: async () => [],
  listChecks: async () => ({ items: [], pagination: { page: 1, page_size: 20, total: 0, total_pages: 0 } }),
}))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: h.can }) }))
vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ push: h.push }) }))

import DailyCheckView from '../DailyCheckView.vue'

const BOARD = {
  date: '2026-12-29', shift: 'Sáng', shifts: ['Sáng', 'Chiều', 'Đêm'], configured: 1, needs_department: 0, done: 0, failed: 0,
  items: [{ asset: 'A1', asset_name: 'Máy thở 01', location_name: 'P3', department_name: '', checks: ['Nguồn', 'Báo động'], check: '', result: '', run_hours: 0, incident_report: '' }],
}
async function open() {
  const w = mount(DailyCheckView, { global: { stubs: { SmartSelect: true, RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } } })
  await flushPromises()
  return w
}
const btn = (w: Awaited<ReturnType<typeof open>>, t: string) => w.findAll('button').find((b) => b.text() === t)

describe('Kiểm tra máy đầu ca', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    Object.values(h).forEach((f) => f.mockReset())
    h.board.mockResolvedValue(BOARD)
    h.can.mockReturnValue(true)
  })

  it('mục không đạt phải ghi máy bị gì mới lưu được, lưu xong sang báo hỏng', async () => {
    h.record.mockResolvedValue({ name: 'DC-1', result: 'Không đạt' })
    const w = await open()
    await btn(w, 'Kiểm tra')!.trigger('click')
    await w.findAll('button').filter((b) => b.text() === 'Không đạt')[1].trigger('click')
    expect(btn(w, 'Lưu kết quả')!.attributes('disabled')).toBeDefined()
    await w.get('[data-testid="note-1"]').setValue('không kêu')
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(h.record.mock.calls[0][0]).toMatchObject({
      asset: 'A1', shift: 'Sáng', items: [{ label: 'Nguồn', passed: 1, note: '' }, { label: 'Báo động', passed: 0, note: 'không kêu' }],
    })
    expect(h.push).toHaveBeenCalledWith({ path: '/incidents/new', query: { asset: 'A1', daily_check: 'DC-1' } })
  })

  it('người chỉ xem không có nút kiểm tra', async () => {
    h.can.mockReturnValue(false)
    const w = await open()
    expect(btn(w, 'Kiểm tra')).toBeUndefined()
  })

  it('chưa có bảng kiểm thì nói rõ phải làm gì', async () => {
    h.board.mockResolvedValue({ ...BOARD, configured: 0, items: [] })
    expect((await open()).text()).toContain('Mở phần Bảng kiểm để thêm')
  })
})
