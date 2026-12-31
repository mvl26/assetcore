// Phiếu sửa làm việc tại chỗ: chẩn đoán, kiểm tra sau sửa, thanh «Còn thiếu».
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { ref } from 'vue'
import { createPinia, setActivePinia } from 'pinia'

const { push, store } = vi.hoisted(() => ({ push: vi.fn(), store: {} as Record<string, unknown> }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  useRoute: () => ({ query: {}, params: {} }),
}))
vi.mock('@/stores/imm09', () => ({ useImm09Store: () => store }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true, canAny: () => true, canAll: () => true }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))

import View from '../CMWorkOrderDetailView.vue'

const action = (key: string, label: string, enabled = true) => ({ key, label, enabled, reason: enabled ? '' : 'Chưa tới bước' })
const row = (idx: number, result: string | null) => ({
  idx, test_description: `Mục ${idx}`, test_category: 'Safety', expected_value: '', measured_value: '', result, notes: '', photo: null,
})
function wo(over: Record<string, unknown>) {
  return {
    name: 'WO-1', asset_ref: 'AC-1', asset_name: 'Máy thở 01', status: 'In Repair', priority: 'Normal', repair_type: 'Corrective',
    root_cause_category: 'Electrical', diagnosis_notes: 'Hỏng nguồn', repair_summary: '', dept_head_name: '', serial_no: '',
    spare_parts_used: [], total_parts_cost: 0, repair_checklist: [], open_datetime: '2026-12-01 08:00:00', allowed_transitions: [],
    sla_target_hours: 72, ...over,
  }
}
async function open(doc: Record<string, unknown>) {
  store.currentWO = ref(doc).value
  const w = mount(View, {
    props: { id: 'WO-1' }, attachTo: document.body,
    global: { stubs: { RouterLink: true, RepairQueue: { template: '<div />', methods: { reload: vi.fn() } }, SourceCostPanel: true, RelatedRecords: true, ApproverSelect: true } },
  })
  await flushPromises()
  return w
}

describe('CMWorkOrderDetailView: làm việc ngay trên phiếu', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    localStorage.clear()
    setActivePinia(createPinia())
    push.mockClear()
    Object.assign(store, {
      loading: false, error: null, lastApiError: null, fetchWorkOrder: vi.fn(),
      doSubmitDiagnosis: vi.fn().mockResolvedValue(true), doCloseWorkOrder: vi.fn().mockResolvedValue(true),
    })
  })

  const closing = (rows: unknown[]) => wo({ repair_checklist: rows, available_actions: [action('close_work_order', 'Hoàn thành')] })

  it("dòng máy chủ trả '' vẫn tính là chưa kiểm tra; bấm hoàn thành đưa tới dòng đó", async () => {
    const w = await open(closing([row(1, 'Pass'), row(2, '')]))
    expect(w.text()).toContain('Còn thiếu: kết quả 1 mục kiểm tra, tên trưởng khoa xác nhận')
    await w.find('[data-testid="cta-complete"]').trigger('click')
    await flushPromises()
    expect(store.doCloseWorkOrder).not.toHaveBeenCalled()
    expect(document.activeElement?.id).toBe('repair-check-2')
  })

  it('đủ kết quả ⇒ gửi đúng những gì đã chọn trên màn', async () => {
    const w = await open(closing([row(1, ''), row(2, '')]))
    for (const g of w.findAll('[data-testid="repair-checklist"] [role="group"]')) await g.findAll('button')[0].trigger('click')
    await w.find('#repair-summary').setValue('Thay nguồn')
    await w.find('#repair-dept-head').setValue('BS. An')
    await w.find('[data-testid="cta-complete"]').trigger('click')
    await flushPromises()
    expect(store.doCloseWorkOrder).toHaveBeenCalledWith(expect.objectContaining({
      name: 'WO-1', repair_summary: 'Thay nguồn', dept_head_name: 'BS. An', root_cause_category: 'Electrical',
      checklist_results: [expect.objectContaining({ idx: 1, result: 'Pass' }), expect.objectContaining({ idx: 2, result: 'Pass' })],
    }))
  })

  it('còn mục không đạt ⇒ không cho hoàn thành', async () => {
    const w = await open(closing([row(1, 'Fail')]))
    await w.find('#repair-dept-head').setValue('BS. An')
    expect(w.text()).toContain('1 mục chưa đạt')
    await w.find('[data-testid="cta-complete"]').trigger('click')
    expect(store.doCloseWorkOrder).not.toHaveBeenCalled()
  })

  it('máy chủ khoá thao tác hoàn thành ⇒ danh mục chỉ xem', async () => {
    const w = await open(wo({ repair_checklist: [row(1, '')], available_actions: [action('close_work_order', 'Hoàn thành', false)] }))
    expect(w.findAll('[data-testid="repair-checklist"] button')).toHaveLength(0)
    expect(w.text()).toContain('Chưa kiểm tra')
  })

  it('chẩn đoán tại chỗ gửi đủ bốn giá trị', async () => {
    const w = await open(wo({ status: 'Assigned', root_cause_category: '', diagnosis_notes: '', available_actions: [action('submit_diagnosis', 'Lưu chẩn đoán')] }))
    await w.find('[data-testid="cta-diagnose"]').trigger('click')
    expect(store.doSubmitDiagnosis).not.toHaveBeenCalled()
    await w.findAll('#repair-root-cause button')[0].trigger('click')
    await w.find('#repair-diagnosis').setValue('Bo nguồn cháy tụ, không có điện ra')
    await w.findAll('input[type="checkbox"]')[0].setValue(true)
    await w.find('[data-testid="cta-diagnose"]').trigger('click')
    expect(store.doSubmitDiagnosis).toHaveBeenCalledWith('Bo nguồn cháy tụ, không có điện ra', true, false, 'Electrical')
  })
})
