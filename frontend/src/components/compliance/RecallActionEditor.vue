<script setup lang="ts">
// IMM-10 P1-E8 — Cập nhật 1 dòng thiết bị thu hồi (06 §P1-E8.2).
// Trạng thái chỉ tiến (mirror BE `_STATUS_RANK`); bằng chứng bắt buộc khi đóng-mở-khoá
// (BR-10-13); "Có ảnh hưởng người bệnh" ⇒ bắt chọn phiếu sự cố (BR-10-22);
// khắc phục tại chỗ ⇒ tạo phiếu sửa chữa (BR-10-23). Server vẫn là chốt chặn.
import { computed, reactive, ref } from 'vue'
import type { RecallAction, RecallActionStatus } from '@/api/imm10'
import { toApiError } from '@/api/errors'
import { useRecallStore } from '@/stores/imm10'
import { useToast } from '@/composables/useToast'
import {
  RECALL_ACTION_STATUS_OPTIONS, RECALL_ACTION_STATUS_RANK, RECALL_CLEARING_STATUSES,
} from '@/constants/labels'
import FileUploadField from '@/components/common/FileUploadField.vue'

const props = defineProps<{ row: RecallAction; requiredAction: string }>()
const emit = defineEmits<{ saved: [RecallAction]; cancel: [] }>()
const store = useRecallStore()
const toast = useToast()

const form = reactive({
  action_status: props.row.action_status as RecallActionStatus,
  action_taken: props.row.action_taken || '',
  evidence: props.row.evidence || '',
  patient_impact_reported: !!props.row.patient_impact_reported,
  incident_report: props.row.incident_report || '',
  create_repair: false,
})
const busy = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

const statusOptions = computed(() => {
  const cur = RECALL_ACTION_STATUS_RANK[props.row.action_status] ?? 0
  return RECALL_ACTION_STATUS_OPTIONS.filter(
    (s) => s === props.row.action_status || (RECALL_ACTION_STATUS_RANK[s] ?? 0) > cur)
})
const needsEvidence = computed(() =>
  (RECALL_CLEARING_STATUSES as readonly string[]).includes(form.action_status))
const canCreateRepair = computed(() =>
  props.requiredAction === 'Khắc phục tại chỗ' && !props.row.linked_repair)

function validate(): boolean {
  const fe: Record<string, string> = {}
  if (needsEvidence.value && !form.evidence) fe.evidence = 'Đính kèm bằng chứng (biên bản, ảnh, phiếu kiểm tra)'
  if (form.patient_impact_reported && !form.incident_report) fe.incident_report = 'Nhập mã phiếu báo cáo sự cố'
  if (form.action_status === 'Đang khắc phục' && props.requiredAction === 'Khắc phục tại chỗ'
    && !props.row.linked_repair && !form.create_repair) {
    fe.create_repair = 'Khắc phục tại chỗ cần phiếu sửa chữa — tích "Tạo phiếu sửa chữa"'
  }
  fieldErrors.value = fe
  return !Object.keys(fe).length
}

async function save(): Promise<void> {
  error.value = ''
  if (!validate()) return
  busy.value = true
  try {
    const row = await store.updateAction(props.row.name, {
      action_status: form.action_status,
      action_taken: form.action_taken || null,
      evidence: form.evidence || null,
      patient_impact_reported: form.patient_impact_reported ? 1 : 0,
      incident_report: form.incident_report || null,
      create_repair: form.create_repair ? 1 : 0,
    })
    toast.success(row.linked_transfer && !props.row.linked_transfer
      ? `Đã cập nhật — tạo phiếu trả thiết bị ${row.linked_transfer}`
      : 'Đã cập nhật dòng thu hồi')
    emit('saved', row)
  } catch (e) {
    const err = toApiError(e)
    error.value = err.message
    fieldErrors.value = err.fields ?? {}
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="p-3 grid md:grid-cols-2 gap-3" data-testid="recall-action-editor">
    <div class="form-group">
      <label class="form-label" :for="`st-${row.name}`">Trạng thái</label>
      <select :id="`st-${row.name}`" v-model="form.action_status" class="form-select" data-testid="sel-status">
        <option v-for="s in statusOptions" :key="s" :value="s">{{ s }}</option>
      </select>
    </div>
    <div class="form-group">
      <label class="form-label" :for="`taken-${row.name}`">Việc đã làm</label>
      <input :id="`taken-${row.name}`" v-model="form.action_taken" class="form-input" />
    </div>
    <div>
      <FileUploadField v-model="form.evidence" doctype="IMM Recall Asset Action" fieldname="evidence"
        :docname="row.name" :label="needsEvidence ? 'Bằng chứng *' : 'Bằng chứng'" />
      <p v-if="fieldErrors.evidence" class="text-xs text-red-600" data-testid="err-evidence">{{ fieldErrors.evidence }}</p>
    </div>
    <div>
      <label class="flex items-center gap-2 text-sm">
        <input v-model="form.patient_impact_reported" type="checkbox" data-testid="chk-patient" />
        Có ảnh hưởng tới người bệnh
      </label>
      <div v-if="form.patient_impact_reported" class="mt-2">
        <input v-model="form.incident_report" class="form-input" placeholder="Mã phiếu báo cáo sự cố (IR-…)"
          data-testid="inp-incident" />
        <p v-if="fieldErrors.incident_report" class="text-xs text-red-600" data-testid="err-incident">
          {{ fieldErrors.incident_report }}
        </p>
      </div>
      <label v-if="canCreateRepair" class="flex items-center gap-2 text-sm mt-2">
        <input v-model="form.create_repair" type="checkbox" data-testid="chk-repair" />
        Tạo phiếu sửa chữa khắc phục tại chỗ
      </label>
      <p v-if="fieldErrors.create_repair" class="text-xs text-red-600">{{ fieldErrors.create_repair }}</p>
      <p v-if="row.linked_repair" class="text-sm mt-1">Phiếu sửa chữa: {{ row.linked_repair }}</p>
    </div>
    <p v-if="error" class="md:col-span-2 text-red-700 text-sm" role="alert" data-testid="editor-error">{{ error }}</p>
    <div class="md:col-span-2 flex gap-2">
      <button class="btn-primary text-sm" :disabled="busy" data-testid="btn-save-row" @click="save">Lưu</button>
      <button class="btn-ghost text-sm" @click="emit('cancel')">Huỷ</button>
    </div>
  </div>
</template>
