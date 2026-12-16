// TDD (FE) — P1-E4 BR-14-32: sửa gói thầu / hợp đồng liên quan (`contract_ref` Dynamic Link).
//
// Khoá: nút «Sửa» chỉ khi BE trả can_edit = 1; tìm theo loại chứng từ đã chọn; lưu gửi cặp
// (contract_ref_doctype, contract_ref) qua update_decommission; bỏ gắn gửi chuỗi rỗng; lỗi
// lưu hiện trong hộp thoại, không phát saved.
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

const searchContractRefs = vi.fn()
const updateDecommission = vi.fn()
vi.mock('@/api/imm14', () => ({
  searchContractRefs: (...a: unknown[]) => searchContractRefs(...a),
  updateDecommission: (...a: unknown[]) => updateDecommission(...a),
}))

import DecommissionContractRefCard from '@/components/eol/DecommissionContractRefCard.vue'

function mountCard(props: Record<string, unknown> = {}) {
  return mount(DecommissionContractRefCard, {
    props: { name: 'DECOM-1', canEdit: 1, ...props },
    global: { stubs: { teleport: true, Transition: false } },
  })
}

beforeEach(() => {
  lastError.value = null
  searchContractRefs.mockReset().mockResolvedValue([
    { value: 'PO-0001', label: 'PO-2026-01', description: 'NCC A · 01/12/2026' },
  ])
  updateDecommission.mockReset().mockResolvedValue({ name: 'DECOM-1' })
})

describe('DecommissionContractRefCard', () => {
  it('a) can_edit = 0 ⇒ không có nút Sửa; hiển thị chứng từ đang gắn', () => {
    const w = mountCard({ canEdit: 0, contractRefDoctype: 'IMM Procurement Decision', contractRef: 'PD-7' })
    expect(w.find('[data-testid="decom-contract-ref-edit"]').exists()).toBe(false)
    expect(w.find('[data-testid="decom-contract-ref-value"]').text()).toBe('Quyết định mua sắm PD-7')
  })

  it('b) chọn chứng từ rồi lưu ⇒ update_decommission với cặp Dynamic Link, phát saved', async () => {
    const w = mountCard()
    await w.find('[data-testid="decom-contract-ref-edit"]').trigger('click')
    await flushPromises()
    expect(searchContractRefs).toHaveBeenCalledWith('AC Purchase', '')
    await w.find('[data-testid="decom-contract-ref-options"] button').trigger('click')
    await w.find('[data-testid="decom-contract-ref-save"]').trigger('click')
    await flushPromises()
    expect(updateDecommission).toHaveBeenCalledWith('DECOM-1',
      { contract_ref_doctype: 'AC Purchase', contract_ref: 'PO-0001' })
    expect(w.emitted('saved')).toHaveLength(1)
  })

  it('c) đổi loại chứng từ ⇒ tìm lại theo loại mới', async () => {
    const w = mountCard()
    await w.find('[data-testid="decom-contract-ref-edit"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="decom-contract-ref-doctype"]').setValue('IMM Procurement Decision')
    await flushPromises()
    expect(searchContractRefs).toHaveBeenLastCalledWith('IMM Procurement Decision', '')
  })

  it('d) bỏ gắn gửi chuỗi rỗng; lỗi lưu hiện trong hộp thoại', async () => {
    updateDecommission.mockRejectedValue({ message: 'Không được sửa ở trạng thái này.' })
    const w = mountCard({ contractRefDoctype: 'AC Purchase', contractRef: 'PO-0001' })
    await w.find('[data-testid="decom-contract-ref-edit"]').trigger('click')
    await flushPromises()
    await w.find('[data-testid="decom-contract-ref-clear"]').trigger('click')
    await flushPromises()
    expect(updateDecommission).toHaveBeenCalledWith('DECOM-1',
      { contract_ref_doctype: '', contract_ref: '' })
    expect(w.emitted('saved')).toBeUndefined()
    expect(w.text()).toContain('Không được sửa ở trạng thái này.')
  })
})
