// Copyright (c) 2026, AssetCore Team
//
// useQuickReport — luồng báo hỏng trên điện thoại cho khoa lâm sàng. Người báo trả lời
// bằng lời thường; ở đây đổi sang đúng trường của báo cáo sự cố (IMM-12).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useStorage } from '@vueuse/core'
import { getAssetActionMeta, resolveQrToken, type AssetActionMeta } from '@/api/imm00'
import { attachIncidentPhoto, reportIncident, type ReportIncidentPayload } from '@/api/imm12'
import { linkCheckIncident } from '@/api/dailyCheck'
import { ErrorCode, toApiError } from '@/api/errors'
import { useFormDraft } from '@/composables/useFormDraft'
import { useOfflineReports } from '@/composables/useOfflineReports'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { newRequestId } from '@/utils/requestId'

export const SYMPTOMS = [
  'Không lên nguồn', 'Báo động liên tục', 'Màn hình lỗi', 'Số đo sai', 'Rò khí, rò nước', 'Gãy, vỡ',
] as const
/** Máy không dùng được nữa ⇒ «Hỏng hóc»; còn chạy nhưng sai ⇒ «Hoạt động sai». */
const BROKEN: readonly string[] = ['Không lên nguồn', 'Gãy, vỡ']

export const URGENCIES = [
  { value: 'Critical', label: 'Khẩn cấp', hint: 'Không có máy thay. Máy sẽ chuyển sang ngừng sử dụng ngay khi gửi.' },
  { value: 'High', label: 'Gấp', hint: 'Cần sửa sớm, còn xoay xở được.' },
  { value: 'Medium', label: 'Thường', hint: 'Chưa ảnh hưởng việc khám chữa.' },
] as const

export type Affected = '' | 'none' | 'patient' | 'staff'
export const MAX_PHOTOS = 5
const MAX_RECENT = 4

interface RecentAsset { name: string; label: string; location: string }
interface Photo { file: File; url: string; key: string; error: string; sent: boolean }

const emptyForm = () => ({
  asset: '',
  source: 'manual' as 'manual' | 'qr-scan',
  symptoms: [] as string[],
  note: '',
  affected: '' as Affected,
  affectedNote: '',
  urgency: '',
  urgencyNote: '',
})

export function useQuickReport(initial: { asset: string; source: 'manual' | 'qr-scan'; dailyCheck?: string }) {
  const auth = useAuthStore()
  const offline = useOfflineReports()
  const toast = useToast()
  const form = ref(emptyForm())
  const draft = useFormDraft('incident-quick', form)
  const step = ref<'device' | 'problem' | 'done' | 'queued'>('device')
  const asset = ref<AssetActionMeta | null>(null)
  const loadingAsset = ref(false)
  const assetError = ref('')
  const photos = ref<Photo[]>([])
  const sending = ref(false)
  const error = ref('')
  const created = ref<{ name: string } | null>(null)
  let requestId = newRequestId()

  const recents = useStorage<RecentAsset[]>(`ac_recent_report_assets_${auth.user?.name ?? ''}`, [])

  async function chooseAsset(name: string, source: 'manual' | 'qr-scan' = 'manual'): Promise<void> {
    if (!name) return
    loadingAsset.value = true
    assetError.value = ''
    try {
      const meta = await getAssetActionMeta(name)
      asset.value = meta
      form.value.asset = meta.name
      form.value.source = source
      recents.value = [
        { name: meta.name, label: meta.asset_name || meta.name, location: meta.location_name ?? '' },
        ...recents.value.filter((r) => r.name !== meta.name),
      ].slice(0, MAX_RECENT)
      step.value = 'problem'
    } catch (e: unknown) {
      const err = toApiError(e)
      const known = recents.value.find((r) => r.name === name)
      if (err.code !== ErrorCode.NETWORK_ERROR || !known) { assetError.value = err.message; return }
      // Mất mạng mà máy này từng báo ⇒ đủ thông tin để viết báo hỏng rồi gửi sau.
      asset.value = null
      form.value.asset = known.name
      form.value.source = source
      step.value = 'problem'
    } finally {
      loadingAsset.value = false
    }
  }

  async function chooseByToken(token: string): Promise<void> {
    loadingAsset.value = true
    assetError.value = ''
    try {
      const found = await resolveQrToken(token)
      await chooseAsset(found.name, 'qr-scan')
    } catch (e: unknown) {
      assetError.value = toApiError(e).message
    } finally {
      loadingAsset.value = false
    }
  }

  function toggleSymptom(s: string): void {
    const has = form.value.symptoms.includes(s)
    form.value.symptoms = has ? form.value.symptoms.filter((x) => x !== s) : [...form.value.symptoms, s]
  }

  function addPhotos(files: File[]): void {
    const room = MAX_PHOTOS - photos.value.length
    photos.value.push(...files.slice(0, room).map((file) => ({
      file, url: URL.createObjectURL(file), key: newRequestId(), error: '', sent: false,
    })))
  }
  function removePhoto(i: number): void {
    const [gone] = photos.value.splice(i, 1)
    if (gone) URL.revokeObjectURL(gone.url)
  }

  const someoneAffected = computed(() => form.value.affected === 'patient' || form.value.affected === 'staff')
  const missing = computed(() => {
    const f = form.value
    const out: { label: string; target: string }[] = []
    if (!f.symptoms.length && !f.note.trim()) out.push({ label: 'máy bị sao', target: 'qr-symptoms' })
    if (!f.affected) out.push({ label: 'có ai bị ảnh hưởng không', target: 'qr-affected' })
    else if (someoneAffected.value && !f.affectedNote.trim()) out.push({ label: 'ảnh hưởng thế nào', target: 'qr-affected-note' })
    if (!f.urgency) out.push({ label: 'mức cần gấp', target: 'qr-urgency' })
    else if (f.urgency === 'Critical' && !f.urgencyNote.trim()) out.push({ label: 'lý do khẩn cấp', target: 'qr-urgency-note' })
    return out
  })

  function incidentType(): string {
    if (someoneAffected.value) return 'Safety Event'
    const s = form.value.symptoms
    return !s.length || s.some((x) => BROKEN.includes(x)) ? 'Failure' : 'Malfunction'
  }

  function description(): string {
    const f = form.value
    return [
      f.symptoms.join(', '),
      f.note.trim(),
      // Báo cáo sự cố chỉ có trường riêng cho người bệnh; nhân viên ghi vào mô tả.
      f.affected === 'staff' ? `Nhân viên bị ảnh hưởng: ${f.affectedNote.trim()}` : '',
    ].filter(Boolean).join('\n')
  }

  async function sendPhotos(): Promise<void> {
    if (!created.value) return
    sending.value = true
    for (const p of photos.value.filter((x) => !x.sent)) {
      p.error = ''
      try {
        await attachIncidentPhoto(created.value.name, p.file, p.key)
        p.sent = true
      } catch (e: unknown) {
        p.error = toApiError(e).message
      }
    }
    sending.value = false
  }

  const assetLabel = computed(() => asset.value?.asset_name
    || recents.value.find((r) => r.name === form.value.asset)?.label || form.value.asset)

  async function keepForLater(payload: ReportIncidentPayload, reason: string): Promise<void> {
    try {
      await offline.enqueue({
        id: requestId, label: assetLabel.value, payload, dailyCheck: initial.dailyCheck,
        photos: photos.value.map((p) => ({ key: p.key, file: p.file })),
      })
      draft.clear()
      step.value = 'queued'
    } catch {
      error.value = reason
    }
  }

  async function submit(): Promise<void> {
    if (missing.value.length || sending.value) return
    const f = form.value
    const patient = f.affected === 'patient'
    sending.value = true
    error.value = ''
    const payload: ReportIncidentPayload = {
      asset: f.asset,
      incident_type: incidentType(),
      severity: f.urgency,
      description: description(),
      clinical_impact: f.urgency === 'Critical' ? f.urgencyNote.trim() : '',
      patient_affected: patient ? 1 : 0,
      patient_impact_description: patient ? f.affectedNote.trim() : '',
      source: f.source,
      // Giữ nguyên khoá khi gửi lại sau lỗi mạng ⇒ máy chủ không tạo phiếu thứ hai.
      client_request_id: requestId,
    }
    try {
      created.value = await reportIncident(payload)
    } catch (e: unknown) {
      const err = toApiError(e)
      if (err.code === ErrorCode.NETWORK_ERROR) await keepForLater(payload, err.message)
      else error.value = err.message
      sending.value = false
      return
    }
    if (initial.dailyCheck) {
      try { await linkCheckIncident(initial.dailyCheck, created.value.name) }
      catch (e: unknown) { toast.warning(`Chưa gắn được vào phiếu kiểm tra đầu ca: ${toApiError(e).message}`) }
    }
    draft.clear()
    await sendPhotos()
    step.value = 'done'
  }

  function dropPhotos(): void {
    photos.value.forEach((p) => URL.revokeObjectURL(p.url))
    photos.value = []
  }

  function restart(): void {
    dropPhotos()
    form.value = emptyForm()
    draft.clear()
    asset.value = null
    created.value = null
    error.value = ''
    assetError.value = ''
    requestId = newRequestId()
    step.value = 'device'
  }

  // Sau khi useFormDraft nạp bản nháp: máy trong liên kết thắng, và bản nháp của máy
  // khác không được dán sang máy này.
  onMounted(() => {
    if (initial.asset) {
      if (form.value.asset !== initial.asset) form.value = emptyForm()
      void chooseAsset(initial.asset, initial.source)
    } else if (form.value.asset) {
      void chooseAsset(form.value.asset, form.value.source)
    }
  })
  onBeforeUnmount(dropPhotos)

  return {
    form, step, asset, assetLabel, loadingAsset, assetError, photos, sending, error, created, recents,
    missing, someoneAffected, chooseAsset, chooseByToken, toggleSymptom, addPhotos,
    removePhoto, sendPhotos, submit, restart,
  }
}
