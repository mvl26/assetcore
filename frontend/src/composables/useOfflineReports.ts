// Copyright (c) 2026, AssetCore Team
// Báo hỏng khi mất mạng: giữ trong máy, tự gửi khi có mạng lại. Dùng chung một hàng chờ
// cho cả ứng dụng. Mỗi người chỉ thấy và chỉ gửi báo hỏng của chính mình.
import { ref } from 'vue'
import { attachIncidentPhoto, reportIncident } from '@/api/imm12'
import { linkCheckIncident } from '@/api/dailyCheck'
import { ErrorCode, toApiError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'
import { listQueued, putQueued, removeQueued, type QueuedReport } from '@/utils/offlineQueue'

const RETRY_MS = 60_000

const pending = ref<QueuedReport[]>([])
const sending = ref(false)
/** Số báo cáo vừa gửi được, để báo cho người dùng biết. */
const lastSent = ref<string[]>([])
let started = false

const isOffline = (e: unknown): boolean => toApiError(e).code === ErrorCode.NETWORK_ERROR

async function sendOne(report: QueuedReport): Promise<void> {
  if (!report.created) {
    report.created = (await reportIncident(report.payload)).name
    await putQueued(report)
  }
  if (report.dailyCheck) {
    await linkCheckIncident(report.dailyCheck, report.created)
    report.dailyCheck = undefined
    await putQueued(report)
  }
  while (report.photos.length) {
    const [photo, ...rest] = report.photos
    await attachIncidentPhoto(report.created, photo.file, photo.key)
    report.photos = rest
    await putQueued(report)
  }
  await removeQueued(report.id)
}

export function useOfflineReports() {
  const auth = useAuthStore()
  const me = (): string => auth.user?.name ?? ''

  async function refresh(): Promise<void> {
    if (!me() || typeof indexedDB === 'undefined') { pending.value = []; return }
    try { pending.value = await listQueued(me()) } catch { pending.value = [] }
  }

  async function flush(): Promise<void> {
    if (sending.value) return
    sending.value = true
    try {
      await refresh()
      for (const item of pending.value) {
        // Bản sao thuần: IndexedDB không lưu được đối tượng reactive của Vue.
        const report: QueuedReport = { ...item, payload: { ...item.payload }, photos: item.photos.map((p) => ({ ...p })) }
        try {
          await sendOne(report)
          lastSent.value = [...lastSent.value, report.created ?? '']
        } catch (e: unknown) {
          if (isOffline(e)) break
          await putQueued({ ...report, error: toApiError(e).message })
        }
      }
      await refresh()
    } finally {
      sending.value = false
    }
  }

  /** Lưu lại để gửi sau. Ném lỗi nếu máy không lưu được — người báo phải biết. */
  async function enqueue(report: Omit<QueuedReport, 'user' | 'createdAt'>): Promise<void> {
    await putQueued({ ...report, user: me(), createdAt: Date.now() })
    await refresh()
  }

  async function discard(id: string): Promise<void> {
    await removeQueued(id)
    await refresh()
  }

  function start(): void {
    if (started) { void refresh(); return }
    started = true
    globalThis.addEventListener('online', () => void flush())
    // Wi-Fi bệnh viện có khi báo có mạng mà chưa tới được máy chủ, nên thử lại định kỳ.
    setInterval(() => { if (pending.value.length) void flush() }, RETRY_MS)
    void flush()
  }

  return { pending, sending, lastSent, enqueue, flush, discard, start }
}
