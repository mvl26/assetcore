// #30 (IMM-08 QT4, BR-08-25/30/31) — xem trước chu kỳ PM đã resolve trên form PM:
// giá trị + nguồn, ứng viên, cảnh báo thiếu EM, ngoài IPM (skip), lỗi + thử lại, đổi thiết bị.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { PmIntervalPreview as Preview } from '@/api/imm08'

enableAutoUnmount(afterEach)

const getPmIntervalPreview = vi.fn()
vi.mock('@/api/imm08', () => ({ getPmIntervalPreview: (...a: unknown[]) => getPmIntervalPreview(...a) }))

import PmIntervalPreview from '@/components/pm/PmIntervalPreview.vue'

const BASE: Preview = {
  asset: 'AC-1', interval_days: 180, source: 'em', candidates: { em: 180, manufacturer: 365, category: 0 },
  em_missing: false, warning: '', skip: false, em_scoring: 'EM-0001',
}

describe('PmIntervalPreview', () => {
  beforeEach(() => { getPmIntervalPreview.mockReset().mockResolvedValue(BASE) })

  it('hiện chu kỳ + nguồn được chọn + ứng viên > 0', async () => {
    const w = mount(PmIntervalPreview, { props: { asset: 'AC-1' } })
    await flushPromises()
    expect(getPmIntervalPreview).toHaveBeenCalledWith('AC-1')
    expect(w.find('[data-testid="pm-interval-value"]').text()).toContain('180 ngày')
    expect(w.find('[data-testid="pm-interval-value"]').text()).toContain('Điểm EM đã duyệt')
    const cands = w.find('[data-testid="pm-interval-candidates"]').text()
    expect(cands).toContain('Khuyến cáo nhà sản xuất: 365 ngày')
    expect(cands).not.toContain('Danh mục tài sản')
  })

  it('chưa chấm điểm EM ⇒ vẫn có chu kỳ + cảnh báo của server', async () => {
    getPmIntervalPreview.mockResolvedValue({ ...BASE, source: 'manufacturer', interval_days: 365,
      candidates: { manufacturer: 365 }, em_missing: true, warning: 'Chưa chấm điểm EM cho model này.' })
    const w = mount(PmIntervalPreview, { props: { asset: 'AC-1' } })
    await flushPromises()
    expect(w.find('[data-testid="pm-interval-warning"]').text()).toContain('Chưa chấm điểm EM')
    expect(w.find('[data-testid="pm-interval-candidates"]').exists()).toBe(false)
  })

  it('ngoài chương trình IPM (skip) ⇒ báo không tạo lịch, không hiện chu kỳ', async () => {
    getPmIntervalPreview.mockResolvedValue({ ...BASE, skip: true, interval_days: null, warning: 'x' })
    const w = mount(PmIntervalPreview, { props: { asset: 'AC-1' } })
    await flushPromises()
    expect(w.find('[data-testid="pm-interval-skip"]').exists()).toBe(true)
    expect(w.find('[data-testid="pm-interval-value"]').exists()).toBe(false)
  })

  it('lỗi ⇒ thông báo + Thử lại; đổi thiết bị ⇒ gọi lại', async () => {
    getPmIntervalPreview.mockRejectedValueOnce(new Error('Không có quyền'))
    const w = mount(PmIntervalPreview, { props: { asset: 'AC-1' } })
    await flushPromises()
    expect(w.find('[role="alert"]').text()).toContain('Không có quyền')
    await w.find('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="pm-interval-value"]').exists()).toBe(true)
    await w.setProps({ asset: 'AC-2' })
    await flushPromises()
    expect(getPmIntervalPreview).toHaveBeenLastCalledWith('AC-2')
  })
})
