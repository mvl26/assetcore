// Copyright (c) 2026, AssetCore Team
// Guard parity #30a: `HOLD_REASON_LABEL` (FE) khớp 1-1 `HoldReason.LABELS` (BE
// assetcore/services/shared/constants.py) — mã lẫn nhãn tiếng Việt. Lệch ⇒ FE gửi mã BE
// không nhận (transition_status trả VALIDATION) hoặc hiện nhãn khác báo cáo.
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { REPO_ROOT } from '@/test/paths'
import { HOLD_REASON_LABEL } from '@/constants/labels'

function beLabels(): Record<string, string> {
  const src = readFileSync(join(REPO_ROOT, 'assetcore/services/shared/constants.py'), 'utf-8')
  const start = src.indexOf('class HoldReason')
  const next = src.indexOf('\nclass ', start + 1)
  const cls = src.slice(start, next === -1 ? undefined : next)
  const consts = Object.fromEntries(
    [...cls.matchAll(/^ {4}([A-Z_]+) = "([^"]+)"\r?$/gm)].map((m) => [m[1], m[2]]),
  )
  const block = cls.slice(cls.indexOf('LABELS'), cls.indexOf('}', cls.indexOf('LABELS')))
  return Object.fromEntries(
    [...block.matchAll(/([A-Z_]+): "([^"]+)"/g)].map((m) => [consts[m[1]], m[2]]),
  )
}

describe('HOLD_REASON_LABEL ↔ HoldReason.LABELS', () => {
  it('cùng tập mã và cùng nhãn tiếng Việt', () => {
    const be = beLabels()
    expect(Object.keys(be).length, 'không đọc được HoldReason.LABELS — guard rỗng').toBeGreaterThan(5)
    expect(HOLD_REASON_LABEL).toEqual(be)
  })
})
