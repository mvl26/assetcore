// TDD (FE) — P1-E4 #20: chuyển trạng thái hàng loạt theo số bộ hồ sơ (ADR-IMM14-E4-03).
//
// Khoá: chỉ hiện lựa chọn «áp dụng cho cả bộ» khi có ≥ 2 hồ sơ mở cùng `dossier_no` ở CÙNG
// trạng thái; bật ⇒ gửi `bulk_transition_decommissions` (không gọi transition từng hồ sơ);
// không bật ⇒ giữ đường transition 1 hồ sơ.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

const notifyShow = vi.fn()
vi.mock('@/composables/useNotify', () => ({
  useNotify: () => ({
    show: notifyShow, fromError: vi.fn(), fromOk: vi.fn(), confirm: vi.fn().mockResolvedValue(true),
  }),
}))

vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => await fn(), loading: ref(false), lastError: ref(null),
  }),
}))

type Rec = Record<string, unknown>
const currentRecord = ref<Rec | null>(null)
const peers = ref<Rec[]>([])
const transitionDecommission = vi.fn().mockResolvedValue({
  name: 'DECOM-1', workflow_state: 'Executing', docstatus: 1,
})
const bulkTransitionDecommissions = vi.fn().mockResolvedValue({
  dossier_no: 'BHS-01', count: 3, items: [],
})
const listDecommissions = vi.fn(async () => ({ data: peers.value, pagination: {} }))
vi.mock('@/api/imm14', () => ({
  getDecommission: async () => currentRecord.value,
  transitionDecommission: (...a: unknown[]) => transitionDecommission(...a),
  bulkTransitionDecommissions: (...a: unknown[]) => bulkTransitionDecommissions(...a),
  listDecommissions: (...a: unknown[]) => listDecommissions(...(a as [])),
  cancelDecommission: vi.fn(),
  getDossierPrint: vi.fn(),
}))

import DecommissionDetailView from '@/views/eol/DecommissionDetailView.vue'

const START = {
  action: 'start_execution', label: 'Bắt đầu thực hiện', to_state: 'Executing',
  required_fields: [], blocked_reason: null,
}

function record(over: Rec = {}): Rec {
  return {
    name: 'DECOM-1', asset: 'AC-1', asset_name_snapshot: 'Máy X quang', dossier_no: 'BHS-01',
    responsible: 'a@bv.test', responsible_name: 'Nguyễn Văn A', disposal_type: 'Thanh lý',
    procedure_type: 'Tài sản công (NĐ 186/2025)', decommission_reason: 'Hư hỏng nặng',
    workflow_state: 'Decided', docstatus: 1, allowed_actions: [START], field_meta: {},
    deadlines: { decision_due_date: null, execution_due_date: null, writeoff_due_date: null, overdue: [] },
    asset_holds: [], can_cancel: 0, ...over,
  }
}

async function mountDetail() {
  const w = mount(DecommissionDetailView, {
    props: { id: 'DECOM-1' },
    global: {
      stubs: {
        PageHeader: true, SkeletonLoader: true, RouterLink: true, Transition: false,
        teleport: true, FileUploadField: true, DateInput: true, ApproverSelect: true,
      },
    },
  })
  await flushPromises()
  return w
}

async function runAction(w: Awaited<ReturnType<typeof mountDetail>>) {
  await w.find('[data-testid="cta-action-start_execution"]').trigger('click')
  await flushPromises()
  await w.find('[data-testid="decom-action-submit"]').trigger('click')
  await flushPromises()
}

beforeEach(() => {
  currentRecord.value = record()
  peers.value = []
  transitionDecommission.mockClear()
  bulkTransitionDecommissions.mockClear()
  listDecommissions.mockClear()
  notifyShow.mockClear()
})

describe('DecommissionDetail — chuyển hàng loạt theo bộ hồ sơ', () => {
  it('a) chỉ 1 hồ sơ cùng trạng thái trong bộ ⇒ KHÔNG hiện lựa chọn hàng loạt', async () => {
    peers.value = [{ name: 'DECOM-1', workflow_state: 'Decided' },
      { name: 'DECOM-2', workflow_state: 'Executing' }]
    const w = await mountDetail()
    expect(listDecommissions).toHaveBeenCalledWith({ dossier_no: 'BHS-01' }, 1, 100)
    expect(w.find('[data-testid="decom-bulk-toggle"]').exists()).toBe(false)
  })

  it('b) không có số bộ hồ sơ ⇒ không gọi danh sách, không lựa chọn hàng loạt', async () => {
    currentRecord.value = record({ dossier_no: null })
    const w = await mountDetail()
    expect(listDecommissions).not.toHaveBeenCalled()
    expect(w.find('[data-testid="decom-bulk-toggle"]').exists()).toBe(false)
  })

  it('c) bật «áp dụng cho cả bộ» ⇒ gọi bulk với số bộ + mã action, không transition lẻ', async () => {
    peers.value = ['DECOM-1', 'DECOM-2', 'DECOM-3'].map((name) => ({ name, workflow_state: 'Decided' }))
    const w = await mountDetail()
    const toggle = w.find('[data-testid="decom-bulk-toggle"]')
    expect(toggle.text()).toContain('3 hồ sơ cùng bộ BHS-01')
    await toggle.find('input').setValue(true)
    await runAction(w)
    expect(bulkTransitionDecommissions).toHaveBeenCalledWith('BHS-01', 'start_execution', {})
    expect(transitionDecommission).not.toHaveBeenCalled()
    expect(notifyShow.mock.calls[0][0].ctx.entity).toContain('3 hồ sơ thuộc bộ BHS-01')
  })

  it('d) có bộ nhưng không bật ⇒ vẫn chuyển riêng hồ sơ đang xem', async () => {
    peers.value = ['DECOM-1', 'DECOM-2'].map((name) => ({ name, workflow_state: 'Decided' }))
    const w = await mountDetail()
    await runAction(w)
    expect(transitionDecommission).toHaveBeenCalledWith('DECOM-1', 'start_execution', {})
    expect(bulkTransitionDecommissions).not.toHaveBeenCalled()
  })
})
