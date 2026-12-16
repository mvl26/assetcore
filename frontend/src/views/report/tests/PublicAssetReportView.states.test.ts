// P1-E3 (IMM-05 §P1-E3.4) — /reports/public-assets (BC-15): tải / lỗi + thử lại / đơn vị ngoài
// công lập (IMM05-BC15-NOT-PUBLIC ⇒ trang giải thích, KHÔNG lỗi đỏ) / nội dung cột ĐỘNG theo
// `columns` server + dòng tổng + biến động + hạn nộp «Chưa khai báo» + xuất Excel.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import { MSG } from '@/locales/messages'
import type { PublicAssetReport } from '@/types/imm05'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  report: null as PublicAssetReport | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchReport: vi.fn(), exportReport: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
const saveBlob = vi.fn()
vi.mock('@/utils/saveBlob', () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }))

import PublicAssetReportView from '@/views/report/PublicAssetReportView.vue'

const REPORT: PublicAssetReport = {
  period_from: '2025-01-01', period_to: '2025-12-31',
  template: { name: 'RPT-BC15', report_name: 'Báo cáo kê khai tài sản công', form_no: 'Mẫu 01', version: '2026' },
  columns: [
    { key: 'stt', label: 'STT', fmt: 'Số' }, { key: 'asset_name', label: 'Tên tài sản', fmt: 'Text' },
    { key: 'original_cost', label: 'Nguyên giá', fmt: 'Tiền' },
  ],
  rows: [{ stt: 1, asset: 'AC-1', asset_name: 'Máy X-quang', original_cost: 1500000000 }],
  totals: { original_cost: 1500000000, accumulated_wear: 0, residual_value: 1500000000 },
  count: 1,
  increases: [{ reason: 'Mua sắm', count: 1, original_cost: 1500000000 }],
  decreases: [],
  deadline: null,
  by_funding_source: [{ funding_source: 'NSNN', count: 1, original_cost: 1500000000, accumulated_wear: 0, residual_value: 1500000000 }],
  filter_options: { funding_source: ['NSNN', 'Tài trợ'], asset_origin: ['Mua sắm'] },
}

const stubs = { PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' }, DateInput: true, SmartSelect: true }

async function mountView() {
  const w = mount(PublicAssetReportView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/reports/public-assets — BC-15', () => {
  beforeEach(() => {
    fakeStore.report = null
    fakeStore.lastApiError = null
    saveBlob.mockReset()
    fakeStore.exportReport.mockReset()
    fakeStore.fetchReport.mockReset().mockImplementation(async () => { fakeStore.report = REPORT; return REPORT })
  })

  it('(a) đang tải ⇒ chỉ khối tải, 0 bảng', async () => {
    fakeStore.fetchReport.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(w.find('[data-testid="bc15-loading"]').exists()).toBe(true)
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) kỳ mặc định = năm trước, gửi đúng tham số', async () => {
    await mountView()
    const y = new Date().getFullYear() - 1
    expect(fakeStore.fetchReport).toHaveBeenCalledWith({ period_from: `${y}-01-01`, period_to: `${y}-12-31`,
      department: undefined, category: undefined, funding_source: undefined, asset_origin: undefined })
  })

  it('(c) IMM05-BC15-NOT-PUBLIC ⇒ trang giải thích (role=status), KHÔNG banner lỗi', async () => {
    fakeStore.fetchReport.mockImplementation(async () => {
      fakeStore.lastApiError = new ApiError('Bệnh viện không áp dụng quy định tài sản công.', {
        code: ErrorCode.VALIDATION_ERROR, messageCode: MSG.IMM05_BC15_NOT_PUBLIC })
      return null
    })
    const w = await mountView()
    const box = w.find('[data-testid="bc15-not-public"]')
    expect(box.exists()).toBe(true)
    expect(box.attributes('role')).toBe('status')
    expect(box.text()).toContain('đơn vị sự nghiệp công lập')
    expect(w.find('[data-testid="bc15-error"]').exists()).toBe(false)
  })

  it('(d) lỗi khác ⇒ banner lỗi + «Thử lại» nạp lại', async () => {
    fakeStore.fetchReport
      .mockImplementationOnce(async () => { fakeStore.lastApiError = new ApiError('Mất kết nối.', ErrorCode.NETWORK_ERROR, 0); return null })
    const w = await mountView()
    expect(w.find('[data-testid="bc15-error"]').text()).toContain('Mất kết nối.')
    await w.findAll('button').find(b => b.text().trim() === 'Thử lại')!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchReport).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="bc15-table"]').exists()).toBe(true)
  })

  it('(e) nội dung: cột theo `columns` server, tiền định dạng, dòng tổng, hạn nộp «Chưa khai trong Hồ sơ bệnh viện»', async () => {
    const w = await mountView()
    const ths = w.findAll('[data-testid="bc15-table"] th').map(t => t.text())
    expect(ths).toEqual(['STT', 'Tên tài sản', 'Nguyên giá'])
    const table = w.find('[data-testid="bc15-table"]').text()
    expect(table).toContain('Máy X-quang')
    expect(table).toContain('Tổng cộng')
    expect(w.find('[data-testid="bc15-template"]').text()).toContain('Chưa khai trong Hồ sơ bệnh viện')
  })

  it('(f) tab Biến động + xuất Excel lưu tệp server trả', async () => {
    fakeStore.exportReport.mockResolvedValue({ blob: new Blob(['x']), filename: 'bc15.xlsx' })
    const w = await mountView()
    await w.findAll('[role="tab"]').find(t => t.text().includes('Biến động'))!.trigger('click')
    expect(w.find('[data-testid="bc15-movement"]').text()).toContain('Mua sắm')
    await w.findAll('button').find(b => b.text().trim() === 'Xuất Excel')!.trigger('click')
    await flushPromises()
    expect(saveBlob).toHaveBeenCalledWith(expect.any(Blob), 'bc15.xlsx')
  })

  it('(g) một bản BC-15: tab «Theo nguồn vốn» + lọc nguồn vốn gửi tham số', async () => {
    const w = await mountView()
    await w.findAll('[role="tab"]').find(t => t.text().includes('Theo nguồn vốn'))!.trigger('click')
    expect(w.find('[data-testid="bc15-funding-summary"]').text()).toContain('NSNN')
    await w.find('[data-testid="bc15-funding"]').setValue('NSNN')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(fakeStore.fetchReport).toHaveBeenLastCalledWith(expect.objectContaining({ funding_source: 'NSNN' }))
  })
})
