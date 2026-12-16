// Copyright (c) 2026, AssetCore Team
// Guard chống ENDPOINT 404 toàn module: mọi `const BASE = '…'` trong `src/api/*.ts`
// phải bắt đầu bằng `/api/method/`. `frappeGet/frappePost` (api/helpers.ts) KHÔNG tự
// thêm tiền tố — quên tiền tố ⇒ axios gọi đường dẫn tương đối, Frappe trả 404 cho
// MỌI lệnh gọi của module (sự cố IMM-10 Thu hồi: `const BASE = 'assetcore.api.imm10'`).
// Đồng thời chặn chuỗi `'assetcore.api.…'` truyền thẳng vào frappeGet/frappePost.
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { API, listFiles, rel } from '@/test/paths'

const files = listFiles(API, { ext: '.ts', min: 20, recursive: false, skip: (p) => p.endsWith('.test.ts') })

describe('api/*.ts — đường dẫn endpoint Frappe', () => {
  it('mọi const BASE bắt đầu bằng /api/method/', () => {
    const bad: string[] = []
    let seen = 0
    for (const f of files) {
      const src = readFileSync(f, 'utf-8')
      for (const m of src.matchAll(/const\s+BASE\s*=\s*['"`]([^'"`]*)['"`]/g)) {
        seen++
        if (!m[1].startsWith('/api/method/')) bad.push(`${rel(f)}: ${m[1]}`)
      }
    }
    expect(seen, 'không quét thấy const BASE nào — guard đang rỗng').toBeGreaterThan(15)
    expect(bad, `BASE thiếu tiền tố /api/method/:\n${bad.join('\n')}`).toEqual([])
  })

  it('không truyền chuỗi assetcore.api.* trần vào frappeGet/frappePost', () => {
    const bad: string[] = []
    for (const f of files) {
      const src = readFileSync(f, 'utf-8')
      for (const m of src.matchAll(/frappe(?:Get|Post)\w*(?:<[^>]*>)?\(\s*['"`](assetcore\.api\.[^'"`]*)/g)) {
        bad.push(`${rel(f)}: ${m[1]}`)
      }
    }
    expect(bad).toEqual([])
  })
})
