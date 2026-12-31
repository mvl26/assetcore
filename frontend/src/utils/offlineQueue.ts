// Copyright (c) 2026, AssetCore Team
// Hàng chờ báo hỏng lưu trong máy (IndexedDB, giữ được cả ảnh). Chỉ lưu và đọc; việc gửi
// nằm ở composables/useOfflineReports.
import type { ReportIncidentPayload } from '@/api/imm12'

export interface QueuedPhoto { key: string; file: File }
export interface QueuedReport {
  /** Cũng là client_request_id: gửi lại bao nhiêu lần máy chủ cũng chỉ tạo một phiếu. */
  id: string
  user: string
  createdAt: number
  label: string
  payload: ReportIncidentPayload
  photos: QueuedPhoto[]
  dailyCheck?: string
  /** Số báo cáo, có khi phiếu đã lên nhưng ảnh chưa lên hết. */
  created?: string
  error?: string
}

const DB = 'assetcore-offline'
const STORE = 'reports'

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id' })
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function run<T>(mode: IDBTransactionMode, act: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await open()
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(STORE, mode)
      const req = act(tx.objectStore(STORE))
      // Chờ cả giao dịch xong mới báo đã lưu, không chỉ chờ yêu cầu.
      tx.oncomplete = () => resolve(req.result)
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error)
    })
  } finally {
    db.close()
  }
}

export async function listQueued(user: string): Promise<QueuedReport[]> {
  const all = await run<QueuedReport[]>('readonly', (s) => s.getAll())
  return all.filter((r) => r.user === user).sort((a, b) => a.createdAt - b.createdAt)
}
export async function putQueued(report: QueuedReport): Promise<void> {
  await run('readwrite', (s) => s.put(report))
}
export async function removeQueued(id: string): Promise<void> {
  await run('readwrite', (s) => s.delete(id))
}
