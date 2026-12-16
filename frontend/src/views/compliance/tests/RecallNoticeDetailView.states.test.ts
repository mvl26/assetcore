// IMM-10 P1-E8 — chi tiết thông báo thu hồi: nút từ allowed_actions, nhãn "Cần kiểm tra tay",
// đối chiếu thiết bị, bằng chứng "Không áp dụng", khoá tay (BR-10-24), lỗi server hiện ra.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { setActivePinia, createPinia } from 'pinia'
import { resetRouteMock, routerPushSpy } from '@/test/vueRouterMock'
import { ApiError, ErrorCode } from '@/api/errors'

enableAutoUnmount(afterEach)

const getSpy = vi.fn()
const transitionSpy = vi.fn()
const matchSpy = vi.fn()
const blockSpy = vi.fn()
const confirmSpy = vi.fn()
const reportSpy = vi.fn()
const printSpy = vi.fn()
vi.mock('@/api/imm10', async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  getRecallNotice: (...a: unknown[]) => getSpy(...a),
  transitionRecallNotice: (...a: unknown[]) => transitionSpy(...a),
  runRecallMatch: (...a: unknown[]) => matchSpy(...a),
  blockRecallAction: (...a: unknown[]) => blockSpy(...a),
  getRecallResultReport: (...a: unknown[]) => reportSpy(...a),
  getRecallPrint: (...a: unknown[]) => printSpy(...a),
}))
vi.mock('@/composables/useModal', () => ({ useModal: () => ({ confirm: confirmSpy }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import RecallNoticeDetailView from '@/views/compliance/RecallNoticeDetailView.vue'

function row(over: Record<string, unknown> = {}) {
  return {
    name: 'RAA-2026-00001', recall_notice: 'RCL-2026-00001', asset: 'AC-ASSET-2026-00012',
    asset_name: 'Bơm truyền dịch', match_basis: 'Serial', department: 'D1', department_name: 'Hồi sức',
    location: null, action_status: 'Chờ xử lý', is_blocked: 0, action_taken: null, performed_by: null,
    performed_on: null, evidence: null, linked_repair: null, linked_transfer: null,
    patient_impact_reported: 0, incident_report: null, action_deadline: '2027-01-15',
    deadline_status: 'Trong hạn', closed_on: null, is_open: true, needs_manual_check: false, ...over,
  }
}

function detail(over: Record<string, unknown> = {}) {
  return {
    name: 'RCL-2026-00001', title: 'Thu hồi bơm truyền dịch X', workflow_state: 'Under Review',
    status: 'Draft', source: 'Chủ sở hữu số lưu hành', notice_type: 'Thu hồi',
    required_action: 'Kiểm tra và báo cáo', byt_decision_no: '123/QĐ-BYT', byt_decision_file: null,
    reference_no: 'FSCA-1', published_date: '2026-12-01', action_deadline: '2027-01-15',
    report_due_date: null, report_file: null, device_model: 'MDL-1', match_run_on: '2026-12-02',
    matched_count: 2, closed_count: 0, not_applicable_evidence: null, not_applicable_file: null,
    affected_models: [{ device_model: 'MDL-1', udi_di: '0123', model_name: 'Bơm X' }],
    unmatched_serials: ['SN-404'], serial_count: 3,
    actions: [row(), row({ name: 'RAA-2026-00002', asset: 'AC-ASSET-2026-00031',
      match_basis: 'Model (chưa đủ dữ liệu xác định)', needs_manual_check: true })],
    counts: {}, can_edit: true, can_match: true, can_add_action: true, can_block: false,
    auto_block: false, report_required: false,
    allowed_actions: [
      { action: 'activate', label: 'Kích hoạt', next_state: 'Active' },
      { action: 'not_applicable', label: 'Không áp dụng', next_state: 'Not Applicable' },
    ],
    ...over,
  }
}

const stubs = { PageHeader: true, FileUploadField: true, SmartSelect: true, RecallActionEditor: true }

async function mountView() {
  const w = mount(RecallNoticeDetailView, { props: { id: 'RCL-2026-00001' }, global: { stubs } })
  await flushPromises()
  return w
}

describe('RecallNoticeDetailView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    getSpy.mockReset().mockResolvedValue(detail())
    transitionSpy.mockReset().mockResolvedValue(detail({ workflow_state: 'Active', allowed_actions: [] }))
    matchSpy.mockReset().mockResolvedValue({ matched: 2, created: 0, skipped: 2, removed: 0, unmatched_serials: [], matched_count: 2 })
    blockSpy.mockReset().mockResolvedValue(row({ is_blocked: 1 }))
    confirmSpy.mockReset().mockResolvedValue(true)
  })

  it('nút workflow lấy đúng từ allowed_actions + nhãn trạng thái tiếng Việt', async () => {
    const w = await mountView()
    const btns = w.find('[data-testid="workflow-actions"]').findAll('button').map((b) => b.text())
    expect(btns).toEqual(expect.arrayContaining(['Kích hoạt', 'Không áp dụng', 'Đối chiếu lại', 'Sửa']))
    expect(w.find('[data-testid="state-badge"]').text()).toBe('Chờ duyệt phạm vi')
  })

  it('dòng khớp theo model hiện nhãn "Cần kiểm tra tay" (BR-10-10)', async () => {
    const w = await mountView()
    expect(w.findAll('[data-testid="manual-check"]')).toHaveLength(1)
  })

  it('Kích hoạt ⇒ hỏi xác nhận rồi gọi transition activate', async () => {
    const w = await mountView()
    await w.find('[data-testid="action-activate"]').trigger('click')
    await flushPromises()
    expect(confirmSpy).toHaveBeenCalled()
    expect(transitionSpy).toHaveBeenCalledWith('RCL-2026-00001', 'activate', {})
  })

  it('Không áp dụng ⇒ mở ô căn cứ, gửi kèm bằng chứng', async () => {
    const w = await mountView()
    await w.find('[data-testid="action-not_applicable"]').trigger('click')
    await w.find('#na-ev').setValue('Thiết bị của viện không thuộc lô bị ảnh hưởng')
    await w.find('[data-testid="btn-pending-ok"]').trigger('click')
    await flushPromises()
    expect(transitionSpy).toHaveBeenCalledWith('RCL-2026-00001', 'not_applicable',
      expect.objectContaining({ not_applicable_evidence: 'Thiết bị của viện không thuộc lô bị ảnh hưởng' }))
  })

  it('lỗi nghiệp vụ từ server hiện ra (vd còn thiết bị mở khi đóng)', async () => {
    transitionSpy.mockRejectedValue(new ApiError('Còn 2 thiết bị chưa xử lý xong', { code: 'BUSINESS_RULE' }))
    const w = await mountView()
    await w.find('[data-testid="action-activate"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="form-error"]').text()).toContain('Còn 2 thiết bị')
  })

  it('đối chiếu thiết bị gọi run_recall_match rồi nạp lại', async () => {
    const w = await mountView()
    await w.find('[data-testid="btn-match"]').trigger('click')
    await flushPromises()
    expect(matchSpy).toHaveBeenCalledWith('RCL-2026-00001')
    expect(getSpy).toHaveBeenCalledTimes(2)
  })

  it('khoá tay chỉ hiện khi can_block; bắt nhập lý do', async () => {
    getSpy.mockResolvedValue(detail({ workflow_state: 'Active', can_block: true }))
    const w = await mountView()
    await w.findAll('[data-testid="btn-block"]')[0].trigger('click')
    await w.find('[data-testid="btn-block-ok"]').trigger('click')
    expect(blockSpy).not.toHaveBeenCalled()
    await w.find('[data-testid="block-box"] input').setValue('Nghi lỗi cảm biến áp lực')
    await w.find('[data-testid="btn-block-ok"]').trigger('click')
    await flushPromises()
    expect(blockSpy).toHaveBeenCalledWith('RAA-2026-00001', 'Nghi lỗi cảm biến áp lực')
  })

  it('tab serial không tìm thấy liệt kê serial', async () => {
    const w = await mountView()
    await w.find('[data-testid="tab-unmatched"]').trigger('click')
    expect(w.find('[data-testid="unmatched"]').text()).toContain('SN-404')
  })
})

describe('RecallNoticeDetailView — 4 trạng thái loại trừ (DetailPageShell, AC-UX-071/072)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    resetRouteMock()
    getSpy.mockReset()
  })

  it('a) ĐANG TẢI ⇒ khung xương, chưa có nút thao tác', async () => {
    getSpy.mockReturnValue(new Promise(() => {}))
    const w = await mountView()
    expect(w.attributes('data-state')).toBe('loading')
    expect(w.find('[data-testid="workflow-actions"]').exists()).toBe(false)
  })

  it('b) 404 ⇒ notfound, nút về danh sách thu hồi', async () => {
    getSpy.mockRejectedValue(new ApiError('Không tìm thấy', ErrorCode.NOT_FOUND, 404))
    const w = await mountView()
    expect(w.find('[data-testid="detail-load-error"]').attributes('data-kind')).toBe('notfound')
    expect(w.find('[data-testid="workflow-actions"]').exists()).toBe(false)
    const back = w.findAll('button').find((b) => b.text().includes('Về danh sách thu hồi'))
    await back!.trigger('click')
    expect(routerPushSpy()).toHaveBeenCalledWith('/recalls')
  })

  it('c) lỗi mạng ⇒ «Thử lại» ⇒ lần 2 OK thì vào content', async () => {
    getSpy.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValue(detail())
    const w = await mountView()
    expect(w.find('[data-testid="detail-load-error"]').attributes('data-kind')).toBe('unknown')
    const retry = w.findAll('button').find((b) => b.text().includes('Thử lại'))
    await retry!.trigger('click')
    await flushPromises()
    expect(getSpy).toHaveBeenCalledTimes(2)
    expect(w.attributes('data-state')).toBe('content')
  })

  it('d) CONTENT ⇒ có huy hiệu trạng thái và nút theo allowed_actions', async () => {
    getSpy.mockResolvedValue(detail())
    const w = await mountView()
    expect(w.attributes('data-state')).toBe('content')
    expect(w.find('[data-testid="state-badge"]').exists()).toBe(true)
    expect(w.find('[data-testid="workflow-actions"]').exists()).toBe(true)
  })

  it('#19: tab báo cáo — In báo cáo kết quả / bản gửi khoa gọi get_recall_print đúng mã mẫu', async () => {
    reportSpy.mockReset().mockResolvedValue({
      summary: { affected: 2, isolated: 0, fixing: 0, fixed: 0, returned: 0, not_affected: 0, pending: 2,
        on_time: 2, late: 0, avg_processing_days: null },
      by_department: [{ department: 'D1', department_name: 'Hồi sức', total: 2, open: 2, closed: 0 }],
      rows: [], serial_count: 0, unmatched_serials: [],
    })
    printSpy.mockReset().mockResolvedValue({
      html: '<p>x</p>', columns: [], rows: [], filename: 'f',
      template: { name: 'T', report_code: 'RECALL_RESULT', report_name: 'BC', form_no: '', version: '2026.1', legal_reference: '' },
    })
    getSpy.mockResolvedValue(detail())
    const w = await mountView()
    await w.find('[data-testid="tab-report"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="recall-print-result"]').trigger('click')
    await flushPromises()
    expect(printSpy).toHaveBeenLastCalledWith('RCL-2026-00001', 'RECALL_RESULT', '')
    w.findComponent({ name: 'ReportPrintModal' }).vm.$emit('close')
    await flushPromises()
    await w.get('[data-testid="recall-print-dept-D1"]').trigger('click')
    await flushPromises()
    expect(printSpy).toHaveBeenLastCalledWith('RCL-2026-00001', 'RECALL_AFFECTED_BY_DEPT', 'D1')
  })
})

