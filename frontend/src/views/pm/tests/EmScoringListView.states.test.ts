// Copyright (c) 2026, AssetCore Team
// P1-E1 / NT-12 — /pm/em-scorings: 4 trạng thái danh sách (ListPageShell) + «Thử lại».
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const pushSpy = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push: pushSpy }) }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => true }) }))

const listSpy = vi.fn()
vi.mock('@/api/imm08', () => ({ listEmScorings: (...a: unknown[]) => listSpy(...a) }))

import EmScoringListView from '@/views/pm/EmScoringListView.vue'

const ROWS = [
  { name: 'EMS-2026-00001', device_model: 'M1', model_name: 'Máy thở', byt_device_class: 'C', em_number: 17,
    in_ipm_program: 1, suggested_ipm_months: 6, approved_ipm_months: 6, workflow_state: 'Approved',
    valid_until: '2027-12-15', history_source: 'Nhập tay', modified: '2026-12-15' },
  { name: 'EMS-2026-00002', device_model: 'M2', model_name: 'Monitor', byt_device_class: 'B', em_number: 10,
    in_ipm_program: 0, suggested_ipm_months: 0, approved_ipm_months: 0, workflow_state: 'Draft',
    valid_until: null, history_source: 'Nhập tay', modified: '2026-12-15' },
]
const stubs = { PageHeader: true, RouterLink: true }

async function mountView() {
  const w = mount(EmScoringListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.findAll('button').filter((b) => (b.attributes('aria-label') ?? b.text()).trim() === 'Thử lại')

describe('/pm/em-scorings — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    pushSpy.mockClear()
    listSpy.mockReset().mockResolvedValue({ items: ROWS, pagination: { total: ROWS.length } })
  })

  it('(a) đang tải ⇒ khung xương, 0 nội dung', async () => {
    listSpy.mockReturnValue(new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('[data-testid="list-content"]')).toHaveLength(0)
    expect(retry(w)).toHaveLength(0)
  })

  it('(b) lỗi ⇒ ui-error + đúng 1 «Thử lại», không có câu rỗng', async () => {
    listSpy.mockRejectedValue(new Error('Máy chủ trả về 500.'))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.text()).not.toContain('Chưa có bản chấm điểm EM')
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng thật ⇒ ui-empty tiếng Việt', async () => {
    listSpy.mockResolvedValue({ items: [], pagination: { total: 0 } })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    expect(w.find('[data-testid="ui-empty-title"]').text()).toBe('Chưa có bản chấm điểm EM')
  })

  it('(d) có dữ liệu ⇒ đúng N dòng, nhãn loại/trạng thái tiếng Việt', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.findAll('[data-testid="em-row"]')).toHaveLength(ROWS.length)
    expect(w.text()).toContain('Loại C')
    expect(w.text()).toContain('Đã duyệt')
    expect(w.text()).not.toContain('Approved')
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
    await w.findAll('[data-testid="em-row"]')[0].trigger('click')
    expect(pushSpy).toHaveBeenCalledWith('/pm/em-scorings/EMS-2026-00001')
  })
})
