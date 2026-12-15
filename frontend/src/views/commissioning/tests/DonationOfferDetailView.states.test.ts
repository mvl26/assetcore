// P1-E7 (IMM-04) — /donations/:id: 4 trạng thái LOẠI TRỪ qua DetailPageShell
// (docs/ui-ux/03 §13.6) + nút workflow CHỈ theo `allowed_actions` của server (nút có
// `blocked_reason` xám + lý do), chấm tiêu chí theo `can_answer`, câu REG-01 khoá chỉ đọc,
// tab phiếu nghiệm thu liên kết sang /commissioning/:id.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { DonationOfferDoc } from '@/types/donation'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  current: null as DonationOfferDoc | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchOne: vi.fn(),
  update: vi.fn(), transition: vi.fn(), cancel: vi.fn(), answer: vi.fn(), print: vi.fn(),
  preview: vi.fn(),
})
vi.mock('@/stores/donation', () => ({ useDonationStore: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import DonationOfferDetailView from '@/views/commissioning/DonationOfferDetailView.vue'

const BASE: DonationOfferDoc = {
  name: 'DON-2026-0003', docstatus: 0, workflow_state: 'Committee Review',
  donor_name: 'Tổ chức X', donor_type: 'Tổ chức nước ngoài', donor_country: 'Nhật Bản',
  donation_form: 'Viện trợ không hoàn lại', receiving_department: 'DEP-0007',
  receiving_department_name: 'Khoa Hồi sức',
  items: [{ name: 'it1', idx: 1, device_model: 'MDL-1', device_model_name: 'Monitor ABC-100', qty: 2,
    condition: 'Mới', registration_no: '', import_permit_no: '', declared_unit_value: 65000000,
    norm_status: 'Trong định mức' }],
  assessment_score: 82, critical_fail: 1,
  assessment: [
    { name: 'c1', idx: 1, criterion_group: 'Pháp lý lưu hành', question: 'Có số lưu hành hoặc GPNK tại VN',
      is_critical: 1, answer: 'Không đạt', locked: 1, template_item: 'REG-01' },
    { name: 'c2', idx: 2, criterion_group: 'Nhu cầu và phù hợp với kế hoạch', question: 'Phù hợp kế hoạch',
      is_critical: 0, answer: '', locked: 0 },
  ],
  failed_criteria: [{ idx: 1, question: 'Có số lưu hành hoặc GPNK tại VN', is_critical: 1, criterion_group: 'Pháp lý lưu hành' }],
  commissionings: [],
  allowed_actions: [
    { action: 'return_assessment', label: 'Trả lại đánh giá', to_state: 'Technical Assessment', blocked_reason: null },
    { action: 'decline', label: 'Từ chối tiếp nhận', to_state: 'Declined', blocked_reason: null },
    { action: 'submit_decision', label: 'Trình quyết định', to_state: 'Pending Decision',
      blocked_reason: 'Có tiêu chí bắt buộc không đạt — chỉ được Từ chối hoặc Chấp nhận có điều kiện' },
  ],
  can_edit: 1, can_answer: 0, editable_fields: ['committee_conclusion'],
  allocation_preview: { units: [], total: 0, error: null }, days_in_state: 4,
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  SmartSelect: true, FileUploadField: true, DateInput: true, CurrencyInput: true,
  BaseModal: { props: ['title'], template: '<div data-testid="modal"><slot /><slot name="footer" /></div>' },
  StatusBadge: { props: ['state'], template: '<span>{{ state }}</span>' },
  RouterLink: { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' },
}

function fail(err: ApiError) {
  return async () => {
    fakeStore.current = null
    fakeStore.lastApiError = err
    return null
  }
}
function serve(doc: DonationOfferDoc) {
  fakeStore.fetchOne.mockImplementation(async () => {
    fakeStore.current = doc
    return doc
  })
}
async function mountView() {
  const w = mount(DonationOfferDetailView, { props: { id: 'DON-2026-0003' }, global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="detail-page-shell"]').attributes('data-state')
const btn = (w: ReturnType<typeof mount>, label: string) => w.findAll('button').find(b => b.text().trim() === label)
async function openTab(w: ReturnType<typeof mount>, label: string) {
  const t = w.findAll('[role="tab"], button').find(b => b.text().includes(label))
  await t!.trigger('click')
  await flushPromises()
}

describe('/donations/:id — 4 trạng thái loại trừ', () => {
  beforeEach(() => {
    fakeStore.current = null
    fakeStore.lastApiError = null
    fakeStore.fetchOne.mockReset()
    serve({ ...BASE })
  })

  it('(a) đang tải ⇒ khung xương, 0 nút hành động', async () => {
    fakeStore.fetchOne.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.find('[data-testid="donation-actions"]').exists()).toBe(false)
  })

  it('(b1) 404 ⇒ lỗi, KHÔNG nút thao tác', async () => {
    fakeStore.fetchOne.mockImplementation(fail(new ApiError('Không tìm thấy', { code: ErrorCode.NOT_FOUND, httpStatus: 404 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="detail-load-error"]').exists()).toBe(true)
    expect(btn(w, 'Từ chối tiếp nhận')).toBeUndefined()
  })

  it('(b2) 403 ⇒ lỗi', async () => {
    fakeStore.fetchOne.mockImplementation(fail(new ApiError('Không đủ quyền', { code: ErrorCode.FORBIDDEN, httpStatus: 403 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
  })

  it('(b3) lỗi khác ⇒ «Thử lại» nạp lại thật rồi về nội dung', async () => {
    fakeStore.fetchOne.mockImplementationOnce(fail(new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    await w.findAll('button').find(b => b.text().includes('Thử lại'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchOne).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) nội dung: nhãn trạng thái tiếng Việt, tên khoa (không mã), dòng thiếu số lưu hành bị đánh dấu', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.find('h1').text()).toContain('DON-2026-0003')
    expect(w.find('[data-testid="donation-state"]').text()).toBe('Hội đồng xem xét')
    expect(w.text()).not.toContain('Committee Review')
    const info = w.find('[data-testid="donation-info-tab"]')
    expect(info.text()).toContain('Khoa Hồi sức')
    expect(info.text()).not.toContain('DEP-0007')
    expect(info.text()).toContain('Monitor ABC-100')
    expect(info.text()).toContain('Thiếu cả hai số')
  })
})

describe('/donations/:id — hành động theo allowed_actions của server (GATE-8)', () => {
  beforeEach(() => {
    fakeStore.current = null
    fakeStore.fetchOne.mockReset()
    serve({ ...BASE })
  })

  it('nút = đúng danh sách server; nút có blocked_reason bị vô hiệu + hiện lý do', async () => {
    const w = await mountView()
    const bar = w.find('[data-testid="donation-actions"]')
    const labels = bar.findAll('button').map(b => b.text().trim())
    expect(labels).toEqual(expect.arrayContaining(['Trả lại đánh giá', 'Từ chối tiếp nhận', 'Trình quyết định']))
    expect(labels).not.toContain('Quyết định tiếp nhận')
    expect(btn(w, 'Trình quyết định')!.attributes('disabled')).toBeDefined()
    expect(btn(w, 'Từ chối tiếp nhận')!.attributes('disabled')).toBeUndefined()
    expect(w.find('[data-testid="donation-blocked-reasons"]').text()).toContain('Có tiêu chí bắt buộc không đạt')
    // In phiếu đánh giá: sau bước ghi nhận; thư từ chối chỉ khi Declined.
    expect(btn(w, 'In phiếu đánh giá')).toBeDefined()
    expect(btn(w, 'In thư từ chối')).toBeUndefined()
  })

  it('allowed_actions rỗng (chỉ đọc) ⇒ 0 nút workflow, không nút sửa', async () => {
    serve({ ...BASE, allowed_actions: [], can_edit: 0, editable_fields: [] })
    const w = await mountView()
    expect(w.find('[data-testid="donation-actions"]').findAll('button').map(b => b.text().trim()))
      .toEqual(['In phiếu đánh giá'])
    expect(btn(w, 'Sửa thông tin và thiết bị')).toBeUndefined()
  })

  it('Received + editable_fields có items ⇒ hiện «Sửa thông tin và thiết bị»; không in phiếu đánh giá', async () => {
    serve({ ...BASE, workflow_state: 'Received', editable_fields: ['donor_name', 'items'], allowed_actions: [] })
    const w = await mountView()
    expect(btn(w, 'Sửa thông tin và thiết bị')).toBeDefined()
    expect(btn(w, 'In phiếu đánh giá')).toBeUndefined()
  })

  it('bấm hành động không bị chặn ⇒ mở hộp thoại thu thập giá trị', async () => {
    const w = await mountView()
    await btn(w, 'Từ chối tiếp nhận')!.trigger('click')
    await flushPromises()
    expect(w.findComponent({ name: 'DonationActionDialog' }).exists()).toBe(true)
  })
})

describe('/donations/:id — chấm tiêu chí theo can_answer', () => {
  beforeEach(() => {
    fakeStore.current = null
    fakeStore.fetchOne.mockReset()
  })

  it('can_answer = 1 ⇒ có ô chọn; câu REG-01 khoá chỉ đọc; câu bắt buộc không có «Không áp dụng»', async () => {
    serve({ ...BASE, workflow_state: 'Technical Assessment', can_answer: 1,
      assessment: [...BASE.assessment, { name: 'c3', idx: 3, criterion_group: 'Pháp lý lưu hành',
        question: 'Có tài liệu tiếng Việt', is_critical: 1, answer: '', locked: 0 }] })
    const w = await mountView()
    await openTab(w, 'Đánh giá')
    expect(w.find('[data-testid="donation-criterion-locked"]').exists()).toBe(true)
    const locked = w.find('[data-testid="donation-criterion-1"]')
    expect(locked.findAll('input[type="radio"]')).toHaveLength(0)
    const optional = w.find('[data-testid="donation-criterion-2"]')
    expect(optional.findAll('input[type="radio"]')).toHaveLength(3)
    const critical = w.find('[data-testid="donation-criterion-3"]')
    expect(critical.findAll('input[type="radio"]')).toHaveLength(2)
    expect(critical.text()).not.toContain('Không áp dụng')
    expect(w.find('[data-testid="donation-critical-fail"]').exists()).toBe(true)
  })

  it('can_answer = 0 ⇒ chỉ đọc, không nút lưu chấm', async () => {
    serve({ ...BASE })
    const w = await mountView()
    await openTab(w, 'Đánh giá')
    expect(w.findAll('input[type="radio"]')).toHaveLength(0)
    expect(w.findAll('button').some(b => b.text().includes('Lưu kết quả chấm'))).toBe(false)
  })

  it('chọn đáp án rồi lưu ⇒ gửi đúng {row, answer} cho câu đã đổi', async () => {
    serve({ ...BASE, workflow_state: 'Technical Assessment', can_answer: 1 })
    fakeStore.answer.mockReset().mockResolvedValue({ ...BASE })
    const w = await mountView()
    await openTab(w, 'Đánh giá')
    const radio = w.find('[data-testid="donation-criterion-2"]').findAll('input[type="radio"]')[0]
    await radio.setValue(true)
    await w.findAll('button').find(b => b.text().includes('Lưu kết quả chấm'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.answer).toHaveBeenCalledWith('DON-2026-0003',
      [expect.objectContaining({ row: 'c2', answer: 'Đạt' })])
  })
})

describe('/donations/:id — phiếu nghiệm thu sinh ra', () => {
  it('liên kết sang CommissioningDetail + tiến độ đã kết thúc', async () => {
    fakeStore.fetchOne.mockReset()
    serve({ ...BASE, workflow_state: 'Received in Hospital', docstatus: 1, allowed_actions: [],
      commissioning_count: 2, commissioning_closed_count: 1,
      commissionings: [
        { name: 'IMM04-26-00011', workflow_state: 'Clinical Release', docstatus: 1, final_asset: 'AC-ASSET-0091',
          donation_unit_index: 1, donation_item_row: 'it1' },
        { name: 'IMM04-26-00012', workflow_state: 'Draft', docstatus: 0, donation_unit_index: 2, donation_item_row: 'it1' },
      ] })
    const w = await mountView()
    await openTab(w, 'Phiếu nghiệm thu')
    const tabEl = w.find('[data-testid="donation-commissionings-tab"]')
    expect(tabEl.text()).toContain('Đã kết thúc 1/2 phiếu')
    expect(tabEl.text()).toContain('Monitor ABC-100')
    const link = tabEl.findAll('a').find(a => a.text() === 'IMM04-26-00011')!
    expect(JSON.parse(link.attributes('data-to') as string)).toEqual({ name: 'CommissioningDetail', params: { id: 'IMM04-26-00011' } })
    expect(tabEl.text()).toContain('Chưa nghiệm thu')
  })
})

describe('/donations/:id — in phiếu: iframe sandbox, KHÔNG document.write (phòng thủ XSS)', () => {
  it('bấm «In phiếu đánh giá» ⇒ HTML vào iframe sandbox không có allow-scripts; không mở cửa sổ mới', async () => {
    fakeStore.fetchOne.mockReset()
    serve({ ...BASE })
    fakeStore.print.mockReset().mockResolvedValue({ title: 'Phiếu đánh giá — DON-2026-0003',
      html: '<h2>PHIẾU</h2><script>window.__pwned = 1</script>' })
    const open = vi.spyOn(window, 'open')
    const w = await mountView()
    await btn(w, 'In phiếu đánh giá')!.trigger('click')
    await flushPromises()
    expect(fakeStore.print).toHaveBeenCalledWith('DON-2026-0003', 'assessment_sheet')
    const frame = w.find('[data-testid="donation-print-frame"]')
    expect(frame.exists()).toBe(true)
    const sandbox = frame.attributes('sandbox') as string
    expect(sandbox).toBeDefined()
    expect(sandbox.split(/\s+/)).not.toContain('allow-scripts')
    expect(frame.attributes('srcdoc')).toContain('<h2>PHIẾU</h2>')
    expect(open).not.toHaveBeenCalled()
    expect((window as unknown as { __pwned?: number }).__pwned).toBeUndefined()
    expect(btn(w, 'In')).toBeDefined()
    open.mockRestore()
  })
})
