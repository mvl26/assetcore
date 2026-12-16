// P1-E7 (IMM-04 RP-E7-01) — /donations/report: tải / lỗi + thử lại / rỗng / nội dung (dòng theo
// bên tặng, tổng, tỷ lệ «—» khi chưa có kết luận) + đổi năm gửi đúng tham số.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { DonationAnnualReport } from '@/types/donation'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  annualReport: null as DonationAnnualReport | null,
  lastApiError: null as ApiError | null,
  fetchAnnualReport: vi.fn(),
})
vi.mock('@/stores/donation', () => ({ useDonationStore: () => fakeStore }))

import DonationAnnualReportView from '@/views/commissioning/DonationAnnualReportView.vue'

const THIS_YEAR = new Date().getFullYear()
const REPORT: DonationAnnualReport = {
  year: THIS_YEAR,
  rows: [
    { donor_name: 'Quỹ Thiện Tâm', donor_type: 'Tổ chức trong nước', donation_form: 'Tặng cho',
      offers: 3, accepted: 2, declined: 1, units_accepted: 4, recognized_value: 240000000, acceptance_rate: 66.7 },
    { donor_name: 'Tổ chức Y', donor_type: 'Tổ chức nước ngoài', donation_form: 'Viện trợ không hoàn lại',
      offers: 1, accepted: 0, declined: 0, units_accepted: 0, recognized_value: 0, acceptance_rate: null },
  ],
  totals: { offers: 4, accepted: 2, declined: 1, units_accepted: 4, recognized_value: 240000000, acceptance_rate: 66.7 },
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(DonationAnnualReportView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/donations/report — tài trợ theo năm', () => {
  beforeEach(() => {
    fakeStore.annualReport = null
    fakeStore.lastApiError = null
    fakeStore.fetchAnnualReport.mockReset().mockImplementation(async () => {
      fakeStore.annualReport = REPORT
      return REPORT
    })
  })

  it('(a) đang tải ⇒ chỉ khối tải, 0 bảng', async () => {
    fakeStore.fetchAnnualReport.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(w.find('[data-testid="don-report-loading"]').exists()).toBe(true)
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) mặc định năm hiện tại; đổi năm + «Xem báo cáo» gửi năm mới', async () => {
    const w = await mountView()
    expect(fakeStore.fetchAnnualReport).toHaveBeenCalledWith(THIS_YEAR)
    await w.find('[data-testid="don-report-year"]').setValue(String(THIS_YEAR - 1))
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(fakeStore.fetchAnnualReport).toHaveBeenLastCalledWith(THIS_YEAR - 1)
  })

  it('(c) lỗi ⇒ banner lỗi + «Thử lại» nạp lại', async () => {
    fakeStore.fetchAnnualReport.mockImplementationOnce(async () => {
      fakeStore.lastApiError = new ApiError('Mất kết nối.', ErrorCode.NETWORK_ERROR, 0)
      return null
    })
    const w = await mountView()
    expect(w.find('[data-testid="don-report-error"]').text()).toContain('Mất kết nối.')
    await w.findAll('button').find(b => b.text().trim() === 'Thử lại')!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchAnnualReport).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="don-report-table"]').exists()).toBe(true)
  })

  it('(d) năm chưa có đề nghị ⇒ thông báo rỗng, không bảng', async () => {
    fakeStore.fetchAnnualReport.mockImplementation(async () => {
      fakeStore.annualReport = { ...REPORT, rows: [] }
      return fakeStore.annualReport
    })
    const w = await mountView()
    expect(w.find('[data-testid="don-report-empty"]').text()).toContain(String(THIS_YEAR))
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(e) nội dung: một dòng mỗi bên tặng, dòng tổng, tỷ lệ «—» khi chưa kết luận', async () => {
    const w = await mountView()
    const rows = w.findAll('[data-testid="don-report-table"] tbody tr')
    expect(rows).toHaveLength(3)
    expect(rows[0].text()).toContain('Quỹ Thiện Tâm')
    expect(rows[0].text()).toContain('66,7%')
    expect(rows[1].findAll('td').at(-1)!.text()).toBe('—')
    expect(w.find('[data-testid="don-report-total"]').text()).toContain('Tổng cộng')
  })
})
