// P1-E1 / TC-IMM05-E1-10 — màn hình chỉ hiển thị loại TTBYT A–D (NĐ 98/2021), KHÔNG còn
// phân loại Class I–III làm phân loại chính (BR-05-26, docs/imm-05 06 §P1-E1).
//
// Quét mọi SFC trong views/ + components/: FAIL nếu còn
//   • bind field cũ `medical_device_class` (đã ẩn ở BE — chỉ giữ để đối chiếu), hoặc
//   • nhãn kiểu «Loại I/II/III — Rủi ro …» (bản sao map Class I–III tự khai).
// KHÔNG bắt `risk_class` 'Class I/II/III' của Asset Repair (domain SLA khác, LL-BE-58) và
// option `intl_class` (phân loại quốc tế THAM CHIẾU, nhãn I/IIa/IIb/III không có «Loại»).
import { describe, it, expect } from 'vitest'

const sfcFiles = (import.meta as any).glob(['/src/views/**/*.vue', '/src/components/**/*.vue'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

const LEGACY_FIELD_RE = /\bmedical_device_class\b/
const LEGACY_LABEL_RE = /Loại I{1,3} — Rủi ro/

describe('P1-E1 guard: loại TTBYT A–D thay Class I–III trên giao diện', () => {
  it('quét được ≥190 SFC (chốt dân số — chống false-green do glob hụt)', () => {
    // [K8] dân số: glob hụt file ⇒ guard quét vào hư vô mà vẫn PASS.
    expect(Object.keys(sfcFiles).length).toBeGreaterThanOrEqual(190)
  })

  it('không SFC nào còn dùng medical_device_class hoặc nhãn «Loại I/II/III — Rủi ro»', () => {
    const hits = Object.entries(sfcFiles)
      .filter(([, src]) => LEGACY_FIELD_RE.test(src) || LEGACY_LABEL_RE.test(src))
      .map(([file]) => file)
    expect(hits, `Còn phân loại Class I–III trên giao diện:\n${hits.join('\n')}`).toEqual([])
  })
})
