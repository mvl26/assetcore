// TDD (FE) — P1-E4 IMM-14: nút thao tác 100% server-driven từ `allowed_actions`
// (GATE-8 / LL-FE-51) + hộp thoại dựng từ `field_meta` + nhãn 15 trạng thái VI.
//
// Khoá: KHÔNG suy nút từ workflow_state/docstatus; action có `blocked_reason` ⇒ nút
// vô hiệu + lý do hiển thị (LL-FE-47); gửi đúng mã action + giá trị bước lên BE;
// tên thiết bị/người KHÔNG rò mã/email.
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

const runSpy = vi.fn(async (fn: () => Promise<unknown>) => await fn())
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({ run: runSpy, loading: ref(false), lastError: ref(null) }),
}))

type Rec = Record<string, unknown>
const currentRecord = ref<Rec | null>(null)
const getDecommission = vi.fn(async () => currentRecord.value)
const transitionDecommission = vi.fn().mockResolvedValue({
  name: 'DECOM-2026-0007', workflow_state: 'Technical Assessment', docstatus: 0,
})
const getDossierPrint = vi.fn()
vi.mock('@/api/imm14', () => ({
  getDecommission: () => getDecommission(),
  transitionDecommission: (...a: unknown[]) => transitionDecommission(...a),
  cancelDecommission: vi.fn(),
  getDossierPrint: (...a: unknown[]) => getDossierPrint(...a),
}))

import DecommissionDetailView from '@/views/eol/DecommissionDetailView.vue'

const SEND = {
  action: 'send_assessment', label: 'Gửi đánh giá kỹ thuật', to_state: 'Technical Assessment',
  required_fields: ['disposal_type', 'decommission_reason'], blocked_reason: null,
}

function makeRecord(over: Rec = {}): Rec {
  return {
    name: 'DECOM-2026-0007', asset: 'AC-ASSET-2026-00407',
    asset_name: 'Máy thở Hamilton C6', asset_name_snapshot: 'Máy thở Hamilton C6',
    responsible: 'nva@benhvien.test', responsible_name: 'Nguyễn Văn A',
    disposal_type: 'Thanh lý', procedure_type: 'Tài sản công (NĐ 186/2025)',
    decommission_reason: 'Thiết bị hư hỏng nặng, chi phí sửa vượt ngưỡng.',
    patient_data_sanitized: 0, risk_classification_snapshot: 'Critical',
    workflow_state: 'Draft', docstatus: 0,
    allowed_actions: [SEND],
    field_meta: {
      disposal_type: { label: 'Hình thức xử lý', fieldtype: 'Select', options: ['Thanh lý', 'Bán'] },
      decommission_reason: { label: 'Lý do đề nghị', fieldtype: 'Small Text', options: '' },
    },
    deadlines: { decision_due_date: null, execution_due_date: null, writeoff_due_date: null, overdue: [] },
    asset_holds: [], can_cancel: 0,
    ...over,
  }
}

async function mountDetail() {
  const w = mount(DecommissionDetailView, {
    props: { id: 'DECOM-2026-0007' },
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

beforeEach(() => {
  currentRecord.value = null
  getDecommission.mockClear()
  transitionDecommission.mockClear()
  notifyShow.mockClear()
})

describe('DecommissionDetail — action server-driven (allowed_actions)', () => {
  it('render 1 nút/action với nhãn tiếng Việt của BE', async () => {
    currentRecord.value = makeRecord()
    const w = await mountDetail()
    const btn = w.find('[data-testid="cta-action-send_assessment"]')
    expect(btn.exists()).toBe(true)
    expect(btn.text()).toBe('Gửi đánh giá kỹ thuật')
  })

  it('allowed_actions rỗng ⇒ KHÔNG nút; có approve_blocked_reason ⇒ hint (no dead-control)', async () => {
    currentRecord.value = makeRecord({
      allowed_actions: [], approve_blocked_reason: 'Bạn không có quyền ghi quyết định.',
    })
    const w = await mountDetail()
    expect(w.findAll('[data-testid^="cta-action-"]')).toHaveLength(0)
    expect(w.find('[data-testid="no-actions-hint"]').text()).toContain('không có quyền')
  })

  it('KHÔNG suy nút từ workflow_state: Draft nhưng allowed_actions rỗng ⇒ không nút', async () => {
    currentRecord.value = makeRecord({ workflow_state: 'Draft', allowed_actions: [] })
    const w = await mountDetail()
    expect(w.findAll('[data-testid^="cta-action-"]')).toHaveLength(0)
  })

  it('blocked_reason ⇒ nút vô hiệu + lý do hiển thị', async () => {
    currentRecord.value = makeRecord({
      allowed_actions: [{ ...SEND, blocked_reason: 'Thiết bị còn hành động thu hồi mở.' }],
    })
    const w = await mountDetail()
    expect(w.find('[data-testid="cta-action-send_assessment"]').attributes('disabled')).toBeDefined()
    expect(w.find('[data-testid="blocked-hints"]').text()).toContain('thu hồi mở')
  })

  it('bấm action ⇒ hộp thoại dựng từ field_meta; xác nhận gửi mã action + giá trị', async () => {
    currentRecord.value = makeRecord()
    const w = await mountDetail()
    await w.find('[data-testid="cta-action-send_assessment"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('Hình thức xử lý')
    expect(w.text()).toContain('Lý do đề nghị')
    await w.find('#decom-f-disposal_type').setValue('Bán')
    await w.find('[data-testid="decom-action-submit"]').trigger('click')
    await flushPromises()
    expect(transitionDecommission).toHaveBeenCalledWith('DECOM-2026-0007', 'send_assessment', {
      disposal_type: 'Bán',
      decommission_reason: 'Thiết bị hư hỏng nặng, chi phí sửa vượt ngưỡng.',
    })
    expect(notifyShow).toHaveBeenCalled()
    expect(getDecommission).toHaveBeenCalledTimes(2)
  }, 20_000)
})

describe('DecommissionDetail — hiển thị', () => {
  it('badge trạng thái 15 state tiếng Việt (Draft, Decided, Radiation Clearance)', async () => {
    for (const [state, label] of [
      ['Draft', 'Nháp đề nghị'], ['Decided', 'Đã có quyết định'],
      ['Radiation Clearance', 'Chờ xác nhận an toàn bức xạ'],
    ]) {
      currentRecord.value = makeRecord({ workflow_state: state })
      const w = await mountDetail()
      expect(w.find('[data-testid="decom-state-badge"]').text()).toBe(label)
      w.unmount()
    }
  })

  it('quá hạn + khoá thiết bị hiển thị nhãn VI', async () => {
    currentRecord.value = makeRecord({
      deadlines: { decision_due_date: '2027-01-01', execution_due_date: null,
                   writeoff_due_date: null, overdue: ['decision'] },
      asset_holds: [{ name: 'H1', source_doctype: 'Asset Decommission', source_name: 'X',
                      reason: null, label: 'Chờ xử lý tài sản (IMM-14)' }],
    })
    const w = await mountDetail()
    expect(w.find('[data-testid="decom-overdue"]').text()).toBe('Quá hạn quyết định')
    expect(w.find('[data-testid="decom-holds"]').text()).toContain('Chờ xử lý tài sản (IMM-14)')
  })

  it('tên thiết bị + người phụ trách, KHÔNG rò mã/email', async () => {
    currentRecord.value = makeRecord()
    const w = await mountDetail()
    expect(w.text()).toContain('Máy thở Hamilton C6')
    expect(w.find('[data-testid="decom-responsible"]').text()).toBe('Nguyễn Văn A')
    expect(w.text()).not.toContain('nva@benhvien.test')
  })

  it('can_cancel=1 ⇒ nút Huỷ hồ sơ', async () => {
    currentRecord.value = makeRecord({ can_cancel: 1, allowed_actions: [] })
    const w = await mountDetail()
    expect(w.find('[data-testid="cta-cancel"]').exists()).toBe(true)
  })
})

describe('DecommissionDetail — in mẫu (chống XSS)', () => {
  it('bản in hiện trong iframe sandbox KHÔNG allow-scripts, không mở cửa sổ cùng origin', async () => {
    currentRecord.value = makeRecord()
    getDossierPrint.mockResolvedValueOnce({ template: 'W-DECOM', html: '<p>Lý do: &lt;b&gt;</p>', count: 1 })
    const openSpy = vi.spyOn(window, 'open')
    const w = await mountDetail()
    const btn = w.findAll('button').find(b => b.text().includes('Báo cáo ngừng sử dụng'))
    expect(btn, 'nút in báo cáo ngừng sử dụng').toBeTruthy()
    await btn!.trigger('click')
    await flushPromises()
    expect(openSpy).not.toHaveBeenCalled()
    const frame = w.find('[data-testid="decommission-print-frame"]')
    expect(frame.exists()).toBe(true)
    expect(frame.attributes('sandbox')).not.toContain('allow-scripts')
    expect(frame.attributes('srcdoc')).toContain('Lý do: &lt;b&gt;')
    openSpy.mockRestore()
  })
})
