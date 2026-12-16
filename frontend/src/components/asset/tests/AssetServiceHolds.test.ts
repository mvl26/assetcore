// #30 (§10.1, BR-00-59) — khoá ngừng sử dụng trên màn chi tiết tài sản: khoá đang hiệu lực
// hiện nhãn lý do + nguồn do server trả; khoá đã gỡ vào lịch sử; không còn khoá ⇒ ghi rõ.
import { describe, it, expect, afterEach } from 'vitest'
import { mount, enableAutoUnmount } from '@vue/test-utils'
import AssetServiceHolds from '@/components/asset/AssetServiceHolds.vue'
import type { AssetServiceHold } from '@/types/imm00'

enableAutoUnmount(afterEach)

const ACTIVE: AssetServiceHold = {
  name: 'ASH-1', is_active: 1, source_doctype: 'IMM Asset Inspection', source_name: 'INSP-0001',
  source_label: 'Kiểm định (IMM-11)', reason_code: 'Inspection', reason_label: 'Kiểm định chưa đạt hoặc quá hạn',
  reason: 'Quá hạn kiểm định', placed_at: '2026-12-01 08:00:00', placed_by: 'qa@example.com',
}
const RELEASED: AssetServiceHold = {
  name: 'ASH-0', is_active: 0, source_doctype: 'Incident Report', source_name: 'INC-0009',
  source_label: 'Sự cố (IMM-12)', reason_code: 'Breakdown', reason_label: 'Sự cố, hỏng hóc',
  placed_at: '2026-11-01 08:00:00', released_at: '2026-11-03 10:00:00', released_by: 'tech@example.com',
  release_note: 'Tự gỡ: phiếu nguồn đã đóng',
}

describe('AssetServiceHolds', () => {
  it('khoá đang hiệu lực: nhãn lý do, nguồn, diễn giải', () => {
    const w = mount(AssetServiceHolds, { props: { holds: [ACTIVE, RELEASED] } })
    const rows = w.findAll('[data-testid="asset-hold-row"]')
    expect(rows).toHaveLength(1)
    expect(w.find('[data-testid="asset-hold-reason"]').text()).toBe('Kiểm định chưa đạt hoặc quá hạn')
    expect(rows[0].text()).toContain('Kiểm định (IMM-11)')
    expect(rows[0].text()).toContain('INSP-0001')
    expect(rows[0].text()).toContain('Quá hạn kiểm định')
    expect(w.text()).toContain('chỉ hoạt động lại khi mọi khoá')
  })

  it('khoá đã gỡ nằm trong lịch sử kèm ghi chú gỡ', () => {
    const w = mount(AssetServiceHolds, { props: { holds: [ACTIVE, RELEASED] } })
    const hist = w.find('[data-testid="asset-holds-history"]')
    expect(hist.text()).toContain('Lịch sử khoá đã gỡ (1)')
    expect(hist.find('[data-testid="asset-hold-released"]').text()).toContain('Tự gỡ: phiếu nguồn đã đóng')
  })

  it('chỉ còn lịch sử ⇒ báo không có khoá đang hiệu lực', () => {
    const w = mount(AssetServiceHolds, { props: { holds: [RELEASED] } })
    expect(w.find('[data-testid="asset-holds-none-active"]').exists()).toBe(true)
    expect(w.find('[data-testid="asset-holds-active"]').exists()).toBe(false)
  })
})
