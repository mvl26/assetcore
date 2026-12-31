// Copyright (c) 2026, AssetCore Team
//
// useRepairForm — phần người sửa máy đang nhập trên phiếu sửa: chẩn đoán, kết quả
// kiểm tra sau sửa, xác nhận của khoa. Chỉ giữ những gì người dùng ĐÃ SỬA (null =
// chưa đụng tới) nên bản nháp không bao giờ che dữ liệu mới hơn từ máy chủ.
import { computed, ref, type Ref } from 'vue'
import type { AssetRepair, RepairChecklistRow } from '@/api/imm09'
import { useFormDraft } from '@/composables/useFormDraft'

/** Độ dài tối thiểu của mô tả chẩn đoán, cùng ngưỡng với màn chẩn đoán riêng. */
export const MIN_DIAGNOSIS_LENGTH = 20

export type ChecklistPatch = Partial<Pick<RepairChecklistRow, 'result' | 'measured_value' | 'notes'>>

export interface MissingItem {
  label: string
  /** id phần tử cần đưa người dùng tới */
  target: string
}

interface RepairFormState {
  rootCause: string | null
  diagnosis: string | null
  needsParts: boolean
  majorRepair: boolean | null
  summary: string | null
  deptHead: string | null
  results: Record<number, ChecklistPatch>
}

const emptyState = (): RepairFormState => ({
  rootCause: null, diagnosis: null, needsParts: false, majorRepair: null,
  summary: null, deptHead: null, results: {},
})

export function useRepairForm(id: string, wo: Ref<AssetRepair | null>) {
  const form = ref<RepairFormState>(emptyState())
  const draft = useFormDraft(`cm-repair-${id}`, form)

  const rootCause = computed({
    get: () => form.value.rootCause ?? wo.value?.root_cause_category ?? '',
    set: (v: string) => { form.value.rootCause = v },
  })
  const diagnosis = computed({
    get: () => form.value.diagnosis ?? wo.value?.diagnosis_notes ?? '',
    set: (v: string) => { form.value.diagnosis = v },
  })
  const needsParts = computed({
    get: () => form.value.needsParts,
    set: (v: boolean) => { form.value.needsParts = v },
  })
  const majorRepair = computed({
    get: () => form.value.majorRepair ?? !!wo.value?.major_repair,
    set: (v: boolean) => { form.value.majorRepair = v },
  })
  const summary = computed({
    get: () => form.value.summary ?? wo.value?.repair_summary ?? '',
    set: (v: string) => { form.value.summary = v },
  })
  const deptHead = computed({
    get: () => form.value.deptHead ?? wo.value?.dept_head_name ?? '',
    set: (v: string) => { form.value.deptHead = v },
  })

  const rows = computed<RepairChecklistRow[]>(() =>
    (wo.value?.repair_checklist ?? []).map((r) => ({ ...r, ...form.value.results[r.idx] })),
  )
  function setRow(idx: number, patch: ChecklistPatch): void {
    form.value.results = { ...form.value.results, [idx]: { ...form.value.results[idx], ...patch } }
  }

  const diagnosisMissing = computed<MissingItem[]>(() => {
    const out: MissingItem[] = []
    if (!rootCause.value) out.push({ label: 'nguyên nhân hỏng', target: 'repair-root-cause' })
    const left = MIN_DIAGNOSIS_LENGTH - diagnosis.value.trim().length
    if (left > 0) out.push({ label: `mô tả chẩn đoán (thêm ${left} ký tự)`, target: 'repair-diagnosis' })
    return out
  })

  const closeMissing = computed<MissingItem[]>(() => {
    const out: MissingItem[] = []
    // Máy chủ trả '' cho dòng chưa đo ⇒ kiểm theo giá trị rỗng, không chỉ null.
    const open = rows.value.filter((r) => !r.result)
    const failed = rows.value.filter((r) => r.result === 'Fail')
    if (open.length) out.push({ label: `kết quả ${open.length} mục kiểm tra`, target: `repair-check-${open[0].idx}` })
    if (failed.length) out.push({ label: `${failed.length} mục chưa đạt cần sửa và đo lại`, target: `repair-check-${failed[0].idx}` })
    if (!deptHead.value.trim()) out.push({ label: 'tên trưởng khoa xác nhận', target: 'repair-dept-head' })
    return out
  })

  /** Đã lưu lên máy chủ ⇒ bỏ bản nháp, màn hình đọc lại dữ liệu thật. */
  function reset(): void {
    form.value = emptyState()
    draft.clear()
  }

  return {
    rootCause, diagnosis, needsParts, majorRepair, summary, deptHead,
    rows, setRow, diagnosisMissing, closeMissing, reset,
  }
}
