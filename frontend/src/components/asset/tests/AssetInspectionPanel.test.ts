// #8 (P1-E2, QT6) — khối kiểm định pháp lý trên chi tiết tài sản: trạng thái, cảnh báo màu do
// server tính, lý do khoá, phiếu đang mở; thiết bị ngoài danh mục ⇒ ẩn; lỗi ⇒ Thử lại.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { AssetInspectionStatusInfo } from '@/api/imm11'

enableAutoUnmount(afterEach)

const getAssetInspectionStatus = vi.fn()
vi.mock('@/api/imm11', () => ({ getAssetInspectionStatus: (...a: unknown[]) => getAssetInspectionStatus(...a) }))

import AssetInspectionPanel from '@/components/asset/AssetInspectionPanel.vue'

const BASE: AssetInspectionStatusInfo = {
  asset: 'AC-1', requires_inspection: true, inspection_status: 'Chưa kiểm định',
  inspection_legal_deadline: '2027-12-31', deadline_type: 'Trước ngày cố định',
  legal_reference: 'TT 05/2022/TT-BYT Đ8', regulation: 'TT05-D5-01', device_type_name: 'Máy X-quang',
  last_inspection_date: null, next_inspection_due: null, purchase_date_basis: null,
  warning: 'yellow', is_locked: false, lock_reasons: [], open_inspection: null,
}
const stubs = { RouterLink: { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' } }

async function mountPanel() {
  const w = mount(AssetInspectionPanel, { props: { asset: 'AC-1' }, global: { stubs } })
  await flushPromises()
  return w
}

describe('AssetInspectionPanel', () => {
  beforeEach(() => { getAssetInspectionStatus.mockReset().mockResolvedValue(BASE) })

  it('thuộc danh mục: trạng thái, hạn pháp lý, cảnh báo vàng', async () => {
    const w = await mountPanel()
    expect(getAssetInspectionStatus).toHaveBeenCalledWith('AC-1')
    expect(w.find('[data-testid="asset-inspection-status"]').text()).toBe('Chưa kiểm định')
    expect(w.find('[data-testid="asset-inspection-deadline"]').text()).toContain('Trước ngày cố định')
    expect(w.find('[data-testid="asset-inspection-warning"]').text()).toContain('Sắp tới hạn')
    expect(w.text()).toContain('Máy X-quang')
  })

  it('đang bị khoá: cảnh báo đỏ + lý do khoá + link phiếu đang mở', async () => {
    getAssetInspectionStatus.mockResolvedValue({ ...BASE, inspection_status: 'Quá hạn', warning: 'red',
      is_locked: true, lock_reasons: ['Kiểm định (IMM-11): INSP-1 — quá hạn'], open_inspection: 'INSP-1' })
    const w = await mountPanel()
    const warn = w.find('[data-testid="asset-inspection-warning"]')
    expect(warn.text()).toContain('khoá sử dụng')
    expect(warn.text()).toContain('INSP-1 — quá hạn')
    expect(w.find('[data-testid="asset-inspection-open"]').attributes('data-to')).toContain('/inspection/INSP-1')
  })

  it('không thuộc danh mục ⇒ không hiện khối', async () => {
    getAssetInspectionStatus.mockResolvedValue({ ...BASE, requires_inspection: false, regulation: null,
      inspection_status: 'Không áp dụng', warning: null })
    const w = await mountPanel()
    expect(w.find('[data-testid="asset-inspection-panel"]').exists()).toBe(false)
  })

  it('lỗi ⇒ thông báo + Thử lại tải lại', async () => {
    getAssetInspectionStatus.mockRejectedValueOnce(new Error('Mất kết nối'))
    const w = await mountPanel()
    expect(w.find('[data-testid="asset-inspection-error"]').text()).toContain('Mất kết nối')
    await w.find('[data-testid="asset-inspection-error"] button').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="asset-inspection-panel"]').exists()).toBe(true)
  })
})
