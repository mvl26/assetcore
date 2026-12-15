<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-02 §P1-E5 / §P1-E6b — Định mức khi khoá đặc tả (BR-02-11…14) + hình thức hợp
// đồng dự kiến và điều kiện đặt máy (BR-02-15…17). Dữ liệu `norm` do BE tính lại khi
// mở hồ sơ (get_tech_spec); cổng chặn thật nằm ở BE khi khoá.
import { computed, ref, watch } from 'vue'
import { updateTechSpec, getPlacementTerms } from '@/api/imm02'
import { toApiError } from '@/api/errors'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import { PROCUREMENT_CONTRACT_MODEL_OPTIONS, normScopeLabel } from '@/constants/labels'
import { formatCurrency } from '@/utils/formatters'
import type { PlacementTerms, TechSpecDoc } from '@/types/imm02'

const props = defineProps<{ spec: TechSpecDoc; editable: boolean }>()
const emit = defineEmits<{ saved: [] }>()
const notify = useNotify()

const OUTRIGHT = 'Mua đứt'
const contractModel = ref(props.spec.intended_contract_model || OUTRIGHT)
const priceAck = ref(Boolean(props.spec.price_over_norm_ack))
const saving = ref(false)
const terms = ref<PlacementTerms | null>(null)

const norm = computed(() => props.spec.norm || {})
const missing = computed(() => props.spec.missing_placement_terms || [])
const isLocked = computed(() => (props.spec.docstatus ?? 0) === 1)
const dirty = computed(() =>
  contractModel.value !== (props.spec.intended_contract_model || OUTRIGHT)
  || priceAck.value !== Boolean(props.spec.price_over_norm_ack))

async function save(): Promise<void> {
  if (!props.spec.name) return
  saving.value = true
  try {
    await updateTechSpec(props.spec.name, {
      intended_contract_model: contractModel.value, price_over_norm_ack: priceAck.value ? 1 : 0,
    })
    notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'hình thức hợp đồng' } })
    emit('saved')
  } catch (e: unknown) {
    notify.fromError(toApiError(e))
  } finally {
    saving.value = false
  }
}

async function loadTerms(): Promise<void> {
  terms.value = null
  if (!props.spec.name || !isLocked.value || contractModel.value === OUTRIGHT) return
  try {
    terms.value = await getPlacementTerms(props.spec.name)
  } catch {
    terms.value = null
  }
}

watch(() => props.spec, (s) => {
  contractModel.value = s.intended_contract_model || OUTRIGHT
  priceAck.value = Boolean(s.price_over_norm_ack)
  loadTerms()
}, { immediate: true })
</script>

<template>
  <div class="card" data-testid="tech-spec-norm-panel">
    <h3>Định mức và hình thức hợp đồng</h3>
    <div v-if="!norm.equipment_type" class="text-sm text-slate-500">
      Chưa xác định được chủng loại định mức cho hồ sơ này.
    </div>
    <template v-else>
      <p v-if="norm.message" class="text-sm" :class="norm.check_enabled ? 'text-red-700 font-medium' : 'text-amber-800'">
        {{ norm.message }}
      </p>
      <dl v-if="norm.has_norm">
        <dt>Định mức tối đa:</dt><dd>{{ norm.norm_max_qty }} ({{ normScopeLabel(norm.scope) }})</dd>
        <dt>Hiện có / đang mua:</dt><dd>{{ norm.current_qty }} / {{ norm.in_procurement_qty }}</dd>
        <dt>Còn lại:</dt><dd :class="(norm.remaining_norm ?? 0) < 0 ? 'text-red-700 font-semibold' : ''">{{ norm.remaining_norm }}</dd>
        <dt>Đơn giá tối đa:</dt><dd>{{ norm.max_unit_price ? formatCurrency(norm.max_unit_price) : '—' }}</dd>
        <dt>Giá khảo sát (trung vị):</dt><dd>{{ norm.benchmark_median_price ? formatCurrency(norm.benchmark_median_price) : '—' }}</dd>
      </dl>
      <div v-if="norm.price_over_norm" class="mt-2 rounded border border-amber-200 bg-amber-50 p-2 text-sm text-amber-800">
        Giá khảo sát vượt đơn giá tối đa của định mức. Cần xác nhận trước khi khoá hồ sơ.
        <label class="mt-1 flex items-center gap-2">
          <input v-model="priceAck" type="checkbox" :disabled="!editable" />
          Đã xem xét và xác nhận giá vượt đơn giá định mức
        </label>
      </div>
    </template>

    <label class="mt-3 block text-sm">Hình thức hợp đồng dự kiến
      <select v-model="contractModel" class="form-input w-full" :disabled="!editable">
        <option v-for="m in PROCUREMENT_CONTRACT_MODEL_OPTIONS" :key="m" :value="m">{{ m }}</option>
      </select>
    </label>
    <p v-if="contractModel !== 'Mua đứt' && missing.length" class="mt-1 text-sm text-amber-800" role="status">
      Cần bổ sung yêu cầu nhóm «Điều kiện đặt máy»: {{ missing.join(', ') }}.
    </p>
    <button v-if="editable && dirty" class="btn-secondary mt-2 text-sm" :disabled="saving" @click="save">
      {{ saving ? 'Đang lưu…' : 'Lưu' }}
    </button>

    <dl v-if="terms" class="mt-3">
      <dt>Trách nhiệm bảo trì:</dt><dd>{{ terms.maintenance_responsibility || '—' }}</dd>
      <dt>Trách nhiệm hiệu chuẩn, kiểm định:</dt><dd>{{ terms.calibration_inspection_responsibility || '—' }}</dd>
      <dt>Trách nhiệm bảo hiểm:</dt><dd>{{ terms.insurance_responsibility || '—' }}</dd>
      <dt>Xử lý khi hết hạn:</dt><dd>{{ terms.end_of_term_action || '—' }}</dd>
      <template v-if="terms.committed_volume">
        <dt>Khối lượng cam kết:</dt><dd>{{ terms.committed_volume }} {{ terms.volume_uom || '' }}</dd>
        <dt>Thời hạn hợp đồng:</dt><dd>{{ terms.max_term_years }} năm</dd>
      </template>
    </dl>
  </div>
</template>
