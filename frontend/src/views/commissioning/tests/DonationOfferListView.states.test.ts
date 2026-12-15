// P1-E7 (IMM-04) — /donations: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// (docs/ui-ux/02 §14.6) + nhãn trạng thái tiếng Việt + bộ lọc gửi đúng giá trị BE.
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
vi.mock('@/stores/donation', () => ({ useDonationStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import DonationOfferListView from '@/views/commissioning/DonationOfferListView.vue'

const ROWS = [{
  name: 'DON-2026-0003', donor_name: 'Tổ chức X', donor_type: 'Tổ chức nước ngoài',
  donation_form: 'Viện trợ không hoàn lại', receiving_department: 'DEP-0007',
  receiving_department_name: 'Khoa Hồi sức', workflow_state: 'Committee Review', docstatus: 0,
  recognized_value: 0, unit_count: 3, has_used_equipment: 1, assessment_score: 82, critical_fail: 1,
  commissioning_count: 0, commissioning_closed_count: 0,
}]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(DonationOfferListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/donations — 4 trạng thái loại trừ + thử lại', () => {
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

  it('(c) rỗng ⇒ ui-empty có hướng dẫn + CTA ghi nhận đề nghị đầu tiên', async () => {
    fakeStore.fetchList.mockImplementation(async () => { fakeStore.items = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    const empty = w.find('[data-testid="ui-empty"]')
    expect(empty.text()).toContain('Chưa có đề nghị tài trợ nào')
    expect(empty.text()).toContain('Ghi nhận đề nghị đầu tiên')
  })

  it('(d) có dữ liệu ⇒ tên khoa (không mã), nhãn trạng thái tiếng Việt, số chiếc, điểm + cờ bắt buộc', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('Tổ chức X')
    expect(row.text()).toContain('Khoa Hồi sức')
    expect(row.text()).not.toContain('DEP-0007')
    expect(row.text()).toContain('Hội đồng xem xét')
    expect(row.text()).not.toContain('Committee Review')
    expect(row.text()).toContain('82%')
    expect(row.text()).toContain('★ không đạt')
    expect(row.text()).toContain('Có máy đã qua sử dụng')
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

  it('(f) lọc trạng thái / loại bên tặng / năm gửi đúng giá trị BE (control không chết)', async () => {
    const w = await mountView()
    const selects = w.findAll('select')
    await selects[0].setValue('Committee Review')
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith({ workflow_state: 'Committee Review' }, 1, 20)
    await selects[1].setValue('Cá nhân')
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith(
      { workflow_state: 'Committee Review', donor_type: 'Cá nhân' }, 1, 20)
    const year = String(new Date().getFullYear())
    await selects[3].setValue(year)
    expect(fakeStore.fetchList).toHaveBeenLastCalledWith(
      { workflow_state: 'Committee Review', donor_type: 'Cá nhân', year }, 1, 20)
  })
})
