<script setup lang="ts">
// P1-E1 / NT-12 — Form chấm điểm EM (docs/imm-08 06 §P1-E1.2).
// Tạo mới (`/pm/em-scorings/new`) hoặc sửa bản Draft (`/pm/em-scorings/:id/edit`).
// Điểm EM / chương trình / chu kỳ đề xuất chỉ XEM TRƯỚC ở client — server tính lại khi lưu
// (BR-08-21/22/23). Ô lý do bắt buộc khi chu kỳ duyệt > đề xuất (BR-08-24).
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  createEmScoring, getEmScoring, previewEm, submitEmScoring, updateEmScoring, type EmScoringInput,
} from '@/api/imm08'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import {
  EM_FUNCTION_SCORE_LABEL, EM_HISTORY_FACTOR_LABEL, EM_MAINTENANCE_SCORE_LABEL, EM_RISK_SCORE_LABEL,
} from '@/constants/labels'

const route = useRoute()
const router = useRouter()
const editName = computed(() => (route.params.id as string | undefined) || '')
const isEdit = computed(() => !!editName.value)

const form = ref<EmScoringInput>({
  device_model: (route.query.device_model as string) || '',
  function_score: '',
  risk_score: '',
  maintenance_score: '',
  history_factor: '',
  approved_ipm_months: undefined,
  deviation_reason: '',
  notes: '',
})
const loading = ref(false)
const saving = ref(false)
const err = ref('')
/** Lỗi NẠP bản ghi (≠ lỗi lưu) ⇒ hiện nút «Thử lại» thay vì form rỗng. */
const loadFailed = ref(false)
const approvedTouched = ref(false)

const FUNCTION_OPTS = ['10', '9', '8', '7', '6', '5', '4', '3', '2']
const LEVEL5_OPTS = ['5', '4', '3', '2', '1']
const HISTORY_OPTS = ['2', '1', '0', '-1', '-2']

const preview = computed(() => previewEm(form.value))
/** Chu kỳ duyệt hiển thị: theo đề xuất cho tới khi người dùng tự sửa. */
const approvedMonths = computed<number>({
  get: () => (approvedTouched.value && form.value.approved_ipm_months !== undefined
    ? Number(form.value.approved_ipm_months)
    : preview.value.suggested_ipm_months),
  set: (v) => { approvedTouched.value = true; form.value.approved_ipm_months = Number(v) },
})
const needsReason = computed(() => approvedMonths.value > preview.value.suggested_ipm_months)
const missingReason = computed(() => needsReason.value && !(form.value.deviation_reason || '').trim())
const canSave = computed(() =>
  !!form.value.device_model && preview.value.complete && !missingReason.value && !saving.value)

async function load() {
  if (!isEdit.value) return
  loading.value = true
  err.value = ''
  loadFailed.value = false
  try {
    const d = await getEmScoring(editName.value)
    form.value = {
      device_model: d.device_model,
      function_score: String(d.function_score ?? ''),
      risk_score: String(d.risk_score ?? ''),
      maintenance_score: String(d.maintenance_score ?? ''),
      history_factor: String(d.history_factor ?? ''),
      approved_ipm_months: d.approved_ipm_months,
      deviation_reason: d.deviation_reason || '',
      notes: d.notes || '',
    }
    approvedTouched.value = d.approved_ipm_months !== d.suggested_ipm_months
  } catch (e) {
    err.value = (e as Error).message || 'Không tải được bản chấm điểm'
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

function payload(): EmScoringInput {
  const p: EmScoringInput = { ...form.value }
  if (!approvedTouched.value) delete p.approved_ipm_months
  else p.approved_ipm_months = approvedMonths.value
  return p
}

async function save(andSubmit: boolean) {
  if (!canSave.value) return
  saving.value = true
  err.value = ''
  try {
    const res = isEdit.value
      ? await updateEmScoring(editName.value, payload())
      : await createEmScoring(payload())
    if (andSubmit) await submitEmScoring(res.name)
    router.push(`/pm/em-scorings/${res.name}`)
  } catch (e) {
    err.value = (e as Error).message || 'Lưu thất bại'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in space-y-5">
    <PageHeader
      back-to="/pm/em-scorings"
      :title="isEdit ? `Sửa chấm điểm EM — ${editName}` : 'Chấm điểm quản lý thiết bị (EM)'"
      :breadcrumb="[
        { label: 'Chấm điểm EM', to: '/pm/em-scorings' },
        { label: isEdit ? editName : 'Tạo mới' },
      ]"
    />

    <div v-if="err" class="bg-red-50 text-red-700 p-3 rounded-lg text-sm flex items-center justify-between gap-3" data-testid="em-form-error">
      <span>{{ err }}</span>
      <button v-if="loadFailed" class="btn-secondary" @click="load">Thử lại</button>
    </div>
    <div v-if="loading" class="text-center text-gray-400 py-12">Đang tải...</div>
    <div v-else-if="loadFailed" />

    <div v-else class="card p-6 space-y-4 max-w-3xl">
      <div>
        <label class="form-label">Model thiết bị <span class="text-red-500">*</span></label>
        <SmartSelect
          v-model="form.device_model"
          doctype="IMM Device Model"
          placeholder="Chọn model..."
          :disabled="isEdit"
        />
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="form-label">Chức năng <span class="text-red-500">*</span></label>
          <select v-model="form.function_score" class="form-select w-full" data-testid="em-function">
            <option value="">— Chọn —</option>
            <option v-for="v in FUNCTION_OPTS" :key="v" :value="v">{{ EM_FUNCTION_SCORE_LABEL[v] }}</option>
          </select>
        </div>
        <div>
          <label class="form-label">Rủi ro <span class="text-red-500">*</span></label>
          <select v-model="form.risk_score" class="form-select w-full" data-testid="em-risk">
            <option value="">— Chọn —</option>
            <option v-for="v in LEVEL5_OPTS" :key="v" :value="v">{{ EM_RISK_SCORE_LABEL[v] }}</option>
          </select>
        </div>
        <div>
          <label class="form-label">Yêu cầu bảo trì <span class="text-red-500">*</span></label>
          <select v-model="form.maintenance_score" class="form-select w-full" data-testid="em-maintenance">
            <option value="">— Chọn —</option>
            <option v-for="v in LEVEL5_OPTS" :key="v" :value="v">{{ EM_MAINTENANCE_SCORE_LABEL[v] }}</option>
          </select>
        </div>
        <div>
          <label class="form-label">Lịch sử hỏng <span class="text-red-500">*</span></label>
          <select v-model="form.history_factor" class="form-select w-full" data-testid="em-history">
            <option value="">— Chọn —</option>
            <option v-for="v in HISTORY_OPTS" :key="v" :value="v">{{ EM_HISTORY_FACTOR_LABEL[v] }}</option>
          </select>
        </div>
      </div>

      <div class="border-t pt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm" data-testid="em-preview">
        <span>Điểm EM: <b class="text-lg">{{ preview.complete ? preview.em_number : '—' }}</b></span>
        <span v-if="preview.complete" :class="preview.in_ipm_program ? 'text-green-700' : 'text-amber-700'">
          {{ preview.in_ipm_program ? '✔ Thuộc chương trình IPM' : 'Không thuộc chương trình IPM — chỉ sửa khi hỏng' }}
        </span>
        <span v-if="preview.complete && preview.in_ipm_program">Chu kỳ đề xuất: <b>{{ preview.suggested_ipm_months }} tháng</b></span>
        <span class="text-xs text-slate-400">(xem trước — máy chủ tính lại khi lưu)</span>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label class="form-label">Chu kỳ duyệt (tháng)</label>
          <input v-model.number="approvedMonths" type="number" min="0" class="form-input w-full" data-testid="em-approved-months" />
        </div>
        <div>
          <label class="form-label">
            Lý do chênh lệch <span v-if="needsReason" class="text-red-500">* (chu kỳ duyệt dài hơn đề xuất)</span>
          </label>
          <textarea v-model="form.deviation_reason" rows="2" class="form-input w-full" data-testid="em-deviation" />
          <p v-if="missingReason" class="text-xs text-red-600 mt-1">Bắt buộc ghi lý do khi chu kỳ duyệt dài hơn đề xuất.</p>
        </div>
      </div>
      <div>
        <label class="form-label">Ghi chú</label>
        <textarea v-model="form.notes" rows="2" class="form-input w-full" />
      </div>

      <div class="flex justify-end gap-2 pt-2">
        <button class="btn-secondary" :disabled="!canSave" data-testid="em-save" @click="save(false)">Lưu nháp</button>
        <button class="btn-primary" :disabled="!canSave" data-testid="em-save-submit" @click="save(true)">Gửi duyệt</button>
      </div>
    </div>
  </div>
</template>
