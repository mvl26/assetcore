<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.2 — Chi tiết đề nghị tài trợ: thông tin + thiết bị, chấm tiêu chí,
// quyết định & giá trị, phiếu nghiệm thu sinh ra. Nút workflow CHỈ theo `allowed_actions`
// của BE (nút có `blocked_reason` hiện xám + tooltip lý do); sửa theo `can_edit` +
// `editable_fields`; chấm theo `can_answer` (GATE-8 / LL-FE-51 — không rộng hơn BE).
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useDonationStore } from '@/stores/donation'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import type { DetailTab } from '@/components/common/DetailTabBar.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DonationOfferForm, { type DonationFormModel } from '@/components/commissioning/DonationOfferForm.vue'
import DonationAssessmentPanel from '@/components/commissioning/DonationAssessmentPanel.vue'
import DonationActionDialog from '@/components/commissioning/DonationActionDialog.vue'
import { DONATION_COST_TYPES, donationStateClass, donationStateLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'
import type {
  DonationAllowedAction, DonationAnswer, DonationCost, DonationPrintTemplate,
} from '@/types/donation'

const props = defineProps<{ id: string }>()
const store = useDonationStore()
const router = useRouter()
const { can } = useCapabilities()
const notify = useNotify()

const doc = computed(() => store.current)
const state = computed(() => doc.value?.workflow_state || 'Received')
const editable = (f: string) => !!doc.value?.can_edit && (doc.value.editable_fields || []).includes(f)
const canEditHeader = computed(() => editable('items') && can('donation.write'))
const canEditCosts = computed(() => editable('hospital_costs') && can('donation.write'))

const tab = ref('info')
const tabs = computed<DetailTab[]>(() => [
  { key: 'info', label: 'Thông tin và thiết bị', badge: doc.value?.items.length || undefined },
  { key: 'assessment', label: 'Đánh giá', badge: doc.value?.failed_criteria.length || undefined },
  { key: 'decision', label: 'Quyết định và giá trị' },
  { key: 'commissionings', label: 'Phiếu nghiệm thu', badge: doc.value?.commissionings.length || undefined },
])

const loading = ref(false)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

async function load(): Promise<void> {
  loadError.value = null
  editing.value = false
  loading.value = true
  try {
    const res = await store.fetchOne(props.id)
    if (!res) loadError.value = store.lastApiError
  } finally {
    loading.value = false
  }
}

// ── Sửa thông tin + thiết bị (Received / Technical Assessment) ─────────────────
const editing = ref(false)
const form = ref<DonationFormModel | null>(null)
function startEdit(): void {
  const d = doc.value
  if (!d) return
  form.value = {
    donor_name: d.donor_name || '', donor_type: d.donor_type || '', donor_country: d.donor_country || '',
    donor_contact: d.donor_contact || '', contract_ref: d.contract_ref || '',
    donation_form: d.donation_form || '', program_name: d.program_name || '',
    linked_needs_request: d.linked_needs_request || '', receiving_department: d.receiving_department || '',
    conditions_attached: d.conditions_attached || '', items: d.items.map(i => ({ ...i })),
  }
  editing.value = true
}

async function saveEdit(): Promise<void> {
  const f = form.value
  if (!f || !doc.value) return
  const allowed = new Set(doc.value.editable_fields)
  const raw: Record<string, unknown> = {
    donor_name: f.donor_name, donor_type: f.donor_type, donor_country: f.donor_country,
    donor_contact: f.donor_contact, contract_ref: f.contract_ref || null, donation_form: f.donation_form,
    program_name: f.program_name, receiving_department: f.receiving_department,
    conditions_attached: f.conditions_attached,
    items: f.items.map(i => ({
      ...(i.name ? { name: i.name } : {}),
      device_model: i.device_model || null, model_description: i.model_description || '',
      qty: Number(i.qty) || 1, condition: i.condition, manufacture_year: i.manufacture_year || null,
      serial_nos: i.serial_nos || '', registration_no: i.registration_no || '',
      import_permit_no: i.import_permit_no || '', declared_unit_value: i.declared_unit_value || 0,
      remaining_life_years: i.remaining_life_years || null,
      decontamination_confirmed: i.decontamination_confirmed ? 1 : 0,
      condition_report_file: i.condition_report_file || '',
    })),
  }
  const payload = Object.fromEntries(Object.entries(raw).filter(([k]) => allowed.has(k)))
  const res = await store.update(props.id, payload)
  if (!res) { notify.fromError(store.lastApiError); return }
  editing.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'đề nghị tài trợ' } })
}

// ── Chấm tiêu chí ───────────────────────────────────────────────────────────────
async function saveAnswers(answers: DonationAnswer[]): Promise<void> {
  const res = await store.answer(props.id, answers)
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'kết quả chấm tiêu chí' } })
}

// ── Chi phí bệnh viện tự chi (Accepted / Received in Hospital) ─────────────────
const costs = ref<DonationCost[]>([])
watch(doc, (d) => { costs.value = (d?.hospital_costs || []).map(c => ({ ...c })) }, { immediate: true })
async function saveCosts(): Promise<void> {
  const res = await store.update(props.id, {
    hospital_costs: costs.value.map(c => ({ cost_type: c.cost_type, amount: c.amount || 0, note: c.note || '' })),
  })
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'chi phí tiếp nhận' } })
}

// ── Hành động workflow ──────────────────────────────────────────────────────────
const actions = computed<DonationAllowedAction[]>(() => (can('donation.write') ? doc.value?.allowed_actions || [] : []))
const pending = ref<DonationAllowedAction | null>(null)
const actionError = ref('')

function openAction(a: DonationAllowedAction): void {
  if (a.blocked_reason) return
  actionError.value = ''
  pending.value = a
}

async function runAction(values: Record<string, unknown>): Promise<void> {
  const a = pending.value
  if (!a) return
  actionError.value = ''
  const res = a.action === 'cancel'
    ? await store.cancel(props.id, String(values.reason || ''))
    : await store.transition(props.id, a.action, values)
  if (!res) {
    actionError.value = store.lastApiError?.message || 'Không thực hiện được thao tác.'
    return
  }
  pending.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `trạng thái «${donationStateLabel(res.workflow_state)}»` } })
}

function previewRules(payload: Record<string, unknown>) {
  return store.preview({ payload })
}

// ── In (HTML từ BE — PF-E7-01/02) ───────────────────────────────────────────────
const canPrintSheet = computed(() => !!doc.value && state.value !== 'Received')
const canPrintDecline = computed(() => state.value === 'Declined')

/**
 * Bản in HTML do BE dựng (mọi trường đã `escape_html`). Phòng thủ nhiều lớp: KHÔNG
 * `document.write` vào cửa sổ cùng origin — hiển thị trong `<iframe sandbox>` KHÔNG có
 * `allow-scripts` (script trong HTML không chạy được), nút «In» gọi `print()` từ cửa sổ cha.
 */
/** Link tệp đính kèm: chỉ đường dẫn cùng origin (http/https) — chặn `javascript:`/origin lạ. */
function safeFileUrl(u?: string | null): string | undefined {
  if (!u) return undefined
  try {
    const url = new URL(u, window.location.origin)
    return (url.protocol === 'https:' || url.protocol === 'http:') && url.origin === window.location.origin
      ? url.href : undefined
  } catch {
    return undefined
  }
}

const printView = ref<{ title: string; srcdoc: string; error: string } | null>(null)
const printFrame = ref<HTMLIFrameElement | null>(null)
const PRINT_STYLE = '<style>body{font-family:system-ui,sans-serif;padding:24px}'
  + 'table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top}</style>'

async function printDoc(template: DonationPrintTemplate): Promise<void> {
  // Mở hộp thoại ngay; lỗi tải bản in hiện INLINE trong hộp thoại (không toast tự tắt).
  printView.value = {
    title: template === 'decline_letter' ? 'Thư từ chối tiếp nhận' : 'Phiếu đánh giá thiết bị tài trợ',
    srcdoc: '', error: '',
  }
  const res = await store.print(props.id, template)
  if (!printView.value) return
  if (!res) {
    printView.value.error = store.lastApiError?.message || 'Không tải được bản in.'
    return
  }
  printView.value = {
    title: res.title,
    srcdoc: `<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">${PRINT_STYLE}</head><body>${res.html}</body></html>`,
    error: '',
  }
}

function runPrint(): void {
  printFrame.value?.contentWindow?.print()
}

// ── Hiển thị ────────────────────────────────────────────────────────────────────
function itemLabel(row?: string | null): string {
  const it = doc.value?.items.find(i => i.name === row)
  return it?.device_model_name || it?.model_description || '—'
}

const progress = computed(() => {
  const total = doc.value?.commissioning_count || doc.value?.commissionings.length || 0
  const closed = doc.value?.commissioning_closed_count || 0
  return { total, closed, pct: total ? Math.round((closed * 100) / total) : 0 }
})

watch(() => props.id, load)
onMounted(load)
</script>

<template>
  <DetailPageShell
    v-model:active-tab="tab"
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="doc"
    :tabs="tabs"
    entity-label="đề nghị tài trợ"
    :record-id="props.id"
    back-label="Về danh sách đề nghị tài trợ"
    @retry="load()"
    @back="router.push({ name: 'DonationOfferList' })">
    <template #title>
      <PageHeader
        :back-to="{ name: 'DonationOfferList' }" back-label="← Danh sách đề nghị tài trợ"
        :title="`Đề nghị tài trợ ${doc?.name || props.id}`"
        :subtitle="doc ? `${doc.donor_name} · ${doc.donation_form}` : ''">
        <template #actions>
          <span v-if="doc" class="rounded px-2 py-0.5 text-xs font-medium" :class="donationStateClass(state)" data-testid="donation-state">
            {{ donationStateLabel(state) }}
          </span>
          <span v-if="doc && doc.days_in_state !== null && doc.days_in_state !== undefined" class="text-xs text-slate-500">
            {{ doc.days_in_state }} ngày ở bước này
          </span>
        </template>
      </PageHeader>
    </template>

    <template #actions>
      <div class="flex flex-wrap justify-end gap-2" data-testid="donation-actions">
        <button v-if="canPrintSheet" class="btn-ghost text-sm" @click="printDoc('assessment_sheet')">In phiếu đánh giá</button>
        <button v-if="canPrintDecline" class="btn-ghost text-sm" @click="printDoc('decline_letter')">In thư từ chối</button>
        <span v-for="a in actions" :key="a.action" :title="a.blocked_reason || undefined" class="inline-flex">
          <button
            class="text-sm" :class="a.action === 'cancel' || a.action === 'withdraw' || a.action.startsWith('decline') ? 'btn-ghost text-danger-700' : 'btn-secondary'"
            :disabled="store.saving || !!a.blocked_reason"
            :aria-describedby="a.blocked_reason ? `don-blocked-${a.action}` : undefined"
            @click="openAction(a)">
            {{ a.label }}
          </button>
          <span v-if="a.blocked_reason" :id="`don-blocked-${a.action}`" class="sr-only">Chưa thực hiện được: {{ a.blocked_reason }}</span>
        </span>
      </div>
    </template>

    <template v-if="doc">
      <!-- ── Thông tin + thiết bị ─────────────────────────────────────────────── -->
      <section v-if="tab === 'info'" data-testid="donation-info-tab">
        <template v-if="editing && form">
          <DonationOfferForm v-model="form" :docname="doc.name" />
          <div class="mt-3 flex justify-end gap-2">
            <button class="btn-ghost text-sm" @click="editing = false">Huỷ sửa</button>
            <button class="btn-primary text-sm" :disabled="store.saving" @click="saveEdit">{{ store.saving ? 'Đang lưu…' : 'Lưu thay đổi' }}</button>
          </div>
        </template>
        <template v-else>
          <div class="card mb-4 grid gap-x-6 gap-y-2 p-4 text-sm sm:grid-cols-2">
            <p><span class="text-slate-500">Bên tặng:</span> {{ doc.donor_name }} ({{ doc.donor_type }}<span v-if="doc.donor_country">, {{ doc.donor_country }}</span>)</p>
            <p><span class="text-slate-500">Hình thức:</span> {{ doc.donation_form }}<span v-if="doc.program_name"> — {{ doc.program_name }}</span></p>
            <p><span class="text-slate-500">Khoa nhận:</span> {{ doc.receiving_department_name || '—' }}</p>
            <p v-if="doc.donor_contact"><span class="text-slate-500">Đầu mối liên hệ:</span> {{ doc.donor_contact }}</p>
            <p v-if="doc.contract_ref"><span class="text-slate-500">Hợp đồng kèm theo:</span> <span class="font-mono">{{ doc.contract_ref }}</span></p>
            <p v-if="doc.linked_needs_request"><span class="text-slate-500">Nhu cầu liên quan:</span> <span class="font-mono">{{ doc.linked_needs_request }}</span></p>
            <p v-if="doc.authority_level"><span class="text-slate-500">Cấp có thẩm quyền:</span> {{ doc.authority_level }}<span v-if="doc.authority_rule_ref"> ({{ doc.authority_rule_ref }})</span></p>
            <p v-if="doc.conditions_attached" class="sm:col-span-2"><span class="text-slate-500">Điều kiện kèm theo:</span> {{ doc.conditions_attached }}</p>
            <p v-if="doc.decline_reason" class="sm:col-span-2 text-danger-700"><span class="text-slate-500">Lý do từ chối:</span> {{ doc.decline_reason }}</p>
            <p v-if="doc.cancel_reason" class="sm:col-span-2"><span class="text-slate-500">Lý do huỷ / rút:</span> {{ doc.cancel_reason }}</p>
          </div>
          <div class="card overflow-x-auto p-0">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Thiết bị</th><th class="num">SL</th><th>Tình trạng</th><th>Số lưu hành / GPNK</th>
                  <th class="num">Kê khai / chiếc</th><th>Định mức</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="it in doc.items" :key="it.name || it.idx">
                  <td>{{ it.device_model_name || it.model_description || '—' }}</td>
                  <td class="num">{{ it.qty }}</td>
                  <td>{{ it.condition }}</td>
                  <td>
                    <span v-if="it.registration_no || it.import_permit_no">{{ it.registration_no || '—' }} / {{ it.import_permit_no || '—' }}</span>
                    <span v-else class="text-danger-700">Thiếu cả hai số</span>
                  </td>
                  <td class="num">{{ it.declared_unit_value ? formatCurrency(it.declared_unit_value) : '—' }}</td>
                  <td :class="(it.norm_status || '').startsWith('Vượt') ? 'text-amber-700' : ''">{{ it.norm_status || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="canEditHeader" class="mt-3 flex justify-end">
            <button class="btn-secondary text-sm" @click="startEdit">Sửa thông tin và thiết bị</button>
          </div>
        </template>
      </section>

      <!-- ── Đánh giá ─────────────────────────────────────────────────────────── -->
      <DonationAssessmentPanel
        v-if="tab === 'assessment'"
        :rows="doc.assessment" :docname="doc.name" :can-answer="!!doc.can_answer && can('donation.write')"
        :busy="store.saving" :score="doc.assessment_score ?? null" :critical-fail="!!doc.critical_fail"
        @save="saveAnswers" />

      <!-- ── Quyết định và giá trị ────────────────────────────────────────────── -->
      <section v-if="tab === 'decision'" class="space-y-4" data-testid="donation-decision-tab">
        <div class="card grid gap-x-6 gap-y-2 p-4 text-sm sm:grid-cols-2">
          <p><span class="text-slate-500">Kết luận hội đồng:</span> {{ doc.committee_conclusion || '—' }}</p>
          <p v-if="doc.remediation_plan"><span class="text-slate-500">Biện pháp khắc phục:</span> {{ doc.remediation_plan }}</p>
          <p><span class="text-slate-500">Số quyết định:</span> {{ doc.decision_no || '—' }}</p>
          <p><span class="text-slate-500">Ngày quyết định:</span> {{ doc.decision_date ? formatDate(doc.decision_date) : '—' }}</p>
          <p><span class="text-slate-500">Cách xác định giá trị:</span> {{ doc.valuation_method || '—' }}</p>
          <p><span class="text-slate-500">Giá trị ghi sổ:</span> {{ doc.recognized_value ? formatCurrency(doc.recognized_value) : '—' }}</p>
          <p><span class="text-slate-500">Ngày nhận thiết bị:</span> {{ doc.received_date ? formatDate(doc.received_date) : '—' }}</p>
          <p class="flex flex-wrap gap-3 sm:col-span-2">
            <a v-if="safeFileUrl(doc.committee_minutes_file)" :href="safeFileUrl(doc.committee_minutes_file)" target="_blank" rel="noopener" class="text-emerald-700 underline">Biên bản họp hội đồng</a>
            <a v-if="safeFileUrl(doc.decision_file)" :href="safeFileUrl(doc.decision_file)" target="_blank" rel="noopener" class="text-emerald-700 underline">Tệp quyết định</a>
            <a v-if="safeFileUrl(doc.valuation_file)" :href="safeFileUrl(doc.valuation_file)" target="_blank" rel="noopener" class="text-emerald-700 underline">Tệp thẩm định</a>
            <a v-if="safeFileUrl(doc.used_equipment_permit_file)" :href="safeFileUrl(doc.used_equipment_permit_file)" target="_blank" rel="noopener" class="text-emerald-700 underline">Văn bản cho phép máy đã qua sử dụng</a>
            <a v-if="safeFileUrl(doc.handover_minutes)" :href="safeFileUrl(doc.handover_minutes)" target="_blank" rel="noopener" class="text-emerald-700 underline">Biên bản bàn giao</a>
          </p>
        </div>

        <div class="card p-4 text-sm" data-testid="donation-allocation">
          <h3 class="mb-2 font-semibold text-slate-800">Phân bổ giá trị ghi sổ từng chiếc</h3>
          <p v-if="doc.allocation_preview.error" class="text-danger-700" role="status">{{ doc.allocation_preview.error }}</p>
          <p v-else-if="!doc.recognized_value" class="text-slate-500">Chưa có giá trị ghi sổ — nhập khi ghi quyết định tiếp nhận.</p>
          <div v-else class="overflow-x-auto">
          <table class="data-table">
            <thead><tr><th>Thiết bị</th><th class="num">Chiếc thứ</th><th class="num">Giá trị</th></tr></thead>
            <tbody>
              <tr v-for="u in doc.allocation_preview.units" :key="`${u.row}-${u.unit}`">
                <td>{{ itemLabel(u.row) }}</td><td class="num">{{ u.unit }}</td><td class="num">{{ formatCurrency(u.value) }}</td>
              </tr>
            </tbody>
          </table>
          </div>
        </div>

        <div v-if="canEditCosts || costs.length" class="card p-4 text-sm" data-testid="donation-costs">
          <h3 class="mb-2 font-semibold text-slate-800">Chi phí bệnh viện tự chi khi tiếp nhận</h3>
          <p v-if="!costs.length" class="text-slate-500">Chưa ghi chi phí nào.</p>
          <div v-for="(c, i) in costs" :key="i" class="mb-2 grid gap-2 sm:grid-cols-4">
            <select v-model="c.cost_type" :aria-label="`Loại chi phí dòng ${i + 1}`" class="form-input" :disabled="!canEditCosts">
              <option v-for="t in DONATION_COST_TYPES" :key="t" :value="t">{{ t }}</option>
            </select>
            <CurrencyInput v-model="c.amount" :aria-label="`Số tiền dòng ${i + 1}`" :disabled="!canEditCosts" />
            <input v-model="c.note" :aria-label="`Ghi chú chi phí dòng ${i + 1}`" class="form-input" :disabled="!canEditCosts" />
            <button v-if="canEditCosts" class="btn-ghost text-sm" :aria-label="`Xoá chi phí dòng ${i + 1}`" @click="costs.splice(i, 1)">Xoá</button>
          </div>
          <div v-if="canEditCosts" class="flex justify-between">
            <button class="btn-ghost text-sm" @click="costs.push({ cost_type: DONATION_COST_TYPES[0], amount: 0, note: '' })">+ Thêm chi phí</button>
            <button class="btn-primary text-sm" :disabled="store.saving" @click="saveCosts">Lưu chi phí</button>
          </div>
        </div>
      </section>

      <!-- ── Phiếu nghiệm thu ─────────────────────────────────────────────────── -->
      <section v-if="tab === 'commissionings'" data-testid="donation-commissionings-tab">
        <p v-if="!doc.commissionings.length" class="card p-4 text-sm text-slate-500">
          Chưa có phiếu nghiệm thu — hệ thống sinh một phiếu cho mỗi chiếc khi ghi quyết định tiếp nhận.
        </p>
        <template v-else>
          <div class="mb-3 text-sm">
            Đã kết thúc {{ progress.closed }}/{{ progress.total }} phiếu
            <div
class="mt-1 h-2 w-full max-w-md rounded bg-slate-100" role="progressbar" :aria-valuenow="progress.pct"
              aria-valuemin="0" aria-valuemax="100" aria-label="Tiến độ nghiệm thu">
              <div class="h-2 rounded bg-emerald-500" :style="{ width: `${progress.pct}%` }" />
            </div>
          </div>
          <div class="card overflow-x-auto p-0">
            <table class="data-table">
              <thead><tr><th>Phiếu nghiệm thu</th><th>Thiết bị</th><th class="num">Chiếc thứ</th><th>Số serial</th><th>Trạng thái</th><th>Tài sản</th></tr></thead>
              <tbody>
                <tr v-for="c in doc.commissionings" :key="c.name">
                  <td>
                    <router-link :to="{ name: 'CommissioningDetail', params: { id: c.name } }" class="font-mono text-emerald-700 underline">{{ c.name }}</router-link>
                  </td>
                  <td>{{ itemLabel(c.donation_item_row) }}</td>
                  <td class="num">{{ c.donation_unit_index || '—' }}</td>
                  <td class="font-mono text-xs">{{ c.vendor_serial_no || '—' }}</td>
                  <td><StatusBadge :state="c.workflow_state" /></td>
                  <td>
                    <router-link v-if="c.final_asset" :to="`/assets/${c.final_asset}`" class="text-emerald-700 underline">Xem tài sản</router-link>
                    <span v-else class="text-slate-400">Chưa nghiệm thu</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </section>

      <!-- ── Thanh hành động ──────────────────────────────────────────────────── -->
      <ul v-if="actions.some(a => a.blocked_reason)" class="mt-2 space-y-1 text-right text-xs text-amber-700" data-testid="donation-blocked-reasons">
        <li v-for="a in actions.filter(x => x.blocked_reason)" :key="a.action">«{{ a.label }}» chưa thực hiện được: {{ a.blocked_reason }}</li>
      </ul>

      <BaseModal v-if="printView" :title="printView.title" size="xl" :error="printView.error" @close="printView = null">
        <iframe
          v-if="printView.srcdoc" ref="printFrame" :title="printView.title" sandbox="allow-same-origin allow-modals"
          :srcdoc="printView.srcdoc" class="h-[60vh] w-full rounded border border-slate-200 bg-white"
          data-testid="donation-print-frame" />
        <template #footer>
          <button class="btn-ghost text-sm" @click="printView = null">Đóng</button>
          <button class="btn-primary text-sm" :disabled="!printView.srcdoc" @click="runPrint">In</button>
        </template>
      </BaseModal>

      <DonationActionDialog
        v-if="pending" :action="pending" :doc="doc" :busy="store.saving" :error="actionError"
        :preview-fn="previewRules" @close="pending = null" @confirm="runAction" />
    </template>
  </DetailPageShell>
</template>
