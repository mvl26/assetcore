// P1-E5 (IMM-01) — Panel đối chiếu định mức TT 10/2026/TT-BYT trên đề xuất nhu cầu.
// TC-IMM01-E5-01/08 phía FE: hiển thị số liệu BE, ô lý do + quyết định điều chỉnh khi vượt.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { NormEvaluation } from '@/types/imm01'

enableAutoUnmount(afterEach)

const evaluateNorm = vi.fn()
const update = vi.fn()
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => ({ evaluateNorm, update }) }))
const show = vi.fn()
const fromError = vi.fn()
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show, fromError }) }))

import NeedsNormPanel from '@/components/needs/NeedsNormPanel.vue'

function evaluation(over: Partial<NormEvaluation> = {}): NormEvaluation {
  return {
    equipment_type: 'MAY-THO', norm_ref: 'NORM-2026-0001', norm_line: 'l1', norm_max_qty: 20,
    current_qty: 18, in_procurement_qty: 1, remaining_norm: 1, exceeds_norm: 1,
    message: 'Vượt tiêu chuẩn định mức (TT 10/2026/TT-BYT Đ5: định mức là mức tối đa).',
    message_code: 'IMM01-NORM-EXCEEDED', scope: 'department', has_norm: true,
    check_enabled: true, max_unit_price: null, lines: [], ...over,
  }
}

const stubs = { FileUploadField: { template: '<div data-testid="file-upload" />' } }

describe('NeedsNormPanel', () => {
  beforeEach(() => {
    evaluateNorm.mockReset()
    update.mockReset()
    show.mockReset()
    fromError.mockReset()
  })

  it('vượt định mức ⇒ số liệu BE + thông báo + ô ngoại lệ', async () => {
    evaluateNorm.mockResolvedValue(evaluation())
    const w = mount(NeedsNormPanel, { props: { needsRequest: 'NR-1', editable: true }, global: { stubs } })
    await flushPromises()
    expect(evaluateNorm).toHaveBeenCalledWith({ needs_request: 'NR-1' })
    const t = w.text()
    expect(t).toContain('Vượt tiêu chuẩn định mức')
    expect(t).toContain('20')
    expect(t).toContain('Theo khoa')
    expect(w.find('textarea').exists()).toBe(true)
    expect(w.find('[data-testid="file-upload"]').exists()).toBe(true)
  })

  it('lưu lý do gửi đúng 2 trường lên update_needs_request', async () => {
    evaluateNorm.mockResolvedValue(evaluation())
    update.mockResolvedValue({ name: 'NR-1' })
    const w = mount(NeedsNormPanel, { props: { needsRequest: 'NR-1', editable: true }, global: { stubs } })
    await flushPromises()
    await w.find('textarea').setValue('Tăng ca bệnh hồi sức')
    await w.findAll('button').find(b => b.text().includes('Lưu lý do'))!.trigger('click')
    await flushPromises()
    expect(update).toHaveBeenCalledWith('NR-1', {
      norm_exception_reason: 'Tăng ca bệnh hồi sức', norm_adjustment_file: null,
    })
    expect(show).toHaveBeenCalled()
  })

  it('trong định mức ⇒ không có ô ngoại lệ', async () => {
    evaluateNorm.mockResolvedValue(evaluation({ exceeds_norm: 0, message: null, remaining_norm: 1 }))
    const w = mount(NeedsNormPanel, { props: { needsRequest: 'NR-1' }, global: { stubs } })
    await flushPromises()
    expect(w.text()).toContain('Trong định mức')
    expect(w.find('textarea').exists()).toBe(false)
  })

  it('chế độ chỉ cảnh báo (norm_check_enabled = 0) nói rõ không chặn', async () => {
    evaluateNorm.mockResolvedValue(evaluation({ check_enabled: false, has_norm: false,
      message: 'Chưa có tiêu chuẩn định mức cho chủng loại này theo TT 10/2026.' }))
    const w = mount(NeedsNormPanel, { props: { params: { device_category: 'CAT', quantity: 1 } }, global: { stubs } })
    await flushPromises()
    expect(w.text()).toContain('chỉ cảnh báo')
  })

  it('xem trước khi soạn: chưa chọn danh mục ⇒ không gọi BE', async () => {
    const w = mount(NeedsNormPanel, { props: { params: { quantity: 2 } }, global: { stubs } })
    await flushPromises()
    expect(evaluateNorm).not.toHaveBeenCalled()
    expect(w.text()).toContain('Chọn danh mục thiết bị')
  })

  it('lỗi tải ⇒ có nút Thử lại (không im lặng)', async () => {
    evaluateNorm.mockResolvedValue(null)
    const w = mount(NeedsNormPanel, { props: { needsRequest: 'NR-1' }, global: { stubs } })
    await flushPromises()
    expect(w.text()).toContain('Không đối chiếu được')
    expect(w.findAll('button').some(b => b.text() === 'Thử lại')).toBe(true)
  })
})
