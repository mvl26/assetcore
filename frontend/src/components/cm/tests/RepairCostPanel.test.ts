import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

enableAutoUnmount(afterEach)
const h = vi.hoisted(() => ({ status: vi.fn(), ask: vi.fn(), decide: vi.fn() }))
vi.mock('@/api/finance', () => ({ getRepairCostStatus: h.status, requestRepairCost: h.ask, decideRepairCost: h.decide }))

import RepairCostPanel from '../RepairCostPanel.vue'

const REQ = {
  name: 'RC-1', repair: 'WO-1', asset: 'A', asset_name: 'Máy thở', amount: 9_000_000, reason: 'Thay bo nguồn', quotation: null,
  status: 'Chờ duyệt', requested_by_name: 'An', decided_by_name: '', decided_at: null, decision_note: null,
  creation: '2026-12-29 08:00:00', can_decide: 1, over_my_limit: 0,
}
const BASE = { enabled: 1, cost: 9_000_000, my_limit: 5_000_000, approved_amount: 0, needs_approval: 1, can_request: 1, requests: [] }
async function open() {
  const w = mount(RepairCostPanel, { props: { repair: 'WO-1' }, global: { stubs: { FileUploadField: true, RouterLink: true } } })
  await flushPromises()
  return w
}

describe('Duyệt chi trên phiếu sửa', () => {
  beforeEach(() => { setActivePinia(createPinia()); Object.values(h).forEach((f) => f.mockReset()) })

  it('chưa khai hạn mức hoặc không có quyền xem ⇒ không hiện', async () => {
    h.status.mockResolvedValue({ ...BASE, enabled: 0 })
    expect((await open()).find('section').exists()).toBe(false)
    h.status.mockRejectedValue(new Error('403'))
    expect((await open()).find('section').exists()).toBe(false)
  })

  it('vượt mức ⇒ nói phải duyệt trước, xin duyệt gửi đúng số tiền', async () => {
    h.status.mockResolvedValue(BASE)
    h.ask.mockResolvedValue({ name: 'RC-1' })
    const w = await open()
    expect(w.text()).toContain('Phải được duyệt chi trước khi hoàn thành phiếu')
    await w.findAll('button').find((b) => b.text() === 'Xin duyệt chi')!.trigger('click')
    await w.get('textarea').setValue('Thay bo nguồn')
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(h.ask).toHaveBeenCalledWith('WO-1', 9_000_000, 'Thay bo nguồn', '')
  })

  it('từ chối phải có ý kiến', async () => {
    h.status.mockResolvedValue({ ...BASE, requests: [REQ] })
    h.decide.mockResolvedValue({ name: 'RC-1', status: 'Từ chối' })
    const w = await open()
    const no = w.findAll('button').find((b) => b.text() === 'Từ chối')!
    expect(no.attributes('disabled')).toBeDefined()
    await w.get('input').setValue('Giá cao')
    await no.trigger('click')
    await flushPromises()
    expect(h.decide).toHaveBeenCalledWith('RC-1', 0, 'Giá cao')
  })
})
