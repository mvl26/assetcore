// Copyright (c) 2026, AssetCore Team
// P1 #11 — /finance/wear-rate-rules: phiên bản theo hiệu lực, nhóm tài sản chưa có tỷ lệ,
// nhập Excel kiểm tra trước rồi mới ghi (tất cả hoặc không). Không có tỷ lệ mặc định.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  rules: [] as unknown[],
  rulesMeta: null as null | Record<string, unknown>,
  rulesLoading: false,
  rulesError: null as string | null,
  saving: false,
  lastApiError: null,
  fetchRules: vi.fn(),
  saveRule: vi.fn(),
  importRules: vi.fn(),
})
vi.mock('@/stores/finance', () => ({ useFinanceStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))

import WearRateRuleListView from '@/views/finance/WearRateRuleListView.vue'

const ROWS = [{ name: 'TT141-TBYT-V2', rule_code: 'TT141-TBYT-V2', asset_class_name: 'Thiết bị y tế chuyên dùng',
  applies_to_regime: 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)', useful_life_years: 8, annual_wear_rate: 12.5,
  legal_reference: 'TT 141/2025/TT-BTC, Phụ lục 1', effective_from: '2027-01-01', effective_to: null,
  is_effective: true, category_count: 3, version_no: 2, version_count: 2 }]
const META = { can_configure: true, applies: true, regime: 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)',
  unconfigured_category_count: 2, unconfigured_categories: ['Máy thở', 'Monitor'] }

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  BaseModal: { template: '<div data-testid="modal"><slot /><slot name="footer" /></div>' },
  DateInput: true,
}

async function mountView() {
  const w = mount(WearRateRuleListView, { global: { stubs } })
  await flushPromises()
  return w
}

const CHECKED = { rows: [{ row: 6, rule_code: 'TT141-X', asset_class_name: 'Máy X', action: 'created', superseded: null, errors: [] }],
  total: 1, error_count: 0, dry_run: true, committed: false }

async function pick(w: Awaited<ReturnType<typeof mountView>>) {
  await w.find('[data-testid="wear-import"]').trigger('click')
  const input = w.find('input[type="file"]')
  const file = new File(['abc'], 'phu_luc_1.xlsx')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await new Promise((r) => setTimeout(r, 20))
  await flushPromises()
}

describe('/finance/wear-rate-rules — phiên bản + nhập Excel (P1 #11)', () => {
  beforeEach(() => {
    fakeStore.fetchRules.mockReset().mockImplementation(async () => {
      fakeStore.rules = ROWS
      fakeStore.rulesMeta = META
    })
    fakeStore.importRules.mockReset()
  })

  it('hiện phiên bản n/N và cảnh báo nhóm tài sản chưa cấu hình tỷ lệ', async () => {
    const w = await mountView()
    expect(w.find('[data-testid="wear-version"]').text()).toBe('2/2')
    const warn = w.find('[data-testid="wear-unconfigured"]').text()
    expect(warn).toContain('2 nhóm tài sản chưa cấu hình tỷ lệ')
    expect(warn).toContain('không áp tỷ lệ mặc định')
    expect(warn).toContain('Máy thở')
  })

  it('«Phiên bản mới» giữ loại tài sản, để trống số năm/tỷ lệ/ngày (không bịa số)', async () => {
    const w = await mountView()
    await w.find('[data-testid="wear-new-version"]').trigger('click')
    const val = (label: string) => (w.find(`input[aria-label="${label}"]`).element as HTMLInputElement).value
    expect(val('Loại tài sản')).toBe('Thiết bị y tế chuyên dùng')
    expect(val('Mã luật')).toBe('TT141-TBYT-V2-V3')
    expect(val('Thời gian sử dụng')).toBe('')
    expect(val('Tỷ lệ hao mòn')).toBe('')
  })

  it('nhập Excel: «Nhập» khoá tới khi kiểm tra sạch; kiểm tra gửi dry_run rồi nhập gửi thật', async () => {
    fakeStore.importRules.mockResolvedValueOnce(CHECKED)
      .mockResolvedValueOnce({ ...CHECKED, dry_run: false, committed: true })
    const w = await mountView()
    await pick(w)
    expect(w.find('[data-testid="wear-import-commit"]').attributes('disabled')).toBeDefined()
    await w.find('[data-testid="wear-import-check"]').trigger('click')
    await flushPromises()
    expect(fakeStore.importRules.mock.calls[0]).toEqual(['phu_luc_1.xlsx', expect.any(String), true])
    expect(w.find('[data-testid="wear-import-result"]').text()).toContain('Thêm mới')
    await w.find('[data-testid="wear-import-commit"]').trigger('click')
    await flushPromises()
    expect(fakeStore.importRules.mock.calls[1][2]).toBe(false)
    expect(fakeStore.fetchRules).toHaveBeenCalledTimes(2)
  })

  it('nhập Excel có dòng lỗi ⇒ hiện lỗi từng dòng, không cho nhập', async () => {
    fakeStore.importRules.mockResolvedValue({ ...CHECKED, error_count: 1,
      rows: [{ ...CHECKED.rows[0], action: null, errors: ['Thiếu «Thời gian sử dụng (năm)».'] }] })
    const w = await mountView()
    await pick(w)
    await w.find('[data-testid="wear-import-check"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="wear-import-result"]').text()).toContain('Thiếu «Thời gian sử dụng (năm)»')
    expect(w.find('[data-testid="wear-import-summary"]').text()).toContain('chưa ghi gì')
    expect(w.find('[data-testid="wear-import-commit"]').attributes('disabled')).toBeDefined()
  })
})
