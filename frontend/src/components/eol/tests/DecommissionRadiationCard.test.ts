// TDD (FE) — IMM-14 BR-14-21/22: khối «Thông tin nguồn bức xạ» trên hồ sơ xử lý tài sản.
//
// Khoá: chỉ hiện khi BE trả meta bức xạ; nút «Sửa» chỉ khi can_edit = 1; tệp nhập bằng
// FileUploadField (không ô gõ đường dẫn); chỉ gửi trường đã đổi qua update_decommission.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const lastError = ref<{ message: string } | null>(null)
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => {
      try { return await fn() } catch (e) { lastError.value = e as { message: string }; return null }
    },
    loading: ref(false),
    lastError,
  }),
}))

const updateDecommission = vi.fn()
vi.mock('@/api/imm14', () => ({
  updateDecommission: (...a: unknown[]) => updateDecommission(...a),
}))

import DecommissionRadiationCard from '@/components/eol/DecommissionRadiationCard.vue'

const META = {
  radiation_source_type: { label: 'Loại nguồn', fieldtype: 'Select', options: ['Thiết bị phát tia X', 'Nguồn phóng xạ kín'] },
  source_serial: { label: 'Số serial nguồn', fieldtype: 'Data', options: '' },
  regulator_notification_date: { label: 'Ngày thông báo cơ quan quản lý', fieldtype: 'Date', options: '' },
  regulator_notification_file: { label: 'Văn bản thông báo', fieldtype: 'Attach', options: '' },
}
const FileUploadStub = {
  name: 'FileUploadField',
  props: ['modelValue', 'doctype', 'fieldname', 'docname', 'label'],
  emits: ['update:modelValue'],
  template: '<button class="fu" :data-field="fieldname" @click="$emit(\'update:modelValue\', \'/private/files/tb.pdf\')">tải</button>',
}

function mountCard(props: Record<string, unknown> = {}) {
  return mount(DecommissionRadiationCard, {
    props: { name: 'DECOM-1', record: { source_serial: 'SN-1' }, fieldMeta: META, canEdit: 1, ...props },
    global: { stubs: { teleport: true, Transition: false, DateInput: true, FileUploadField: FileUploadStub } },
  })
}

beforeEach(() => {
  lastError.value = null
  updateDecommission.mockReset().mockResolvedValue({ name: 'DECOM-1' })
})

describe('DecommissionRadiationCard', () => {
  it('a) không có meta bức xạ ⇒ không hiện', () => {
    const w = mountCard({ fieldMeta: {} })
    expect(w.find('[data-testid="decom-radiation"]').exists()).toBe(false)
  })

  it('b) hiện giá trị + gợi ý thiếu văn bản thông báo; can_edit=0 ⇒ không có nút Sửa', () => {
    const w = mountCard({ canEdit: 0 })
    expect(w.find('[data-testid="decom-radiation-source_serial"]').text()).toContain('SN-1')
    expect(w.find('[data-testid="decom-radiation-hint"]').exists()).toBe(true)
    expect(w.find('[data-testid="decom-radiation-edit"]').exists()).toBe(false)
  })

  it('c) chọn loại nguồn + tải văn bản ⇒ chỉ gửi trường đã đổi, phát saved', async () => {
    const w = mountCard()
    await w.find('[data-testid="decom-radiation-edit"]').trigger('click')
    await w.find('[data-testid="decom-radiation-input-radiation_source_type"]').setValue('Nguồn phóng xạ kín')
    await w.find('button.fu[data-field="regulator_notification_file"]').trigger('click')
    expect(w.find('input[placeholder*="/files"]').exists()).toBe(false)
    await w.find('[data-testid="decom-radiation-save"]').trigger('click')
    await flushPromises()
    expect(updateDecommission).toHaveBeenCalledWith('DECOM-1', {
      radiation_source_type: 'Nguồn phóng xạ kín',
      regulator_notification_file: '/private/files/tb.pdf',
    })
    expect(w.emitted('saved')).toHaveLength(1)
  })

  it('d) BE từ chối ⇒ lỗi hiện trong hộp thoại, không phát saved', async () => {
    updateDecommission.mockRejectedValue({ message: 'Không được sửa ở trạng thái này.' })
    const w = mountCard()
    await w.find('[data-testid="decom-radiation-edit"]').trigger('click')
    await w.find('[data-testid="decom-radiation-input-source_serial"]').setValue('SN-2')
    await w.find('[data-testid="decom-radiation-save"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('Không được sửa ở trạng thái này.')
    expect(w.emitted('saved')).toBeUndefined()
  })
})
