// Copyright (c) 2026, AssetCore Team
// P1 #9 — /inspection/regulations: chu kỳ kiểm định là cấu hình (Q3 chờ Bộ Y tế) — trống thì báo
// «chưa cấu hình chu kỳ», có vết sửa; lưu gửi đúng cycle_months/cycle_source.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const listSpy = vi.fn()
const saveSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  listRegulations: (...a: unknown[]) => listSpy(...a),
  saveRegulation: (...a: unknown[]) => saveSpy(...a),
}))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('@/composables/useModal', () => ({ useModal: () => ({ confirm: vi.fn().mockResolvedValue(true) }) }))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

import InspectionRegulationView from '@/views/inspection/InspectionRegulationView.vue'

function reg(over: Record<string, unknown> = {}) {
  return {
    name: 'TT05-D5-01', code: 'TT05-D5-01', device_type_name: 'Máy thở', regime: 'TTBYT (TT05)',
    legal_reference: 'TT 05/2022/TT-BYT Đ5', cycle_months: null, cycle_source: null,
    effective_from: '2026-07-01', effective_to: null, is_effective: true, model_count: 1, asset_count: 3,
    deadline_rule: [], cycle_configured: false, cycle_history: [], ...over,
  }
}

async function mountView() {
  const w = mount(InspectionRegulationView, { global: { stubs: { PageHeader: true } } })
  await flushPromises()
  return w
}

describe('/inspection/regulations — chu kỳ kiểm định cấu hình được', () => {
  beforeEach(() => {
    listSpy.mockReset().mockResolvedValue([reg()])
    saveSpy.mockReset().mockResolvedValue({ name: 'TT05-D5-01', recompute_enqueued: true })
  })

  it('chưa có chu kỳ ⇒ «Chưa cấu hình chu kỳ», không có số tháng', async () => {
    const w = await mountView()
    expect(w.find('[data-testid="no-cycle"]').text()).toContain('Chưa cấu hình chu kỳ')
    expect(w.find('[data-testid="cycle-history"]').exists()).toBe(false)
  })

  it('đã cấu hình ⇒ hiện chu kỳ + căn cứ + vết sửa gần nhất (tên người, không phải email)', async () => {
    listSpy.mockResolvedValue([reg({
      cycle_months: 12, cycle_source: 'QĐ 123/QĐ-BYT', cycle_configured: true,
      cycle_history: [{ at: '2026-12-16 10:00:00', by: 'htm@bv.vn', by_name: 'Nguyễn HTM',
        field: 'cycle_months', old: null, new: 12 }],
    })])
    const w = await mountView()
    const row = w.find('[data-testid="reg-row"]').text()
    expect(row).toContain('12 tháng')
    expect(row).toContain('QĐ 123/QĐ-BYT')
    expect(w.find('[data-testid="cycle-history"]').text()).toContain('Nguyễn HTM')
    expect(row).not.toContain('htm@bv.vn')
  })

  it('sửa ⇒ gửi cycle_months + cycle_source rồi tải lại', async () => {
    const w = await mountView()
    await w.find('[data-testid="btn-edit"]').trigger('click')
    const inputs = w.find('[data-testid="reg-drawer"]').findAll('input')
    const months = inputs.find((i) => i.attributes('type') === 'number' && i.attributes('min') === '1')!
    await months.setValue('24')
    const source = inputs.find((i) => i.attributes('placeholder') === 'Bắt buộc khi có chu kỳ')!
    await source.setValue('QĐ 456/QĐ-BYT')
    await w.find('[data-testid="btn-reg-save"]').trigger('click')
    await flushPromises()
    expect(saveSpy.mock.calls[0][0]).toMatchObject({ code: 'TT05-D5-01', cycle_months: 24, cycle_source: 'QĐ 456/QĐ-BYT' })
    expect(listSpy).toHaveBeenCalledTimes(2)
  })
})
