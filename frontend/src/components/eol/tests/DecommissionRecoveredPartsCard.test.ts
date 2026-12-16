// TDD (FE) — P1-E4 BR-14-16: phụ tùng thu hồi + phiếu nhập kho trên hồ sơ xử lý tài sản.
//
// Khoá: dòng có phiếu ⇒ liên kết mở phiếu kho; nút lập phiếu chỉ khi BE trả can_create = 1;
// kho lấy từ BE, một kho thì chọn sẵn; lập xong phát created; lỗi hiện trong hộp thoại.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'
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

const listPartsReceiptWarehouses = vi.fn()
const createPartsReceipt = vi.fn()
const updateDecommission = vi.fn()
vi.mock('@/api/imm14', () => ({
  listPartsReceiptWarehouses: (...a: unknown[]) => listPartsReceiptWarehouses(...a),
  createPartsReceipt: (...a: unknown[]) => createPartsReceipt(...a),
  updateDecommission: (...a: unknown[]) => updateDecommission(...a),
}))

import DecommissionRecoveredPartsCard from '@/components/eol/DecommissionRecoveredPartsCard.vue'

const PARTS = [
  { name: 'r1', spare_part: 'SP-1', part_description: 'Bo nguồn', qty: 2, handling: 'Nhập kho dùng tiếp', stock_entry_ref: 'SM-0009' },
  { name: 'r2', spare_part: 'SP-2', part_description: 'Quạt', qty: 1, handling: 'Nhập kho dùng tiếp', stock_entry_ref: null },
]

function mountCard(receipt = { pending: 1, can_create: 1 }) {
  return mount(DecommissionRecoveredPartsCard, {
    props: { name: 'DECOM-1', parts: PARTS, receipt },
    global: { stubs: { RouterLink: RouterLinkStub, teleport: true, Transition: false } },
  })
}

beforeEach(() => {
  lastError.value = null
  listPartsReceiptWarehouses.mockReset().mockResolvedValue([
    { name: 'WH-1', label: 'Kho khoa A', department: 'A' },
    { name: 'WH-2', label: 'Kho vật tư A', department: 'A' },
  ])
  createPartsReceipt.mockReset().mockResolvedValue({ stock_movement: 'SM-0010' })
})

describe('DecommissionRecoveredPartsCard', () => {
  it('a) dòng có phiếu ⇒ liên kết mở phiếu kho; dòng chưa có ⇒ —', () => {
    const w = mountCard()
    const links = w.findAllComponents(RouterLinkStub)
    expect(links).toHaveLength(1)
    expect(links[0].props('to')).toEqual({ name: 'StockMovementDetail', params: { name: 'SM-0009' } })
    expect(w.findAll('[data-testid="decom-part-row"]')[1].text()).toContain('—')
  })

  it('b) can_create = 0 ⇒ không có nút lập phiếu', () => {
    const w = mountCard({ pending: 1, can_create: 0 })
    expect(w.find('[data-testid="decom-parts-receipt-create"]').exists()).toBe(false)
  })

  it('c) chọn kho rồi lập ⇒ gọi BE với kho đã chọn, phát created', async () => {
    const w = mountCard()
    await w.find('[data-testid="decom-parts-receipt-create"]').trigger('click')
    await flushPromises()
    expect(listPartsReceiptWarehouses).toHaveBeenCalledWith('DECOM-1')
    expect(w.find('[data-testid="decom-parts-receipt-submit"]').attributes('disabled')).toBeDefined()
    await w.find('[data-testid="decom-parts-receipt-warehouse"]').setValue('WH-2')
    await flushPromises()
    const submit = w.find('[data-testid="decom-parts-receipt-submit"]')
    expect(submit.attributes('disabled')).toBeUndefined()
    await submit.trigger('click')
    await flushPromises()
    expect(createPartsReceipt).toHaveBeenCalledWith('DECOM-1', 'WH-2')
    expect(w.emitted('created')?.[0]).toEqual(['SM-0010'])
  })

  it('d) một kho ⇒ chọn sẵn; lỗi BE hiện trong hộp thoại', async () => {
    listPartsReceiptWarehouses.mockResolvedValue([{ name: 'WH-1', label: 'Kho khoa A', department: 'A' }])
    createPartsReceipt.mockRejectedValue({ message: 'Kho nhận không hợp lệ.' })
    const w = mountCard()
    await w.find('[data-testid="decom-parts-receipt-create"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="decom-parts-receipt-submit"]').trigger('click')
    await flushPromises()
    expect(createPartsReceipt).toHaveBeenCalledWith('DECOM-1', 'WH-1')
    expect(w.emitted('created')).toBeUndefined()
    expect(w.text()).toContain('Kho nhận không hợp lệ.')
  })
})

describe('DecommissionRecoveredPartsCard — nhập phụ tùng thu hồi', () => {
  const META = { condition: ['Dùng được', 'Cần sửa'], handling: ['Nhập kho dùng tiếp', 'Bán theo Đ13'] }
  const stubs = { RouterLink: RouterLinkStub, teleport: true, Transition: false, LinkSearch: true, CurrencyInput: true }

  beforeEach(() => { updateDecommission.mockReset().mockResolvedValue({ name: 'DECOM-1' }) })

  it('e) chưa có phụ tùng + can_edit ⇒ thẻ vẫn hiện, có nút «Nhập phụ tùng»', () => {
    const w = mount(DecommissionRecoveredPartsCard, {
      props: { name: 'DECOM-1', parts: [], canEdit: 1, partMeta: META }, global: { stubs },
    })
    expect(w.find('[data-testid="decom-parts-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="decom-parts-edit"]').text()).toBe('Nhập phụ tùng')
  })

  it('f) không có quyền sửa + chưa có phụ tùng ⇒ không hiện thẻ', () => {
    const w = mount(DecommissionRecoveredPartsCard, {
      props: { name: 'DECOM-1', parts: [], canEdit: 0 }, global: { stubs },
    })
    expect(w.find('[data-testid="decom-recovered-parts"]').exists()).toBe(false)
  })

  it('g) nhập dòng mô tả + số lượng ⇒ lưu qua update_decommission, phát saved', async () => {
    const w = mount(DecommissionRecoveredPartsCard, {
      props: { name: 'DECOM-1', parts: [], canEdit: 1, partMeta: META }, global: { stubs },
    })
    await w.find('[data-testid="decom-parts-edit"]').trigger('click')
    await w.find('[data-testid="decom-parts-desc"]').setValue('Bo nguồn còn tốt')
    await w.find('[data-testid="decom-parts-qty"]').setValue('2')
    await w.find('[data-testid="decom-parts-handling"]').setValue('Bán theo Đ13')
    await w.find('[data-testid="decom-parts-save"]').trigger('click')
    await flushPromises()
    expect(updateDecommission).toHaveBeenCalledWith('DECOM-1', {
      recovered_parts: [{
        spare_part: null, part_description: 'Bo nguồn còn tốt', qty: 2, condition: 'Dùng được',
        estimated_value: null, handling: 'Bán theo Đ13',
      }],
    })
    expect(w.emitted('saved')).toHaveLength(1)
  })

  it('h) dòng thiếu mã lẫn mô tả ⇒ không gọi BE, báo lỗi', async () => {
    const w = mount(DecommissionRecoveredPartsCard, {
      props: { name: 'DECOM-1', parts: [], canEdit: 1, partMeta: META }, global: { stubs },
    })
    await w.find('[data-testid="decom-parts-edit"]').trigger('click')
    await w.find('[data-testid="decom-parts-save"]').trigger('click')
    await flushPromises()
    expect(updateDecommission).not.toHaveBeenCalled()
    expect(w.text()).toContain('Chọn mã phụ tùng hoặc nhập mô tả.')
  })

  it('i) đã có dòng lập phiếu nhập kho ⇒ khoá sửa (tránh mất liên kết phiếu)', () => {
    const w = mount(DecommissionRecoveredPartsCard, {
      props: { name: 'DECOM-1', parts: PARTS, canEdit: 1, partMeta: META }, global: { stubs },
    })
    expect(w.find('[data-testid="decom-parts-edit"]').exists()).toBe(false)
  })
})
