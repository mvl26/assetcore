// P1-E5 / E6b (IMM-02) — panel định mức + hình thức hợp đồng trên hồ sơ kỹ thuật.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { TechSpecDoc } from '@/types/imm02'

enableAutoUnmount(afterEach)

const { updateTechSpec, getPlacementTerms, show, fromError } = vi.hoisted(() => ({
  updateTechSpec: vi.fn(), getPlacementTerms: vi.fn(), show: vi.fn(), fromError: vi.fn(),
}))
vi.mock('@/api/imm02', () => ({ updateTechSpec, getPlacementTerms }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show, fromError }) }))

import TechSpecNormPanel from '@/components/tech-specs/TechSpecNormPanel.vue'

function spec(over: Partial<TechSpecDoc> = {}): TechSpecDoc {
  return {
    name: 'TS-26-00001', draft_date: '2026-12-01', version: '1', source_plan: 'PP-1',
    source_needs_request: 'NR-1', device_model_ref: 'M-1', quantity: 1, requirements: [],
    infra_compat: [], docstatus: 0, intended_contract_model: 'Mua đứt', price_over_norm_ack: 0,
    norm: {
      equipment_type: 'MAY-THO', has_norm: true, norm_max_qty: 20, current_qty: 18,
      in_procurement_qty: 1, remaining_norm: 1, scope: 'department', max_unit_price: 1_000_000_000,
      benchmark_median_price: 1_200_000_000, price_over_norm: true, check_enabled: true,
    },
    missing_placement_terms: [],
    ...over,
  }
}

describe('TechSpecNormPanel', () => {
  beforeEach(() => {
    updateTechSpec.mockReset().mockResolvedValue({ name: 'TS-26-00001' })
    getPlacementTerms.mockReset()
    show.mockReset()
  })

  it('giá khảo sát vượt đơn giá định mức ⇒ ô xác nhận', async () => {
    const w = mount(TechSpecNormPanel, { props: { spec: spec(), editable: true } })
    await flushPromises()
    expect(w.text()).toContain('Giá khảo sát vượt đơn giá tối đa')
    expect(w.find('input[type="checkbox"]').exists()).toBe(true)
  })

  it('lựa chọn hình thức hợp đồng + xác nhận giá được GỬI đúng lên BE (không phải control chết)', async () => {
    const w = mount(TechSpecNormPanel, { props: { spec: spec(), editable: true } })
    await flushPromises()
    await w.find('select').setValue('Hợp đồng theo khối lượng dịch vụ')
    await w.find('input[type="checkbox"]').setValue(true)
    await w.findAll('button').find(b => b.text() === 'Lưu')!.trigger('click')
    await flushPromises()
    expect(updateTechSpec).toHaveBeenCalledWith('TS-26-00001', {
      intended_contract_model: 'Hợp đồng theo khối lượng dịch vụ', price_over_norm_ack: 1,
    })
  })

  it('thiếu điều kiện đặt máy ⇒ liệt kê mục thiếu', async () => {
    const w = mount(TechSpecNormPanel, { props: {
      spec: spec({ intended_contract_model: 'Đặt thiết bị', missing_placement_terms: ['Trách nhiệm bảo hiểm'] }),
      editable: true } })
    await flushPromises()
    expect(w.text()).toContain('Trách nhiệm bảo hiểm')
  })

  it('hồ sơ đã khoá + đặt máy ⇒ hiển thị điều kiện từ get_placement_terms', async () => {
    getPlacementTerms.mockResolvedValue({
      contract_model: 'Đặt thiết bị', maintenance_responsibility: 'Nhà thầu',
      calibration_inspection_responsibility: 'Nhà thầu', insurance_responsibility: 'Bệnh viện',
      end_of_term_action: 'Thu hồi', committed_volume: null, volume_uom: null,
      max_term_years: null, complete: true,
    })
    const w = mount(TechSpecNormPanel, { props: {
      spec: spec({ docstatus: 1, intended_contract_model: 'Đặt thiết bị' }), editable: false } })
    await flushPromises()
    expect(getPlacementTerms).toHaveBeenCalledWith('TS-26-00001')
    expect(w.text()).toContain('Thu hồi')
    expect(w.find('select').attributes('disabled')).toBeDefined()
  })
})
