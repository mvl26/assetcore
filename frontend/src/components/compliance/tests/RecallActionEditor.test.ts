// IMM-10 P1-E8 — cập nhật dòng thu hồi: trạng thái chỉ tiến, bằng chứng bắt buộc khi đóng
// (BR-10-13), ảnh hưởng người bệnh ⇒ phiếu sự cố (BR-10-22), khắc phục tại chỗ ⇒ phiếu sửa (BR-10-23).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'

enableAutoUnmount(afterEach)

const updateSpy = vi.fn()
vi.mock('@/api/imm10', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  updateRecallAction: (...a: unknown[]) => updateSpy(...a),
}))

import RecallActionEditor from '@/components/compliance/RecallActionEditor.vue'
import type { RecallAction } from '@/api/imm10'

function row(over: Partial<RecallAction> = {}): RecallAction {
  return {
    name: 'RAA-2026-00001', recall_notice: 'RCL-2026-00001', asset: 'AC-ASSET-2026-00012',
    asset_name: 'Bơm', match_basis: 'Serial', department: 'D1', department_name: 'Hồi sức',
    location: null, action_status: 'Đã cách ly', is_blocked: 1, action_taken: null, performed_by: null,
    performed_on: null, evidence: null, linked_repair: null, linked_transfer: null,
    patient_impact_reported: 0, incident_report: null, action_deadline: null, deadline_status: null,
    closed_on: null, is_open: true, needs_manual_check: false, ...over,
  }
}

function mountEditor(r: RecallAction, requiredAction = 'Cách ly chờ khắc phục') {
  return mount(RecallActionEditor, {
    props: { row: r, requiredAction },
    global: { stubs: { FileUploadField: true } },
  })
}

describe('RecallActionEditor', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    updateSpy.mockReset().mockImplementation(async (name: string, d: Record<string, unknown>) => row({ ...d } as Partial<RecallAction>))
  })

  it('chỉ cho chọn trạng thái hiện tại hoặc tiến lên', () => {
    const w = mountEditor(row())
    const opts = w.find('[data-testid="sel-status"]').findAll('option').map((o) => o.text())
    expect(opts).not.toContain('Chờ xử lý')
    expect(opts).toContain('Đã cách ly')
    expect(opts).toContain('Đã khắc phục')
  })

  it('đóng "Đã khắc phục" thiếu bằng chứng ⇒ báo lỗi, không gọi API', async () => {
    const w = mountEditor(row())
    await w.find('[data-testid="sel-status"]').setValue('Đã khắc phục')
    await w.find('[data-testid="btn-save-row"]').trigger('click')
    expect(updateSpy).not.toHaveBeenCalled()
    expect(w.find('[data-testid="err-evidence"]').exists()).toBe(true)
  })

  it('ảnh hưởng người bệnh ⇒ bắt mã phiếu sự cố', async () => {
    const w = mountEditor(row())
    await w.find('[data-testid="chk-patient"]').setValue(true)
    await w.find('[data-testid="btn-save-row"]').trigger('click')
    expect(updateSpy).not.toHaveBeenCalled()
    await w.find('[data-testid="inp-incident"]').setValue('IR-2026-00003')
    await w.find('[data-testid="btn-save-row"]').trigger('click')
    await flushPromises()
    expect(updateSpy).toHaveBeenCalledWith('RAA-2026-00001',
      expect.objectContaining({ patient_impact_reported: 1, incident_report: 'IR-2026-00003' }))
    expect(w.emitted('saved')).toBeTruthy()
  })

  it('khắc phục tại chỗ ⇒ tick tạo phiếu sửa chữa được gửi lên', async () => {
    const w = mountEditor(row(), 'Khắc phục tại chỗ')
    await w.find('[data-testid="sel-status"]').setValue('Đang khắc phục')
    await w.find('[data-testid="btn-save-row"]').trigger('click')
    expect(updateSpy).not.toHaveBeenCalled()
    await w.find('[data-testid="chk-repair"]').setValue(true)
    await w.find('[data-testid="btn-save-row"]').trigger('click')
    await flushPromises()
    expect(updateSpy).toHaveBeenCalledWith('RAA-2026-00001',
      expect.objectContaining({ action_status: 'Đang khắc phục', create_repair: 1 }))
  })
})
