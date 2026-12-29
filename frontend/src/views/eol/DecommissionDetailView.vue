<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 · Xử lý tài sản (P1-E4, NĐ 186/2025 + thiết bị bức xạ) — chi tiết hồ sơ.
//
// Nút thao tác 100% SERVER-DRIVEN từ `allowed_actions` (get_decommission): mỗi action
// mở hộp thoại nhập trường của bước (meta từ `field_meta`), gửi `transition_decommission`.
// KHÔNG suy nút từ workflow_state/docstatus ở FE (GATE-8/LL-FE-51). Action có
// `blocked_reason` ⇒ nút vô hiệu + lý do hiển thị (no dead-control, LL-FE-47).
//
// 4-layer: view → useApi → api/imm14. Nhãn VI qua SSoT constants/labels.ts.
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useApi } from '@/composables/useApi'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import {
  getDecommission, transitionDecommission, cancelDecommission, getDossierPrint,
  listDecommissions, bulkTransitionDecommissions, downloadDossierPdf,
  type DecommissionAction, type DecommissionRecord, type DossierTemplate, type DossierTemplateInfo,
} from '@/api/imm14'
import PageHeader from '@/components/common/PageHeader.vue'
import AssetContextCard from '@/components/asset/AssetContextCard.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import DecommissionActionDialog from '@/components/eol/DecommissionActionDialog.vue'
import DecommissionContractRefCard from '@/components/eol/DecommissionContractRefCard.vue'
import DecommissionRecoveredPartsCard from '@/components/eol/DecommissionRecoveredPartsCard.vue'
import DecommissionRadiationCard from '@/components/eol/DecommissionRadiationCard.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import {
  disposalMethodLabel,
  decommissionStateLabel,
  decommissionStateClass,
  disposalOverdueLabel,
  riskClassificationLabel,
} from '@/constants/labels'
import { formatDate, formatCurrency } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'

const props = defineProps<{ id: string }>()

const router = useRouter()
const api = useApi()
const notify = useNotify()

const record = ref<DecommissionRecord | null>(null)
const loading = ref(true)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

async function load() {
  loadError.value = null
  loading.value = true
  try {
    const res = await api.run(() => getDecommission(props.id), {
      silentSuccess: true,
      silentError: true,
    })
    if (res) {
      record.value = res
      void loadDossierPeers(res)
    } else {
      loadError.value = api.lastError.value ?? null
      record.value = null
    }
  } finally {
    loading.value = false
  }
}

// ── Thao tác workflow (server-driven) ───────────────────────────────────────────
const actions = computed<DecommissionAction[]>(() => record.value?.allowed_actions ?? [])
const blockedHints = computed(() =>
  actions.value.filter((a) => a.blocked_reason).map((a) => `${a.label}: ${a.blocked_reason}`),
)
const fallbackHint = computed(() => record.value?.approve_blocked_reason ?? '')
const showNoActionsHint = computed(
  () => !actions.value.length && !canCancel.value && fallbackHint.value.trim().length > 0,
)

const activeAction = ref<DecommissionAction | null>(null)
const actionError = ref<string | null>(null)
const busy = ref(false)

function openAction(a: DecommissionAction) {
  if (a.blocked_reason) return
  actionError.value = null
  activeAction.value = a
}

// ── P1-E4 #20 — chuyển hàng loạt mọi hồ sơ cùng số bộ hồ sơ (ADR-IMM14-E4-03) ─────────
// BE chỉ nhận khi mọi hồ sơ mở cùng `dossier_no` ở CÙNG trạng thái; tất cả hoặc không.
const dossierPeers = ref(0)
const applyToDossier = ref(false)

async function loadDossierPeers(rec: DecommissionRecord): Promise<void> {
  dossierPeers.value = 0
  applyToDossier.value = false
  if (!rec.dossier_no) return
  const res = await api.run(() => listDecommissions({ dossier_no: rec.dossier_no ?? '' }, 1, 100), {
    silentSuccess: true,
    silentError: true,
  })
  dossierPeers.value = (res?.data ?? []).filter((r) => r.workflow_state === rec.workflow_state).length
}

const canBulk = computed(() => dossierPeers.value > 1 && !!record.value?.dossier_no)

async function submitAction(values: Record<string, unknown>) {
  const rec = record.value
  const a = activeAction.value
  if (!rec || !a) return
  busy.value = true
  actionError.value = null
  const bulk = canBulk.value && applyToDossier.value
  const res = bulk
    ? await api.run(() => bulkTransitionDecommissions(rec.dossier_no ?? '', a.action, values), {
      silentSuccess: true,
      silentError: true,
    })
    : await api.run(() => transitionDecommission(rec.name, a.action, values), {
      silentSuccess: true,
      silentError: true,
    })
  busy.value = false
  if (res) {
    activeAction.value = null
    notify.show({
      code: MSG.UI_SAVE_SUCCESS,
      ctx: {
        entity: 'count' in res
          ? `${res.count} hồ sơ thuộc bộ ${res.dossier_no} — ${a.label}`
          : `hồ sơ ${rec.name} — ${decommissionStateLabel(res.workflow_state)}`,
      },
    })
    await load()
  } else {
    // Lỗi chặn (thiếu trường, căn cứ pháp lý…) hiện TRONG hộp thoại, không đóng.
    actionError.value = api.lastError.value?.message ?? 'Không thực hiện được thao tác.'
  }
}

// ── Huỷ hồ sơ sau quyết định (cần văn bản thu hồi) ─────────────────────────────
const canCancel = computed(() => record.value?.can_cancel === 1)
const cancelOpen = ref(false)
const cancelReason = ref('')
const cancelFile = ref('')
const cancelError = ref<string | null>(null)
const needsRevocation = computed(() => record.value?.decision_outcome === 'Chấp thuận')

function openCancel() {
  cancelReason.value = ''
  cancelFile.value = ''
  cancelError.value = null
  cancelOpen.value = true
}

async function submitCancel() {
  const rec = record.value
  if (!rec) return
  busy.value = true
  const res = await api.run(
    () => cancelDecommission(rec.name, cancelReason.value, cancelFile.value),
    { silentSuccess: true, silentError: true },
  )
  busy.value = false
  if (res) {
    cancelOpen.value = false
    notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `huỷ hồ sơ ${rec.name}` } })
    await load()
  } else {
    cancelError.value = api.lastError.value?.message ?? 'Không huỷ được hồ sơ.'
  }
}

// ── In mẫu (HTML từ BE, in bằng trình duyệt) ────────────────────────────────────
/**
 * Bản in HTML do BE dựng (mọi trường đã escape). Phòng thủ nhiều lớp: KHÔNG
 * `document.write` vào cửa sổ cùng origin — hiển thị trong `<iframe sandbox>` KHÔNG có
 * `allow-scripts` (script trong HTML không chạy được), nút «In» gọi `print()` từ cửa sổ cha.
 */
const PRINT_TITLES: Record<DossierTemplate, string> = {
  '01/TSC-XLTS': 'Văn bản đề nghị xử lý tài sản công (01/TSC-XLTS)',
  '02/TSC-BBGN': 'Biên bản bàn giao, tiếp nhận (02/TSC-BBGN)',
  'W-DECOM': 'Báo cáo ngừng sử dụng thiết bị',
}
const PRINT_STYLE = '<style>body{font-family:system-ui,sans-serif;padding:24px}'
  + 'table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top}</style>'
interface PrintView {
  title: string
  srcdoc: string
  error: string
  template: DossierTemplate
  opts: { dossier_no?: string; name?: string }
  info: DossierTemplateInfo | null
}
const printView = ref<PrintView | null>(null)
const pdfBusy = ref(false)
const printFrame = ref<HTMLIFrameElement | null>(null)

async function printTemplate(template: DossierTemplate) {
  const rec = record.value
  if (!rec) return
  const opts = template === '01/TSC-XLTS'
    ? { dossier_no: rec.dossier_no || '' }
    : { name: rec.name }
  printView.value = {
    title: PRINT_TITLES[template] ?? 'Bản in', srcdoc: '', error: '', template, opts, info: null,
  }
  const res = await api.run(() => getDossierPrint(template, opts), { silentSuccess: true, silentError: true })
  if (!printView.value) return
  if (!res) {
    printView.value.error = api.lastError.value?.message || 'Không tải được bản in.'
    return
  }
  printView.value.info = res.template_info ?? null
  printView.value.srcdoc = '<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">'
    + `${PRINT_STYLE}</head><body>${res.html}</body></html>`
}

function runPrint(): void {
  printFrame.value?.contentWindow?.print()
}

/** P1 #18 — tệp PDF do BE dựng từ cùng mẫu (IMM Report Template). */
async function downloadPdf(): Promise<void> {
  const view = printView.value
  if (!view) return
  pdfBusy.value = true
  const file = await api.run(() => downloadDossierPdf(view.template, view.opts),
    { silentSuccess: true, silentError: true })
  pdfBusy.value = false
  if (file) saveBlob(file.blob, file.filename)
  else if (printView.value) {
    printView.value.error = api.lastError.value?.message || 'Không tải được tệp PDF.'
  }
}

// ── Hiển thị ────────────────────────────────────────────────────────────────────
const assetDisplayName = computed(
  () => record.value?.asset_name as string || record.value?.asset_name_snapshot || '—',
)
const responsibleDisplay = computed(() => record.value?.responsible_name || '—')
const typeLabel = computed(() =>
  record.value?.disposal_type || disposalMethodLabel(record.value?.disposal_method),
)
const stateLabel = computed(() => decommissionStateLabel(record.value?.workflow_state))
const stateClass = computed(() => decommissionStateClass(record.value?.workflow_state))
const patientDataDone = computed(() => !!record.value?.patient_data_sanitized)
const riskLabel = computed(() =>
  record.value?.risk_classification_snapshot
    ? riskClassificationLabel(record.value.risk_classification_snapshot)
    : '—',
)
const overdue = computed(() => record.value?.deadlines?.overdue ?? [])
const holds = computed(() => record.value?.asset_holds ?? [])
const money = (v?: number | null) => (v || v === 0 ? formatCurrency(v) : '—')
// C7 — có nguyên giá nhưng hao mòn luỹ kế và giá trị còn lại đều 0 ⇒ tài sản chưa từng được
// tính hao mòn (chưa cấu hình tỷ lệ), KHÔNG phải còn 0 ₫ — tránh đọc nhầm khi quyết định xử lý.
const netBookText = computed(() => {
  const r = record.value
  if (!r) return '—'
  const notComputed = Number(r.original_cost) > 0 && !Number(r.accumulated_wear) && !Number(r.net_book_value)
  return notComputed ? 'Chưa tính (chưa cấu hình tỷ lệ hao mòn)' : money(r.net_book_value)
})

function goAsset() {
  if (record.value?.asset) router.push(`/assets/${record.value.asset}`)
}

onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="record"
    entity-label="hồ sơ xử lý tài sản"
    :record-id="props.id"
    back-label="Về danh sách hồ sơ xử lý"
    @retry="load()"
    @back="router.push('/decommissions')">
    <template #title>
      <PageHeader
        back-to="/decommissions"
        back-label="← Hồ sơ xử lý tài sản"
        title="Hồ sơ xử lý tài sản"
        :subtitle="record ? `Số hồ sơ: ${record.name}` : ''"
        :breadcrumb="[
          { label: 'IMM-14 · Xử lý tài sản' },
          { label: 'Hồ sơ xử lý tài sản', to: '/decommissions' },
          { label: record?.name || id },
        ]"
      />
    </template>

    <template #side>
      <AssetContextCard :asset="record?.asset" />
    </template>

    <template #actions>
      <button
        class="text-sm text-brand-600 hover:text-brand-700 font-medium underline focus-visible:ring-2 focus-visible:ring-emerald-500 rounded"
        data-testid="cta-open-asset"
        aria-label="Mở hồ sơ thiết bị liên quan"
        @click="goAsset"
      >Xem hồ sơ thiết bị →</button>

      <div class="ml-auto flex flex-wrap items-center justify-end gap-2" data-testid="decom-actions">
        <button
          v-for="a in actions"
          :key="`${a.action}-${a.to_state}`"
          class="btn-primary text-sm focus-visible:ring-2 focus-visible:ring-emerald-500"
          :class="{ 'btn-secondary': a.action === 'withdraw' }"
          :data-testid="`cta-action-${a.action}`"
          :disabled="!!a.blocked_reason || busy"
          :title="a.blocked_reason || ''"
          @click="openAction(a)"
        >{{ a.label }}</button>
        <button
          v-if="canCancel"
          class="btn-secondary text-sm text-red-700 focus-visible:ring-2 focus-visible:ring-emerald-500"
          data-testid="cta-cancel"
          @click="openCancel"
        >Huỷ hồ sơ</button>
        <p
          v-if="showNoActionsHint"
          class="text-sm text-slate-500 italic max-w-md text-right"
          data-testid="no-actions-hint"
          role="note"
        >{{ fallbackHint }}</p>
      </div>
      <label
        v-if="canBulk && actions.length"
        class="w-full inline-flex items-center justify-end gap-2 text-sm text-slate-600"
        data-testid="decom-bulk-toggle"
      >
        <input v-model="applyToDossier" type="checkbox"
               class="rounded border-slate-300 focus-visible:ring-2 focus-visible:ring-emerald-500" />
        Áp dụng thao tác cho cả {{ dossierPeers }} hồ sơ cùng bộ {{ record?.dossier_no }}
      </label>
      <ul v-if="blockedHints.length" class="w-full text-xs text-amber-700 text-right" role="note"
          data-testid="blocked-hints">
        <li v-for="h in blockedHints" :key="h">{{ h }}</li>
      </ul>
    </template>

    <template v-if="record">
      <div class="card p-5 mb-5">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p class="text-xs text-slate-400">Thiết bị</p>
            <h2 class="text-lg font-semibold text-slate-800">{{ assetDisplayName }}</h2>
            <p class="text-xs text-slate-500 mt-1">{{ record.procedure_type || '' }}</p>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <span
              v-for="o in overdue"
              :key="o"
              class="inline-flex items-center rounded-full px-3 py-1 text-xs bg-red-100 text-red-700"
              data-testid="decom-overdue"
            >{{ disposalOverdueLabel(o) }}</span>
            <span
              class="inline-flex items-center font-medium rounded-full px-3 py-1 text-xs leading-none whitespace-nowrap"
              :class="stateClass"
              data-testid="decom-state-badge"
            >{{ stateLabel }}</span>
          </div>
        </div>
      </div>

      <div v-if="holds.length" class="card p-4 mb-5 border-amber-200 bg-amber-50" data-testid="decom-holds">
        <p class="text-sm font-medium text-amber-800 mb-1">Thiết bị đang bị khoá sử dụng bởi:</p>
        <ul class="text-sm text-amber-800 list-disc pl-5">
          <li v-for="h in holds" :key="h.name">{{ h.label }}<span v-if="h.reason"> — {{ h.reason }}</span></li>
        </ul>
      </div>

      <div class="card p-5 mb-5">
        <h3 class="text-sm font-semibold text-slate-700 mb-3">Đề nghị và đánh giá</h3>
        <dl class="grid gap-x-6 gap-y-4 sm:grid-cols-3 text-sm">
          <div>
            <dt class="text-slate-400 mb-0.5">Hình thức xử lý</dt>
            <dd class="text-slate-700" data-testid="decom-disposal">{{ typeLabel || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Số hồ sơ đề nghị</dt>
            <dd class="text-slate-700">{{ record.dossier_no || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Người chịu trách nhiệm</dt>
            <dd class="text-slate-700" data-testid="decom-responsible">{{ responsibleDisplay }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Hình thức thanh lý</dt>
            <dd class="text-slate-700">{{ record.liquidation_form || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Căn cứ</dt>
            <dd class="text-slate-700">{{ record.liquidation_ground || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Phân loại rủi ro</dt>
            <dd class="text-slate-700">{{ riskLabel }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Nguyên giá</dt>
            <dd class="text-slate-700">{{ money(record.original_cost) }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Giá trị còn lại</dt>
            <dd class="text-slate-700" data-testid="decom-net-book-value">{{ netBookText }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Tỷ lệ chi phí sửa chữa</dt>
            <dd class="text-slate-700">{{ record.repair_cost_ratio ? `${record.repair_cost_ratio}%` : '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Giá trị đánh giá lại</dt>
            <dd class="text-slate-700">{{ money(record.revalued_amount) }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Phương thức bán</dt>
            <dd class="text-slate-700">{{ record.sale_method || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Thẩm quyền quyết định</dt>
            <dd class="text-slate-700">{{ record.authority_level || '—' }}</dd>
          </div>
          <div class="sm:col-span-3">
            <dt class="text-slate-400 mb-0.5">Lý do đề nghị</dt>
            <dd class="text-slate-700 whitespace-pre-line">{{ record.decommission_reason || '—' }}</dd>
          </div>
        </dl>
      </div>

      <div class="card p-5 mb-5">
        <h3 class="text-sm font-semibold text-slate-700 mb-3">Quyết định và thực hiện</h3>
        <dl class="grid gap-x-6 gap-y-4 sm:grid-cols-3 text-sm">
          <div>
            <dt class="text-slate-400 mb-0.5">Số quyết định</dt>
            <dd class="text-slate-700">{{ record.decision_no || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Ngày quyết định</dt>
            <dd class="text-slate-700">{{ formatDate(record.decision_date) || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Kết quả</dt>
            <dd class="text-slate-700">{{ record.decision_outcome || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Hạn quyết định</dt>
            <dd class="text-slate-700">{{ formatDate(record.deadlines?.decision_due_date) || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Hạn thực hiện</dt>
            <dd class="text-slate-700">{{ formatDate(record.deadlines?.execution_due_date) || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Hạn ghi giảm</dt>
            <dd class="text-slate-700">{{ formatDate(record.deadlines?.writeoff_due_date) || '—' }}</dd>
          </div>
          <div>
            <dt class="text-slate-400 mb-0.5">Ngày hoàn tất</dt>
            <dd class="text-slate-700">{{ formatDate(record.decommissioned_on) || '—' }}</dd>
          </div>
          <div class="sm:col-span-2">
            <dt class="text-slate-400 mb-0.5">Xử lý dữ liệu bệnh nhân</dt>
            <dd class="text-slate-700" data-testid="decom-patient-data">
              <span :class="patientDataDone ? 'text-emerald-700' : 'text-amber-700'">
                {{ patientDataDone ? 'Đã xử lý' : 'Chưa xử lý' }}
              </span>
              <span v-if="record.sanitization_note" class="text-slate-500">
                — {{ record.sanitization_note }}
              </span>
            </dd>
          </div>
          <template v-if="record.is_radiation_device">
            <div>
              <dt class="text-slate-400 mb-0.5">Thiết bị bức xạ</dt>
              <dd class="text-orange-700">Có — cần xác nhận an toàn bức xạ</dd>
            </div>
            <div>
              <dt class="text-slate-400 mb-0.5">Người xác nhận an toàn bức xạ</dt>
              <dd class="text-slate-700">{{ record.radiation_officer_name || '—' }}</dd>
            </div>
            <div>
              <dt class="text-slate-400 mb-0.5">Ngày xác nhận</dt>
              <dd class="text-slate-700">{{ formatDate(record.radiation_cleared_on) || '—' }}</dd>
            </div>
          </template>
          <div v-if="record.cancel_reason" class="sm:col-span-3">
            <dt class="text-slate-400 mb-0.5">Lý do rút/huỷ</dt>
            <dd class="text-slate-700">{{ record.cancel_reason }}</dd>
          </div>
        </dl>
      </div>

      <DecommissionContractRefCard
        :name="record.name" :contract-ref-doctype="record.contract_ref_doctype as string | null"
        :contract-ref="record.contract_ref as string | null" :can-edit="record.can_edit"
        @saved="load"
      />

      <DecommissionRadiationCard
        v-if="record.is_radiation_device"
        :name="record.name" :record="record" :field-meta="record.field_meta"
        :can-edit="record.can_edit" @saved="load"
      />

      <DecommissionRecoveredPartsCard
        :name="record.name" :parts="record.recovered_parts" :receipt="record.parts_receipt"
        :can-edit="record.can_edit" :part-meta="record.recovered_part_meta"
        @created="load" @saved="load"
      />

      <div class="card p-4 mb-5 flex flex-wrap gap-2" data-testid="decom-prints">
        <span class="text-sm text-slate-500 mr-2 self-center">In mẫu:</span>
        <button
          v-if="record.dossier_no"
          class="btn-secondary text-sm"
          @click="printTemplate('01/TSC-XLTS')"
        >Đề nghị xử lý (01/TSC-XLTS)</button>
        <button class="btn-secondary text-sm" @click="printTemplate('02/TSC-BBGN')">
          Biên bản bàn giao (02/TSC-BBGN)
        </button>
        <button class="btn-secondary text-sm" @click="printTemplate('W-DECOM')">
          Báo cáo ngừng sử dụng
        </button>
      </div>
      <DecommissionActionDialog
        v-if="activeAction"
        :action="activeAction"
        :field-meta="record.field_meta ?? {}"
        :docname="record.name"
        :current="record"
        :busy="busy"
        :error="actionError"
        @close="activeAction = null"
        @submit="submitAction"
      />

      <BaseModal v-if="printView" :title="printView.title" size="xl" :error="printView.error" @close="printView = null">
        <iframe
          v-if="printView.srcdoc" ref="printFrame" :title="printView.title" sandbox="allow-same-origin allow-modals"
          :srcdoc="printView.srcdoc" class="h-[60vh] w-full rounded border border-slate-200 bg-white"
          data-testid="decommission-print-frame" />
        <p v-if="printView.info" class="mt-2 text-xs text-slate-500" data-testid="decommission-print-template">
          Mẫu {{ printView.info.form_no || printView.info.report_name }} — phiên bản {{ printView.info.version }}
        </p>
        <template #footer>
          <button class="btn-ghost text-sm" @click="printView = null">Đóng</button>
          <button
            class="btn-secondary text-sm" data-testid="decommission-print-pdf"
            :disabled="!printView.srcdoc || pdfBusy" @click="downloadPdf"
          >Tải PDF</button>
          <button class="btn-primary text-sm" :disabled="!printView.srcdoc" @click="runPrint">In</button>
        </template>
      </BaseModal>
      <BaseModal v-if="cancelOpen" title="Huỷ hồ sơ xử lý" danger :error="cancelError" @close="cancelOpen = false">
        <div class="space-y-4">
          <div class="flex flex-col gap-1">
            <label for="decom-cancel-reason" class="text-sm text-slate-600">Lý do huỷ</label>
            <textarea id="decom-cancel-reason" v-model="cancelReason" rows="3" class="form-input w-full" />
          </div>
          <FileUploadField
            v-if="needsRevocation"
            v-model="cancelFile"
            doctype="Asset Decommission"
            fieldname="revocation_file"
            :docname="record?.name"
            label="Văn bản thu hồi quyết định"
          />
          <p class="text-xs text-slate-500">
            Sau khi huỷ, thiết bị được trả về trạng thái hoạt động nếu không còn khoá nào khác.
          </p>
        </div>
        <template #footer>
          <button type="button" class="btn-secondary text-sm" @click="cancelOpen = false">Đóng</button>
          <button
            type="button"
            class="btn-primary text-sm bg-red-600 hover:bg-red-700"
            data-testid="decom-cancel-submit"
            :disabled="busy"
            @click="submitCancel"
          >Huỷ hồ sơ</button>
        </template>
      </BaseModal>
    </template>
  </DetailPageShell>

</template>
