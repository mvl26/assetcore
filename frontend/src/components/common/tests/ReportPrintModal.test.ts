// #19 — hộp thoại in dùng chung (IMM Report Template): iframe sandbox KHÔNG allow-scripts,
// xuất CSV theo cột của mẫu, lỗi ⇒ Thử lại.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import type { ReportPrint } from '@/types/reportPrint'

enableAutoUnmount(afterEach)

const saveBlob = vi.fn()
vi.mock('@/utils/saveBlob', () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }))

import ReportPrintModal from '@/components/common/ReportPrintModal.vue'

const DATA: ReportPrint = {
  html: '<h2>BÁO CÁO</h2><p>&lt;script&gt;alert(1)&lt;/script&gt;</p>',
  template: { name: 'RPT-RECALL_RESULT-2026', report_code: 'RECALL_RESULT', report_name: 'Báo cáo kết quả',
    form_no: '', version: '2026.1', legal_reference: 'NĐ 98' },
  columns: [{ key: 'stt', label: 'STT', source: 'stt', fmt: 'Số' },
    { key: 'asset_name', label: 'Tên thiết bị', source: 'asset_name', fmt: 'Text' }],
  rows: [{ stt: 1, asset_name: '=HYPERLINK("x")' }],
  filename: 'thu-hoi-RCL-1-bao-cao-ket-qua',
}

const mountModal = (loader: () => Promise<ReportPrint>) =>
  mount(ReportPrintModal, { props: { title: 'Bản in', loader }, attachTo: document.body })

describe('ReportPrintModal (#19)', () => {
  beforeEach(() => saveBlob.mockReset())

  it('hiện HTML trong iframe sandbox KHÔNG allow-scripts + phiên bản mẫu', async () => {
    mountModal(() => Promise.resolve(DATA))
    await flushPromises()
    const frame = document.querySelector('[data-testid="report-print-frame"]') as HTMLIFrameElement
    expect(frame).toBeTruthy()
    const sandbox = frame.getAttribute('sandbox') ?? ''
    expect(sandbox).not.toContain('allow-scripts')
    expect(frame.getAttribute('srcdoc')).toContain('<h2>BÁO CÁO</h2>')
    expect(document.querySelector('[data-testid="report-print-meta"]')?.textContent).toContain('phiên bản 2026.1')
  })

  it('Xuất tệp: CSV theo nhãn cột của mẫu, vô hiệu hoá công thức, tên tệp gợi ý', async () => {
    mountModal(() => Promise.resolve(DATA))
    await flushPromises()
    ;(document.querySelector('[data-testid="report-print-export"]') as HTMLButtonElement).click()
    expect(saveBlob).toHaveBeenCalledTimes(1)
    const [blob, fname] = saveBlob.mock.calls[0] as [Blob, string]
    expect(fname).toBe('thu-hoi-RCL-1-bao-cao-ket-qua.csv')
    const text = await blob.text()
    expect(text).toContain('"STT","Tên thiết bị"')
    expect(text).toContain(`"'=HYPERLINK(""x"")"`)
  })

  it('lỗi tải ⇒ thông báo + Thử lại gọi lại loader', async () => {
    const loader = vi.fn().mockRejectedValueOnce(new Error('Không có quyền')).mockResolvedValue(DATA)
    mountModal(loader)
    await flushPromises()
    expect(document.body.textContent).toContain('Không có quyền')
    const retry = [...document.querySelectorAll('button')].find((b) => b.textContent?.includes('Thử lại'))!
    retry.click()
    await flushPromises()
    expect(loader).toHaveBeenCalledTimes(2)
    expect(document.querySelector('[data-testid="report-print-frame"]')).toBeTruthy()
  })
})
