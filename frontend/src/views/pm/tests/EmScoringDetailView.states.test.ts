// Copyright (c) 2026, AssetCore Team
// P1-E1 / NT-12 — EmScoringDetailView áp khuôn `DetailPageShell` (AC-UX-071/072).
//
// 4 trạng thái LOẠI TRỪ (loading / notfound / error / content) + nút workflow CHỈ
// theo `allowed_actions` server trả (GATE-8) và CHỈ ở trạng thái content (INV-UX4-5).
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'

const pushSpy = vi.fn()
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: 'EMS-2026-00001' } }),
  useRouter: () => ({ push: pushSpy, back: vi.fn() }),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => true }) }))

type Fixture = Record<string, unknown>
const getEmScoring = vi.fn<() => Promise<Fixture | null>>()
const approveEmScoring = vi.fn()
vi.mock('@/api/imm08', () => ({
  getEmScoring: () => getEmScoring(),
  submitEmScoring: vi.fn(),
  approveEmScoring: (...a: unknown[]) => approveEmScoring(...a),
  returnEmScoring: vi.fn(),
}))

import EmScoringDetailView from '@/views/pm/EmScoringDetailView.vue'

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot /><slot name="actions" /></div>' },
  BaseModal: { template: '<div><slot /><slot name="footer" /></div>' },
  RouterLink: { template: '<a><slot /></a>' },
}

function fixture(over: Fixture = {}): Fixture {
  return {
    name: 'EMS-2026-00001', device_model: 'IMM-MDL-0001', model_name: 'Máy thở demo',
    byt_device_class: 'C', function_score: '9', risk_score: '4', maintenance_score: '4',
    history_factor: '0', history_source: 'Nhập tay', em_number: 17, in_ipm_program: 1,
    suggested_ipm_months: 6, approved_ipm_months: 6, workflow_state: 'Pending Approval',
    allowed_actions: [{ action: 'Phê duyệt', next_state: 'Approved' }, { action: 'Trả lại', next_state: 'Draft' }],
    warnings: [], asset_count: 3, history: [],
    ...over,
  }
}

const mountView = () => mount(EmScoringDetailView, { global: { stubs } })
const ctaCount = (w: ReturnType<typeof mountView>) =>
  w.findAll('[data-testid="detail-actions"]').length + w.findAll('[data-testid^="em-action-"]').length
const reloadButton = (w: ReturnType<typeof mountView>) => w.findAll('button').find((b) => b.text().includes('Thử lại'))

beforeEach(() => {
  getEmScoring.mockReset()
  approveEmScoring.mockReset()
  pushSpy.mockClear()
})

describe('EmScoringDetailView — 4 trạng thái loại trừ', () => {
  it('a) ĐANG TẢI ⇒ khung xương, 0 panel thao tác', async () => {
    getEmScoring.mockReturnValue(new Promise(() => {}))
    const w = mountView()
    await flushPromises()
    expect(w.attributes('data-state')).toBe('loading')
    expect(ctaCount(w)).toBe(0)
  })

  it('b) 404 ⇒ notfound, tiêu đề vẫn hiện mã, nút về danh sách', async () => {
    getEmScoring.mockRejectedValue(new ApiError('Không tìm thấy', ErrorCode.NOT_FOUND, 404))
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="detail-load-error"]').attributes('data-kind')).toBe('notfound')
    expect(w.find('h1').text()).toContain('EMS-2026-00001')
    expect(ctaCount(w)).toBe(0)
    const back = w.findAll('button').find((b) => b.text().includes('Về danh sách chấm điểm EM'))
    await back!.trigger('click')
    expect(pushSpy).toHaveBeenCalledWith('/pm/em-scorings')
  })

  it('c) lỗi mạng ⇒ «Thử lại» ⇒ lần 2 OK thì vào content', async () => {
    getEmScoring.mockRejectedValueOnce(new Error('Network Error')).mockResolvedValue(fixture())
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="detail-load-error"]').attributes('data-kind')).toBe('unknown')
    await reloadButton(w)!.trigger('click')
    await flushPromises()
    expect(getEmScoring).toHaveBeenCalledTimes(2)
    expect(w.attributes('data-state')).toBe('content')
  })

  it('d) CONTENT ⇒ nút đúng theo allowed_actions, không có nút Gửi duyệt/Sửa', async () => {
    getEmScoring.mockResolvedValue(fixture())
    const w = mountView()
    await flushPromises()
    expect(w.attributes('data-state')).toBe('content')
    expect(w.find('[data-testid="em-number"]').text()).toBe('17')
    expect(w.find('[data-testid="em-action-approve"]').exists()).toBe(true)
    expect(w.find('[data-testid="em-action-return"]').exists()).toBe(true)
    expect(w.find('[data-testid="em-action-submit"]').exists()).toBe(false)
    expect(w.find('[data-testid="em-edit"]').exists()).toBe(false)
  })

  it('e) bản đã duyệt, không còn hành động ⇒ không render panel thao tác', async () => {
    getEmScoring.mockResolvedValue(fixture({ workflow_state: 'Approved', allowed_actions: [] }))
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="detail-actions"]').exists()).toBe(false)
  })

  it('f) cảnh báo BR-08-26 hiện nhưng không chặn nút Duyệt', async () => {
    getEmScoring.mockResolvedValue(fixture({
      em_number: 10, in_ipm_program: 0,
      warnings: [{ code: 'IMM08-EM-LOW-FOR-CLASS', title: 'Điểm EM thấp', message: 'Loại C mà EM < 12', severity: 'warning' }],
    }))
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="em-warning"]').text()).toContain('Loại C mà EM < 12')
    expect(w.find('[data-testid="em-action-approve"]').attributes('disabled')).toBeUndefined()
  })
})
