// TDD (FE) — P1 #18: mẫu in E4 lấy từ IMM Report Template có phiên bản + tải PDF.
//
// Khoá: bản in hiện trong iframe sandbox KHÔNG allow-scripts; hiện số hiệu + phiên bản mẫu
// BE đã dùng (kể cả «chờ xác nhận»); «Tải PDF» gọi BE với CÙNG mẫu + tham số rồi lưu tệp;
// lỗi PDF hiện trong hộp thoại, không đóng bản in.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

vi.mock('vue-router', async () => (await import('@/test/vueRouterMock')).vueRouterMockFactory())

vi.mock('@/composables/useNotify', () => ({
  useNotify: () => ({
    show: vi.fn(), fromError: vi.fn(), fromOk: vi.fn(), confirm: vi.fn().mockResolvedValue(true),
  }),
}))

const lastError = ref<{ message: string } | null>(null)
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => {
      try { return await fn() } catch (e) { lastError.value = e as { message: string }; return null }
    },
    loading: ref(false),
    lastError,
  }),
}))

const saveBlob = vi.fn()
vi.mock('@/utils/saveBlob', () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }))

type Rec = Record<string, unknown>
const currentRecord = ref<Rec | null>(null)
const getDossierPrint = vi.fn()
const downloadDossierPdf = vi.fn()
vi.mock('@/api/imm14', () => ({
  getDecommission: async () => currentRecord.value,
  transitionDecommission: vi.fn(),
  bulkTransitionDecommissions: vi.fn(),
  listDecommissions: vi.fn(async () => ({ data: [], pagination: {} })),
  cancelDecommission: vi.fn(),
  getDossierPrint: (...a: unknown[]) => getDossierPrint(...a),
  downloadDossierPdf: (...a: unknown[]) => downloadDossierPdf(...a),
}))

import DecommissionDetailView from '@/views/eol/DecommissionDetailView.vue'

const INFO = {
  name: 'RPT-DECOMMISSION_REPORT-2026', report_name: 'Báo cáo ngừng sử dụng thiết bị',
  form_no: 'Mẫu nội bộ', version: '2026.1 (chờ xác nhận)',
}

function record(): Rec {
  return {
    name: 'DECOM-9', asset: 'AC-9', asset_name_snapshot: 'Máy siêu âm', dossier_no: '',
    responsible: 'a@bv.test', responsible_name: 'Nguyễn Văn A', disposal_type: 'Tiêu hủy',
    procedure_type: 'Nội bộ', decommission_reason: 'Hư hỏng nặng', workflow_state: 'Executed',
    docstatus: 1, allowed_actions: [], field_meta: {},
    deadlines: { decision_due_date: null, execution_due_date: null, writeoff_due_date: null, overdue: [] },
    asset_holds: [], can_cancel: 0,
  }
}

async function openReport() {
  const w = mount(DecommissionDetailView, {
    props: { id: 'DECOM-9' },
    global: {
      stubs: {
        PageHeader: true, SkeletonLoader: true, RouterLink: true, Transition: false,
        teleport: true, FileUploadField: true, DateInput: true, ApproverSelect: true,
      },
    },
  })
  await flushPromises()
  await w.findAll('button').find(b => b.text().includes('Báo cáo ngừng sử dụng'))!.trigger('click')
  await flushPromises()
  return w
}

beforeEach(() => {
  currentRecord.value = record()
  lastError.value = null
  getDossierPrint.mockReset().mockResolvedValue({
    template: 'W-DECOM', html: '<p>Lý do: &lt;b&gt;</p>', count: 1, template_info: INFO,
  })
  downloadDossierPdf.mockReset()
  saveBlob.mockReset()
})

describe('DecommissionDetail — mẫu in theo IMM Report Template + PDF', () => {
  it('a) hiện số hiệu + phiên bản mẫu (kể cả «chờ xác nhận»); iframe không allow-scripts', async () => {
    const w = await openReport()
    expect(w.find('[data-testid="decommission-print-template"]').text())
      .toBe('Mẫu Mẫu nội bộ — phiên bản 2026.1 (chờ xác nhận)')
    expect(w.find('[data-testid="decommission-print-frame"]').attributes('sandbox'))
      .not.toContain('allow-scripts')
  })

  it('b) «Tải PDF» gọi BE cùng mẫu + hồ sơ rồi lưu tệp', async () => {
    const blob = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
    downloadDossierPdf.mockResolvedValue({ blob, filename: 'W-DECOM-DECOM-9.pdf' })
    const w = await openReport()
    await w.find('[data-testid="decommission-print-pdf"]').trigger('click')
    await flushPromises()
    expect(downloadDossierPdf).toHaveBeenCalledWith('W-DECOM', { name: 'DECOM-9' })
    expect(saveBlob).toHaveBeenCalledWith(blob, 'W-DECOM-DECOM-9.pdf')
  })

  it('c) lỗi PDF ⇒ báo trong hộp thoại, bản in vẫn mở, không lưu tệp', async () => {
    downloadDossierPdf.mockRejectedValue({ message: 'Chưa có biểu mẫu «DECOMMISSION_REPORT».' })
    const w = await openReport()
    await w.find('[data-testid="decommission-print-pdf"]').trigger('click')
    await flushPromises()
    expect(saveBlob).not.toHaveBeenCalled()
    expect(w.find('[data-testid="decommission-print-frame"]').exists()).toBe(true)
    expect(w.text()).toContain('Chưa có biểu mẫu')
  })
})
