import { describe, expect, it } from 'vitest'
import { extractAssetToken } from '@/utils/qrToken'

describe('extractAssetToken', () => {
  it.each([
    ['https://bv.vn/a/AanTF-3HT', 'AanTF-3HT'],
    ['https://bv.vn/a/ab%2Dc?x=1', 'ab-c'],
    ['/a/%ZZ', '%ZZ'],
    ['  AanTF-3HT ', 'AanTF-3HT'],
    ['https://example.com/khac', ''],
    ['', ''],
  ])('%s → %s', (raw, token) => expect(extractAssetToken(raw)).toBe(token))
})
