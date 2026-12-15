// P1-E3 (IMM-05 L-01) — /asset-loss-cases: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// + nhãn trạng thái tiếng Việt + quá hạn điều tra + lọc «Quá hạn» gửi `overdue: 1`.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  lossItems: [] as unknown[],
  lossTotal: 0,
  error: null as string | null,
  fetchLossList: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import AssetLossCaseListView from '@/views/asset-loss/AssetLossCaseListView.vue'

const ROWS = [{ name: 'ALC-2026-0001', asset: 'AC-ASSET-0009', asset_name: 'Máy đo SpO2', department: 'DEP-1',
  department_name: 'Khoa Cấp cứu', source_stocktake: 'STK-2026-0001', discovered_date: '2026-12-01',
  investigation_deadline: '2026-12-10', days_to_deadline: -5, workflow_state: 'Investigating',
  status: 'Investigating', book_value: 12000000, decision_no: null }]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  SmartSelect: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(AssetLossCaseListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/asset-loss-cases — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.lossItems = []
    fakeStore.lossTotal = 0
    fakeStore.error = null
    fakeStore.fetchLossList.mockReset().mockImplementation(async () => {
      fakeStore.lossItems = ROWS
      fakeStore.lossTotal = 1
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchLossList.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ ui-error + đúng 1 «Thử lại»', async () => {
    fakeStore.fetchLossList.mockImplementation(async () => { fakeStore.error = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="ui-empty"]').exists()).toBe(false)
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng ⇒ ui-empty giải thích hồ sơ sinh từ kiểm kê', async () => {
    fakeStore.fetchLossList.mockImplementation(async () => { fakeStore.lossItems = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    expect(w.find('[data-testid="ui-empty"]').text()).toContain('Lập hồ sơ thiếu mất')
  })

  it('(d) có dữ liệu ⇒ tên thiết bị, khoa, nhãn tiếng Việt, quá hạn', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr').text()
    expect(row).toContain('Máy đo SpO2')
    expect(row).toContain('Khoa Cấp cứu')
    expect(row).toContain('Đang điều tra')
    expect(row).not.toContain('Investigating')
    expect(row).toContain('Quá hạn 5 ngày')
  })

  it('(e) «Thử lại» nạp lại thật và về content', async () => {
    fakeStore.fetchLossList
      .mockImplementationOnce(async () => { fakeStore.error = 'Mất kết nối.' })
      .mockImplementationOnce(async () => { fakeStore.error = null; fakeStore.lossItems = ROWS })
    const w = await mountView()
    await retry(w)[0].trigger('click')
    await flushPromises()
    expect(fakeStore.fetchLossList).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(f) lọc trạng thái + «Quá hạn điều tra» gửi đúng khoá BE', async () => {
    const w = await mountView()
    await w.find('select').setValue('Submitted to Authority')
    expect(fakeStore.fetchLossList).toHaveBeenLastCalledWith({ status: 'Submitted to Authority' }, 1, 20)
    await w.find('input[type="checkbox"]').setValue(true)
    expect(fakeStore.fetchLossList).toHaveBeenLastCalledWith({ status: 'Submitted to Authority', overdue: 1 }, 1, 20)
  })
})
