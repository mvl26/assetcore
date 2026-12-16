// P1 #25 — /procurement/tt57-grouping-report: tải · lỗi + thử lại · rỗng · dữ liệu (số theo nhóm,
// thiếu nhóm, thiếu văn bản, mở dòng hàng hoá).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount, RouterLinkStub } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  tt57Report: null as null | Record<string, unknown>,
  loading: false,
  error: null as string | null,
  fetchTt57Report: vi.fn(),
})
vi.mock('@/stores/imm03', () => ({ useImm03Store: () => fakeStore }))

import Tt57GroupingReportView from '@/views/procurement/Tt57GroupingReportView.vue'

const GROUPS = ['Nhóm 1', 'Nhóm 2', 'Nhóm 3', 'Nhóm 4', 'Nhóm 5', 'Nhóm 6', 'Không phân nhóm']
const zero = () => Object.fromEntries(GROUPS.map(g => [g, 0]))
const REPORT = {
  groups: GROUPS, effective_from: '2027-01-01',
  packages: [{
    decision: 'PD-2027-0001', plan_ref: 'PP-2027-01', plan_approved_date: '2027-02-01', applies: true,
    workflow_state: 'Draft', winner_supplier_name: 'Công ty Thiết bị A', items_count: 2,
    by_group: { ...zero(), 'Nhóm 1': 1 }, missing_group: 1, missing_doc: 0,
    items: [
      { idx: 1, item_description: 'Máy thở', tt57_group: 'Nhóm 1', byt_device_class: 'C', grouping_doc: '/private/files/pn.pdf' },
      { idx: 2, item_description: 'Monitor', tt57_group: null },
    ],
  }],
  totals: { packages: 1, items: 2, missing_group: 1, missing_doc: 0, by_group: { ...zero(), 'Nhóm 1': 1 } },
}

const stubs = { PageHeader: { template: '<div><slot name="actions" /></div>' }, DateInput: true, RouterLink: RouterLinkStub }

async function mountView() {
  const w = mount(Tt57GroupingReportView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/procurement/tt57-grouping-report', () => {
  beforeEach(() => {
    fakeStore.tt57Report = null
    fakeStore.error = null
    fakeStore.loading = false
    fakeStore.fetchTt57Report.mockReset().mockImplementation(async () => { fakeStore.tt57Report = REPORT })
  })

  it('(a) đang tải ⇒ không có bảng', async () => {
    fakeStore.fetchTt57Report.mockImplementation(async () => { fakeStore.loading = true })
    const w = await mountView()
    expect(w.find('[data-testid="tt57-table"]').exists()).toBe(false)
  })

  it('(b) lỗi ⇒ thông báo + Thử lại gọi lại', async () => {
    fakeStore.fetchTt57Report.mockImplementation(async () => { fakeStore.error = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(w.find('[role="alert"]').text()).toContain('Lỗi máy chủ')
    await w.findAll('button').find(b => b.text() === 'Thử lại')!.trigger('click')
    expect(fakeStore.fetchTt57Report).toHaveBeenCalledTimes(2)
  })

  it('(c) rỗng ⇒ hướng dẫn sang danh sách quyết định', async () => {
    fakeStore.fetchTt57Report.mockImplementation(async () => {
      fakeStore.tt57Report = { ...REPORT, packages: [], totals: { ...REPORT.totals, packages: 0, items: 0 } }
    })
    const w = await mountView()
    expect(w.find('[data-testid="tt57-empty"]').text()).toContain('Chưa có quyết định mua sắm nào')
  })

  it('(d) dữ liệu ⇒ số theo nhóm, thiếu nhóm, mở dòng hàng hoá', async () => {
    const w = await mountView()
    const table = w.find('[data-testid="tt57-table"]')
    expect(table.text()).toContain('Công ty Thiết bị A')
    expect(table.text()).toContain('thuộc diện áp dụng')
    expect(w.find('[data-testid="tt57-items"]').exists()).toBe(false)
    await w.findAll('button').find(b => b.text() === '2 dòng')!.trigger('click')
    const items = w.find('[data-testid="tt57-items"]').text()
    expect(items).toContain('Máy thở')
    expect(items).toContain('loại C')
    expect(items).toContain('chưa có nhóm')
  })
})
