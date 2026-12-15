// P1-E5 — /finance/accounting: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại, dải trạng
// thái adapter (tắt ⇒ nêu lý do), nhãn trạng thái tiếng Việt, «Chạy lại» theo `can_retry` server.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  postings: [] as unknown[],
  postingsTotal: 0,
  postingsLoading: false,
  postingsError: null as string | null,
  accStatus: null as unknown,
  reconciliation: null,
  mappings: [],
  saving: false,
  lastApiError: null,
  fetchPostings: vi.fn(),
  fetchAccountingStatus: vi.fn(),
  fetchReconciliation: vi.fn(),
  fetchMappings: vi.fn(),
  retry: vi.fn(),
})
vi.mock('@/stores/finance', () => ({ useFinanceStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))

import AccountingPostingListView from '@/views/finance/AccountingPostingListView.vue'

const ROWS = [
  { name: 'ACP-2026-00001', event_type: 'Ghi tăng', status: 'Skipped', period: '', amount: 120000000,
    source_doctype: 'AC Asset', source_name: 'AC-0001', message: 'ERPNext chưa cài', can_retry: true, creation: '2026-12-15 10:00:00' },
  { name: 'ACP-2026-00002', event_type: 'Hao mòn', status: 'Drafted', period: '2026-11', amount: 2500000,
    source_doctype: 'IMM Hospital Profile', source_name: 'IMM Hospital Profile', journal_entry: 'ACC-JV-0001', can_retry: false },
]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  AccountingMappingPanel: true,
}

async function mountView() {
  const w = mount(AccountingPostingListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retryBtns = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/finance/accounting — 4 trạng thái loại trừ + adapter', () => {
  beforeEach(() => {
    fakeStore.postings = []
    fakeStore.postingsTotal = 0
    fakeStore.postingsError = null
    fakeStore.postingsLoading = false
    fakeStore.accStatus = { enabled: false, reason: 'ERPNext chưa cài', erpnext_installed: false, mapping_count: 0, can_configure: true }
    fakeStore.fetchPostings.mockReset().mockImplementation(async () => {
      fakeStore.postings = ROWS
      fakeStore.postingsTotal = 2
    })
    fakeStore.retry.mockReset()
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchPostings.mockImplementation(async () => { fakeStore.postingsLoading = true })
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ đúng 1 «Thử lại»', async () => {
    fakeStore.fetchPostings.mockImplementation(async () => { fakeStore.postingsError = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(retryBtns(w)).toHaveLength(1)
  })

  it('(c) rỗng ⇒ hướng dẫn hàng đợi', async () => {
    fakeStore.fetchPostings.mockImplementation(async () => { fakeStore.postings = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    expect(w.find('[data-testid="ui-empty"]').text()).toContain('Chưa có bút toán nào')
  })

  it('(d) có dữ liệu ⇒ nhãn tiếng Việt, «Chạy lại» chỉ ở dòng can_retry, hao mòn toàn kỳ', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const rows = w.findAll('tbody tr')
    expect(rows[0].text()).toContain('Bỏ qua')
    expect(rows[0].text()).not.toContain('Skipped')
    expect(rows[0].find('button').text()).toBe('Chạy lại')
    expect(rows[1].text()).toContain('Đã tạo bút toán nháp')
    expect(rows[1].text()).toContain('Hao mòn toàn kỳ')
    expect(rows[1].find('button').exists()).toBe(false)
  })

  it('(e) adapter tắt ⇒ dải nêu lý do', async () => {
    const w = await mountView()
    expect(w.find('[data-testid="accounting-status"]').text()).toContain('Chưa nối sổ kế toán ERPNext: ERPNext chưa cài')
  })

  it('(f) lọc trạng thái gửi đúng giá trị BE', async () => {
    const w = await mountView()
    await w.findAll('select')[0].setValue('Failed')
    expect(fakeStore.fetchPostings).toHaveBeenLastCalledWith({ status: 'Failed' }, 1, 20)
  })

  it('(g) «Chạy lại» gọi store.retry đúng tên', async () => {
    fakeStore.retry.mockResolvedValue({ status: 'Drafted' })
    const w = await mountView()
    await w.findAll('tbody tr')[0].find('button').trigger('click')
    expect(fakeStore.retry).toHaveBeenCalledWith('ACP-2026-00001')
  })
})
