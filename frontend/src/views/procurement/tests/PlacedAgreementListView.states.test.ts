// P1-E6b (IMM-03) — /procurement/placed-agreements: 4 trạng thái LOẠI TRỪ qua ListPageShell
// + thử lại (docs/ui-ux/02 §14.6) + nhãn trạng thái tiếng Việt + bộ lọc gửi đúng giá trị BE.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  items: [] as unknown[],
  total: 0,
  error: null as string | null,
  fetchList: vi.fn(),
})
vi.mock('@/stores/imm03', () => ({ usePlacedAgreementStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import PlacedAgreementListView from '@/views/procurement/PlacedAgreementListView.vue'

const ROWS = [{ name: 'PEA-2026-0001', contract_no: 'HĐ-12/2026', supplier: 'SUP-0001',
  supplier_name: 'Công ty Hoá chất A', agreement_type: 'Mượn', department_name: 'Khoa Xét nghiệm',
  start_date: '2026-01-01', end_date: '2027-01-20', status: 'Expiring', asset_count: 2, days_to_end: 20 }]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  SmartSelect: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(PlacedAgreementListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/procurement/placed-agreements — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.items = []
    fakeStore.total = 0
    fakeStore.error = null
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

  it('(c) rỗng ⇒ ui-empty có hướng dẫn + CTA soạn hợp đồng đầu tiên', async () => {
    fakeStore.fetchList.mockImplementation(async () => { fakeStore.items = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    const empty = w.find('[data-testid="ui-empty"]')
    expect(empty.text()).toContain('Chưa có hợp đồng đặt, mượn thiết bị nào')
    expect(empty.text()).toContain('Soạn hợp đồng đầu tiên')
  })

  it('(d) có dữ liệu ⇒ tên NCC (không mã), nhãn trạng thái tiếng Việt, số ngày còn lại', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('Công ty Hoá chất A')
    expect(row.text()).not.toContain('SUP-0001')
    expect(row.text()).toContain('Sắp hết hạn')
    expect(row.text()).not.toContain('Expiring')
    expect(row.text()).toContain('20 ngày')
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

  it('(f) lọc trạng thái + sắp hết hạn gửi đúng giá trị BE', async () => {
    const w = await mountView()
    const selects = w.findAll('select')
    await selects[1].setValue('Expiring')
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith({ status: 'Expiring' }, 1, 20)
    await selects[2].setValue('30')
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith({ status: 'Expiring', expiring_within_days: '30' }, 1, 20)
  })
})
