// P1-E5 (IMM-01) — /equipment-norms/:id: 4 trạng thái LOẠI TRỪ qua DetailPageShell
// (docs/ui-ux/03 §13.6) — tải / lỗi (404 · 403 · khác) + «Thử lại» nạp lại thật / nội dung,
// và màn tạo mới (/equipment-norms/new) vào thẳng nội dung, không gọi nạp bản ghi.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import type { EquipmentNormDoc } from '@/types/imm01'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  currentNorm: null as EquipmentNormDoc | null,
  lastApiError: null as ApiError | null,
  typeOptions: [] as unknown[],
  ensureTypeOptions: vi.fn(async () => []),
  typeName: (c: string) => c,
  fetchNorm: vi.fn(),
  saveNorm: vi.fn(),
  applyNormAction: vi.fn(),
})
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => fakeStore }))
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: () => true }) }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

import EquipmentNormDetailView from '@/views/needs/EquipmentNormDetailView.vue'

const DOC: EquipmentNormDoc = {
  name: 'NORM-2026-0001', decision_no: '15/QĐ-BV', valid_from: '2026-12-01', valid_to: '2029-11-30',
  workflow_state: 'Draft', docstatus: 0, lines: [], allowed_transitions: [],
  can_edit: true, can_publish_edit: false, overlaps: [],
}

const stubs = {
  PageHeader: { props: ['title'], template: '<h1>{{ title }}</h1>' },
  SmartSelect: true, FileUploadField: true, DateInput: true, CurrencyInput: true, BaseModal: true,
}

function fail(err: ApiError) {
  return async () => {
    fakeStore.currentNorm = null
    fakeStore.lastApiError = err
    return null
  }
}
async function mountView(props: Record<string, unknown> = { id: 'NORM-2026-0001' }) {
  const w = mount(EquipmentNormDetailView, { props, global: { stubs } })
  await flushPromises()
  return w
}
const state = (w: ReturnType<typeof mount>) => w.find('[data-testid="detail-page-shell"]').attributes('data-state')

describe('/equipment-norms/:id — 4 trạng thái loại trừ', () => {
  beforeEach(() => {
    fakeStore.currentNorm = null
    fakeStore.lastApiError = null
    fakeStore.fetchNorm.mockReset().mockImplementation(async () => {
      fakeStore.currentNorm = DOC
      return DOC
    })
  })

  it('(a) đang tải ⇒ khung xương, 0 form', async () => {
    fakeStore.fetchNorm.mockImplementation(() => new Promise(() => {}))
    const w = await mountView()
    expect(state(w)).toBe('loading')
    expect(w.find('[data-testid="detail-skeleton"]').exists()).toBe(true)
    expect(w.findAll('input')).toHaveLength(0)
  })

  it('(b1) 404 ⇒ lỗi kind notfound, KHÔNG panel thao tác', async () => {
    fakeStore.fetchNorm.mockImplementation(fail(new ApiError('Không tìm thấy', { code: ErrorCode.NOT_FOUND, httpStatus: 404 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="detail-load-error"]').exists()).toBe(true)
    expect(w.text()).toContain('quyết định định mức')
    expect(w.findAll('button').some(b => b.text() === 'Lưu')).toBe(false)
  })

  it('(b2) 403 ⇒ lỗi kind forbidden', async () => {
    fakeStore.fetchNorm.mockImplementation(fail(new ApiError('Không đủ quyền', { code: ErrorCode.FORBIDDEN, httpStatus: 403 })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    expect(w.find('[data-testid="detail-load-error"]').exists()).toBe(true)
  })

  it('(b3) lỗi khác ⇒ «Thử lại» nạp lại thật rồi về nội dung', async () => {
    fakeStore.fetchNorm
      .mockImplementationOnce(fail(new ApiError('Mất kết nối.', { code: ErrorCode.NETWORK_ERROR })))
    const w = await mountView()
    expect(state(w)).toBe('error')
    await w.findAll('button').find(b => b.text().includes('Thử lại'))!.trigger('click')
    await flushPromises()
    expect(fakeStore.fetchNorm).toHaveBeenCalledTimes(2)
    expect(state(w)).toBe('content')
  })

  it('(c) có bản ghi ⇒ nội dung + tiêu đề theo số quyết định', async () => {
    const w = await mountView()
    expect(state(w)).toBe('content')
    expect(w.find('h1').text()).toContain('15/QĐ-BV')
  })

  it('(d) tạo mới ⇒ vào thẳng nội dung, không gọi nạp bản ghi', async () => {
    const w = await mountView({})
    expect(state(w)).toBe('content')
    expect(fakeStore.fetchNorm).not.toHaveBeenCalled()
  })
})
