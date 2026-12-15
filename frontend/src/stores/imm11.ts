// Copyright (c) 2026, AssetCore Team — IMM-11 Calibration store
import { ref } from 'vue'
import { defineStore } from 'pinia'
import {
  listCalibrations,
  listCalibrationSchedules,
  getCalibrationKpis,
  getDueCalibrations,
  createCalibration,
  submitCalibration,
  cancelCalibration,
  sendToLab,
  receiveCertificate,
  rescheduleCalibration,
} from '@/api/imm11'
import type { AssetCalibration, CalibrationSchedule, CalibrationKpis, DueCalibrationItem } from '@/api/imm11'
import { ApiError, toApiError } from '@/api/errors'
import {
  listInspections,
  getInspection,
  updateInspection,
  transitionInspection,
  cancelInspection,
} from '@/api/imm11'
import type {
  InspectionDetail,
  InspectionListFilters,
  InspectionListItem,
  InspectionPatch,
  InspectionTransitionResult,
} from '@/api/imm11'

const DEFAULT_PAGINATION = { total: 0, page: 1, page_size: 20, total_pages: 1 }

export const useImm11Store = defineStore('imm11', () => {
  const calibrations = ref<AssetCalibration[]>([])
  const pagination = ref({ ...DEFAULT_PAGINATION })
  const loading = ref(false)
  const error = ref<string | null>(null)
  // Notification framework (Sprint 2026-05-29 vòng 4): giữ ApiError đã hydrate
  // (message_code/severity/title/action_hint) để view gọi notify.fromError().
  const lastApiError = ref<ApiError | null>(null)

  const schedules = ref<CalibrationSchedule[]>([])
  const schedulesLoading = ref(false)

  const kpis = ref<CalibrationKpis | null>(null)
  const kpisLoading = ref(false)

  const dueItems = ref<DueCalibrationItem[]>([])

  /** Ghi nhận lỗi: vừa set string (legacy banner) vừa giữ ApiError (notify). */
  function _captureError(e: unknown): void {
    const err = toApiError(e)
    lastApiError.value = err
    error.value = err.message
  }

  async function fetchList(params: {
    page?: number
    page_size?: number
    status?: string
    asset?: string
    calibration_type?: string
    overall_result?: string
  } = {}) {
    loading.value = true
    error.value = null
    try {
      const f: Record<string, unknown> = {}
      if (params.status) f.status = params.status
      if (params.asset) f.asset = params.asset
      if (params.calibration_type) f.calibration_type = params.calibration_type
      if (params.overall_result) f.overall_result = params.overall_result
      const res = await listCalibrations(
        f,
        params.page ?? 1,
        params.page_size ?? 20,
      )
      calibrations.value = res.data ?? []
      if (res.pagination) pagination.value = res.pagination as typeof pagination.value
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      loading.value = false
    }
  }

  async function fetchSchedules(filters = {}) {
    schedulesLoading.value = true
    try {
      const res = await listCalibrationSchedules(filters, 1, 100)
      schedules.value = res.data ?? []
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      schedulesLoading.value = false
    }
  }

  async function fetchKpis(year?: number, month?: number) {
    kpisLoading.value = true
    try {
      kpis.value = await getCalibrationKpis(year, month)
    } catch (e: unknown) {
      _captureError(e)
    } finally {
      kpisLoading.value = false
    }
  }

  async function fetchDue() {
    try {
      const res = await getDueCalibrations()
      dueItems.value = res.items ?? []
    } catch { /* non-blocking */ }
  }

  // ─── Mutating actions: trả về data khi OK, null khi fail (giữ lastApiError) ──

  async function doCreate(payload: Parameters<typeof createCalibration>[0]) {
    try {
      return await createCalibration(payload)
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  async function doSubmit(name: string) {
    try {
      return await submitCalibration(name)
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  async function doCancel(name: string, reason: string) {
    try {
      return await cancelCalibration(name, reason)
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  async function doSendToLab(name: string, payload: Parameters<typeof sendToLab>[1]) {
    try {
      return await sendToLab(name, payload)
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  /**
   * AC-CR-86 — dời lịch phiếu hiệu chuẩn (status GIỮ NGUYÊN, có vết audit BE).
   *
   * Envelope Decision-B: `success:false` ⇒ `frappePost` throw `ApiError` (đã hydrate
   * message VI + `code` + `fields`) → `_captureError` giữ nguyên trong `lastApiError`
   * để view (a) hiện NGUYÊN VĂN câu VI của server, (b) gắn lỗi vào đúng ô qua `fields`.
   * Trả `null` khi lỗi ⇒ view KHÔNG đóng modal, KHÔNG refetch.
   *
   * Thành công ⇒ trả `data {name, old_date, new_date, status}`; view **refetch phiếu**
   * bằng `getCalibration` (đọc lại từ DB = SSoT) — store này giữ state DANH SÁCH, còn
   * state phiếu chi tiết thuộc về `CalibrationDetailView` (4-layer: không nhân bản
   * nguồn dữ liệu chi tiết ở 2 nơi).
   */
  async function doReschedule(name: string, newDate: string, reason: string) {
    try {
      const res = await rescheduleCalibration(name, newDate, reason)
      // Đồng bộ dòng tương ứng trong danh sách đang mở (nếu có) THEO GIÁ TRỊ SERVER
      // trả về — không tự tính, không đổi `status`.
      const row = calibrations.value.find(c => c.name === res.name)
      if (row) row.scheduled_date = res.new_date
      return res
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  async function doReceiveCertificate(name: string, payload: Parameters<typeof receiveCertificate>[1]) {
    try {
      return await receiveCertificate(name, payload)
    } catch (e: unknown) {
      _captureError(e)
      return null
    }
  }

  return {
    calibrations, pagination, loading, error, lastApiError,
    schedules, schedulesLoading,
    kpis, kpisLoading,
    dueItems,
    fetchList, fetchSchedules, fetchKpis, fetchDue,
    doCreate, doSubmit, doCancel, doSendToLab, doReceiveCertificate, doReschedule,
    _captureError,
  }
})

// ═══════════════════════════════════════════════════════════════════════════
// P1-E2 — Kiểm định thiết bị (pháp lý). Store RIÊNG (không dùng chung ô `error`
// của hiệu chuẩn): danh sách + chi tiết. KHÔNG cache `allowed_transitions` qua lần
// chuyển — sau mỗi action luôn nạp lại chi tiết từ server (06 §P1-E2.3).
// ═══════════════════════════════════════════════════════════════════════════
export const useInspectionStore = defineStore('imm11-inspection', () => {
  const items = ref<InspectionListItem[]>([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(20)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  const current = ref<InspectionDetail | null>(null)
  const detailLoading = ref(false)
  const detailError = ref<string | null>(null)
  /** Lỗi gốc lần nạp chi tiết — cho `useDetailAccess` phân loại 404/403/mạng. */
  const detailRawError = ref<unknown>(null)

  function _capture(e: unknown, target: typeof error): ApiError {
    const err = toApiError(e)
    lastApiError.value = err
    target.value = err.message
    return err
  }

  async function fetchList(filters: InspectionListFilters = {}, scope: 'all' | 'mine' = 'all',
    p = 1, size = 20): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await listInspections(filters, scope, p, size)
      items.value = res.items ?? []
      total.value = res.total ?? 0
      page.value = res.page ?? p
      pageSize.value = res.page_size ?? size
    } catch (e: unknown) {
      items.value = []
      _capture(e, error)
    } finally {
      loading.value = false
    }
  }

  async function fetchDetail(name: string): Promise<void> {
    detailLoading.value = true
    detailError.value = null
    detailRawError.value = null
    try {
      current.value = await getInspection(name)
    } catch (e: unknown) {
      current.value = null
      detailRawError.value = e
      _capture(e, detailError)
    } finally {
      detailLoading.value = false
    }
  }

  /** Lưu trường nháp; lỗi ném lại cho view (hiển thị `fields` cạnh ô). */
  async function save(name: string, patch: InspectionPatch): Promise<InspectionDetail> {
    const res = await updateInspection(name, patch)
    current.value = res
    return res
  }

  /** Thực hiện action rồi NẠP LẠI chi tiết (allowed_transitions mới từ server). */
  async function transition(name: string, action: string,
    data: InspectionPatch = {}): Promise<InspectionTransitionResult> {
    const res = await transitionInspection(name, action, data)
    await fetchDetail(name)
    return res
  }

  async function cancelSubmitted(name: string, reason: string): Promise<void> {
    await cancelInspection(name, reason)
    await fetchDetail(name)
  }

  return {
    items, total, page, pageSize, loading, error, lastApiError,
    current, detailLoading, detailError, detailRawError,
    fetchList, fetchDetail, save, transition, cancelSubmitted,
  }
})
