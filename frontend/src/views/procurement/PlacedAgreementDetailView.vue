<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b — Hợp đồng đặt, mượn, thuê thiết bị: soạn / chi tiết / workflow.
// Nút chuyển trạng thái theo `allowed_transitions`, nút phụ theo cờ `can_*` (GATE-8 / LL-FE-51).
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePlacedAgreementStore } from '@/stores/imm03'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import type { DetailTab } from '@/components/common/DetailTabBar.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import PlacedAgreementAssetsTab from '@/components/procurement/PlacedAgreementAssetsTab.vue'
import PlacedAgreementVolumeTab from '@/components/procurement/PlacedAgreementVolumeTab.vue'
import PlacedTransferToHospitalDialog from '@/components/procurement/PlacedTransferToHospitalDialog.vue'
import {
  PLACED_AGREEMENT_TYPES, PLACED_END_OF_TERM, PLACED_JOINT_VENTURE_TYPE, PLACED_RESPONSIBILITIES,
  PLACED_SERVICE_VOLUME_TYPE, placedStateClass, placedStateLabel,
} from '@/constants/labels'
import { formatDate, formatDateTime } from '@/utils/formatters'
import type { PlacedAgreementAssetLine } from '@/types/imm03'

const props = defineProps<{ id?: string }>()
const store = usePlacedAgreementStore()
const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const notify = useNotify()

const DT = 'IMM Placed Equipment Agreement'
const isNew = computed(() => !props.id)
const doc = computed(() => (isNew.value ? null : store.current))
const editable = computed(() => isNew.value || !!doc.value?.can_edit)
const state = computed(() => doc.value?.workflow_state || 'Draft')

const form = reactive({
  agreement_type: PLACED_AGREEMENT_TYPES[0] as string, supplier: '', contract_no: '', sign_date: '',
  department: '', procurement_decision: '', tender_package_ref: '', contract_file: '',
  start_date: '', end_date: '', max_term_years: null as number | null, term_warning_reason: '',
  committed_volume: null as number | null, volume_uom: '',
  maintenance_responsibility: 'Nhà cung cấp', calibration_inspection_responsibility: 'Nhà cung cấp',
  insurance_responsibility: 'Nhà cung cấp', end_of_term_action: 'Trả lại', jv_approval_file: '',
  assets: [] as PlacedAgreementAssetLine[],
})
const isServiceVolume = computed(() => form.agreement_type === PLACED_SERVICE_VOLUME_TYPE)
const isJointVenture = computed(() => form.agreement_type === PLACED_JOINT_VENTURE_TYPE)

const tab = ref('info')
const tabs = computed<DetailTab[]>(() => [
  { key: 'info', label: 'Thông tin hợp đồng' },
  { key: 'assets', label: 'Thiết bị', badge: form.assets.length ? String(form.assets.length) : undefined },
  ...(isNew.value ? [] : [{ key: 'volume', label: 'Khối lượng' }]),
])

const loading = ref(false)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)
const confirmAction = ref<string | null>(null)
const actionReason = ref('')
const actionError = ref('')
const showTransfer = ref(false)
const transferError = ref('')
const showAccountant = ref(false)

function fillForm(): void {
  const d = doc.value
  if (!d) return
  for (const k of Object.keys(form) as (keyof typeof form)[]) {
    if (k === 'assets') continue
    const v = (d as unknown as Record<string, unknown>)[k]
    ;(form as Record<string, unknown>)[k] = v ?? (typeof form[k] === 'number' ? null : '')
  }
  form.assets = d.assets.map(a => ({ ...a }))
}

async function load(): Promise<void> {
  loadError.value = null
  if (!props.id) {
    const dec = route.query.from_decision
    if (typeof dec === 'string' && dec) form.procurement_decision = dec
    return
  }
  loading.value = true
  try {
    const res = await store.fetchOne(props.id)
    if (res) fillForm()
    else loadError.value = store.lastApiError
  } finally {
    loading.value = false
  }
}

function payload(): Record<string, unknown> {
  const { assets, ...rest } = form
  const out: Record<string, unknown> = { ...rest }
  if (!isServiceVolume.value) out.max_term_years = rest.max_term_years || null
  out.assets = assets.map(a => ({ asset: a.asset, received_date: a.received_date || null }))
  return out
}

async function save(): Promise<void> {
  const fromDecision = isNew.value ? form.procurement_decision : ''
  const res = isNew.value
    ? await store.create(payload(), fromDecision)
    : await store.update(props.id as string, payload())
  if (!res) {
    notify.fromError(store.lastApiError)
    return
  }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'hợp đồng đặt, mượn thiết bị' } })
  if (isNew.value) router.replace({ name: 'PlacedAgreementDetail', params: { id: res.name } })
  else fillForm()
}

function openConfirm(action: string): void {
  actionError.value = ''
  actionReason.value = ''
  confirmAction.value = action
}

async function runAction(action: string): Promise<void> {
  if (!props.id) return
  actionError.value = ''
  const res = await store.transition(props.id, action, actionReason.value)
  if (!res) {
    actionError.value = store.lastApiError?.message || 'Không thực hiện được thao tác.'
    return
  }
  confirmAction.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `trạng thái «${placedStateLabel(res.workflow_state)}»` } })
  if (res.renewed_to) {
    router.push({ name: 'PlacedAgreementDetail', params: { id: res.renewed_to } })
    return
  }
  fillForm()
}

function addDraftAsset(asset: string, receivedDate: string): void {
  if (form.assets.some(a => a.asset === asset)) return
  form.assets.push({ name: '', idx: form.assets.length + 1, asset, received_date: receivedDate || null,
    line_status: 'Đang sử dụng' })
}

async function attach(asset: string, receivedDate: string): Promise<void> {
  if (editable.value) { addDraftAsset(asset, receivedDate); return }
  const res = await store.attachAsset(props.id as string, asset, receivedDate)
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'thiết bị vào hợp đồng' } })
  fillForm()
}

async function recordVolume(period: string, used: number, note: string): Promise<void> {
  const res = await store.recordVolume(props.id as string, period, used, note)
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `khối lượng tháng ${period}` } })
}

async function confirmHandover(_d: string, _m: string, values: { asset: string; handover_value: number }[]): Promise<void> {
  transferError.value = ''
  const res = await store.confirmHandover(props.id as string, values)
  if (!res) { transferError.value = store.lastApiError?.message || 'Không xác nhận được.'; return }
  showAccountant.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'xác nhận của kế toán' } })
  fillForm()
}

async function transfer(date: string, minutes: string, values: { asset: string; handover_value: number }[],
                        confirmed: boolean): Promise<void> {
  transferError.value = ''
  const res = await store.transferToHospital(props.id as string, date, minutes, values, confirmed)
  if (!res) {
    transferError.value = store.lastApiError?.message || 'Không chuyển giao được.'
    return
  }
  showTransfer.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'chuyển giao thiết bị cho bệnh viện' } })
  fillForm()
}

const openLines = computed(() => (doc.value?.assets || []).filter(a => a.line_status === 'Đang sử dụng'))
const needsReason = (a: string) => a === 'Chấm dứt'

watch(() => props.id, load)
onMounted(load)
</script>

<template>
  <DetailPageShell
    v-model:active-tab="tab"
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="isNew ? form : doc"
    :tabs="tabs"
    entity-label="hợp đồng đặt, mượn thiết bị"
    :record-id="props.id"
    back-label="Về danh sách hợp đồng"
    @retry="load()"
    @back="router.push({ name: 'PlacedAgreementList' })">
    <template #title>
      <PageHeader
:back-to="{ name: 'PlacedAgreementList' }" back-label="← Danh sách hợp đồng đặt, mượn"
        :title="isNew ? 'Soạn hợp đồng đặt, mượn, thuê thiết bị' : `Hợp đồng ${doc?.contract_no || props.id}`"
        :subtitle="doc ? `${doc.supplier_name} · ${doc.agreement_type}` : 'Thiết bị thuộc sở hữu bên thứ ba: không tính hao mòn, không thanh lý.'">
        <template #actions>
          <span v-if="doc" class="rounded px-2 py-0.5 text-xs font-medium" :class="placedStateClass(state)">
            {{ placedStateLabel(state) }}
          </span>
          <span
v-if="doc && doc.days_to_end !== null && doc.days_to_end !== undefined && doc.docstatus === 1"
            class="text-xs text-slate-500">
            {{ doc.days_to_end >= 0 ? `Còn ${doc.days_to_end} ngày` : `Quá hạn ${-doc.days_to_end} ngày` }}
          </span>
        </template>
      </PageHeader>
    </template>

    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
      <button
v-if="editable && (isNew ? can('procurement.create') : can('procurement.write'))" class="btn-primary text-sm"
        :disabled="store.saving" @click="save">
        {{ store.saving ? 'Đang lưu…' : 'Lưu' }}
      </button>
      <button
v-for="t in doc?.allowed_transitions || []" :key="t.action" class="btn-secondary text-sm"
        :disabled="store.saving" @click="openConfirm(t.action)">
        {{ t.action }}
      </button>
      <button
v-if="doc?.can_confirm_handover" class="btn-secondary text-sm" :disabled="store.saving"
        data-testid="pea-confirm-handover" @click="transferError = ''; showAccountant = true">
        Kế toán xác nhận chuyển giao
      </button>
      <button v-if="doc?.can_transfer_to_hospital" class="btn-secondary text-sm" @click="transferError = ''; showTransfer = true">
        Chuyển giao cho bệnh viện
      </button>
    </div>
    </template>

    <div v-if="doc?.warnings?.length" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" role="status">
      <p v-for="w in doc.warnings" :key="w.code">{{ w.message }}</p>
    </div>
    <div v-if="doc?.renewed_to" class="mb-3 rounded border border-slate-200 bg-slate-50 p-3 text-sm">
      Hợp đồng đã được gia hạn —
      <router-link :to="{ name: 'PlacedAgreementDetail', params: { id: doc.renewed_to } }" class="text-emerald-700 underline">mở bản gia hạn</router-link>.
    </div>
    <div v-if="doc?.amended_from" class="mb-3 text-xs text-slate-500">
      Gia hạn từ
      <router-link :to="{ name: 'PlacedAgreementDetail', params: { id: doc.amended_from } }" class="underline">bản trước</router-link>;
      thời hạn tính từ {{ formatDate(doc.original_start_date) }}.
    </div>

    <section v-if="tab === 'info'" class="card mb-4 grid gap-3 p-4 sm:grid-cols-2" data-testid="placed-info-tab">
      <label class="text-sm">Loại hợp đồng *
        <select v-model="form.agreement_type" aria-label="Loại hợp đồng" class="form-input w-full" :disabled="!editable">
          <option v-for="t in PLACED_AGREEMENT_TYPES" :key="t" :value="t">{{ t }}</option>
        </select>
      </label>
      <label class="text-sm">Nhà cung cấp *
        <SmartSelect id="placed-supplier" v-model="form.supplier" doctype="AC Supplier" :disabled="!editable" />
      </label>
      <label class="text-sm">Số hợp đồng *
        <input v-model="form.contract_no" aria-label="Số hợp đồng" class="form-input w-full" :disabled="!editable" />
      </label>
      <label class="text-sm">Ngày ký
        <DateInput v-model="form.sign_date" :disabled="!editable" />
      </label>
      <label class="text-sm">Khoa sử dụng
        <SmartSelect id="placed-department" v-model="form.department" doctype="AC Department" :disabled="!editable" />
      </label>
      <label class="text-sm">Gói thầu
        <input v-model="form.tender_package_ref" aria-label="Gói thầu" class="form-input w-full" :disabled="!editable" />
      </label>
      <label class="text-sm">Hiệu lực từ ngày *
        <DateInput v-model="form.start_date" :disabled="!editable" />
      </label>
      <label class="text-sm">Hiệu lực đến ngày *
        <DateInput v-model="form.end_date" :disabled="!editable" />
      </label>
      <template v-if="isServiceVolume">
        <label class="text-sm">Khối lượng cam kết
          <input v-model.number="form.committed_volume" aria-label="Khối lượng cam kết" type="number" min="0" class="form-input w-full" :disabled="!editable" />
        </label>
        <label class="text-sm">Đơn vị tính khối lượng
          <SmartSelect id="placed-uom" v-model="form.volume_uom" doctype="AC UOM" :disabled="!editable" />
        </label>
        <p class="text-xs text-slate-500 sm:col-span-2">
          Thời hạn hợp đồng theo khối lượng dịch vụ không quá mức trần trong tham số pháp lý (Luật Đấu thầu 60/2026/QH16 Điều 35).
        </p>
      </template>
      <label v-if="doc?.warnings?.length || form.term_warning_reason" class="text-sm sm:col-span-2">Lý do vẫn áp dụng thời hạn (bắt buộc khi có cảnh báo) *
        <textarea v-model="form.term_warning_reason" aria-label="Lý do vẫn áp dụng thời hạn" rows="2" class="form-input w-full" :disabled="!editable" />
      </label>
      <label class="text-sm">Trách nhiệm bảo trì
        <select v-model="form.maintenance_responsibility" aria-label="Trách nhiệm bảo trì" class="form-input w-full" :disabled="!editable">
          <option v-for="r in PLACED_RESPONSIBILITIES" :key="r" :value="r">{{ r }}</option>
        </select>
      </label>
      <label class="text-sm">Trách nhiệm hiệu chuẩn, kiểm định
        <select v-model="form.calibration_inspection_responsibility" aria-label="Trách nhiệm hiệu chuẩn, kiểm định" class="form-input w-full" :disabled="!editable">
          <option v-for="r in PLACED_RESPONSIBILITIES" :key="r" :value="r">{{ r }}</option>
        </select>
      </label>
      <label class="text-sm">Trách nhiệm bảo hiểm
        <select v-model="form.insurance_responsibility" aria-label="Trách nhiệm bảo hiểm" class="form-input w-full" :disabled="!editable">
          <option v-for="r in PLACED_RESPONSIBILITIES" :key="r" :value="r">{{ r }}</option>
        </select>
      </label>
      <label class="text-sm">Xử lý khi hết hạn
        <select v-model="form.end_of_term_action" aria-label="Xử lý khi hết hạn" class="form-input w-full" :disabled="!editable">
          <option v-for="r in PLACED_END_OF_TERM" :key="r" :value="r">{{ r }}</option>
        </select>
      </label>
      <div class="sm:col-span-2">
        <FileUploadField
v-model="form.contract_file" :doctype="DT" fieldname="contract_file"
          :docname="props.id || ''" label="Tệp hợp đồng đã ký (bắt buộc để gửi duyệt)" :disabled="!editable" />
      </div>
      <div v-if="isJointVenture" class="sm:col-span-2">
        <FileUploadField
v-model="form.jv_approval_file" :doctype="DT" fieldname="jv_approval_file"
          :docname="props.id || ''" label="Văn bản phê duyệt đề án liên doanh, liên kết" :disabled="!editable" />
      </div>
      <p v-if="doc?.termination_reason" class="text-sm sm:col-span-2">Lý do chấm dứt: {{ doc.termination_reason }}</p>
      <p v-if="doc?.can_transfer_to_hospital || doc?.accountant_confirmation" class="text-sm sm:col-span-2" data-testid="pea-accountant-confirmation">
        <template v-if="doc?.accountant_confirmation">
          Kế toán đã xác nhận chuyển giao: {{ doc.accountant_confirmation.by_name }}<span v-if="doc.accountant_confirmation.on"> — {{ formatDateTime(doc.accountant_confirmation.on) }}</span>
        </template>
        <span v-else class="text-amber-700">Chưa có xác nhận của kế toán tài sản — cần xác nhận trước khi chuyển giao cho bệnh viện.</span>
      </p>
    </section>

    <PlacedAgreementAssetsTab
v-if="tab === 'assets'" :lines="form.assets" :draft="editable"
      :can-attach="editable || !!doc?.can_attach_asset" :busy="store.saving"
      @attach="attach" @remove="(a: string) => (form.assets = form.assets.filter(x => x.asset !== a))" />

    <PlacedAgreementVolumeTab
v-if="tab === 'volume' && doc" :log="doc.volume_log" :summary="doc.volume_summary"
      :uom="doc.volume_uom" :can-record="!!doc.can_record_volume" :busy="store.saving" @record="recordVolume" />


    <BaseModal v-if="confirmAction" :title="`Xác nhận: ${confirmAction}`" size="sm" :error="actionError" @close="confirmAction = null">
      <p class="text-sm">Thực hiện «{{ confirmAction }}» cho hợp đồng {{ doc?.contract_no }}?</p>
      <label v-if="needsReason(confirmAction)" class="mt-2 block text-sm">Lý do chấm dứt *
        <textarea v-model="actionReason" aria-label="Lý do chấm dứt" rows="2" class="form-input w-full" />
      </label>
      <p v-if="confirmAction === 'Gia hạn'" class="mt-2 text-xs text-slate-500">
        Bản hiện tại chuyển sang «Đã gia hạn»; hệ thống tạo bản gia hạn (nháp) mang các thiết bị đang dùng sang để sửa thời hạn rồi gửi duyệt.
      </p>
      <template #footer>
        <button class="btn-ghost text-sm" @click="confirmAction = null">Huỷ</button>
        <button
class="btn-primary text-sm" :disabled="store.saving || (needsReason(confirmAction) && !actionReason.trim())"
          @click="runAction(confirmAction)">
Đồng ý
</button>
      </template>
    </BaseModal>

    <PlacedTransferToHospitalDialog
v-if="showTransfer && doc" :agreement="doc.name" :lines="openLines"
      :busy="store.saving" :error="transferError" :confirmed-values="doc.accountant_confirmation?.values ?? null"
      @close="showTransfer = false" @confirm="transfer" />
    <PlacedTransferToHospitalDialog
v-if="showAccountant && doc" mode="accountant" :agreement="doc.name" :lines="openLines"
      :busy="store.saving" :error="transferError" @close="showAccountant = false" @confirm="confirmHandover" />
  </DetailPageShell>
</template>
