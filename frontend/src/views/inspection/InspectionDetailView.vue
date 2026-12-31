<script setup lang="ts">
// IMM-11 P1-E2 — Chi tiết phiếu kiểm định (06 §P1-E2.2.2).
// Nút workflow lấy NGUYÊN từ `allowed_transitions[]` của server — FE không tự suy.
// Lỗi `fields` của server (vd thiếu giấy chứng nhận khi Đạt) hiện cạnh đúng ô.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useInspectionStore } from '@/stores/imm11'
import type { InspectionFinding, InspectionPatch } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { useModal } from '@/composables/useModal'
import { useToast } from '@/composables/useToast'
import { formatDate } from '@/utils/formatters'
import {
  INSPECTION_RESULT_OPTIONS, inspectionResultClass, inspectionStateClass, inspectionStateLabel,
} from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import AssetContextCard from '@/components/asset/AssetContextCard.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import SourceCostPanel from '@/components/finance/SourceCostPanel.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import FileUploadField from '@/components/common/FileUploadField.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'

const props = defineProps<{ id?: string }>()
const route = useRoute()
const router = useRouter()
const store = useInspectionStore()
const modal = useModal()
const toast = useToast()

const name = computed(() => props.id || (route.params.id as string) || '')
const doc = computed(() => store.current)
const busy = ref(false)
const fieldErrors = ref<Record<string, string>>({})
const formError = ref('')

const form = reactive<Required<Pick<InspectionPatch,
  'inspection_org' | 'org_registration_no' | 'planned_date' | 'inspection_date' | 'result'
  | 'certificate_no' | 'certificate_file' | 'stamp_no' | 'valid_until' | 'cost'>>>({
  inspection_org: null, org_registration_no: null, planned_date: null, inspection_date: null,
  result: null, certificate_no: null, certificate_file: null, stamp_no: null,
  valid_until: null, cost: null,
})
const findings = ref<InspectionFinding[]>([])

/** Lý do cho action cần lý do (Trả lại / Huỷ) hoặc huỷ kết quả đã xác nhận. */
const reasonFor = ref<'' | 'Trả lại' | 'Huỷ' | 'cancel-submitted'>('')
const reason = ref('')

const isPass = computed(() => form.result === 'Đạt')
const editable = computed(() => !!doc.value?.can_edit)
/** Lỗi nạp bản ghi — phân loại 404/403/mạng qua SSoT `useDetailAccess` (AC-UX-072). */
const access = useDetailAccess(() => store.detailRawError)
/** Chỉ mở đường dẫn tệp nội bộ — chặn `javascript:`/URL ngoài lưu trong trường đính kèm. */
const certificateHref = computed(() => {
  const f = doc.value?.certificate_file || ''
  return /^\/(private\/)?files\//.test(f) ? f : ''
})

function hydrate(): void {
  const d = doc.value
  if (!d) return
  for (const k of Object.keys(form) as (keyof typeof form)[]) {
    ;(form as Record<string, unknown>)[k] = (d as unknown as Record<string, unknown>)[k] ?? null
  }
  findings.value = (d.findings || []).map((f) => ({ ...f }))
}

watch(doc, hydrate)

async function load(): Promise<void> {
  fieldErrors.value = {}
  await store.fetchDetail(name.value)
}

function patch(): InspectionPatch {
  return { ...form, findings: findings.value.filter((f) => (f.item || '').trim()) }
}

function showError(e: unknown): void {
  const err = toApiError(e)
  fieldErrors.value = err.fields ?? {}
  formError.value = err.message
}

async function save(): Promise<void> {
  busy.value = true
  formError.value = ''
  fieldErrors.value = {}
  try {
    await store.save(name.value, patch())
    toast.success('Đã lưu phiếu kiểm định')
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function runAction(action: string): Promise<void> {
  if (action === 'Trả lại' || action === 'Huỷ') {
    reasonFor.value = action
    reason.value = ''
    return
  }
  if (action === 'Xác nhận' && form.result === 'Không đạt') {
    const ok = await modal.confirm({
      title: 'Xác nhận kết quả Không đạt',
      body: 'Thiết bị sẽ chuyển sang Ngừng sử dụng và hệ thống tạo phiếu sửa chữa. Tiếp tục?',
      confirmText: 'Xác nhận', cancelText: 'Huỷ', tone: 'critical',
    })
    if (!ok) return
  }
  await doTransition(action, editable.value ? patch() : {})
}

async function doTransition(action: string, data: InspectionPatch): Promise<void> {
  busy.value = true
  formError.value = ''
  fieldErrors.value = {}
  try {
    const res = await store.transition(name.value, action, data)
    if (res.suggested_repair && action === 'Xác nhận') {
      toast.warning(`Đã tạo phiếu sửa chữa ${res.suggested_repair}. Thiết bị ngừng sử dụng tới khi kiểm định đạt.`)
    } else {
      toast.success(`Đã thực hiện: ${action}`)
    }
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function submitReason(): Promise<void> {
  const r = reason.value.trim()
  if (r.length < 5) {
    fieldErrors.value = { reason: 'Nhập lý do (≥ 5 ký tự)' }
    return
  }
  if (reasonFor.value === 'cancel-submitted') {
    busy.value = true
    try {
      await store.cancelSubmitted(name.value, r)
      toast.success('Đã huỷ kết quả kiểm định')
      reasonFor.value = ''
    } catch (e) {
      showError(e)
    } finally {
      busy.value = false
    }
    return
  }
  const field = reasonFor.value === 'Trả lại' ? 'rejection_reason' : 'cancel_reason'
  const action = reasonFor.value
  await doTransition(action, { [field]: r })
  if (!formError.value) reasonFor.value = ''
}

function addFinding(): void {
  findings.value.push({ item: '', measured_value: '', limit_value: '', unit: '', passed: 1 })
}
function removeFinding(i: number): void {
  findings.value.splice(i, 1)
}

onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="store.detailLoading && !doc"
    :error-kind="access.kind.value"
    :error-message="access.message.value || store.detailError || ''"
    :doc="doc"
    entity-label="phiếu kiểm định"
    :record-id="name"
    back-label="Về danh sách kiểm định"
    @retry="load()"
    @back="router.push('/inspection')">
    <template #title>
    <PageHeader
      :title="doc ? `Phiếu kiểm định ${doc.name}` : 'Phiếu kiểm định'"
      back-to="/inspection"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection' }, { label: name }]" />
    </template>

    <template #side>
      <AssetContextCard :asset="doc?.asset" />
      <SourceCostPanel v-if="doc" doctype="IMM Asset Inspection" :name="doc.name" />
    </template>

    <template v-if="doc" #actions>
      <div class="ml-auto flex gap-2" data-testid="workflow-actions">
          <button v-if="editable" class="btn-ghost" :disabled="busy" data-testid="btn-save" @click="save">Lưu</button>
          <button v-for="t in doc.allowed_transitions" :key="t.action" class="btn-primary"
            :disabled="busy" :data-testid="`action-${t.action}`" @click="runAction(t.action)">
            {{ t.action }}
          </button>
          <button v-if="doc.can_cancel_submitted" class="btn-ghost text-red-700" :disabled="busy"
            data-testid="btn-cancel-submitted" @click="reasonFor = 'cancel-submitted'; reason = ''">
            Huỷ kết quả
          </button>
        </div>
    </template>

    <template v-if="doc">
      <!-- Đầu trang -->
      <div class="card p-4 mb-4 flex flex-wrap items-center gap-3">
        <span class="badge" :class="inspectionStateClass(doc.workflow_state)" data-testid="state-badge">
          {{ inspectionStateLabel(doc.workflow_state) }}
        </span>
        <span>Thiết bị:
          <a class="link" @click="router.push(`/assets/${doc.asset}`)">{{ doc.asset_name || doc.asset }}</a>
        </span>
        <span>{{ doc.device_type_name }} · {{ doc.inspection_type }}</span>
        <span class="text-xs text-gray-500">{{ doc.legal_reference }}</span>
      </div>

      <div v-if="formError" class="card p-3 mb-4 bg-red-50 text-red-700" role="alert" data-testid="form-error">
        {{ formError }}
      </div>

      <!-- Hộp nhập lý do -->
      <div v-if="reasonFor" class="card p-4 mb-4" data-testid="reason-box">
        <label class="form-label" for="reason">
          Lý do {{ reasonFor === 'cancel-submitted' ? 'huỷ kết quả' : reasonFor.toLowerCase() }} *
        </label>
        <textarea id="reason" v-model="reason" class="form-input w-full" rows="2" />
        <p v-if="fieldErrors.reason" class="text-xs text-red-600">{{ fieldErrors.reason }}</p>
        <div class="flex gap-2 mt-2">
          <button class="btn-primary" :disabled="busy" data-testid="btn-reason-ok" @click="submitReason">Đồng ý</button>
          <button class="btn-ghost" @click="reasonFor = ''">Đóng</button>
        </div>
      </div>

      <div class="grid md:grid-cols-2 gap-4">
        <!-- Tổ chức và lịch -->
        <div class="card p-4">
          <h3 class="font-semibold mb-3">Tổ chức và lịch</h3>
          <div class="form-group">
            <label class="form-label" for="org">Tổ chức kiểm định</label>
            <SmartSelect id="org" v-model="form.inspection_org" doctype="AC Supplier" :disabled="!editable"
              placeholder="Chọn tổ chức kiểm định..." />
            <p v-if="fieldErrors.inspection_org" class="text-xs text-red-600">{{ fieldErrors.inspection_org }}</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="regno">Số đăng ký hoạt động</label>
            <input id="regno" v-model="form.org_registration_no" class="form-input" :disabled="!editable" />
          </div>
          <div class="form-group">
            <label class="form-label" for="planned">Ngày dự kiến</label>
            <input id="planned" v-model="form.planned_date" type="date" class="form-input" :disabled="!editable" />
            <p v-if="fieldErrors.planned_date" class="text-xs text-red-600">{{ fieldErrors.planned_date }}</p>
          </div>
        </div>

        <!-- Kết quả -->
        <div class="card p-4">
          <h3 class="font-semibold mb-3">Kết quả</h3>
          <div class="form-group">
            <label class="form-label" for="idate">Ngày kiểm định</label>
            <input id="idate" v-model="form.inspection_date" type="date" class="form-input" :disabled="!editable" />
            <p v-if="fieldErrors.inspection_date" class="text-xs text-red-600">{{ fieldErrors.inspection_date }}</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="result">Kết quả</label>
            <select id="result" v-model="form.result" class="form-select" :disabled="!editable" data-testid="sel-result">
              <option :value="null">—</option>
              <option v-for="r in INSPECTION_RESULT_OPTIONS" :key="r" :value="r">{{ r }}</option>
            </select>
            <span v-if="!editable && doc.result" class="badge ml-2" :class="inspectionResultClass(doc.result)">{{ doc.result }}</span>
          </div>
          <div class="form-group">
            <label class="form-label" for="certno">Số giấy chứng nhận kiểm định<span v-if="isPass"> *</span></label>
            <input id="certno" v-model="form.certificate_no" class="form-input" :disabled="!editable" />
            <p v-if="fieldErrors.certificate_no" class="text-xs text-red-600" data-testid="err-certificate_no">
              {{ fieldErrors.certificate_no }}
            </p>
          </div>
          <div class="form-group">
            <FileUploadField
              v-if="editable"
              :model-value="form.certificate_file || ''"
              @update:model-value="(v: string) => (form.certificate_file = v || null)"
              :label="isPass ? 'File giấy chứng nhận kiểm định *' : 'File giấy chứng nhận kiểm định'"
              doctype="IMM Asset Inspection" fieldname="certificate_file" :docname="doc.name" />
            <a v-else-if="certificateHref" :href="certificateHref" target="_blank" rel="noopener" class="link">
              Xem giấy chứng nhận
            </a>
            <p v-if="fieldErrors.certificate_file" class="text-xs text-red-600" data-testid="err-certificate_file">
              {{ fieldErrors.certificate_file }}
            </p>
          </div>
          <div class="form-group">
            <label class="form-label" for="stamp">Số tem</label>
            <input id="stamp" v-model="form.stamp_no" class="form-input" :disabled="!editable" />
          </div>
          <div class="form-group">
            <label class="form-label" for="until">Hạn kiểm định<span v-if="isPass"> *</span></label>
            <input id="until" v-model="form.valid_until" type="date" class="form-input" :disabled="!editable" />
            <p class="text-xs text-gray-500">
              Ưu tiên ngày ghi trên giấy chứng nhận.
              <template v-if="doc.valid_until_suggested">Gợi ý theo chu kỳ: {{ formatDate(doc.valid_until_suggested) }}.</template>
              <span v-else-if="doc.cycle_configured === false" class="text-amber-700" data-testid="no-cycle-hint">
                Loại thiết bị này chưa cấu hình chu kỳ kiểm định — nhập hạn theo giấy chứng nhận.
              </span>
            </p>
            <p v-if="fieldErrors.valid_until" class="text-xs text-red-600">{{ fieldErrors.valid_until }}</p>
          </div>
          <div class="form-group">
            <label class="form-label" for="cost">Chi phí (VNĐ)</label>
            <input id="cost" v-model.number="form.cost" type="number" min="0" class="form-input" :disabled="!editable" />
          </div>
        </div>
      </div>

      <!-- Hạng mục -->
      <div class="card p-4 mt-4" data-testid="findings">
        <h3 class="font-semibold mb-3">Hạng mục kiểm định</h3>
        <table class="table w-full text-sm">
          <thead><tr><th>Hạng mục</th><th>Giá trị đo</th><th>Giới hạn</th><th>Đơn vị</th><th>Đạt</th><th /></tr></thead>
          <tbody>
            <tr v-for="(f, i) in findings" :key="i">
              <td><input v-model="f.item" class="form-input" :disabled="!editable" aria-label="Hạng mục" /></td>
              <td><input v-model="f.measured_value" class="form-input" :disabled="!editable" aria-label="Giá trị đo" /></td>
              <td><input v-model="f.limit_value" class="form-input" :disabled="!editable" aria-label="Giới hạn" /></td>
              <td><input v-model="f.unit" class="form-input" :disabled="!editable" aria-label="Đơn vị" /></td>
              <td>
                <input type="checkbox" :checked="!!f.passed" :disabled="!editable" aria-label="Đạt"
                  @change="f.passed = ($event.target as HTMLInputElement).checked ? 1 : 0" />
              </td>
              <td><button v-if="editable" class="btn-ghost text-xs" @click="removeFinding(i)">Xoá</button></td>
            </tr>
            <tr v-if="!findings.length"><td colspan="6" class="text-gray-400">Chưa có hạng mục.</td></tr>
          </tbody>
        </table>
        <button v-if="editable" class="btn-ghost text-sm mt-2" @click="addFinding">+ Thêm hạng mục</button>
      </div>

      <!-- Liên kết -->
      <div class="card p-4 mt-4" data-testid="links">
        <h3 class="font-semibold mb-2">Liên kết</h3>
        <p v-if="doc.linked_repair">Phiếu sửa chữa liên quan:
          <a class="link" @click="router.push(`/cm/work-orders/${doc.linked_repair}`)">{{ doc.linked_repair }}</a>
        </p>
        <p v-if="doc.suggested_repair" data-testid="suggested-repair">Phiếu sửa chữa từ kiểm định không đạt:
          <a class="link" @click="router.push(`/cm/work-orders/${doc.suggested_repair}`)">{{ doc.suggested_repair }}</a>
        </p>
        <p v-if="doc.rejection_reason">Lý do trả lại: {{ doc.rejection_reason }}</p>
        <p v-if="doc.cancel_reason">Lý do huỷ: {{ doc.cancel_reason }}</p>
        <p v-if="!doc.linked_repair && !doc.suggested_repair && !doc.rejection_reason && !doc.cancel_reason"
          class="text-gray-400">Không có.</p>
      </div>
    </template>
  </DetailPageShell>
</template>
