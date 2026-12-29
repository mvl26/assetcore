import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { ApiError } from '@/api/errors'

const { push, route, meta, resolveToken, report, attach } = vi.hoisted(() => ({
  push: vi.fn(),
  route: { query: {} as Record<string, string> },
  meta: vi.fn(), resolveToken: vi.fn(), report: vi.fn(), attach: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push }) }))
vi.mock('@/api/imm00', () => ({ getAssetActionMeta: meta, resolveQrToken: resolveToken }))
vi.mock('@/api/imm12', () => ({ reportIncident: report, attachIncidentPhoto: attach }))
const { put, link } = vi.hoisted(() => ({ put: vi.fn(), link: vi.fn() }))
vi.mock('@/utils/offlineQueue', () => ({ listQueued: async () => [], putQueued: put, removeQueued: vi.fn() }))
vi.mock('@/api/dailyCheck', () => ({ linkCheckIncident: link }))

import QuickReport from '../QuickReport.vue'

async function open(query: Record<string, string> = { asset: 'AC-1', source: 'qr-scan' }) {
  route.query = query
  const w = mount(QuickReport, { attachTo: document.body, global: { stubs: { SmartSelect: true, AssetScanner: true } } })
  await flushPromises()
  return w
}
type W = Awaited<ReturnType<typeof open>>
const press = (w: W, text: string) => w.findAll('button').find((b) => b.text().startsWith(text))!.trigger('click')
async function pickPhoto(w: W) {
  const input = w.find('[data-testid="quick-photo"]')
  Object.defineProperty(input.element, 'files', { value: [new File(['x'], 'a.jpg', { type: 'image/jpeg' })], configurable: true })
  await input.trigger('change')
}

describe('QuickReport: báo hỏng trên điện thoại', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    localStorage.clear()
    setActivePinia(createPinia())
    vi.clearAllMocks()
    meta.mockResolvedValue({ name: 'AC-1', asset_name: 'Máy thở 01', location_name: 'Phòng 3', lifecycle_status: 'Active' })
    report.mockResolvedValue({ name: 'IR-1', status: 'Open', severity: 'High' })
    attach.mockResolvedValue({})
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
  })

  it('quét từ màn khác ⇒ vào thẳng bước mô tả với tên máy', async () => {
    const w = await open()
    expect(w.text()).toContain('Máy thở 01')
    expect(w.find('h1').text()).toBe('Máy bị sao?')
  })

  it('máy từ quét tem thì khoá, tự chọn thì đổi được', async () => {
    expect((await open()).text()).not.toContain('Đổi máy')
    expect((await open({ asset: 'AC-1' })).text()).toContain('Đổi máy')
  })

  it('chưa đủ ⇒ nêu đúng chỗ thiếu, không gửi, đưa tiêu điểm tới đó', async () => {
    const w = await open()
    expect(w.find('.action-bar').text()).toContain('máy bị sao, có ai bị ảnh hưởng không, mức cần gấp')
    await press(w, 'Gửi báo hỏng')
    expect(report).not.toHaveBeenCalled()
    expect(document.activeElement?.id).toBe('qr-symptoms')
  })

  it('đủ thông tin ⇒ gửi đúng trường báo cáo sự cố', async () => {
    const w = await open()
    await press(w, 'Không lên nguồn')
    await press(w, 'Không ai')
    await press(w, 'Gấp')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    expect(report).toHaveBeenCalledTimes(1)
    expect(report.mock.calls[0][0]).toMatchObject({
      asset: 'AC-1', incident_type: 'Failure', severity: 'High', description: 'Không lên nguồn',
      patient_affected: 0, clinical_impact: '', source: 'qr-scan',
    })
    expect(w.find('[data-testid="quick-report-done"]').text()).toContain('IR-1')
  })

  it('khẩn cấp và có người bệnh ⇒ bắt buộc nói lý do, ghi đúng trường', async () => {
    const w = await open()
    await press(w, 'Số đo sai')
    await press(w, 'Người bệnh')
    await press(w, 'Khẩn cấp')
    expect(w.find('.action-bar').text()).toContain('ảnh hưởng thế nào, lý do khẩn cấp')
    await w.find('#qr-affected-note').setValue('Tụt oxy')
    await w.find('#qr-urgency-note').setValue('Đang thở máy')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    expect(report.mock.calls[0][0]).toMatchObject({
      incident_type: 'Safety Event', severity: 'Critical', clinical_impact: 'Đang thở máy',
      patient_affected: 1, patient_impact_description: 'Tụt oxy',
    })
  })

  it('nhân viên bị ảnh hưởng ⇒ ghi vào mô tả, không tính là người bệnh', async () => {
    const w = await open()
    await press(w, 'Gãy, vỡ')
    await press(w, 'Nhân viên')
    await w.find('#qr-affected-note').setValue('Đứt tay')
    await press(w, 'Thường')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    expect(report.mock.calls[0][0]).toMatchObject({ patient_affected: 0, patient_impact_description: '' })
    expect(report.mock.calls[0][0].description).toContain('Nhân viên bị ảnh hưởng: Đứt tay')
  })

  it('gửi lỗi ⇒ giữ nguyên nội dung, gửi lại dùng cùng khoá chống trùng', async () => {
    report.mockRejectedValueOnce(new ApiError('Mất kết nối'))
    const w = await open()
    await press(w, 'Màn hình lỗi')
    await press(w, 'Không ai')
    await press(w, 'Thường')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    expect(w.find('[role="alert"]').text()).toContain('Mất kết nối')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    const [a, b] = report.mock.calls.map((c) => c[0].client_request_id)
    expect(a).toBeTruthy()
    expect(b).toBe(a)
  })

  it('ảnh lỗi ⇒ báo cáo vẫn tính đã gửi, gửi lại đúng ảnh đó', async () => {
    attach.mockRejectedValueOnce(new ApiError('Ảnh quá lớn'))
    const w = await open()
    await press(w, 'Màn hình lỗi')
    await pickPhoto(w)
    await press(w, 'Không ai')
    await press(w, 'Thường')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
    expect(w.text()).toContain('còn 1 ảnh chưa lên')
    await press(w, 'Gửi lại ảnh')
    await flushPromises()
    expect(report).toHaveBeenCalledTimes(1)
    expect(attach).toHaveBeenCalledTimes(2)
    expect(attach.mock.calls[1][2]).toBe(attach.mock.calls[0][2])
    expect(w.text()).not.toContain('chưa lên')
  })

  it('không mở được máy ⇒ báo lỗi ngay ở bước chọn máy', async () => {
    meta.mockRejectedValue(new ApiError('Không tìm thấy thiết bị'))
    const w = await open()
    expect(w.find('h1').text()).toBe('Máy nào bị hỏng?')
    expect(w.find('[role="alert"]').text()).toContain('Không tìm thấy thiết bị')
  })

  it('bản nháp của máy khác không dán sang máy đang báo', async () => {
    const first = await open({ asset: 'AC-1' })
    await press(first, 'Rò khí')
    await new Promise((r) => setTimeout(r, 900))
    first.unmount()
    meta.mockResolvedValue({ name: 'AC-2', asset_name: 'Bơm tiêm 02' })
    const w = await open({ asset: 'AC-2' })
    expect(w.text()).toContain('Bơm tiêm 02')
    expect(w.findAll('[aria-pressed="true"]')).toHaveLength(0)
  })

  async function fillAndSend(w: W) {
    await press(w, 'Không lên nguồn')
    await press(w, 'Không ai')
    await press(w, 'Gấp')
    await press(w, 'Gửi báo hỏng')
    await flushPromises()
  }

  it('mất mạng khi gửi ⇒ lưu trong máy, nói rõ phòng kỹ thuật chưa nhận được', async () => {
    report.mockRejectedValue(new ApiError('Mất kết nối', 'NETWORK_ERROR'))
    put.mockResolvedValue(undefined)
    const w = await open()
    await fillAndSend(w)
    expect(put).toHaveBeenCalledTimes(1)
    expect(put.mock.calls[0][0]).toMatchObject({ label: 'Máy thở 01', payload: { asset: 'AC-1' } })
    expect(put.mock.calls[0][0].id).toBe(put.mock.calls[0][0].payload.client_request_id)
    expect(w.text()).toContain('Phòng kỹ thuật chưa nhận được')
  })

  it('mất mạng mà máy không lưu được ⇒ ở lại màn gửi, báo chưa gửi được', async () => {
    report.mockRejectedValue(new ApiError('Mất kết nối', 'NETWORK_ERROR'))
    put.mockRejectedValue(new Error('đầy bộ nhớ'))
    const w = await open()
    await fillAndSend(w)
    expect(w.text()).toContain('Chưa gửi được.')
  })

  it('đến từ kiểm tra đầu ca ⇒ gắn số báo cáo vào phiếu kiểm tra', async () => {
    const w = await open({ asset: 'AC-1', daily_check: 'DC-1' })
    await fillAndSend(w)
    expect(link).toHaveBeenCalledWith('DC-1', 'IR-1')
  })
})
