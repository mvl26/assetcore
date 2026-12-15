// Copyright (c) 2026, AssetCore Team
// IMM-11 P1-E2 — InspectionDetailView áp khuôn `DetailPageShell` (AC-UX-071/072):
// 4 trạng thái LOẠI TRỪ (loading / notfound / error / content), nút workflow chỉ ở content.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, routerPushSpy } from '@/test/vueRouterMock'
import { ApiError, ErrorCode } from '@/api/errors'

enableAutoUnmount(afterEach)

const getSpy = vi.fn()
vi.mock('@/api/imm11', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getInspection: (...a: unknown[]) => getSpy(...a),
}))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import InspectionDetailView from '@/views/inspection/InspectionDetailView.vue'

function detail(over: Record<string, unknown> = {}) {
  return {
    name: 'INSP-2026-00002', asset: 'AC-ASSET-2026-00009', asset_name: 'Máy thở B',
    regulation: 'TT05-D5-01', device_type_name: 'Máy thở', inspection_type: 'Định kỳ',
    workflow_state: 'Performed', docstatus: 0, result: 'Đạt', inspection_date: '2026-12-10',
    inspection_org: 'SUP-1', certificate_no: 'GCN-01', certificate_file: null, valid_until: '2027-12-10',
    legal_reference: 'TT 05/2022/TT-BYT Đ5', findings: [], can_cancel_submitted: false, can_edit: false,
    allowed_transitions: [{ action: 'Xác nhận', next_state: 'Verified' }],
    ...over,
  }
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1></div>' },
  FileUploadField: true, SmartSelect: true,
}
async function mountView() {
  const w = mount(InspectionDetailView, { props: { id: 'INSP-2026-00002' }, global: { stubs } })
  await flushPromises()
  return w
}
const shellState = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.find('[data-testid="detail-page-shell"]').attributes('data-state')
const actionButtons = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.findAll('[data-testid^="action-"]')
const reloadButton = (w: Awaited<ReturnType<typeof mountView>>) =>
  w.findAll('button').find((b) => b.text().includes('Thử lại'))

describe('InspectionDetailView — 4 trạng thái loại trừ', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    getSpy.mockReset()
  })

  it('a) ĐANG TẢI ⇒ khung xương, 0 nút thao tác', async () => {
    getSpy.mockReturnValue(new Promise(() => {}))
    const w = await mountView()
    expect(shellState(w)).toBe('loading')
    expect(actionButtons(w)).toHaveLength(0)
  })

  it('b) 404 ⇒ notfound, nút về danh sách', async () => {
    getSpy.mockRejectedValue(new ApiError('Không tìm thấy', ErrorCode.NOT_FOUND, 404))
    const w = await mountView()
    expect(w.find('[data-testid="detail-load-error"]').attributes('data-kind')).toBe('notfound')
    expect(actionButtons(w)).toHaveLength(0)
    const back = w.findAll('button').find((b) => b.text().includes('Về danh sách kiểm định'))
    await back!.trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith('/inspection')
  })

  it('c) lỗi mạng ⇒ «Thử lại» ⇒ lần 2 OK thì vào content', async () => {
    getSpy.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValue(detail())
    const w = await mountView()
    expect(shellState(w)).toBe('error')
    await reloadButton(w)!.trigger('click')
    await flushPromises()
    expect(getSpy).toHaveBeenCalledTimes(2)
    expect(shellState(w)).toBe('content')
  })

  it('d) CONTENT ⇒ nút đúng theo allowed_transitions', async () => {
    getSpy.mockResolvedValue(detail())
    const w = await mountView()
    expect(shellState(w)).toBe('content')
    expect(actionButtons(w).map((b) => b.text())).toEqual(['Xác nhận'])
  })

  it('e) đường dẫn giấy chứng nhận ngoài /files/ ⇒ không render link', async () => {
    getSpy.mockResolvedValue(detail({ certificate_file: 'javascript:alert(1)' }))
    const w = await mountView()
    expect(w.text()).not.toContain('Xem giấy chứng nhận')
  })

  it('f) đường dẫn /private/files/ hợp lệ ⇒ có link mở tab mới', async () => {
    getSpy.mockResolvedValue(detail({ certificate_file: '/private/files/gcn.pdf' }))
    const w = await mountView()
    const a = w.findAll('a').find((x) => x.text().includes('Xem giấy chứng nhận'))
    expect(a!.attributes('href')).toBe('/private/files/gcn.pdf')
  })
})
