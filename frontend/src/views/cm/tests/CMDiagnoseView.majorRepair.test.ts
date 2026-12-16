// #6 (BR-11-27, TT 05/2022 Đ8): ô "Sửa chữa lớn" trên bước chẩn đoán — gửi major_repair
// cùng chẩn đoán; khởi tạo theo giá trị đang có của phiếu.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const store = reactive({
  currentWO: { name: 'WO-CM-1', major_repair: 0 } as Record<string, unknown> | null,
  error: null as string | null,
  lastApiError: null,
  fetchWorkOrder: vi.fn(),
  doSubmitDiagnosis: vi.fn(),
})
vi.mock('@/stores/imm09', () => ({ useImm09Store: () => store }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
const push = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))

import CMDiagnoseView from '@/views/cm/CMDiagnoseView.vue'

async function fillAndSubmit(w: ReturnType<typeof mount>) {
  const causes = w.findAll('button').filter(b => b.text().includes('Lỗi điện'))
  await causes[0].trigger('click')
  await w.find('textarea').setValue('Hỏng bo mạch nguồn chính, cần thay thế toàn bộ')
  const submit = w.findAll('button').filter(b => /Lưu|Gửi|Xác nhận/.test(b.text())).pop()!
  await submit.trigger('click')
  await flushPromises()
}

describe('CMDiagnoseView — Sửa chữa lớn', () => {
  beforeEach(() => {
    store.currentWO = { name: 'WO-CM-1', major_repair: 0 }
    store.doSubmitDiagnosis.mockReset().mockResolvedValue(true)
    push.mockReset()
  })

  it('mặc định chưa tích; tích rồi gửi ⇒ major_repair = true', async () => {
    const w = mount(CMDiagnoseView, { props: { id: 'WO-CM-1' }, global: { stubs: { DateInput: true } } })
    await flushPromises()
    const box = w.find('#cm-major-repair')
    expect((box.element as HTMLInputElement).checked).toBe(false)
    await box.setValue(true)
    await fillAndSubmit(w)
    expect(store.doSubmitDiagnosis).toHaveBeenCalledWith(expect.any(String), false, true, 'Electrical')
  })

  it('gửi kèm nguyên nhân gốc đã chọn (chọn "Lỗi điện" ⇒ Electrical, không rơi về Mechanical)', async () => {
    const w = mount(CMDiagnoseView, { props: { id: 'WO-CM-1' }, global: { stubs: { DateInput: true } } })
    await flushPromises()
    await fillAndSubmit(w)
    expect(store.doSubmitDiagnosis.mock.calls[0][3]).toBe('Electrical')
  })

  it('phiếu đã đánh dấu sửa chữa lớn ⇒ ô tích sẵn', async () => {
    store.currentWO = { name: 'WO-CM-1', major_repair: 1 }
    const w = mount(CMDiagnoseView, { props: { id: 'WO-CM-1' }, global: { stubs: { DateInput: true } } })
    await flushPromises()
    expect((w.find('#cm-major-repair').element as HTMLInputElement).checked).toBe(true)
  })
})
