// P1-E5 (IMM-01) — /equipment-norms: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// (docs/ui-ux/02 §14.6) + nhãn trạng thái tiếng Việt + bộ lọc gửi đúng giá trị BE.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  norms: [] as unknown[],
  normTotal: 0,
  normError: null as string | null,
  fetchNorms: vi.fn(),
})
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import EquipmentNormListView from '@/views/needs/EquipmentNormListView.vue'

const ROWS = [{ name: 'NORM-2026-0001', decision_no: '15/QĐ-BV', valid_from: '2026-12-01',
  valid_to: '2029-11-30', workflow_state: 'Superseded', line_count: 3 }]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  DateInput: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(EquipmentNormListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/equipment-norms — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.norms = []
    fakeStore.normTotal = 0
    fakeStore.normError = null
    fakeStore.fetchNorms.mockReset().mockImplementation(async () => {
      fakeStore.norms = ROWS
      fakeStore.normTotal = 1
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchNorms.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.find('[data-testid="list-skeleton"]').exists()).toBe(true)
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ ui-error + đúng 1 «Thử lại», 0 khối rỗng', async () => {
    fakeStore.fetchNorms.mockImplementation(async () => { fakeStore.normError = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.text()).toContain('Lỗi máy chủ')
    expect(w.find('[data-testid="ui-empty"]').exists()).toBe(false)
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng ⇒ ui-empty có hướng dẫn + CTA nhập quyết định đầu tiên', async () => {
    fakeStore.fetchNorms.mockImplementation(async () => { fakeStore.norms = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    const empty = w.find('[data-testid="ui-empty"]')
    expect(empty.text()).toContain('Chưa có quyết định định mức nào')
    expect(empty.text()).toContain('Nhập quyết định đầu tiên')
  })

  it('(d) có dữ liệu ⇒ nhãn trạng thái tiếng Việt, không lộ mã enum', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('15/QĐ-BV')
    expect(row.text()).toContain('Đã bị thay thế')
    expect(row.text()).not.toContain('Superseded')
  })

  it('(e) «Thử lại» nạp lại thật (fetchNorms lần 2) và về content', async () => {
    fakeStore.fetchNorms
      .mockImplementationOnce(async () => { fakeStore.normError = 'Mất kết nối.' })
      .mockImplementationOnce(async () => { fakeStore.normError = null; fakeStore.norms = ROWS })
    const w = await mountView()
    await retry(w)[0].trigger('click')
    await flushPromises()
    expect(fakeStore.fetchNorms).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(f) bộ lọc còn khi lỗi; lọc trạng thái gửi đúng giá trị BE', async () => {
    const w = await mountView()
    await w.find('select').setValue('Issued')
    expect(fakeStore.fetchNorms).toHaveBeenLastCalledWith('Issued', '', 1, 20)
    fakeStore.normError = 'x'
    await flushPromises()
    expect(w.find('[data-testid="list-filters"] select').exists()).toBe(true)
  })
})
