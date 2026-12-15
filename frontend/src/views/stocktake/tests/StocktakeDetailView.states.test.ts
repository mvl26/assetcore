// P1-E3 (IMM-05) — /stocktakes/:id: 4 trạng thái LOẠI TRỪ qua DetailPageShell (docs/ui-ux/03
// §13.6) + nút workflow theo `allowed_transitions` / cờ `can_*` + `close_blocker` chặn «Đóng phiên»
// + tab chênh lệch gọi S-05 với `discrepancy_only` và chỉ hiện «Xử lý» khi server cho phép.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { StocktakeDoc, StocktakeLine } from '@/types/imm05'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  current: null as StocktakeDoc | null,
  lastApiError: null as ApiError | null,
  saving: false,
  lines: [] as StocktakeLine[],
  linesTotal: 0,
  linesLoading: false,
  linesError: null as string | null,
  fetchOne: vi.fn(), refreshOne: vi.fn(), fetchLines: vi.fn(), transition: vi.fn(), update: vi.fn(),
  resolveLine: vi.fn(), approveAdjustment: vi.fn(), markMissing: vi.fn(), fetchMinutes: vi.fn(),
  exportDiscrepancies: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import StocktakeDetailView from '@/views/stocktake/StocktakeDetailView.vue'

const DOC: StocktakeDoc = {
  name: 'STK-2026-0001', title: 'Kiểm kê định kỳ 2026', stocktake_type: 'Định kỳ năm',
  reference_date: '2026-12-31', start_date: null, end_date: null, decision_no: 'QĐ-12', decision_file: null,
  minutes_file: null, notes: null, workflow_state: 'Reconciling', status: 'Reconciling', docstatus: 0,
  scope_departments: [{ department: 'DEP-1', department_name: 'Khoa Hồi sức' }], scope_categories: [],
  committee: [{ user: 'a@x.vn', full_name: 'Nguyễn Văn A', committee_role: 'Chủ tịch hội đồng' }],
  book_count: 10, checked_count: 8, found_count: 7, missing_count: 1, surplus_count: 1, mislocated_count: 1,
  wrong_condition_count: 0, unchecked_count: 2, location_rate: 70,
  progress_by_department: [{ department: 'DEP-1', department_name: 'Khoa Hồi sức', total: 10, checked: 8, found: 7, missing: 1 }],
  allowed_transitions: [{ action: 'Mở lại quét', next_state: 'In Progress' }, { action: 'Đóng phiên', next_state: 'Closed' }],
  can_edit: 0, can_scan: 1, can_resolve: 1, can_mark_missing: 1, can_upload_minutes: 1, can_approve_adjustment: 0,
  close_blocker: { code: 'IMM05-STK-UNCHECKED-REMAIN', title: 'Còn thiết bị chưa kiểm', message: 'Còn 2 thiết bị chưa kiểm.' },
}

const LINE = {
  name: 'L-1', stocktake: 'STK-2026-0001', asset: 'AC-1', asset_code: 'TB-001', asset_name: 'Máy thở',
  is_third_party: 0, book_department: 'DEP-1', book_department_name: 'Khoa Hồi sức', book_location: null,
  actual_department: 'DEP-2', actual_department_name: 'Khoa Nội', actual_location: null, actual_condition: 'Tốt',
  scan_status: 'Có', discrepancy_type: 'Sai vị trí', condition_mismatch: 0, scan_count: 1, scanned_by: null,
  scanned_at: null, photo: null, surplus_description: null, surplus_serial: null, resolution: null,
  resolution_ref_doctype: null, resolution_ref: null, resolution_note: null, accounting_approved: 0,
  book_value: 100000000, book_accumulated_wear: 0, book_residual_value: 50000000,
  allowed_resolutions: ['Cập nhật vị trí'],
} as StocktakeLine

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  SmartSelect: true, FileUploadField: true, BaseModal: true, StocktakeResolveDialog: true, StocktakeMinutesDialog: true,
  RouterLink: { props: ['to'], template: '<a><slot /></a>' },
}

function fail(err: ApiError) {
  return async () => {
    fakeStore.current = null
    fakeStore.lastApiError = err
    return null
  }
}
async function mountView() {
  const w = mount(StocktakeDetailView, { props: { id: 'STK-2026-0001' }, global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="detail-page-shell"]').attributes('data-state')
const btn = (w: ReturnType<typeof mount>, label: string) => w.findAll('button').find(b => b.text().trim() === label)

describe('/stocktakes/:id — 4 trạng thái loại trừ + nút do server lái', () => {
  beforeEach(() => {
    fakeStore.current = null
    fakeStore.lastApiError = null
    fakeStore.lines = []
    fakeStore.linesError = null
    fakeStore.fetchLines.mockReset().mockImplementation(async () => { fakeStore.lines = [LINE]; fakeStore.linesTotal = 1 })
    fakeStore.fetchOne.mockReset().mockImplementation(async () => {
      fakeStore.current = { ...DOC }
      return fakeStore.current
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 nút workflow', async () => {
    fakeStore.fetchOne.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(btn(w, 'Đóng phiên')).toBeUndefined()
  })

  it('(b1) 404 ⇒ lỗi, KHÔNG nút thao tác', async () => {
    fakeStore.fetchOne.mockImplementation(fail(new ApiError('Không tìm thấy', { code: ErrorCode.NOT_FOUND, httpStatus: 404 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="detail-load-error"]').exists()).toBe(true)
    expect(btn(w, 'Mở lại quét')).toBeUndefined()
  })

  it('(b2) lỗi khác ⇒ «Thử lại» nạp lại thật rồi về nội dung', async () => {
    fakeStore.fetchOne.mockImplementationOnce(fail(new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    await w.findAll('button').find(b => b.text().includes('Thử lại'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchOne).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) nội dung: tiêu đề, nhãn tiếng Việt, nút theo allowed_transitions, «Đóng phiên» bị chặn kèm lý do', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.find('h1').text()).toContain('Kiểm kê định kỳ 2026')
    expect(w.text()).toContain('Đang đối chiếu')
    expect(w.text()).not.toContain('Reconciling')
    expect(btn(w, 'Mở lại quét')).toBeTruthy()
    const close = btn(w, 'Đóng phiên')!
    expect(close.attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="stk-close-blocker"]').text()).toContain('Còn 2 thiết bị chưa kiểm.')
    expect(w.text()).toContain('Quét thiết bị')                      // can_scan = 1
  })

  it('(c2) không còn close_blocker ⇒ «Đóng phiên» bấm được; can_scan = 0 ⇒ ẩn nút quét', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, close_blocker: null, can_scan: 0 }
      return fakeStore.current
    })
    const w = await mountView()
    expect(btn(w, 'Đóng phiên')!.attributes('disabled')).toBeUndefined()
    expect(w.find('[data-testid="stk-close-blocker"]').exists()).toBe(false)
    expect(w.text()).not.toContain('Quét thiết bị')
  })

  it('(d) tab Chênh lệch ⇒ S-05 với discrepancy_only, nút «Xử lý» theo allowed_resolutions', async () => {
    const w = await mountView()
    const tabBtn = w.findAll('[role="tab"]').find(t => t.text().includes('Chênh lệch'))!
    await tabBtn.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchLines).toHaveBeenLastCalledWith('STK-2026-0001', { discrepancy_only: 1 }, 1, 50)
    expect(w.text()).toContain('Sai vị trí')
    expect(btn(w, 'Xử lý')).toBeTruthy()
    expect(btn(w, 'Chuyển chưa kiểm thành không tìm thấy')).toBeTruthy()   // can_mark_missing = 1
    expect(btn(w, 'Duyệt điều chỉnh')).toBeUndefined()                      // can_approve_adjustment = 0
  })

  it('(d2) can_resolve = 0 ⇒ KHÔNG có nút «Xử lý» dù dòng có hướng hợp lệ', async () => {
    fakeStore.fetchOne.mockImplementation(async () => {
      fakeStore.current = { ...DOC, can_resolve: 0, can_mark_missing: 0 }
      return fakeStore.current
    })
    const w = await mountView()
    await w.findAll('[role="tab"]').find(t => t.text().includes('Chênh lệch'))!.trigger('click')
    await flushPromises()
    expect(btn(w, 'Xử lý')).toBeUndefined()
    expect(btn(w, 'Chuyển chưa kiểm thành không tìm thấy')).toBeUndefined()
  })
})
