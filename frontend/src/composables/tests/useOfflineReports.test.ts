import { beforeEach, describe, expect, it, vi } from 'vitest'

const store = vi.hoisted(() => ({ rows: new Map<string, any>() }))
const api = vi.hoisted(() => ({ report: vi.fn(), photo: vi.fn(), link: vi.fn() }))
vi.mock('@/utils/offlineQueue', () => ({
  listQueued: async (user: string) => [...store.rows.values()].filter((r) => r.user === user),
  putQueued: async (r: any) => { store.rows.set(r.id, { ...r }) },
  removeQueued: async (id: string) => { store.rows.delete(id) },
}))
vi.mock('@/api/imm12', () => ({ reportIncident: api.report, attachIncidentPhoto: api.photo }))
vi.mock('@/api/dailyCheck', () => ({ linkCheckIncident: api.link }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ user: { name: 'me@bv' } }) }))

import { ApiError, ErrorCode } from '@/api/errors'
import { useOfflineReports } from '../useOfflineReports'

const offline = () => new ApiError('Mất kết nối', ErrorCode.NETWORK_ERROR)
const file = new File(['x'], 'a.jpg')
const item = (id: string, extra = {}) => ({ id, label: 'Máy thở', payload: { asset: 'A' } as any, photos: [], ...extra })

describe('useOfflineReports — báo hỏng khi mất mạng', () => {
  beforeEach(() => {
    vi.stubGlobal('indexedDB', {})
    store.rows.clear()
    Object.values(api).forEach((f) => f.mockReset())
    api.report.mockResolvedValue({ name: 'IR-1' })
  })

  it('có mạng lại: gửi phiếu, gắn phiếu đầu ca, gửi ảnh, rồi xoá khỏi máy', async () => {
    const q = useOfflineReports()
    await q.enqueue(item('r1', { photos: [{ key: 'p1', file }], dailyCheck: 'DC-1' }))
    expect(q.pending.value).toHaveLength(1)
    await q.flush()
    expect(api.link).toHaveBeenCalledWith('DC-1', 'IR-1')
    expect(api.photo).toHaveBeenCalledWith('IR-1', file, 'p1')
    expect(q.pending.value).toHaveLength(0)
  })

  it('vẫn mất mạng: giữ nguyên, không ghi là lỗi', async () => {
    const q = useOfflineReports()
    await q.enqueue(item('r1'))
    api.report.mockRejectedValue(offline())
    await q.flush()
    expect(q.pending.value[0].error).toBeUndefined()
  })

  it('rớt mạng giữa lúc gửi ảnh: lần sau không gửi lại phiếu', async () => {
    const q = useOfflineReports()
    await q.enqueue(item('r1', { photos: [{ key: 'p1', file }, { key: 'p2', file }] }))
    api.photo.mockResolvedValueOnce({}).mockRejectedValueOnce(offline()).mockResolvedValue({})
    await q.flush()
    expect(q.pending.value[0]).toMatchObject({ created: 'IR-1', photos: [{ key: 'p2' }] })
    await q.flush()
    expect(api.report).toHaveBeenCalledTimes(1)
    expect(q.pending.value).toHaveLength(0)
  })

  it('máy chủ từ chối một phiếu: giữ lại kèm lý do, phiếu sau vẫn đi', async () => {
    const q = useOfflineReports()
    await q.enqueue(item('r1'))
    await q.enqueue(item('r2'))
    api.report.mockRejectedValueOnce(new ApiError('Máy đã thanh lý', ErrorCode.CONFLICT))
    await q.flush()
    expect(q.pending.value.map((r) => [r.id, r.error])).toEqual([['r1', 'Máy đã thanh lý']])
  })

  it('không đụng báo hỏng của người khác dùng chung máy', async () => {
    store.rows.set('x', { ...item('x'), user: 'khac@bv' })
    await useOfflineReports().flush()
    expect(api.report).not.toHaveBeenCalled()
    expect(store.rows.has('x')).toBe(true)
  })
})
