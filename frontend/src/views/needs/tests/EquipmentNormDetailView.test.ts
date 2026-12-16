// P1-E5 (IMM-01) — Quyết định định mức: nút chuyển trạng thái theo allowed_transitions
// của BE (LL-FE-51), lưu gửi đúng payload, «Công khai» lưu ngày/nơi công khai trước.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { EquipmentNormDoc } from '@/types/imm01'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  currentNorm: null as EquipmentNormDoc | null,
  normLoading: false,
  normError: null as string | null,
  lastApiError: null as { message: string } | null,
  typeOptions: [{ name: 'MAY-THO', type_code: 'MAY-THO', type_name: 'Máy thở', is_active: 1 }],
  ensureTypeOptions: vi.fn(async () => []),
  typeName: (c: string) => (c === 'MAY-THO' ? 'Máy thở' : c),
  fetchNorm: vi.fn(),
  saveNorm: vi.fn(),
  applyNormAction: vi.fn(),
})
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
const show = vi.fn()
const fromError = vi.fn()
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show, fromError }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import EquipmentNormDetailView from '@/views/needs/EquipmentNormDetailView.vue'

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  SmartSelect: true, FileUploadField: true, DateInput: true, CurrencyInput: true,
  BaseModal: { props: ['title', 'error'], template: '<div data-testid="modal"><p data-testid="modal-err">{{ error }}</p><slot /><slot name="footer" /></div>' },
}

function norm(over: Partial<EquipmentNormDoc> = {}): EquipmentNormDoc {
  return {
    name: 'NORM-2026-0001', decision_no: '15/QĐ-BV', decision_date: '2026-12-01',
    decision_file: '/files/qd.pdf', valid_from: '2026-12-01', valid_to: '2029-11-30',
    workflow_state: 'Pending Approval', docstatus: 0, legal_reference: 'TT 10/2026/TT-BYT',
    lines: [{ equipment_type: 'MAY-THO', equipment_type_name: 'Máy thở', department: null,
      max_quantity: 20 }],
    allowed_transitions: [{ action: 'Trả lại', next_state: 'Draft' }, { action: 'Ban hành', next_state: 'Issued' }],
    can_edit: true, can_publish_edit: false, overlaps: [], ...over,
  }
}

describe('EquipmentNormDetailView', () => {
  beforeEach(() => {
    fakeStore.currentNorm = norm()
    fakeStore.fetchNorm.mockReset().mockImplementation(async () => fakeStore.currentNorm)
    fakeStore.saveNorm.mockReset()
    fakeStore.applyNormAction.mockReset().mockResolvedValue({ name: 'NORM-2026-0001', workflow_state: 'Issued', docstatus: 1 })
    show.mockReset()
    fromError.mockReset()
  })

  it('render đúng nút theo allowed_transitions của BE', async () => {
    const w = mount(EquipmentNormDetailView, { props: { id: 'NORM-2026-0001' }, global: { stubs } })
    await flushPromises()
    const labels = w.findAll('button').map(b => b.text())
    expect(labels).toContain('Trả lại')
    expect(labels).toContain('Ban hành')
    expect(labels).not.toContain('Công khai')
  })

  it('không có quyền chuyển ⇒ có gợi ý, không im lặng', async () => {
    fakeStore.currentNorm = norm({ allowed_transitions: [] })
    const w = mount(EquipmentNormDetailView, { props: { id: 'NORM-2026-0001' }, global: { stubs } })
    await flushPromises()
    expect(w.text()).toContain('không có quyền chuyển trạng thái')
  })

  it('xác nhận «Ban hành» gọi applyNormAction với đúng nhãn BE', async () => {
    const w = mount(EquipmentNormDetailView, { props: { id: 'NORM-2026-0001' }, global: { stubs } })
    await flushPromises()
    await w.findAll('button').find(b => b.text() === 'Ban hành')!.trigger('click')
    await w.findAll('[data-testid="modal"] button').find(b => b.text() === 'Đồng ý')!.trigger('click')
    await flushPromises()
    expect(fakeStore.applyNormAction).toHaveBeenCalledWith('NORM-2026-0001', 'Ban hành')
    expect(show).toHaveBeenCalled()
  })

  it('lỗi BE khi chuyển ⇒ thông điệp TRONG hộp thoại, hộp thoại giữ nguyên', async () => {
    fakeStore.applyNormAction.mockImplementation(async () => {
      fakeStore.lastApiError = { message: 'Thiếu tệp quyết định đã ký.' }
      return null
    })
    const w = mount(EquipmentNormDetailView, { props: { id: 'NORM-2026-0001' }, global: { stubs } })
    await flushPromises()
    await w.findAll('button').find(b => b.text() === 'Ban hành')!.trigger('click')
    await w.findAll('[data-testid="modal"] button').find(b => b.text() === 'Đồng ý')!.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="modal"]').exists()).toBe(true)
    expect(w.find('[data-testid="modal-err"]').text()).toContain('Thiếu tệp quyết định đã ký.')
    expect(show).not.toHaveBeenCalled()
  })

  it('tạo mới: lưu gửi payload có dòng định mức', async () => {
    fakeStore.saveNorm.mockResolvedValue(norm({ name: 'NORM-2026-0002' }))
    const w = mount(EquipmentNormDetailView, { props: {}, global: { stubs } })
    await flushPromises()
    await w.find('input').setValue('20/QĐ-BV')
    await w.findAll('button').find(b => b.text() === 'Lưu')!.trigger('click')
    await flushPromises()
    const [name, payload] = fakeStore.saveNorm.mock.calls[0]
    expect(name).toBeNull()
    expect(payload.decision_no).toBe('20/QĐ-BV')
    expect(payload.lines).toHaveLength(1)
  })

  it('C10 — ô chọn chủng loại giữ bề rộng tối thiểu (không bị bảng bóp cắt chữ) + title đủ tên', async () => {
    const w = mount(EquipmentNormDetailView, { props: {}, global: { stubs } })
    await flushPromises()
    const sel = w.find('[data-testid="norm-line-type"]')
    expect(sel.classes()).toContain('min-w-[16rem]')
    await sel.setValue('MAY-THO')
    expect(sel.attributes('title')).toBe('Máy thở')
  })

  it('đã ban hành: chỉ-đọc, hiện nhãn trạng thái tiếng Việt', async () => {
    fakeStore.currentNorm = norm({ workflow_state: 'Issued', docstatus: 1, can_edit: false,
      can_publish_edit: true, allowed_transitions: [{ action: 'Công khai', next_state: 'Published' }] })
    const w = mount(EquipmentNormDetailView, { props: { id: 'NORM-2026-0001' }, global: { stubs } })
    await flushPromises()
    expect(w.text()).toContain('Đã ban hành')
    expect(w.text()).toContain('Máy thở')
    expect(w.findAll('button').map(b => b.text())).not.toContain('Lưu')
  })
})
