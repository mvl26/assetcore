// IMM-11 P1-E2 — lập kế hoạch kiểm định (I-03) + báo thiết bị không thuộc danh mục (I-07).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, setRouteQuery, routerPushSpy } from '@/test/vueRouterMock'

enableAutoUnmount(afterEach)

const createSpy = vi.fn()
const statusSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  createInspection: (...a: unknown[]) => createSpy(...a),
  getAssetInspectionStatus: (...a: unknown[]) => statusSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionCreateView from '@/views/inspection/InspectionCreateView.vue'

const STATUS = {
  asset: 'AC-ASSET-1', requires_inspection: true, inspection_status: 'Chưa kiểm định',
  inspection_legal_deadline: '2028-01-01', deadline_type: 'Trước ngày cố định',
  legal_reference: 'TT 05/2022/TT-BYT Đ8', regulation: 'TT05-D5-01', device_type_name: 'Máy thở',
  last_inspection_date: null, next_inspection_due: null, purchase_date_basis: '2026-03-01',
  warning: 'yellow', is_locked: false, lock_reasons: [], open_inspection: null,
}

async function mountView() {
  const w = mount(InspectionCreateView, { global: { stubs: { PageHeader: true, SmartSelect: true } } })
  await flushPromises()
  return w
}

describe('InspectionCreateView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    createSpy.mockReset().mockResolvedValue({ name: 'INSP-2026-00010', duplicated: false })
    statusSpy.mockReset().mockResolvedValue(STATUS)
  })

  it('mở từ tài sản (?asset=) ⇒ hiện trạng thái + mốc pháp lý, lập phiếu rồi sang chi tiết', async () => {
    setRouteQuery({ asset: 'AC-ASSET-1' })
    const w = await mountView()
    expect(w.find('[data-testid="asset-status"]').text()).toContain('TT 05/2022/TT-BYT Đ8')
    await w.find('[data-testid="btn-submit"]').trigger('click')
    await flushPromises()
    expect(createSpy).toHaveBeenCalledWith(expect.objectContaining({ asset: 'AC-ASSET-1', inspection_type: 'Định kỳ' }))
    expect(routerPushSpy()).toHaveBeenCalledWith('/inspection/INSP-2026-00010')
  })

  it('thiết bị không thuộc danh mục ⇒ khoá nút lập phiếu', async () => {
    setRouteQuery({ asset: 'AC-ASSET-2' })
    statusSpy.mockResolvedValue({ ...STATUS, requires_inspection: false, inspection_status: 'Không áp dụng' })
    const w = await mountView()
    expect(w.find('[data-testid="not-applicable"]').exists()).toBe(true)
    expect(w.find('[data-testid="btn-submit"]').attributes('disabled')).toBeDefined()
  })

  it('Sau sửa chữa thiếu phiếu sửa ⇒ báo cạnh ô, không gọi server', async () => {
    setRouteQuery({ asset: 'AC-ASSET-1' })
    const w = await mountView()
    await w.find('#type').setValue('Sau sửa chữa')
    await w.find('[data-testid="btn-submit"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="err-linked_repair"]').exists()).toBe(true)
    expect(createSpy).not.toHaveBeenCalled()
  })
})
