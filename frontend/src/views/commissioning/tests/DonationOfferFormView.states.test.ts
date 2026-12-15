// P1-E7 (IMM-04) — /donations/new: form ghi nhận đề nghị tài trợ.
// 0-state có lối thoát (Huỷ), nút Lưu chỉ bật khi đủ trường tối thiểu, cảnh báo máy đã
// qua sử dụng (Q10), gửi `from_needs_request` từ query, lỗi BE ⇒ notify.fromError.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import { resetRouteMock, setRouteQuery, routerReplaceSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const notify = { show: vi.fn(), fromError: vi.fn() }
const caps = { allowed: true }
const fakeStore = reactive({
  saving: false,
  lastApiError: null as ApiError | null,
  create: vi.fn(),
})
vi.mock('@/stores/donation', () => ({ useDonationStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => caps.allowed }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => notify }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import DonationOfferFormView from '@/views/commissioning/DonationOfferFormView.vue'

const stubs = {
  PageHeader: { props: ['title'], template: '<h1>{{ title }}</h1>' },
  SmartSelect: {
    props: ['modelValue', 'id'],
    emits: ['update:modelValue'],
    template: '<input :data-id="id" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
  },
  FileUploadField: true, CurrencyInput: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

async function mountView() {
  const w = mount(DonationOfferFormView, { global: { stubs } })
  await flushPromises()
  return w
}
const saveBtn = (w: ReturnType<typeof mount>) => w.findAll('button').find(b => b.text().includes('Lưu đề nghị'))!

describe('/donations/new — form ghi nhận đề nghị tài trợ', () => {
  beforeEach(() => {
    resetRouteMock()
    caps.allowed = true
    notify.show.mockReset()
    notify.fromError.mockReset()
    fakeStore.lastApiError = null
    fakeStore.create.mockReset()
  })

  it('0-state: có 1 dòng thiết bị mặc định, nút Lưu tắt + liệt kê trường thiếu, có lối Huỷ', async () => {
    const w = await mountView()
    expect(w.findAll('[data-testid="donation-item-row"]')).toHaveLength(1)
    expect(saveBtn(w).attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="donation-form-missing"]').text()).toContain('tên bên tặng')
    expect(w.findAll('a').some(a => a.text() === 'Huỷ')).toBe(true)
  })

  it('chọn tình trạng «Đã qua sử dụng» ⇒ cảnh báo văn bản cho phép', async () => {
    const w = await mountView()
    expect(w.find('[data-testid="donation-used-warning"]').exists()).toBe(false)
    await w.find('select[aria-label="Tình trạng dòng 1"]').setValue('Đã qua sử dụng')
    expect(w.find('[data-testid="donation-used-warning"]').exists()).toBe(true)
  })

  it('đủ trường ⇒ gọi create với payload + from_needs_request, rồi sang chi tiết', async () => {
    setRouteQuery({ from_needs_request: 'NR-2026-0004' })
    fakeStore.create.mockResolvedValue({ name: 'DON-2026-0009' })
    const w = await mountView()
    await w.find('input[aria-label="Tên bên tặng"]').setValue('Công ty Y')
    await w.find('input[data-id="don-department"]').setValue('DEP-0002')
    expect(saveBtn(w).attributes('disabled')).toBeUndefined()
    await saveBtn(w).trigger('click')
    await flushPromises()
    expect(fakeStore.create).toHaveBeenCalledTimes(1)
    const [payload, nr] = fakeStore.create.mock.calls[0]
    expect(nr).toBe('NR-2026-0004')
    expect(payload).toMatchObject({ donor_name: 'Công ty Y', receiving_department: 'DEP-0002',
      donor_type: 'Tổ chức trong nước', donation_form: 'Tặng cho' })
    expect(payload.items).toHaveLength(1)
    expect(notify.show).toHaveBeenCalled()
    expect(routerReplaceSpy()).toHaveBeenCalledWith({ name: 'DonationOfferDetail', params: { id: 'DON-2026-0009' } })
  })

  it('BE từ chối ⇒ notify.fromError với lỗi thật, ở lại form', async () => {
    const err = new ApiError('Hồ sơ bệnh viện chưa đủ', { code: ErrorCode.VALIDATION_ERROR })
    fakeStore.create.mockImplementation(async () => { fakeStore.lastApiError = err; return null })
    const w = await mountView()
    await w.find('input[aria-label="Tên bên tặng"]').setValue('Công ty Y')
    await w.find('input[data-id="don-department"]').setValue('DEP-0002')
    await saveBtn(w).trigger('click')
    await flushPromises()
    expect(notify.fromError).toHaveBeenCalledWith(err)
    expect(w.find('[data-testid="donation-offer-form"]').exists()).toBe(true)
    const banner = w.find('[data-testid="donation-save-error"]')
    expect(banner.text()).toContain('Hồ sơ bệnh viện chưa đủ')
    fakeStore.create.mockResolvedValue({ name: 'DON-2026-0010' })
    await banner.find('button').trigger('click')
    await flushPromises()
    expect(fakeStore.create).toHaveBeenCalledTimes(2)
  })

  it('không có quyền donation.create ⇒ thông báo, không có form', async () => {
    caps.allowed = false
    const w = await mountView()
    expect(w.find('[data-testid="donation-offer-form"]').exists()).toBe(false)
    expect(w.text()).toContain('chưa được cấp quyền')
  })
})
