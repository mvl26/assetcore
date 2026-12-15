// IMM-10 P1-E8 — /recalls/new: kiểm tra bắt buộc phía client, gửi affected_models, gợi ý tự khoá.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, routerPushSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const createSpy = vi.fn()
vi.mock('@/api/imm10', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  createRecallNotice: (...a: unknown[]) => createSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import RecallNoticeFormView from '@/views/compliance/RecallNoticeFormView.vue'

const SmartSelectStub = {
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<input class="smart-stub" :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}
const stubs = { PageHeader: true, FileUploadField: true, SmartSelect: SmartSelectStub }

async function mountView() {
  const w = mount(RecallNoticeFormView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('RecallNoticeFormView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    createSpy.mockReset().mockResolvedValue({ name: 'RCL-2026-00009' })
  })

  it('thiếu tiêu đề / ngày / model ⇒ báo lỗi, không gọi API', async () => {
    const w = await mountView()
    await w.find('[data-testid="btn-submit"]').trigger('click')
    expect(createSpy).not.toHaveBeenCalled()
    expect(w.find('[data-testid="err-title"]').exists()).toBe(true)
    expect(w.find('[data-testid="err-models"]').exists()).toBe(true)
  })

  it('đủ dữ liệu ⇒ tạo với affected_models rồi mở chi tiết', async () => {
    const w = await mountView()
    await w.find('#title').setValue('Thu hồi máy thở Y')
    await w.find('#pub').setValue('2026-12-10')
    await w.find('.smart-stub').setValue('MDL-9')
    await w.find('#serials').setValue('SN1\nSN2')
    await w.find('[data-testid="btn-submit"]').trigger('click')
    await flushPromises()
    expect(createSpy).toHaveBeenCalledTimes(1)
    const body = createSpy.mock.calls[0][0]
    expect(body.affected_models).toEqual([{ device_model: 'MDL-9', udi_di: '' }])
    expect(body.serial_list).toBe('SN1\nSN2')
    expect(routerPushSpy()).toHaveBeenCalledWith('/recalls/RCL-2026-00009')
  })

  it('chọn hành động tự khoá ⇒ hiện cảnh báo ngừng sử dụng', async () => {
    const w = await mountView()
    expect(w.find('[data-testid="auto-block-hint"]').exists()).toBe(false)
    await w.find('[data-testid="required-action"]').setValue('Cách ly chờ khắc phục')
    expect(w.find('[data-testid="auto-block-hint"]').exists()).toBe(true)
  })
})
