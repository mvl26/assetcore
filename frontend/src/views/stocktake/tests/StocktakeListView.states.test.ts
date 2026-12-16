// P1-E3 (IMM-05) — /stocktakes: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// (docs/ui-ux/02 §14.6) + nhãn trạng thái tiếng Việt + bộ lọc gửi đúng khoá BE (`status`).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  items: [] as unknown[],
  total: 0,
  trend: [] as unknown[],
  error: null as string | null,
  fetchList: vi.fn(),
  fetchTrend: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import StocktakeListView from '@/views/stocktake/StocktakeListView.vue'

const ROWS = [{ name: 'STK-2026-0001', title: 'Kiểm kê định kỳ 2026', stocktake_type: 'Định kỳ năm',
  reference_date: '2026-12-31', start_date: '2027-01-02', end_date: '2027-01-15', workflow_state: 'In Progress',
  status: 'In Progress', book_count: 120, checked_count: 80, found_count: 78, missing_count: 0,
  surplus_count: 1, mislocated_count: 3, location_rate: 65 }]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(StocktakeListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/stocktakes — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.items = []
    fakeStore.total = 0
    fakeStore.trend = []
    fakeStore.error = null
    fakeStore.fetchTrend.mockReset()
    fakeStore.fetchList.mockReset().mockImplementation(async () => {
      fakeStore.items = ROWS
      fakeStore.total = 1
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchList.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ ui-error + đúng 1 «Thử lại», 0 khối rỗng', async () => {
    fakeStore.fetchList.mockImplementation(async () => { fakeStore.error = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.text()).toContain('Lỗi máy chủ')
    expect(w.find('[data-testid="ui-empty"]').exists()).toBe(false)
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng ⇒ ui-empty có hướng dẫn + CTA tạo phiên đầu tiên', async () => {
    fakeStore.fetchList.mockImplementation(async () => { fakeStore.items = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    const empty = w.find('[data-testid="ui-empty"]')
    expect(empty.text()).toContain('Chưa có phiên kiểm kê nào')
    expect(empty.text()).toContain('Tạo phiên kiểm kê đầu tiên')
  })

  it('(d) có dữ liệu ⇒ nhãn trạng thái tiếng Việt, đã kiểm / sổ, tỷ lệ định vị', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('Kiểm kê định kỳ 2026')
    expect(row.text()).toContain('Đang kiểm kê')
    expect(row.text()).not.toContain('In Progress')
    expect(row.text()).toContain('80 / 120')
    expect(row.text()).toContain('65%')
  })

  it('(e) «Thử lại» nạp lại thật và về content', async () => {
    fakeStore.fetchList
      .mockImplementationOnce(async () => { fakeStore.error = 'Mất kết nối.' })
      .mockImplementationOnce(async () => { fakeStore.error = null; fakeStore.items = ROWS })
    const w = await mountView()
    await retry(w)[0].trigger('click')
    await flushPromises()
    expect(fakeStore.fetchList).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(f) lọc trạng thái + năm gửi đúng khoá BE (`status`, `year`)', async () => {
    const w = await mountView()
    const selects = w.findAll('select')
    await selects[0].setValue('Reconciling')
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith({ status: 'Reconciling' }, 1, 20)
    await selects[2].setValue(String(new Date().getFullYear()))
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith(
      { status: 'Reconciling', year: String(new Date().getFullYear()) }, 1, 20)
  })

  it('(g) khối tỷ lệ định vị qua các năm hiện khi có dữ liệu S-13', async () => {
    fakeStore.fetchTrend.mockImplementation(async () => {
      fakeStore.trend = [{ year: 2025, stocktake: 'STK-2025-0001', title: 'x', book_count: 100,
        found_count: 97, missing_count: 3, location_rate: 97 }]
    })
    const w = await mountView()
    expect(w.find('[data-testid="stk-trend"]').text()).toContain('2025')
    expect(w.find('[data-testid="stk-trend"]').text()).toContain('97%')
  })
})
