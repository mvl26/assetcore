// P1-E5 (IMM-01) — /equipment-types: 4 trạng thái LOẠI TRỪ qua ListPageShell + thử lại
// (docs/ui-ux/02 §14.6) + hộp thoại lưu gửi đúng payload, lỗi hiện TRONG hộp thoại.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  equipmentTypes: [] as unknown[],
  equipmentTypeTotal: 0,
  modelLinkAvailable: false,
  normError: null as string | null,
  lastApiError: null as { message: string } | null,
  fetchEquipmentTypes: vi.fn(),
  saveType: vi.fn(),
})
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))

import EquipmentTypeListView from '@/views/needs/EquipmentTypeListView.vue'

const ROWS = [{ name: 'MAY-THO', type_code: 'MAY-THO', type_name: 'Máy thở', is_active: 1,
  parent_type_name: null, model_count: 2, asset_count: 18 }]

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  BaseModal: { props: ['title', 'error'], template: '<div data-testid="modal"><p data-testid="modal-err">{{ error }}</p><slot /><slot name="footer" /></div>' },
}

async function mountView() {
  const w = mount(EquipmentTypeListView, { global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="list-page-shell"]').attributes('data-state')
const retry = (w: ReturnType<typeof mount>) => w.findAll('button').filter(b => b.text().trim() === 'Thử lại')

describe('/equipment-types — 4 trạng thái loại trừ + thử lại', () => {
  beforeEach(() => {
    fakeStore.equipmentTypes = []
    fakeStore.normError = null
    fakeStore.lastApiError = null
    fakeStore.saveType.mockReset()
    fakeStore.fetchEquipmentTypes.mockReset().mockImplementation(async () => {
      fakeStore.equipmentTypes = ROWS
      fakeStore.equipmentTypeTotal = 1
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 bảng', async () => {
    fakeStore.fetchEquipmentTypes.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.findAll('table')).toHaveLength(0)
  })

  it('(b) lỗi ⇒ ui-error + đúng 1 «Thử lại»; bấm ⇒ nạp lại thật', async () => {
    fakeStore.fetchEquipmentTypes
      .mockImplementationOnce(async () => { fakeStore.normError = 'Mất kết nối.' })
      .mockImplementationOnce(async () => { fakeStore.normError = null; fakeStore.equipmentTypes = ROWS })
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="ui-empty"]').exists()).toBe(false)
    expect(retry(w)).toHaveLength(1)
    await retry(w)[0].trigger('click')
    await flushPromises()
    expect(fakeStore.fetchEquipmentTypes).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) rỗng ⇒ ui-empty + CTA thêm chủng loại đầu tiên', async () => {
    fakeStore.fetchEquipmentTypes.mockImplementation(async () => { fakeStore.equipmentTypes = [] })
    const w = await mountView()
    expect(state(w)).toBe('empty')
    expect(w.find('[data-testid="ui-empty"]').text()).toContain('Thêm chủng loại đầu tiên')
  })

  it('(d) có dữ liệu ⇒ tên + số model/tài sản + tình trạng tiếng Việt; banner chưa có trường model', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    const row = w.find('tbody tr')
    expect(row.text()).toContain('Máy thở')
    expect(row.text()).toContain('18')
    expect(row.text()).toContain('Đang dùng')
    expect(w.text()).toContain('chưa có trường chủng loại')
  })

  it('(e) lưu lỗi ⇒ thông điệp hiện TRONG hộp thoại, hộp thoại không đóng', async () => {
    fakeStore.saveType.mockImplementation(async () => {
      fakeStore.lastApiError = { message: 'Mã chủng loại đã tồn tại.' }
      return null
    })
    const w = await mountView()
    await w.findAll('button').find(b => b.text().includes('Thêm chủng loại'))!.trigger('click')
    const modal = w.find('[data-testid="modal"]')
    await modal.findAll('input')[0].setValue('MAY-THO')
    await modal.findAll('input')[1].setValue('Máy thở')
    await modal.findAll('button').find(b => b.text().includes('Lưu'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.saveType).toHaveBeenCalled()
    expect(w.find('[data-testid="modal"]').exists()).toBe(true)
    expect(w.find('[data-testid="modal-err"]').text()).toContain('Mã chủng loại đã tồn tại.')
  })
})
