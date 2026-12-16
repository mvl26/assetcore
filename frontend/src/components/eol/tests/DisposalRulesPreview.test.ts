// TDD (FE) — P1-E4 #20: xem trước quy tắc khi lập hồ sơ (BR-14-12/13/15/17).
//
// Khoá: chưa chọn hình thức ⇒ không gọi BE; chọn ⇒ gọi `preview_disposal_rules` với mã tài
// sản + hình thức; hiển thị thủ tục, thẩm quyền, cảnh báo thiếu phân cấp, chưa hết thời gian
// sử dụng, thiết bị bức xạ; lỗi xem trước chỉ cảnh báo (không chặn form).
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const lastError = ref<{ message: string } | null>(null)
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => {
      try { return await fn() } catch (e) { lastError.value = e as { message: string }; return null }
    },
    loading: ref(false),
    lastError,
  }),
}))

const previewDisposalRules = vi.fn()
vi.mock('@/api/imm14', () => ({
  previewDisposalRules: (...a: unknown[]) => previewDisposalRules(...a),
}))

import DisposalRulesPreview from '@/components/eol/DisposalRulesPreview.vue'

const BASE = {
  procedure_type: 'Tài sản công (NĐ 186/2025)', original_cost: 200_000_000, net_book_value: 20_000_000,
  repair_cost_ratio: null, repair_ratio_threshold: 30, ratio_ok: null, years_in_use: 3.2,
  useful_life_years: 5, useful_life_reached: false, sale_method: null,
  authority_level: 'Thủ trưởng đơn vị', legal_reference: 'QĐ phân cấp 12/2026',
  authority_missing: false, is_radiation_device: 0,
}

beforeEach(() => {
  lastError.value = null
  previewDisposalRules.mockReset()
})

describe('DisposalRulesPreview', () => {
  it('a) chưa chọn hình thức ⇒ không gọi BE, không hiển thị', async () => {
    const w = mount(DisposalRulesPreview, { props: { asset: 'AC-1', disposalType: null } })
    await flushPromises()
    expect(previewDisposalRules).not.toHaveBeenCalled()
    expect(w.find('[data-testid="decom-rules-preview"]').exists()).toBe(false)
  })

  it('b) chọn hình thức ⇒ gọi BE + hiện thủ tục, thẩm quyền, cảnh báo thời gian sử dụng', async () => {
    previewDisposalRules.mockResolvedValue(BASE)
    const w = mount(DisposalRulesPreview, { props: { asset: 'AC-1', disposalType: 'Tiêu hủy' } })
    await flushPromises()
    expect(previewDisposalRules).toHaveBeenCalledWith({ asset: 'AC-1', disposal_type: 'Tiêu hủy' })
    expect(w.find('[data-testid="decom-preview-procedure"]').text()).toBe('Tài sản công (NĐ 186/2025)')
    expect(w.find('[data-testid="decom-preview-authority"]').text()).toContain('Thủ trưởng đơn vị')
    expect(w.find('[data-testid="decom-preview-life"]').text()).toContain('chưa hết thời gian sử dụng')
    expect(w.find('[data-testid="decom-preview-radiation"]').exists()).toBe(false)
  })

  it('c) thiếu phân cấp thẩm quyền + thiết bị bức xạ ⇒ cảnh báo', async () => {
    previewDisposalRules.mockResolvedValue({
      ...BASE, authority_level: null, legal_reference: null, authority_missing: true,
      is_radiation_device: 1, useful_life_reached: true,
    })
    const w = mount(DisposalRulesPreview, { props: { asset: 'AC-1', disposalType: 'Bán' } })
    await flushPromises()
    expect(w.find('[data-testid="decom-preview-authority"]').text()).toContain('Chưa có dòng phân cấp')
    expect(w.find('[data-testid="decom-preview-radiation"]').exists()).toBe(true)
    expect(w.find('[data-testid="decom-preview-life"]').text()).not.toContain('chưa hết')
  })

  it('d) đổi hình thức ⇒ gọi lại; lỗi chỉ hiện cảnh báo', async () => {
    previewDisposalRules.mockResolvedValueOnce(BASE)
    const w = mount(DisposalRulesPreview, { props: { asset: 'AC-1', disposalType: 'Bán' } })
    await flushPromises()
    previewDisposalRules.mockRejectedValueOnce({ message: 'Thiếu tham số pháp lý' })
    await w.setProps({ disposalType: 'Điều chuyển' })
    await flushPromises()
    expect(previewDisposalRules).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="decom-preview-error"]').text()).toContain('Thiếu tham số pháp lý')
  })
})
