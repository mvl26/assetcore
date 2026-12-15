import { describe, it, expect } from 'vitest'
import { csvCell, toCsv } from '../csv'

describe('csvCell — chặn CSV/formula injection', () => {
  it.each(['=1+1', '+SUM(A1)', '-2+3', '@cmd', '\tx', '\rx'])('chuỗi «%s» bị vô hiệu hoá bằng dấu nháy', (v) => {
    expect(csvCell(v).startsWith(`"'`)).toBe(true)
  })
  it('số âm giữ nguyên là số', () => {
    expect(csvCell(-5)).toBe('"-5"')
  })
  it('nhân đôi dấu ngoặc kép, null ⇒ rỗng', () => {
    expect(csvCell('a"b')).toBe('"a""b"')
    expect(csvCell(null)).toBe('""')
  })
  it('toCsv có BOM và CRLF', () => {
    expect(toCsv([['a', 1], ['b', 2]])).toBe('﻿"a","1"\r\n"b","2"')
  })
})
