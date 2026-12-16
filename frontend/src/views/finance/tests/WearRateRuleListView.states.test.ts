// P1-E5 — /finance/wear-rate-rules: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// (docs/ui-ux/02 §14.6) + nút thêm/sửa lái theo cờ server `can_configure` (GATE-8).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  rules: [] as unknown[],
  rulesMeta: null as null | { can_configure: boolean; applies: boolean; regime: string },
  rulesLoading: false,
  rulesError: null as string | null,
  saving: false,
  lastApiError: null,
  fetchRules: vi.fn(),
  saveRule: vi.fn(),
})
vi.mock('@/stores/finance', () => ({ useFinanceStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))

import WearRateRuleListView from '@/views/finance/WearRateRuleListView.vue'

const ROWS = [{ name: 'TT141-TBYT', rule_code: 'TT141-TBYT', asset_class_name: 'Thiết bị y tế chuyên dùng',
  useful_life_years: 8, annual_wear_rate: 12.5, legal_reference: 'TT 141/2025/TT-BTC, Phụ lục 1',
  effective_from: '2026-01-01', effective_to: null, is_effective: true, category_count: 3 }]
const META = { can_configure: true, applies: true, regime: 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)' }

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
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/finance/wear-rate-rules — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.rules = []
    fakeStore.rulesMeta = null
    fakeStore.rulesError = null
    fakeStore.rulesLoading = false
    fakeStore.fetchRules.mockReset().mockImplementation(async () => {
      fakeStore.rules = ROWS
      fakeStore.rulesMeta = META
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchRules.mockImplementation(async () => { fakeStore.rulesLoading = true })
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ đúng 1 «Thử lại», 0 khối rỗng', async () => {
    fakeStore.fetchRules.mockImplementation(async () => { fakeStore.rulesError = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.text()).toContain('Lỗi máy chủ')
    expect(w.find('[data-testid="ui-empty"]').exists()).toBe(false)
    expect(retry(w)).toHaveLength(1)
  })

  it('(c) rỗng ⇒ hướng dẫn + CTA thêm luật đầu tiên (có quyền cấu hình)', async () => {
    fakeStore.fetchRules.mockImplementation(async () => { fakeStore.rulesMeta = META })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    const empty = w.find('[data-testid="ui-empty"]')
    expect(empty.text()).toContain('Chưa có luật hao mòn nào')
    expect(empty.text()).toContain('Thêm luật hao mòn đầu tiên')
  })

  it('(d) có dữ liệu ⇒ năm, tỷ lệ, căn cứ; nút Sửa theo can_configure', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('8 năm')
    expect(row.text()).toContain('12.5%/năm')
    expect(row.text()).toContain('TT 141/2025')
    expect(row.find('button').text()).toBe('Sửa')
  })

  it('(e) không có quyền cấu hình ⇒ không nút thêm/sửa', async () => {
    fakeStore.fetchRules.mockImplementation(async () => {
      fakeStore.rules = ROWS
      fakeStore.rulesMeta = { ...META, can_configure: false }
    })
    const w = await mountView()
    expect(w.findAll('button').filter(b => /Sửa|Thêm luật/.test(b.text()))).toHaveLength(0)
  })

  it('(f) chế độ kế toán khác TT 24 ⇒ dải cảnh báo không áp dụng', async () => {
    fakeStore.fetchRules.mockImplementation(async () => {
      fakeStore.rules = ROWS
      fakeStore.rulesMeta = { ...META, applies: false, regime: 'TT 99/2025/TT-BTC (doanh nghiệp)' }
    })
    const w = await mountView()
    expect(w.find('[data-testid="wear-not-applies"]').text()).toContain('TT 99/2025')
  })
})

describe('/finance/wear-rate-rules — kiểm tra của app thay bong bóng trình duyệt', () => {
  beforeEach(() => {
    fakeStore.saveRule.mockReset()
    fakeStore.fetchRules.mockReset().mockImplementation(async () => {
      fakeStore.rules = ROWS
      fakeStore.rulesMeta = META
    })
  })

  it('form novalidate; thiếu ô bắt buộc ⇒ thông báo tiếng Việt, không gọi lưu', async () => {
    const w = mount(WearRateRuleListView, { global: { stubs: { ...stubs,
      BaseModal: { props: ['error'], template: '<div data-testid="modal"><p data-testid="modal-error">{{ error }}</p><slot /><slot name="footer" /></div>' },
    } } })
    await flushPromises()
    await w.findAll('button').find(b => /Thêm luật/.test(b.text()))!.trigger('click')
    await flushPromises()
    const form = w.find('#wear-rule-form')
    expect(form.attributes('novalidate')).toBeDefined()
    await form.trigger('submit')
    await flushPromises()
    expect(fakeStore.saveRule).not.toHaveBeenCalled()
    const msg = w.find('[data-testid="modal-error"]').text()
    expect(msg).toContain('Vui lòng nhập')
    expect(msg).toContain('Mã luật')
    expect(msg).toContain('Hiệu lực từ')
    expect(msg).not.toContain('Căn cứ pháp lý') // đã điền sẵn
  })
})
