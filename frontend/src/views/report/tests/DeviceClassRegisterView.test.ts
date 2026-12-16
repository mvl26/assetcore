// P1-E1 #22 (BR-05-34) — /reports/device-class "Danh mục thiết bị theo loại A/B/C/D":
// tải / lỗi + thử lại / rỗng / đếm theo loại đủ A–D / lọc gửi đúng filters / xuất CSV.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { DeviceClassRegister } from '@/types/imm05'

enableAutoUnmount(afterEach)

const getDeviceClassRegister = vi.fn()
vi.mock('@/api/imm05', () => ({ getDeviceClassRegister: (...a: unknown[]) => getDeviceClassRegister(...a) }))
const saveBlob = vi.fn()
vi.mock('@/utils/saveBlob', () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }))

import DeviceClassRegisterView from '@/views/report/DeviceClassRegisterView.vue'

const DATA: DeviceClassRegister = {
  rows: [
    { byt_device_class: 'C', department: 'KHOA-ICU', department_name: 'Hồi sức', device_model: 'MDL-1',
      model_name: 'Máy thở X', manufacturer: 'Hãng Y', asset_count: 4, registration_no: 'SLH-01',
      registration_expiry: '2027-06-30', registration_source: 'Asset Document' },
    { byt_device_class: 'A', department: '', department_name: '', device_model: 'MDL-2',
      model_name: '=Bàn khám', manufacturer: '', asset_count: 1, registration_no: '',
      registration_expiry: '', registration_source: '' },
  ],
  totals: { C: 4, A: 1 },
  total_assets: 5,
  by_class: [
    { byt_device_class: 'A', asset_count: 1, model_count: 1, department_count: 0 },
    { byt_device_class: 'B', asset_count: 0, model_count: 0, department_count: 0 },
    { byt_device_class: 'C', asset_count: 4, model_count: 1, department_count: 1 },
    { byt_device_class: 'D', asset_count: 0, model_count: 0, department_count: 0 },
  ],
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  SmartSelect: true,
  RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
}

async function mountView() {
  const w = mount(DeviceClassRegisterView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/reports/device-class — danh mục thiết bị theo loại A/B/C/D', () => {
  beforeEach(() => {
    saveBlob.mockReset()
    getDeviceClassRegister.mockReset().mockResolvedValue(DATA)
  })

  it('đang tải ⇒ chỉ khối tải, chưa có bảng', async () => {
    getDeviceClassRegister.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(w.find('[data-testid="dcr-loading"]').exists()).toBe(true)
    expect(w.find('[data-testid="dcr-table"]').exists()).toBe(false)
  })

  it('lỗi ⇒ thông báo + Thử lại gọi lại API', async () => {
    getDeviceClassRegister.mockRejectedValueOnce(new Error('Mất kết nối'))
    const w = await mountView()
    expect(w.find('[data-testid="dcr-error"]').text()).toContain('Mất kết nối')
    await w.find('[data-testid="dcr-error"] button').trigger('click')
    await flushPromises()
    expect(getDeviceClassRegister).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="dcr-table"]').exists()).toBe(true)
  })

  it('đếm theo loại: đủ 4 thẻ A–D, kể cả loại 0 tài sản; bảng + dòng tổng', async () => {
    const w = await mountView()
    const cards = w.findAll('[data-testid="dcr-summary-card"]')
    expect(cards).toHaveLength(4)
    expect(cards[1].text()).toContain('Loại B')
    expect(cards[1].text()).toContain('0')
    expect(w.findAll('[data-testid="dcr-row"]')).toHaveLength(2)
    expect(w.find('[data-testid="dcr-row"]').text()).toContain('SLH-01')
    expect(w.find('[data-testid="dcr-row"]').text()).toContain('Hồ sơ lưu hành')
    expect(w.find('[data-testid="dcr-total"]').text()).toContain('5')
  })

  it('không có dòng ⇒ trạng thái rỗng, nút xuất bị khoá', async () => {
    getDeviceClassRegister.mockResolvedValue({ ...DATA, rows: [], totals: {}, total_assets: 0 })
    const w = await mountView()
    expect(w.find('[data-testid="dcr-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="dcr-export"]').attributes('disabled')).toBeDefined()
  })

  it('đổi bộ lọc loại + trạng thái rồi Xem ⇒ gửi đúng filters', async () => {
    const w = await mountView()
    await w.find('[data-testid="dcr-class"]').setValue('C')
    await w.find('[data-testid="dcr-status"]').setValue('Active')
    await w.find('form').trigger('submit')
    await flushPromises()
    expect(getDeviceClassRegister).toHaveBeenLastCalledWith(
      expect.objectContaining({ byt_device_class: 'C', lifecycle_status: 'Active' }))
  })

  it('xuất Excel ⇒ CSV có tiêu đề, dòng dữ liệu, tổng; ô bắt đầu bằng "=" bị vô hiệu công thức', async () => {
    const w = await mountView()
    await w.find('[data-testid="dcr-export"]').trigger('click')
    expect(saveBlob).toHaveBeenCalledTimes(1)
    const [blob, filename] = saveBlob.mock.calls[0] as [Blob, string]
    expect(filename).toBe('danh-muc-thiet-bi-theo-loai.csv')
    const text = await blob.text()
    expect(text).toContain('"Số lưu hành"')
    expect(text).toContain('"Máy thở X"')
    expect(text).toContain(`"'=Bàn khám"`)
    expect(text).toContain('"Tổng cộng"')
  })
})
