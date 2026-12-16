<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.2 — Hộp thoại thực hiện một hành động workflow của đề nghị tài trợ.
// Trường thu thập theo `_ACTION_VALUES` của services/donation.py (khoá API → giá trị
// được phép gửi kèm). FE chỉ kiểm bắt buộc tối thiểu để tránh gửi rỗng; BE là nơi
// quyết định cuối (BR-04-32…49) — lỗi trả về hiện qua `error` (envelope message_code).
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import {
  DONATION_CONCLUSION_ACCEPT, DONATION_CONCLUSION_CONDITIONAL, DONATION_CONCLUSION_DECLINE,
  DONATION_VALUATION_METHODS, DONATION_VALUATION_NEEDS_FILE, donationStateLabel,
} from '@/constants/labels'
import { formatCurrency } from '@/utils/formatters'
import type {
  DonationAllowedAction, DonationOfferDoc, DonationRulesPreview,
} from '@/types/donation'

const props = withDefaults(defineProps<{
  action: DonationAllowedAction
  doc: DonationOfferDoc
  busy?: boolean
  error?: string
  /** Xem trước phân bổ giá trị (BE `preview_donation_rules`) — chỉ dùng cho «Quyết định tiếp nhận». */
  previewFn?: (payload: Record<string, unknown>) => Promise<DonationRulesPreview | null>
}>(), { busy: false, error: '', previewFn: undefined })

const emit = defineEmits<{ close: []; confirm: [values: Record<string, unknown>] }>()

const DT = 'IMM Donation Offer'
const key = computed(() => props.action.action)

const v = reactive({
  cancel_reason: '',
  reason: '',
  norm_exceed_reason: props.doc.norm_exceed_reason || '',
  decline_reason: props.doc.decline_reason || '',
  committee_conclusion: props.doc.committee_conclusion || '',
  remediation_plan: props.doc.remediation_plan || '',
  committee_minutes_file: props.doc.committee_minutes_file || '',
  decision_no: props.doc.decision_no || '',
  decision_date: props.doc.decision_date || '',
  decision_file: props.doc.decision_file || '',
  valuation_method: props.doc.valuation_method || '',
  recognized_value: (props.doc.recognized_value || null) as number | null,
  valuation_file: props.doc.valuation_file || '',
  used_equipment_permit_file: props.doc.used_equipment_permit_file || '',
  received_date: props.doc.received_date || '',
  handover_minutes: props.doc.handover_minutes || '',
})
/** Giá trị ghi sổ / chiếc theo dòng thiết bị (`item_values`). */
const unitValues = reactive<Record<string, number | null>>(
  Object.fromEntries(props.doc.items.filter(i => i.name).map(i => [i.name as string, i.recognized_unit_value || null])),
)

const hasNormExceeded = computed(() => props.doc.items.some(i => (i.norm_status || '').startsWith('Vượt')))
const valuationNeedsFile = computed(() => DONATION_VALUATION_NEEDS_FILE.includes(v.valuation_method))
const hasUsed = computed(() => !!props.doc.has_used_equipment)

/** Danh sách trường bắt buộc còn thiếu (nhãn tiếng Việt) — rỗng ⇒ bật nút Đồng ý. */
const missing = computed<string[]>(() => {
  const m: string[] = []
  const need = (ok: unknown, label: string) => { if (!ok) m.push(label) }
  switch (key.value) {
    case 'withdraw': need(v.cancel_reason.trim(), 'lý do bên tặng rút'); break
    case 'cancel': need(v.reason.trim(), 'lý do huỷ tiếp nhận'); break
    case 'submit_committee': if (hasNormExceeded.value) need(v.norm_exceed_reason.trim(), 'lý do vượt định mức'); break
    case 'decline':
      need(v.decline_reason.trim(), 'lý do từ chối'); need(v.committee_minutes_file, 'biên bản họp hội đồng'); break
    case 'submit_decision':
      need(v.committee_conclusion, 'kết luận hội đồng')
      if (v.committee_conclusion === DONATION_CONCLUSION_CONDITIONAL) need(v.remediation_plan.trim(), 'biện pháp khắc phục')
      need(v.committee_minutes_file, 'biên bản họp hội đồng'); break
    case 'decline_decision': need(v.decline_reason.trim(), 'lý do không đồng ý'); break
    case 'accept':
      need(v.decision_no.trim(), 'số quyết định'); need(v.decision_date, 'ngày quyết định')
      need(v.decision_file, 'tệp quyết định'); need(v.valuation_method, 'cách xác định giá trị')
      need(v.recognized_value, 'giá trị ghi sổ')
      if (valuationNeedsFile.value) need(v.valuation_file, 'tệp thẩm định / biên bản định giá')
      if (hasUsed.value) need(v.used_equipment_permit_file, 'văn bản cho phép tiếp nhận thiết bị đã qua sử dụng')
      break
    case 'confirm_received': need(v.received_date, 'ngày nhận thiết bị'); need(v.handover_minutes, 'biên bản bàn giao'); break
  }
  return m
})

function values(): Record<string, unknown> {
  switch (key.value) {
    case 'withdraw': return { cancel_reason: v.cancel_reason.trim() }
    case 'cancel': return { reason: v.reason.trim() }
    case 'submit_committee': return v.norm_exceed_reason.trim() ? { norm_exceed_reason: v.norm_exceed_reason.trim() } : {}
    case 'decline': return { decline_reason: v.decline_reason.trim(), committee_conclusion: DONATION_CONCLUSION_DECLINE,
      committee_minutes_file: v.committee_minutes_file }
    case 'submit_decision': return { committee_conclusion: v.committee_conclusion,
      remediation_plan: v.committee_conclusion === DONATION_CONCLUSION_CONDITIONAL ? v.remediation_plan.trim() : '',
      committee_minutes_file: v.committee_minutes_file }
    case 'decline_decision': {
      const out: Record<string, unknown> = { decline_reason: v.decline_reason.trim() }
      if (v.decision_no.trim()) out.decision_no = v.decision_no.trim()
      if (v.decision_date) out.decision_date = v.decision_date
      if (v.decision_file) out.decision_file = v.decision_file
      return out
    }
    case 'accept': {
      const out: Record<string, unknown> = {
        decision_no: v.decision_no.trim(), decision_date: v.decision_date, decision_file: v.decision_file,
        valuation_method: v.valuation_method, recognized_value: v.recognized_value || 0,
        valuation_file: v.valuation_file,
      }
      if (hasUsed.value) out.used_equipment_permit_file = v.used_equipment_permit_file
      const itemValues = Object.entries(unitValues)
        .filter(([, val]) => val !== null && val !== undefined)
        .map(([row, val]) => ({ row, recognized_unit_value: val }))
      if (itemValues.length) out.item_values = itemValues
      return out
    }
    case 'confirm_received': return { received_date: v.received_date, handover_minutes: v.handover_minutes }
    default: return {}
  }
}

// ── Xem trước phân bổ (BR-04-39) — tính ở BE, FE chỉ hiển thị ─────────────────
const preview = ref<DonationRulesPreview | null>(null)
const previewFailed = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null
function schedulePreview(): void {
  if (key.value !== 'accept' || !props.previewFn) return
  if (timer) clearTimeout(timer)
  timer = setTimeout(async () => {
    const fn = props.previewFn
    if (!fn) return
    const res = await fn({
      donation_form: props.doc.donation_form, receiving_department: props.doc.receiving_department,
      recognized_value: v.recognized_value || 0, decision_date: v.decision_date || undefined,
      items: props.doc.items.map(i => ({
        device_model: i.device_model, qty: i.qty, condition: i.condition,
        declared_unit_value: i.declared_unit_value || 0,
        recognized_unit_value: (i.name && unitValues[i.name]) || 0,
      })),
    })
    preview.value = res
    previewFailed.value = !res
  }, 400)
}
watch([() => v.recognized_value, () => ({ ...unitValues })], schedulePreview, { immediate: true, deep: true })
onBeforeUnmount(() => { if (timer) clearTimeout(timer) })
</script>

<template>
  <BaseModal
    :title="props.action.label" :size="key === 'accept' ? 'xl' : 'md'" :error="props.error"
    :danger="['withdraw', 'cancel', 'decline', 'decline_decision'].includes(key)" @close="emit('close')">
    <div class="space-y-3 text-sm" :data-testid="`donation-action-${key}`">
      <p>
        Thực hiện «{{ props.action.label }}» cho đề nghị {{ props.doc.name }}
        → trạng thái «{{ donationStateLabel(props.action.to_state) }}».
      </p>

      <label v-if="key === 'withdraw'" class="block">Lý do bên tặng rút *
        <textarea v-model="v.cancel_reason" aria-label="Lý do bên tặng rút" rows="2" class="form-input w-full" />
      </label>

      <template v-if="key === 'cancel'">
        <p class="text-amber-700">Chỉ huỷ được khi mọi phiếu nghiệm thu sinh ra còn ở trạng thái nháp; các phiếu nháp sẽ bị xoá.</p>
        <label class="block">Lý do huỷ tiếp nhận *
          <textarea v-model="v.reason" aria-label="Lý do huỷ tiếp nhận" rows="2" class="form-input w-full" />
        </label>
      </template>

      <label v-if="key === 'submit_committee'" class="block">
        Lý do vượt định mức<span v-if="hasNormExceeded"> * (có thiết bị vượt định mức)</span>
        <textarea v-model="v.norm_exceed_reason" aria-label="Lý do vượt định mức" rows="2" class="form-input w-full" />
      </label>

      <template v-if="key === 'decline' || key === 'decline_decision'">
        <label class="block">{{ key === 'decline' ? 'Lý do từ chối *' : 'Lý do không đồng ý tiếp nhận *' }}
          <textarea v-model="v.decline_reason" aria-label="Lý do từ chối" rows="2" class="form-input w-full" />
        </label>
      </template>

      <template v-if="key === 'submit_decision'">
        <fieldset>
          <legend class="mb-1">Kết luận hội đồng *</legend>
          <label class="mr-4 inline-flex items-center gap-1" :class="props.doc.critical_fail ? 'text-slate-400' : ''">
            <input
v-model="v.committee_conclusion" type="radio" name="don-conclusion" :value="DONATION_CONCLUSION_ACCEPT"
              :disabled="!!props.doc.critical_fail" />
            {{ DONATION_CONCLUSION_ACCEPT }}
          </label>
          <label class="inline-flex items-center gap-1">
            <input v-model="v.committee_conclusion" type="radio" name="don-conclusion" :value="DONATION_CONCLUSION_CONDITIONAL" />
            {{ DONATION_CONCLUSION_CONDITIONAL }}
          </label>
          <p v-if="props.doc.critical_fail" class="mt-1 text-xs text-amber-700">
            Có tiêu chí bắt buộc không đạt — chỉ được «Chấp nhận có điều kiện» hoặc từ chối.
          </p>
        </fieldset>
        <label v-if="v.committee_conclusion === DONATION_CONCLUSION_CONDITIONAL" class="block">Biện pháp khắc phục *
          <textarea v-model="v.remediation_plan" aria-label="Biện pháp khắc phục" rows="2" class="form-input w-full" />
        </label>
      </template>

      <FileUploadField
        v-if="key === 'decline' || key === 'submit_decision'"
        v-model="v.committee_minutes_file" :doctype="DT" fieldname="committee_minutes_file"
        :docname="props.doc.name" label="Biên bản họp hội đồng *" />

      <template v-if="key === 'accept' || key === 'decline_decision'">
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="block">Số quyết định{{ key === 'accept' ? ' *' : '' }}
            <input v-model="v.decision_no" aria-label="Số quyết định" class="form-input w-full" />
          </label>
          <label class="block">Ngày quyết định{{ key === 'accept' ? ' *' : '' }}
            <DateInput v-model="v.decision_date" />
          </label>
        </div>
        <FileUploadField
v-model="v.decision_file" :doctype="DT" fieldname="decision_file" :docname="props.doc.name"
          :label="key === 'accept' ? 'Tệp quyết định *' : 'Tệp quyết định'" />
      </template>

      <template v-if="key === 'accept'">
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="block">Cách xác định giá trị *
            <select v-model="v.valuation_method" aria-label="Cách xác định giá trị" class="form-input w-full">
              <option value="" disabled>— Chọn —</option>
              <option v-for="m in DONATION_VALUATION_METHODS" :key="m" :value="m">{{ m }}</option>
            </select>
          </label>
          <label class="block">Giá trị ghi sổ (tổng) *
            <CurrencyInput v-model="v.recognized_value" aria-label="Giá trị ghi sổ" />
          </label>
        </div>
        <FileUploadField
          v-if="valuationNeedsFile" v-model="v.valuation_file" :doctype="DT" fieldname="valuation_file"
          :docname="props.doc.name" label="Tệp thẩm định / biên bản định giá *" />
        <FileUploadField
          v-if="hasUsed" v-model="v.used_equipment_permit_file" :doctype="DT" fieldname="used_equipment_permit_file"
          :docname="props.doc.name" label="Văn bản cho phép tiếp nhận thiết bị đã qua sử dụng *" />

        <div>
          <p class="mb-1 font-medium">Giá trị ghi sổ / chiếc theo dòng (tuỳ chọn)</p>
          <p class="mb-2 text-xs text-slate-500">
            Nhập cho mọi dòng thì tổng phải bằng giá trị ghi sổ; bỏ trống thì hệ thống phân bổ theo tỷ lệ giá trị kê khai.
          </p>
          <table class="data-table">
            <thead><tr><th>Thiết bị</th><th class="num">SL</th><th class="num">Kê khai / chiếc</th><th>Ghi sổ / chiếc</th></tr></thead>
            <tbody>
              <tr v-for="it in props.doc.items" :key="it.name">
                <td>{{ it.device_model_name || it.model_description || '—' }}</td>
                <td class="num">{{ it.qty }}</td>
                <td class="num">{{ it.declared_unit_value ? formatCurrency(it.declared_unit_value) : '—' }}</td>
                <td>
                  <CurrencyInput
v-if="it.name" v-model="unitValues[it.name]"
                    :aria-label="`Giá trị ghi sổ mỗi chiếc của ${it.device_model_name || it.model_description || 'dòng ' + it.idx}`" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="rounded border border-slate-200 p-2" data-testid="donation-allocation-preview">
          <p class="mb-1 font-medium">Xem trước phân bổ từng chiếc</p>
          <p v-if="previewFailed" class="text-xs text-slate-500">Không xem trước được — hệ thống sẽ kiểm khi ghi quyết định.</p>
          <p v-else-if="preview?.allocation.error" class="text-xs text-danger-700" role="alert">{{ preview.allocation.error }}</p>
          <ul v-else-if="preview?.allocation.units.length" class="max-h-40 overflow-y-auto text-xs">
            <li v-for="u in preview.allocation.units" :key="`${u.idx}-${u.unit}`" class="flex justify-between">
              <span>Dòng {{ u.idx }} · chiếc {{ u.unit }}</span><span>{{ formatCurrency(u.value) }}</span>
            </li>
          </ul>
          <p v-else class="text-xs text-slate-500">Nhập giá trị ghi sổ để xem phân bổ.</p>
          <p v-if="preview?.authority_level" class="mt-1 text-xs text-slate-600">
            Cấp có thẩm quyền: {{ preview.authority_level }}<span v-if="preview.legal_reference"> ({{ preview.legal_reference }})</span>
          </p>
          <p v-if="preview?.authority_error" class="mt-1 text-xs text-amber-700">{{ preview.authority_error }}</p>
        </div>
      </template>

      <template v-if="key === 'confirm_received'">
        <label class="block">Ngày nhận thiết bị *
          <DateInput v-model="v.received_date" />
        </label>
        <FileUploadField
v-model="v.handover_minutes" :doctype="DT" fieldname="handover_minutes" :docname="props.doc.name"
          label="Biên bản bàn giao *" />
      </template>

      <p v-if="missing.length" class="text-xs text-slate-500" data-testid="donation-action-missing">Còn thiếu: {{ missing.join(', ') }}</p>
    </div>
    <template #footer>
      <button class="btn-ghost text-sm" @click="emit('close')">Đóng</button>
      <button class="btn-primary text-sm" :disabled="props.busy || missing.length > 0" @click="emit('confirm', values())">
        {{ props.busy ? 'Đang xử lý…' : 'Đồng ý' }}
      </button>
    </template>
  </BaseModal>
</template>
