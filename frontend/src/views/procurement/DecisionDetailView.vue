<template>
  <DetailPageShell
    :loading="store.loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="store.currentDecision"
    entity-label="quyết định mua sắm"
    :record-id="props.id"
    back-label="Về danh sách quyết định mua sắm"
    @retry="load()"
    @back="$router.back()">
    <!-- #title chỉ dùng `props.id` ⇒ null-safe, hiện ở MỌI trạng thái. -->
    <template #title>
      <div class="page-header">
        <h1>{{ props.id }}</h1>
        <button class="btn btn-outline" @click="$router.back()">← Quay lại</button>
      </div>
    </template>

    <template #header>
      <template v-if="store.currentDecision">
        <div class="meta">
          Hồ sơ kỹ thuật: {{ store.currentDecision.spec_ref }} ·
          Phiếu đánh giá: {{ store.currentDecision.evaluation_ref }}
        </div>
        <div class="stepper">
          <span v-for="(s, i) in WORKFLOW_STATES" :key="s" :class="['step', stepClass(i)]">
            {{ stateLabel(s) }}
          </span>
        </div>
      </template>
    </template>

    <!-- Workflow transitions (server-driven — 1 nút/action, trừ 2 action có form riêng).
         Nằm trong #actions ⇒ shell tắt cả cụm ngoài trạng thái có-dữ-liệu. -->
    <template #actions>
      <button v-for="action in workflowActions" :key="action"
              class="btn btn-outline" data-testid="workflow-action" :data-action="action"
              @click="doTransition(action)">
        {{ actionLabel(action) }}
      </button>
    </template>

    <template v-if="store.currentDecision">
    <!-- Lỗi HÀNH ĐỘNG (transition / trao thầu) — banner riêng, KHÔNG thay cả màn. -->
    <div v-if="store.error" class="alert alert-danger">
      <strong>Lỗi:</strong> {{ store.error }}
      <button class="alert-close" @click="store.clearError()">×</button>
    </div>

    <div class="grid-2col">
      <!-- Bên trái: Phương án + nhà cung cấp -->
      <div class="card">
        <h3>1. Phương án mua sắm và nhà cung cấp trúng thầu</h3>
        <dl>
          <dt>Phương án mua sắm:</dt>
          <dd>
            <span class="badge method">{{ store.currentDecision.procurement_method || '—' }}</span>
          </dd>
          <dt v-if="store.currentDecision.method_legal_basis">Cơ sở pháp lý:</dt>
          <dd v-if="store.currentDecision.method_legal_basis" class="legal">
            {{ store.currentDecision.method_legal_basis }}
          </dd>
          <dt>Nhà cung cấp trúng thầu:</dt>
          <dd>
            <span v-if="store.currentDecision.winner_supplier">{{ store.currentDecision.winner_supplier_name || store.currentDecision.winner_supplier }}</span>
            <span v-else class="muted">— chưa chọn —</span>
          </dd>
          <dt>Số lượng:</dt><dd>{{ store.currentDecision.quantity || 1 }}</dd>
          <dt>Giá trúng thầu:</dt>
          <dd>
            <strong v-if="store.currentDecision.awarded_price">
              {{ formatVnd(store.currentDecision.awarded_price) }}
            </strong>
            <span v-else class="muted">— chưa đặt —</span>
          </dd>
          <dt>So với ngân sách:</dt>
          <dd>
            <span v-if="store.currentDecision.envelope_check_pct != null"
                  :class="envClass(store.currentDecision.envelope_check_pct)">
              {{ store.currentDecision.envelope_check_pct.toFixed(1) }}%
            </span>
            <span v-else class="muted">—</span>
          </dd>
        </dl>
      </div>

      <!-- Bên phải: Nguồn vốn + phê duyệt -->
      <div class="card">
        <h3>2. Nguồn vốn và phê duyệt</h3>
        <dl>
          <dt>Nguồn vốn:</dt><dd>{{ store.currentDecision.funding_source || '—' }}</dd>
          <dt>Người phê duyệt:</dt><dd>{{ store.currentDecision.board_approver || '—' }}</dd>
          <dt>Ngày trao thầu:</dt><dd>{{ formatVnDate(store.currentDecision.awarded_date) }}</dd>
          <dt v-if="store.currentDecision.contract_no">Số hợp đồng:</dt>
          <dd v-if="store.currentDecision.contract_no">{{ store.currentDecision.contract_no }}</dd>
          <dt>Đơn hàng đã tạo:</dt>
          <dd>
            <span v-if="store.currentDecision.ac_purchase_ref">
              {{ (store.currentDecision as any).ac_purchase_ref_name || store.currentDecision.ac_purchase_ref }}
            </span>
            <span v-else class="muted">— sẽ tạo khi trao thầu —</span>
          </dd>
        </dl>
      </div>
    </div>

    <DecisionItemsTable
      :items="store.currentDecision.items || []"
      :decision-name="store.currentDecision.name"
      :editable="canEditItems"
      :saving="savingItems"
      class="mb-4"
      @save="doSaveItems" />

    <!-- Hành động: Phê duyệt trao thầu -->
    <div v-if="canAward" class="card award-card" data-testid="cta-award">
      <h3>★ Phê duyệt trao thầu</h3>
      <p class="muted">
        Khi phê duyệt, hệ thống sẽ tự động: (1) tạo đơn hàng nội bộ tương ứng,
        (2) cập nhật trạng thái dòng kế hoạch sang "Đã trao thầu",
        (3) gửi sự kiện sang module Lắp đặt – Nghiệm thu.
      </p>
      <!-- INV-VE-TIE: nguồn Evaluation còn HÒA điểm → KHÔNG prefill winner, bắt chọn tay -->
      <div v-if="evalHasTopTie" class="tie-hint" role="alert" aria-live="assertive">
        <strong>⚖ {{ EVAL_TIE_BANNER }}</strong>
        <p>{{ EVAL_TIE_DECISION_HINT }}</p>
        <ul v-if="tiedSuppliers.length" class="tie-list">
          <li v-for="s in tiedSuppliers" :key="s.supplier">{{ s.label }}</li>
        </ul>
      </div>
      <form class="form" @submit.prevent="doAward">
        <div class="grid-2col">
          <label>Nhà cung cấp trúng thầu <span class="req">*</span>
            <select v-model="awardForm.winner_supplier" required>
              <option value="">— Chọn nhà cung cấp —</option>
              <option v-for="c in evalCandidates" :key="c.supplier" :value="c.supplier">
                {{ c.supplier_name || c.supplier }} (điểm: {{ c.weighted_score?.toFixed(2) ?? '—' }})
                {{ c.in_avl ? '✓ Đã được duyệt' : '⚠ Chưa được duyệt' }}
              </option>
            </select>
          </label>
          <label>Giá trúng thầu (đồng) <span class="req">*</span>
            <CurrencyInput v-model="awardForm.awarded_price" required aria-label="Giá trúng thầu" class="form-input w-full" />
          </label>
          <label>Nguồn vốn <span class="req">*</span>
            <select v-model="awardForm.funding_source" required>
              <option value="">— Chọn —</option>
              <option v-for="f in FUNDING_SOURCES" :key="f" :value="f">{{ f }}</option>
            </select>
          </label>
          <label>Người phê duyệt <span class="req">*</span>
            <ApproverSelect v-model="awardForm.board_approver" context="user" required placeholder="Chọn người phê duyệt..." />
          </label>
        </div>
        <FileUploadField
          v-model="awardForm.contract_doc"
          label="Tệp hợp đồng (nếu có)"
          doctype="IMM Procurement Decision"
          fieldname="contract_doc"
          :docname="store.currentDecision?.name || ''"
          hint="Bấm để tải tệp hợp đồng (pdf, doc — tối đa 10MB)"
        />
        <label>Ghi chú
          <input v-model="awardForm.remarks" type="text" />
        </label>
        <div class="form-actions">
          <button type="submit" class="btn btn-success" :disabled="!canSubmitAward || awarding">
            {{ awarding ? 'Đang phê duyệt...' : '✓ Phê duyệt & tạo đơn hàng' }}
          </button>
        </div>
      </form>
    </div>

    <!-- Hành động: Ghi nhận hợp đồng -->
    <div v-if="canRecordContract" class="card" data-testid="cta-record-contract">
      <h3>Ghi nhận hợp đồng đã ký</h3>
      <form class="form" @submit.prevent="doRecordContract">
        <div class="grid-2col">
          <label>Số hợp đồng <span class="req">*</span>
            <input v-model="contractForm.contract_no" type="text" required placeholder="Số hợp đồng đã ký" />
          </label>
          <label>Ngày ký
            <DateInput v-model="contractForm.signed_date" class="form-input w-full" />
          </label>
        </div>
        <FileUploadField
          v-model="contractForm.contract_doc"
          label="Tệp hợp đồng đã ký"
          doctype="IMM Procurement Decision"
          fieldname="contract_doc"
          :docname="store.currentDecision?.name || ''"
          hint="Bấm để tải bản hợp đồng đã ký (pdf, doc — tối đa 10MB)"
        />
        <div class="form-actions">
          <button type="submit" class="btn btn-primary" :disabled="!contractForm.contract_no">
            Ghi nhận
          </button>
        </div>
      </form>
    </div>
    </template>
  </DetailPageShell>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useImm03Store } from '@/stores/imm03'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import DateInput from '@/components/common/DateInput.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import DecisionItemsTable from '@/components/procurement/DecisionItemsTable.vue'
import { useCapabilities } from '@/composables/useCapabilities'
import { MSG } from '@/locales/messages'
import {
  getEvaluation, awardDecision, recordContract, transitionDecisionWorkflow,
} from '@/api/imm03'
import type { DecisionState, VendorEvalCandidate, EvalDoc, ProcurementItem } from '@/types/imm03'
import {
  stateLabel, formatVnd, formatVnDate, EVAL_TIE_BANNER, EVAL_TIE_DECISION_HINT,
  parseTiedCandidates,
} from '@/utils/wave2Labels'
import { useNotify } from '@/composables/useNotify'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { loadErrorKind, toApiError, type DetailLoadKind } from '@/api/errors'

const props = defineProps<{ id: string }>()
const route = useRoute()
const notify = useNotify()
const store = useImm03Store()

/**
 * Lỗi NẠP — ref RIÊNG trong view. `store.error` là CHUỖI phẳng dùng chung cho mọi
 * hành động (transition / trao thầu / ghi hợp đồng) nên không phân loại được kind,
 * và nối nó vào `:error-kind` sẽ khiến 1 lần transition hỏng thay CẢ MÀN.
 */
const loadKind = ref<'' | DetailLoadKind>('')
const loadMsg = ref('')

const WORKFLOW_STATES: DecisionState[] = [
  'Draft', 'Method Selected', 'Negotiation', 'Award Recommended',
  'Pending Approval', 'Awarded', 'Contract Signed', 'PO Issued',
]

const FUNDING_SOURCES = ['NSNN', 'Tài trợ', 'Xã hội hóa', 'BHYT', 'Khác']

// Nhãn hiển thị cho nút workflow. Value gửi BE giữ NGUYÊN ('Phát hành PO'/'Huỷ Decision'
// là action trong Workflow DocType — đổi sẽ phải migrate + khớp lại BE); ở đây chỉ
// việt-hoá chữ hiển thị (UI copy policy LL-FE-53: 'PO'/'Decision' → tiếng Việt đầy đủ).
const ACTION_LABELS: Record<string, string> = {
  'Phát hành PO': 'Phát hành đơn mua hàng',
  'Huỷ Decision': 'Huỷ quyết định',
}
function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action
}

const evalCandidates = ref<VendorEvalCandidate[]>([])
// INV-VE-TIE: snapshot nguồn Evaluation để biết có hòa điểm chưa giải quyết không.
const sourceEval = ref<EvalDoc | null>(null)
const evalHasTopTie = computed(() => Boolean(sourceEval.value?.has_top_tie))
const tiedSuppliers = computed(() => {
  const byCode = new Map(evalCandidates.value.map(c => [c.supplier, c.supplier_name || c.supplier]))
  return parseTiedCandidates(sourceEval.value?.tied_candidates).map(supplier => ({
    supplier,
    label: byCode.get(supplier) || supplier,
  }))
})

const awardForm = reactive({
  winner_supplier: '', awarded_price: 0,
  funding_source: '', board_approver: '',
  contract_doc: '', remarks: '',
})
const contractForm = reactive({ contract_no: '', contract_doc: '', signed_date: '' })
const awarding = ref(false)

// Server-driven CTA (GATE-8 / LL-FE-51): gate nút theo tập ACTION do BE emit
// (get_decision → _DECISION_VALID_TRANSITIONS, SoT khớp fixture 'IMM-03 Decision
// Workflow'), KHÔNG hardcode theo `workflow_state` literal. Nút Phê duyệt trao thầu
// / Ghi nhận hợp đồng có form riêng nên tách khỏi danh sách nút workflow chung.
const allowedTransitions = computed(() => store.currentDecision?.allowed_transitions ?? [])
const canAward = computed(() => allowedTransitions.value.includes('Phê duyệt trúng thầu'))
const canRecordContract = computed(() => allowedTransitions.value.includes('Ký HĐ'))
const canSubmitAward = computed(() =>
  awardForm.winner_supplier && awardForm.awarded_price > 0
  && awardForm.funding_source && awardForm.board_approver,
)

// Nút workflow chung = mọi action còn lại (loại 2 action đã có form riêng).
// Khôi phục nút 'Huỷ Decision' ở Pending Approval + giữ Chọn phương án / Bắt đầu
// thương thảo / Đề xuất trúng thầu / Trình BGĐ / Phát hành PO.
const workflowActions = computed(() =>
  allowedTransitions.value.filter(a => a !== 'Phê duyệt trúng thầu' && a !== 'Ký HĐ')
)

function stepClass(i: number): string {
  const cur = store.currentDecision?.workflow_state
  if (!cur || cur === 'Cancelled') return ''
  const ci = WORKFLOW_STATES.indexOf(cur)
  if (i < ci) return 'done'
  if (i === ci) return 'active'
  return ''
}

function envClass(pct: number): string {
  if (pct > 105) return 'over'
  if (pct > 90) return 'warn'
  return 'ok'
}

async function loadEvalCandidates() {
  if (!store.currentDecision?.evaluation_ref) return
  try {
    const ev = await getEvaluation(store.currentDecision.evaluation_ref)
    sourceEval.value = ev
    evalCandidates.value = ev.candidates || []
    // INV-VE-TIE: nếu nguồn còn hòa điểm chưa giải quyết → KHÔNG prefill winner.
    // (Decision không kế thừa winner mơ hồ; người dùng phải chọn tay có lý do.)
  } catch { /* ignore — fallback to empty */ }
}

async function doAward() {
  if (!store.currentDecision?.name || !canSubmitAward.value) return
  const ok = await notify.confirm({
    title: 'Xác nhận trao thầu',
    body: `Phê duyệt trúng thầu cho ${awardForm.winner_supplier} với giá ${formatVnd(awardForm.awarded_price)}?`,
    confirmText: 'Phê duyệt',
  })
  if (!ok) return
  awarding.value = true
  try {
    await awardDecision(
      store.currentDecision.name,
      awardForm.winner_supplier,
      awardForm.awarded_price,
      awardForm.funding_source,
      awardForm.board_approver,
      awardForm.contract_doc,
      awardForm.remarks,
    )
    await store.fetchDecision(store.currentDecision.name)
  } catch (e) {
    // VR-03-05 (AVL hết hiệu lực) và mọi lỗi nghiệp vụ khác → toast/modal VI
    // chuẩn notification-contract, KHÔNG nuốt lỗi (giữ form để user sửa).
    notify.fromError(e)
  } finally {
    awarding.value = false
  }
}

// Dòng hàng hoá TT 57: sửa được khi quyết định còn ở giai đoạn soạn thảo
// (docstatus 0 VÀ state soạn thảo) VÀ có capability `procurement.write`.
// Mirror BE `services/imm03.py::_ITEMS_EDITABLE_STATES` — đã trình duyệt thì khoá.
const ITEMS_EDITABLE_STATES: readonly string[] = ['Draft', 'Method Selected', 'Negotiation']
const { can } = useCapabilities()
const savingItems = ref(false)
const canEditItems = computed(() => {
  const d = store.currentDecision
  return (d?.docstatus ?? 0) === 0
    && ITEMS_EDITABLE_STATES.includes(d?.workflow_state || 'Draft')
    && can('procurement.write')
})

async function doSaveItems(rows: ProcurementItem[]) {
  if (!store.currentDecision?.name) return
  savingItems.value = true
  try {
    const ok = await store.saveDecisionItems(store.currentDecision.name, rows)
    if (ok) notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'hàng hoá của quyết định mua sắm' } })
    else notify.fromError(store.lastApiError)
  } finally {
    savingItems.value = false
  }
}

async function doRecordContract() {
  if (!store.currentDecision?.name) return
  try {
    await recordContract(
      store.currentDecision.name,
      contractForm.contract_no,
      contractForm.contract_doc,
      contractForm.signed_date,
    )
    await store.fetchDecision(store.currentDecision.name)
  } catch (e) {
    notify.fromError(e)
  }
}

async function doTransition(action: string) {
  if (!store.currentDecision?.name) return
  const ok = await notify.confirm({
    title: 'Xác nhận thao tác',
    body: `Thực hiện "${action}"?`,
  })
  if (!ok) return
  try {
    await transitionDecisionWorkflow(store.currentDecision.name, action)
    await store.fetchDecision(store.currentDecision.name)
  } catch (e) {
    notify.fromError(e)
  }
}

/**
 * `store.fetchDecision` **throw lại** sau khi set `store.error` (stores/imm03.ts:105)
 * ⇒ `onMounted` await trần trước đây tạo unhandled rejection và màn kẹt ở «Không có
 * dữ liệu». View tự bắt + tự phân loại; KHÔNG sửa file `stores/`.
 */
async function load() {
  loadKind.value = ''   // DÒNG ĐẦU — xoá lỗi lượt trước (INV-UX4-7)
  loadMsg.value = ''
  try {
    await store.fetchDecision(props.id || (route.params.id as string))
    await loadEvalCandidates()
  } catch (e: unknown) {
    loadKind.value = loadErrorKind(e)
    loadMsg.value = toApiError(e).message
    // §7.15 — `currentDecision` là state DÙNG CHUNG, không reset khi đổi route:
    // không dọn ⇒ lần điều hướng kế tiếp nháy dữ liệu của bản ghi TRƯỚC.
    store.currentDecision = null
  }
}

onMounted(load)
</script>

<style scoped>
/* `.decision-detail { padding }` đã bỏ — khuôn `DetailPageShell` mang lớp bao (padding
   + bề rộng tối đa); giữ lại sẽ lồng padding hai lần. */
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 1rem; }
.meta { color: #6b7280; font-size: 0.85rem; }
.muted { color: #6b7280; }
.stepper { display: flex; gap: 0.5rem; margin: 1rem 0 1.5rem; flex-wrap: wrap; }
.step { padding: 0.4rem 0.9rem; border-radius: 999px; background: #f3f4f6; color: #6b7280; font-size: 0.8rem; }
.step.done { background: #d1fae5; color: #065f46; }
.step.active { background: #2563eb; color: white; font-weight: 600; }
.grid-2col { display: grid; grid-template-columns: 1fr; gap: 1rem; }
@media (min-width: 640px) { .grid-2col { grid-template-columns: 1fr 1fr; } }
.card { background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1rem 1.25rem; margin-bottom: 1rem; }
.card h3 { margin: 0 0 0.75rem; }
.award-card { border-left: 4px solid #f59e0b; background: #fffbeb; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 0.5rem 1rem; margin: 0; }
dl dt { color: #6b7280; }
dl dd { margin: 0; font-weight: 500; }
.legal { font-style: italic; }
.form label { display: block; margin-bottom: 0.75rem; font-weight: 500; }
.form input, .form select {
  display: block; width: 100%; padding: 0.5rem; border: 1px solid #d1d5db; border-radius: 6px; margin-top: 0.25rem;
}
.form-actions { padding-top: 0.5rem; display: flex; justify-content: flex-end; }
.action-bar { position: sticky; bottom: 0; background: white; padding: 0.75rem 1rem; margin-top: 1rem; border-top: 1px solid #e5e7eb; display: flex; gap: 0.5rem; justify-content: flex-end; }
.alert { background: #fef2f2; border: 1px solid #fca5a5; padding: 0.75rem 1rem; border-radius: 6px; margin-bottom: 1rem; display: flex; justify-content: space-between; }
.alert-close { background: none; border: none; cursor: pointer; }
.btn { padding: 0.5rem 1rem; border-radius: 6px; border: 1px solid #d1d5db; background: white; cursor: pointer; }
.btn-primary { background: #2563eb; color: white; border-color: #2563eb; }
.btn-success { background: #10b981; color: white; border-color: #10b981; }
.btn-outline { background: white; color: #2563eb; border-color: #2563eb; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.badge { display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }
.badge.method { background: #dbeafe; color: #1e40af; }
.over { color: #b91c1c; font-weight: 700; }
.warn { color: #c2410c; font-weight: 600; }
.ok { color: #065f46; }
.req { color: #ef4444; }
.tie-hint { background: #fef3f2; border: 1px solid #fca5a5; border-left: 4px solid #dc2626;
  border-radius: 6px; padding: 0.85rem 1.1rem; margin-bottom: 1rem; color: #7f1d1d; }
.tie-hint strong { display: block; font-size: 0.95rem; margin-bottom: 0.25rem; }
.tie-hint p { margin: 0 0 0.5rem; font-size: 0.85rem; }
.tie-list { margin: 0; padding-left: 1.2rem; font-size: 0.85rem; }
.tie-list li { font-weight: 600; }
.loading { padding: 3rem; text-align: center; color: #6b7280; }
code { font-family: ui-monospace, monospace; background: #f3f4f6; padding: 0.1rem 0.3rem; border-radius: 4px; font-size: 0.85rem; }
</style>
