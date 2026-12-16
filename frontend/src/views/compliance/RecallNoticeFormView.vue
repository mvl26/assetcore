<script setup lang="ts">
// IMM-10 P1-E8 — Nhập / sửa thông báo thu hồi (06 §P1-E8.1, BR-10-09).
// `/recalls/new` tạo bản Nháp; `/recalls/:id/edit` sửa khi còn Nháp / Chờ duyệt phạm vi
// (server khoá phạm vi sau khi kích hoạt — lỗi `fields` hiện cạnh ô).
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useRecallStore } from '@/stores/imm10'
import type { RecallAffectedModel, RecallNoticeInput, RequiredAction } from '@/api/imm10'
import { toApiError } from '@/api/errors'
import { useToast } from '@/composables/useToast'
import {
  RECALL_LEVELS,
  RECALL_BLOCKING_ACTIONS, RECALL_NOTICE_TYPE_OPTIONS, RECALL_REQUIRED_ACTION_OPTIONS,
  RECALL_SEVERITY_LABEL, RECALL_SOURCE_LABEL,
} from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'

const props = defineProps<{ id?: string }>()
const route = useRoute()
const router = useRouter()
const store = useRecallStore()
const toast = useToast()

const editName = computed(() => props.id || (route.params.id as string) || '')
const isEdit = computed(() => !!editName.value)

const form = reactive({
  title: '', source: 'Manufacturer', notice_type: 'Thu hồi', severity: '', recall_level: '',
  reference_no: '', published_date: '', byt_decision_no: '', byt_decision_file: '',
  required_action: '' as RequiredAction | '', action_required: '', action_deadline: '',
  report_due_date: '', serial_list: '', lot_list: '', mfg_date_from: '', mfg_date_to: '',
  software_versions: '', scope_note: '',
})
const models = ref<RecallAffectedModel[]>([{ device_model: '', udi_di: '' }])
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

const SOURCES = Object.entries(RECALL_SOURCE_LABEL).map(([value, label]) => ({ value, label }))
const SEVERITIES = Object.entries(RECALL_SEVERITY_LABEL).map(([value, label]) => ({ value, label }))
const autoBlocks = computed(() =>
  (RECALL_BLOCKING_ACTIONS as readonly string[]).includes(form.required_action))

function addModel(): void { models.value.push({ device_model: '', udi_di: '' }) }
function removeModel(i: number): void {
  models.value.splice(i, 1)
  if (!models.value.length) addModel()
}

async function loadExisting(): Promise<void> {
  if (!isEdit.value) return
  loading.value = true
  await store.fetchDetail(editName.value)
  loading.value = false
  const d = store.current
  if (!d) { error.value = store.detailError || 'Không tải được thông báo'; return }
  for (const k of Object.keys(form) as (keyof typeof form)[]) {
    ;(form as Record<string, unknown>)[k] = (d as unknown as Record<string, unknown>)[k] ?? ''
  }
  models.value = d.affected_models.length
    ? d.affected_models.map((m) => ({ device_model: m.device_model, udi_di: m.udi_di || '' }))
    : [{ device_model: d.device_model || '', udi_di: '' }]
}

function payload(): RecallNoticeInput {
  return {
    ...form,
    required_action: form.required_action || null,
    affected_models: models.value.filter((m) => m.device_model),
  }
}

function validate(): boolean {
  const fe: Record<string, string> = {}
  if (!form.title.trim()) fe.title = 'Nhập tiêu đề'
  if (!form.published_date) fe.published_date = 'Chọn ngày phát hành'
  if (!models.value.some((m) => m.device_model)) fe.affected_models = 'Chọn ít nhất 1 model bị ảnh hưởng'
  if (form.mfg_date_from && form.mfg_date_to && form.mfg_date_from > form.mfg_date_to) {
    fe.mfg_date_to = 'Ngày đến phải sau ngày từ'
  }
  fieldErrors.value = fe
  return !Object.keys(fe).length
}

async function submit(): Promise<void> {
  error.value = ''
  if (!validate()) return
  busy.value = true
  try {
    const res = isEdit.value
      ? await store.save(editName.value, payload())
      : await store.create(payload())
    toast.success(isEdit.value ? 'Đã lưu thông báo thu hồi' : `Đã tạo thông báo ${res.name}`)
    router.push(`/recalls/${res.name}`)
  } catch (e) {
    const err = toApiError(e)
    error.value = err.message
    fieldErrors.value = err.fields ?? {}
  } finally {
    busy.value = false
  }
}

onMounted(loadExisting)
</script>

<template>
  <div class="page-container" data-testid="recall-form">
    <PageHeader :title="isEdit ? `Sửa thông báo ${editName}` : 'Nhập thông báo thu hồi'"
      :back-to="isEdit ? `/recalls/${editName}` : '/recalls'"
      :breadcrumb="[{ label: 'IMM-10 · Thu hồi', to: '/recalls' }, { label: isEdit ? editName : 'Nhập mới' }]" />

    <div v-if="loading" class="card p-6">Đang tải…</div>
    <div v-else class="grid lg:grid-cols-2 gap-4">
      <div class="card p-4">
        <h3 class="font-semibold mb-3">Văn bản thu hồi</h3>
        <div class="form-group">
          <label class="form-label" for="title">Tiêu đề *</label>
          <input id="title" v-model="form.title" class="form-input" />
          <p v-if="fieldErrors.title" class="text-xs text-red-600" data-testid="err-title">{{ fieldErrors.title }}</p>
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div class="form-group">
            <label class="form-label" for="source">Nguồn *</label>
            <select id="source" v-model="form.source" class="form-select">
              <option v-for="s in SOURCES" :key="s.value" :value="s.value">{{ s.label }}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="ntype">Loại thông báo</label>
            <select id="ntype" v-model="form.notice_type" class="form-select">
              <option v-for="t in RECALL_NOTICE_TYPE_OPTIONS" :key="t" :value="t">{{ t }}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="severity">Mức độ nguy cơ</label>
            <select id="severity" v-model="form.severity" class="form-select">
              <option value="">—</option>
              <option v-for="s in SEVERITIES" :key="s.value" :value="s.value">{{ s.label }}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="level">Cấp thu hồi</label>
            <select id="level" v-model="form.recall_level" class="form-input">
              <option value="">—</option>
              <option v-for="lv in RECALL_LEVELS" :key="lv" :value="lv">{{ lv }}</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="ref">Số văn bản / FSCA</label>
            <input id="ref" v-model="form.reference_no" class="form-input" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pub">Ngày phát hành *</label>
            <input id="pub" v-model="form.published_date" type="date" class="form-input" />
            <p v-if="fieldErrors.published_date" class="text-xs text-red-600">{{ fieldErrors.published_date }}</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="byt">Số quyết định Bộ Y tế</label>
            <input id="byt" v-model="form.byt_decision_no" class="form-input" />
          </div>
        </div>
        <FileUploadField v-model="form.byt_decision_file" doctype="IMM Recall Notice"
          fieldname="byt_decision_file" :docname="editName" label="Tệp quyết định / văn bản" />
      </div>

      <div class="card p-4">
        <h3 class="font-semibold mb-3">Hành động yêu cầu</h3>
        <div class="form-group">
          <label class="form-label" for="ract">Hành động</label>
          <select id="ract" v-model="form.required_action" class="form-select" data-testid="required-action">
            <option value="">—</option>
            <option v-for="a in RECALL_REQUIRED_ACTION_OPTIONS" :key="a" :value="a">{{ a }}</option>
          </select>
          <p v-if="autoBlocks" class="text-xs text-red-700 mt-1" data-testid="auto-block-hint">
            Khi kích hoạt, mọi thiết bị khớp sẽ tự động bị tạm ngừng sử dụng.
          </p>
        </div>
        <div class="form-group">
          <label class="form-label" for="adesc">Mô tả việc cần làm</label>
          <textarea id="adesc" v-model="form.action_required" class="form-input w-full" rows="3" />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div class="form-group">
            <label class="form-label" for="adl">Hạn xử lý</label>
            <input id="adl" v-model="form.action_deadline" type="date" class="form-input" />
          </div>
          <div class="form-group">
            <label class="form-label" for="rdl">Hạn báo cáo kết quả</label>
            <input id="rdl" v-model="form.report_due_date" type="date" class="form-input" />
          </div>
        </div>
      </div>

      <div class="card p-4 lg:col-span-2">
        <h3 class="font-semibold mb-3">Phạm vi thiết bị bị ảnh hưởng</h3>
        <div class="form-group">
          <label class="form-label">Model bị ảnh hưởng *</label>
          <div v-for="(m, i) in models" :key="i" class="flex gap-2 mb-2" data-testid="model-row">
            <div class="flex-1">
              <SmartSelect v-model="m.device_model" doctype="IMM Device Model" placeholder="Chọn model..." />
            </div>
            <input v-model="m.udi_di" class="form-input w-56" placeholder="UDI-DI (nếu có)" />
            <button class="btn-ghost text-sm" type="button" @click="removeModel(i)">Bỏ</button>
          </div>
          <button class="btn-ghost text-sm" type="button" data-testid="btn-add-model" @click="addModel">
            + Thêm model
          </button>
          <p v-if="fieldErrors.affected_models" class="text-xs text-red-600" data-testid="err-models">
            {{ fieldErrors.affected_models }}
          </p>
        </div>
        <div class="grid md:grid-cols-2 gap-3">
          <div class="form-group">
            <label class="form-label" for="serials">Danh sách serial (mỗi dòng 1 số)</label>
            <textarea id="serials" v-model="form.serial_list" class="form-input w-full font-mono" rows="5" />
            <p class="text-xs text-gray-500">Có thể nạp tệp CSV ở màn chi tiết sau khi lưu.</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="lots">Danh sách số lô (mỗi dòng 1 lô)</label>
            <textarea id="lots" v-model="form.lot_list" class="form-input w-full font-mono" rows="5" />
          </div>
          <div class="form-group">
            <label class="form-label" for="mfrom">Ngày sản xuất từ</label>
            <input id="mfrom" v-model="form.mfg_date_from" type="date" class="form-input" />
          </div>
          <div class="form-group">
            <label class="form-label" for="mto">Ngày sản xuất đến</label>
            <input id="mto" v-model="form.mfg_date_to" type="date" class="form-input" />
            <p v-if="fieldErrors.mfg_date_to" class="text-xs text-red-600">{{ fieldErrors.mfg_date_to }}</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="sw">Phiên bản phần mềm bị ảnh hưởng</label>
            <input id="sw" v-model="form.software_versions" class="form-input" placeholder="vd: 2.1.0, 2.1.1" />
          </div>
          <div class="form-group">
            <label class="form-label" for="snote">Ghi chú phạm vi</label>
            <input id="snote" v-model="form.scope_note" class="form-input" />
          </div>
        </div>
        <p class="text-xs text-gray-500">
          Không nhập serial / lô / ngày / phiên bản ⇒ mọi thiết bị cùng model được đưa vào và đánh dấu "Cần kiểm tra tay".
        </p>
      </div>
    </div>

    <p v-if="error" class="text-red-700 text-sm my-2" role="alert" data-testid="form-error">{{ error }}</p>
    <div class="flex gap-2 mt-4">
      <button class="btn-primary" :disabled="busy || loading" data-testid="btn-submit" @click="submit">
        {{ isEdit ? 'Lưu' : 'Tạo thông báo' }}
      </button>
      <button class="btn-ghost" @click="router.push(isEdit ? `/recalls/${editName}` : '/recalls')">Huỷ</button>
    </div>
  </div>
</template>
