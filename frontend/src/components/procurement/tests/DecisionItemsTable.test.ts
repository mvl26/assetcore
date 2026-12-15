// DecisionItemsTable — bảng dòng hàng hoá TT 57/2025 (BR-03-TT57) trên Quyết định mua sắm.
// Mount thật (jsdom + @vue/test-utils): chế độ đọc/sửa, lọc loại tài liệu theo nhóm,
// payload phát ra KHÔNG mang khoá render nội bộ.
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import DecisionItemsTable from '@/components/procurement/DecisionItemsTable.vue'
import type { ProcurementItem } from '@/types/imm03'

const ROW: ProcurementItem = {
  name: 'row-1', item_description: 'Máy thở', quantity: 2, contract_model: 'Mua đứt',
  tt57_group: 'Nhóm 1', standard_evidence_type: 'Chứng nhận hợp chuẩn',
  technical_standards: 'ISO 80601-2-12', group_justification: 'FDA phê duyệt',
}

function optionValues(select: HTMLSelectElement): string[] {
  return Array.from(select.options).map(o => o.value).filter(Boolean)
}

describe('DecisionItemsTable', () => {
  it('chỉ đọc: hiện bảng, không có nút thêm/lưu', () => {
    const w = mount(DecisionItemsTable, { props: { items: [ROW], editable: false } })
    expect(w.text()).toContain('Máy thở')
    expect(w.text()).toContain('Nhóm 1')
    expect(w.find('[data-testid="item-add"]').exists()).toBe(false)
    expect(w.find('[data-testid="items-save"]').exists()).toBe(false)
  })

  it('rỗng: hiện trạng thái trống có hướng dẫn khi sửa được', () => {
    const w = mount(DecisionItemsTable, { props: { items: [], editable: true } })
    expect(w.get('[data-testid="items-empty"]').text()).toContain('Thêm dòng hàng hoá')
  })

  it('thêm dòng → lưu phát payload sạch (không có _key)', async () => {
    const w = mount(DecisionItemsTable, { props: { items: [ROW], editable: true } })
    await w.get('[data-testid="item-add"]').trigger('click')
    expect(w.findAll('[data-testid="item-row"]')).toHaveLength(2)
    await w.get('form').trigger('submit')
    const rows = w.emitted('save')![0][0] as ProcurementItem[]
    expect(rows).toHaveLength(2)
    expect(rows[0]).toEqual(ROW)
    expect(rows[1]).not.toHaveProperty('_key')
    expect(rows[1].item_description).toBe('')
  })

  it('loại tài liệu chứng minh lọc theo nhóm (khớp BE _TT57_EVIDENCE_BY_GROUP)', async () => {
    const w = mount(DecisionItemsTable, { props: { items: [ROW], editable: true } })
    const evidence = w.get('[data-testid="item-evidence"]').element as HTMLSelectElement
    expect(optionValues(evidence)).toEqual(['Chứng nhận hợp chuẩn'])
    await w.get('[data-testid="item-group"]').setValue('Nhóm 5')
    expect(optionValues(evidence)).toEqual([
      'Chứng nhận hợp chuẩn', 'Kết quả đánh giá sự phù hợp', 'Tài liệu của chủ sở hữu',
    ])
  })

  it('đổi nhóm làm tài liệu cũ không còn hợp lệ → xoá lựa chọn cũ', async () => {
    const w = mount(DecisionItemsTable, {
      props: { items: [{ ...ROW, tt57_group: 'Nhóm 5', standard_evidence_type: 'Tài liệu của chủ sở hữu' }], editable: true },
    })
    await w.get('[data-testid="item-group"]').setValue('Nhóm 2')
    await w.get('form').trigger('submit')
    const rows = w.emitted('save')![0][0] as ProcurementItem[]
    expect(rows[0].standard_evidence_type).toBe('')
  })

  it('"Không phân nhóm": khoá ô tài liệu chứng minh', async () => {
    const w = mount(DecisionItemsTable, { props: { items: [ROW], editable: true } })
    await w.get('[data-testid="item-group"]').setValue('Không phân nhóm')
    expect((w.get('[data-testid="item-evidence"]').element as HTMLSelectElement).disabled).toBe(true)
  })

  it('xoá dòng có aria-label theo số dòng', async () => {
    const w = mount(DecisionItemsTable, { props: { items: [ROW], editable: true } })
    await w.get('[aria-label="Xoá dòng 1"]').trigger('click')
    expect(w.findAll('[data-testid="item-row"]')).toHaveLength(0)
  })
})
