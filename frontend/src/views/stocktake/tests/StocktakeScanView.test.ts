// P1-E3 (IMM-05 §P1-E3.2) — /stocktakes/:id/scan: nhập tay → S-06 đúng tham số; bắt buộc khoa
// thực tế; `not_found` ⇒ form dòng thừa mà nút ghi KHOÁ tới khi có ẢNH + mô tả; ngoài phạm vi ⇒
// «Ghi như dòng thừa»; phiên không mở quét ⇒ khoá màn; vào màn ghi `ac_active_stocktake`.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive, ref } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import { MSG } from '@/locales/messages'
import type { StocktakeDoc } from '@/types/imm05'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  current: null as StocktakeDoc | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchOne: vi.fn(), refreshOne: vi.fn(), scan: vi.fn(), recordSurplus: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('@/composables/useQrCameraScanner', () => ({
  useQrCameraScanner: () => ({ error: ref(''), active: ref(false), starting: ref(false),
    isSupported: () => false, start: vi.fn(), stop: vi.fn() }),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import StocktakeScanView from '@/views/stocktake/StocktakeScanView.vue'
import { resetRouteMock, setRouteQuery } from '@/test/vueRouterMock'

const DOC = { name: 'STK-1', title: 'Kiểm kê 2026', workflow_state: 'In Progress', can_scan: 1,
  progress_by_department: [{ department: 'DEP-1', department_name: 'Khoa Hồi sức', total: 10, checked: 4, found: 4, missing: 0 }],
} as unknown as StocktakeDoc

const FOUND_LINE = { name: 'L-1', asset: 'AC-1', asset_code: 'TB-001', asset_name: 'Máy thở', scan_status: 'Có',
  discrepancy_type: 'Sai vị trí', scan_count: 2, book_department_name: 'Khoa Nội', actual_condition: 'Tốt' }

/** SmartSelect giả: một <input> hai chiều cho khoa/vị trí. */
const SmartSelectStub = {
  props: ['modelValue', 'id'],
  emits: ['update:modelValue'],
  template: '<input :id="id" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}
const FileUploadStub = {
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<button type="button" data-testid="upload-stub" @click="$emit(\'update:modelValue\', \'/private/files/anh.jpg\')">tải ảnh</button>',
}
const stubs = {
  SmartSelect: SmartSelectStub, FileUploadField: FileUploadStub,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(StocktakeScanView, { props: { id: 'STK-1' }, global: { stubs } })
  await flushPromises()
  return w
}
async function chooseDept(w: ReturnType<typeof mount>) {
  await w.find('#stk-scan-dept').setValue('DEP-1')
}
async function typeAndSubmit(w: ReturnType<typeof mount>, code: string) {
  await w.find('#stk-scan-code').setValue(code)
  await w.find('form').trigger('submit')
  await flushPromises()
}
const btn = (w: ReturnType<typeof mount>, label: string) => w.findAll('button').find(b => b.text().trim() === label)

describe('/stocktakes/:id/scan — màn quét mobile-first', () => {
  beforeEach(() => {
    localStorage.clear()
    resetRouteMock()
    fakeStore.current = null
    fakeStore.lastApiError = null
    fakeStore.fetchOne.mockReset().mockImplementation(async () => { fakeStore.current = DOC; return DOC })
    fakeStore.scan.mockReset()
    fakeStore.recordSurplus.mockReset()
  })

  it('vào màn ⇒ ghi localStorage.ac_active_stocktake = id phiên', async () => {
    await mountView()
    expect(localStorage.getItem('ac_active_stocktake')).toBe('STK-1')
  })

  it('chưa chọn khoa thực tế ⇒ KHÔNG gọi API, báo lỗi tại chỗ', async () => {
    const w = await mountView()
    await typeAndSubmit(w, 'TB-001')
    expect(fakeStore.scan).not.toHaveBeenCalled()
    expect(w.text()).toContain('Chọn khoa thực tế trước khi quét.')
  })

  it('nhập tay ⇒ S-06 đúng tham số (method Nhập tay, tình trạng mặc định Tốt) + thẻ kết quả', async () => {
    fakeStore.scan.mockResolvedValue({ result: 'found', duplicate: 1, line: FOUND_LINE })
    const w = await mountView()
    await chooseDept(w)
    await typeAndSubmit(w, ' TB-001 ')
    expect(fakeStore.scan).toHaveBeenCalledWith('STK-1', {
      code: 'TB-001', department: 'DEP-1', location: undefined, condition: 'Tốt', method: 'Nhập tay',
    })
    const card = w.find('[data-testid="stk-scan-result"]').text()
    expect(card).toContain('Máy thở')
    expect(card).toContain('Sai vị trí')
    expect(card).toContain('Đã quét 2 lần')
    expect(w.text()).toContain('Vừa quét')
  })

  it('not_found ⇒ mở form dòng thừa; nút ghi KHOÁ khi chưa có ảnh dù đã có mô tả', async () => {
    fakeStore.scan.mockResolvedValue({ result: 'not_found', code: 'XYZ', can_record_surplus: 1 })
    fakeStore.recordSurplus.mockResolvedValue({ line: { name: 'L-9', surplus_description: 'Máy lạ', scan_status: 'Thừa' } })
    const w = await mountView()
    await chooseDept(w)
    await typeAndSubmit(w, 'XYZ')
    expect(w.find('[data-testid="stk-surplus-form"]').exists()).toBe(true)
    await w.find('#stk-surplus-desc').setValue('Máy lạ không nhãn')
    expect(btn(w, 'Ghi dòng thừa')!.attributes('disabled')).toBeDefined()
    expect(fakeStore.recordSurplus).not.toHaveBeenCalled()

    await w.find('[data-testid="upload-stub"]').trigger('click')
    expect(btn(w, 'Ghi dòng thừa')!.attributes('disabled')).toBeUndefined()
    await btn(w, 'Ghi dòng thừa')!.trigger('click')
    await flushPromises()
    expect(fakeStore.recordSurplus).toHaveBeenCalledWith('STK-1', expect.objectContaining({
      photo: '/private/files/anh.jpg', surplus_description: 'Máy lạ không nhãn', code: 'XYZ', department: 'DEP-1',
    }))
  })

  it('ngoài phạm vi phiên ⇒ thông báo + «Ghi như dòng thừa» mở form', async () => {
    fakeStore.scan.mockImplementation(async () => {
      fakeStore.lastApiError = new ApiError('Thiết bị không thuộc phạm vi phiên.', {
        code: ErrorCode.VALIDATION_ERROR, messageCode: MSG.IMM05_STK_ASSET_OUT_OF_SCOPE })
      return null
    })
    const w = await mountView()
    await chooseDept(w)
    await typeAndSubmit(w, 'TB-999')
    expect(w.text()).toContain('Thiết bị ngoài phạm vi phiên')
    await btn(w, 'Ghi như dòng thừa')!.trigger('click')
    expect(w.find('[data-testid="stk-surplus-form"]').exists()).toBe(true)
  })

  it('lỗi nạp phiên ⇒ thông báo + «Thử lại» nạp lại thật rồi mở ô quét', async () => {
    fakeStore.fetchOne.mockImplementationOnce(async () => {
      fakeStore.lastApiError = new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })
      return null
    })
    const w = await mountView()
    expect(w.find('[data-testid="stk-scan-error"]').text()).toContain('Mất kết nối.')
    expect(w.find('#stk-scan-code').exists()).toBe(false)
    await btn(w, 'Thử lại')!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchOne).toHaveBeenCalledTimes(2)
    expect(w.find('#stk-scan-code').exists()).toBe(true)
  })

  it('phiên không mở quét (can_scan = 0) ⇒ khoá màn, không có ô nhập', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, can_scan: 0, workflow_state: 'Closed' } as StocktakeDoc
      return fakeStore.current
    })
    const w = await mountView()
    expect(w.find('[data-testid="stk-scan-locked"]').text()).toContain('Đã đóng')
    expect(w.find('#stk-scan-code').exists()).toBe(false)
  })

  it('vào từ nhãn QR (?code=) ⇒ chỉ điền sẵn, KHÔNG tự gửi; bấm Ghi nhận ⇒ S-06 method QR', async () => {
    localStorage.setItem('ac_stocktake_scan_ctx', JSON.stringify({ stocktake: 'STK-1', department: 'DEP-1', location: '', condition: 'Hỏng' }))
    setRouteQuery({ code: 'tok_abc' })
    fakeStore.scan.mockResolvedValue({ result: 'found', duplicate: 0, line: FOUND_LINE })
    const w = await mountView()
    expect(fakeStore.scan).not.toHaveBeenCalled()
    expect((w.find('#stk-scan-code').element as HTMLInputElement).value).toBe('tok_abc')
    await w.find('#stk-scan-code').element.closest('form')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(fakeStore.scan).toHaveBeenCalledWith('STK-1', expect.objectContaining({
      code: 'tok_abc', department: 'DEP-1', condition: 'Hỏng', method: 'QR' }))
  })
})
