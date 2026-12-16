// P1-E3 (IMM-05 §P1-E3.2) — QrResolveView (/a/:token) khi máy đang quét kiểm kê:
//   • có `ac_active_stocktake` + phiên còn mở quét (can_scan = 1) ⇒ chuyển StocktakeScan kèm ?code
//   • phiên đã đóng / không đọc được ⇒ xoá khoá, giữ luồng tra cứu thiết bị (AssetScanInfo)
//   • không có khoá ⇒ không gọi API kiểm kê
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const routeParams = ref<Record<string, string>>({ token: '' })
const replaceSpy = vi.fn().mockResolvedValue(undefined)
vi.mock('vue-router', () => ({
  useRouter: () => ({ replace: replaceSpy }),
  useRoute: () => ({ get params() { return routeParams.value } }),
}))

const resolveQrTokenSpy = vi.fn()
vi.mock('@/api/imm00', () => ({ resolveQrToken: (t: string) => resolveQrTokenSpy(t) }))
const getStocktakeSpy = vi.fn()
vi.mock('@/api/imm05', () => ({ getStocktake: (id: string) => getStocktakeSpy(id) }))

import QrResolveView from '@/views/system/QrResolveView.vue'

describe('QrResolveView — chuyển nhãn QR sang màn quét kiểm kê đang mở', () => {
  beforeEach(() => {
    localStorage.clear()
    replaceSpy.mockClear()
    resolveQrTokenSpy.mockReset().mockResolvedValue({ name: 'AC-ASSET-0001' })
    getStocktakeSpy.mockReset()
    routeParams.value = { token: 'tok_abc123' }
  })

  it('phiên còn mở quét ⇒ replace StocktakeScan kèm code, KHÔNG tra cứu thiết bị', async () => {
    localStorage.setItem('ac_active_stocktake', 'STK-2026-0001')
    getStocktakeSpy.mockResolvedValue({ name: 'STK-2026-0001', can_scan: 1 })
    mount(QrResolveView)
    await flushPromises()
    expect(getStocktakeSpy).toHaveBeenCalledWith('STK-2026-0001')
    expect(replaceSpy).toHaveBeenCalledWith({
      name: 'StocktakeScan', params: { id: 'STK-2026-0001' }, query: { code: 'tok_abc123' },
    })
    expect(resolveQrTokenSpy).not.toHaveBeenCalled()
  })

  it('phiên đã đóng (can_scan = 0) ⇒ xoá khoá, về luồng AssetScanInfo cũ', async () => {
    localStorage.setItem('ac_active_stocktake', 'STK-2026-0001')
    getStocktakeSpy.mockResolvedValue({ name: 'STK-2026-0001', can_scan: 0 })
    mount(QrResolveView)
    await flushPromises()
    expect(localStorage.getItem('ac_active_stocktake')).toBeNull()
    expect(replaceSpy).toHaveBeenCalledWith({ name: 'AssetScanInfo', params: { id: 'AC-ASSET-0001' } })
  })

  it('không đọc được phiên (lỗi quyền / mạng) ⇒ xoá khoá, về luồng cũ', async () => {
    localStorage.setItem('ac_active_stocktake', 'STK-2026-0001')
    getStocktakeSpy.mockRejectedValue(new Error('403'))
    mount(QrResolveView)
    await flushPromises()
    expect(localStorage.getItem('ac_active_stocktake')).toBeNull()
    expect(replaceSpy).toHaveBeenCalledWith({ name: 'AssetScanInfo', params: { id: 'AC-ASSET-0001' } })
  })

  it('không có khoá ⇒ KHÔNG gọi API kiểm kê', async () => {
    mount(QrResolveView)
    await flushPromises()
    expect(getStocktakeSpy).not.toHaveBeenCalled()
    expect(replaceSpy).toHaveBeenCalledWith({ name: 'AssetScanInfo', params: { id: 'AC-ASSET-0001' } })
  })
})
