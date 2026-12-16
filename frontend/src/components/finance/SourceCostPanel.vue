<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 §P1-E5.3b (BR-00-68/69) — khối «Chi phí» trên phiếu bảo trì định kỳ / sửa chữa /
// hiệu chuẩn / kiểm định. Ô nhập theo `input_fields` server trả; tổng chỉ đọc; nút «Lưu»
// chỉ hiện khi `can_edit_costs` (phiếu chưa hoàn thành + có quyền ghi) — GATE-8.
import { computed, onMounted, ref, watch } from 'vue'
import { useSourceCosts } from '@/composables/useSourceCosts'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import { COST_BEARERS } from '@/constants/labels'
import { formatCurrency } from '@/utils/formatters'
import type { CostSourceDoctype, SourceCosts } from '@/types/finance'

const props = defineProps<{ doctype: CostSourceDoctype; name: string }>()

const costs = useSourceCosts()
const notify = useNotify()
const data = ref<SourceCosts | null>(null)
const form = ref<Record<string, number | string>>({})
const loadFailed = ref(false)

const FIELD_LABEL: Readonly<Record<string, string>> = {
  labor_cost: 'Chi phí nhân công',
  parts_cost: 'Chi phí phụ tùng, vật tư',
  total_parts_cost: 'Chi phí phụ tùng, vật tư',
  external_service_cost: 'Chi phí dịch vụ thuê ngoài',
  calibration_cost: 'Chi phí hiệu chuẩn',
  inspection_cost: 'Chi phí kiểm định',
  total_cost: 'Tổng chi phí',
  total_repair_cost: 'Tổng chi phí sửa chữa',
}

const inputs = computed(() => data.value?.input_fields ?? [])
const totalField = computed(() => data.value?.total_field ?? '')
/** Phụ tùng của phiếu sửa chữa do màn phụ tùng ghi — chỉ hiển thị. */
const partsReadonly = computed(() =>
  props.doctype === 'Asset Repair' ? Number(data.value?.total_parts_cost ?? 0) : null)
const liveTotal = computed(() => {
  const sum = inputs.value.reduce((acc, f) => acc + (Number(form.value[f]) || 0), 0)
  return sum + (partsReadonly.value ?? 0)
})
const showTotal = computed(() => inputs.value.length > 1 || partsReadonly.value !== null)

async function load(): Promise<void> {
  loadFailed.value = false
  const res = await costs.load(props.doctype, props.name)
  if (!res) { loadFailed.value = true; return }
  data.value = res
  form.value = Object.fromEntries([
    ...(res.input_fields ?? []).map(f => [f, Number(res[f] ?? 0)]),
    ['cost_bearer', res.cost_bearer || 'Bệnh viện'],
  ])
}

async function save(): Promise<void> {
  const payload: Record<string, unknown> = { ...form.value }
  if (inputs.value.some(f => Number(payload[f]) < 0)) {
    notify.show({ code: MSG.COST_AMOUNT_INVALID, ctx: { amount: 'âm' } })
    return
  }
  const res = await costs.save(props.doctype, props.name, payload)
  if (!res) { notify.fromError(costs.lastApiError.value); return }
  data.value = { ...(data.value as SourceCosts), ...res }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'chi phí phiếu' } })
}

onMounted(load)
watch(() => props.name, load)
</script>

<template>
  <section class="rounded-lg border border-slate-200 bg-white p-4" aria-labelledby="source-cost-title" data-testid="source-cost-panel">
    <h3 id="source-cost-title" class="mb-3 text-sm font-semibold text-slate-700">Chi phí</h3>

    <p v-if="loadFailed" class="text-sm text-slate-500">
      Không tải được chi phí của phiếu.
      <button class="ml-1 text-emerald-700 underline" @click="load">Thử lại</button>
    </p>
    <p v-else-if="!data" class="text-sm text-slate-400">Đang tải…</p>

    <form v-else class="grid gap-3 sm:grid-cols-2" @submit.prevent="save">
      <label v-for="f in inputs" :key="f" class="text-sm">
        <span class="block text-xs text-slate-500">{{ FIELD_LABEL[f] || f }} (VND)</span>
        <input
          v-if="data.can_edit_costs" v-model.number="form[f]" type="number" min="0" step="1000"
          class="form-input w-full" :aria-label="FIELD_LABEL[f] || f" />
        <span v-else class="block font-medium">{{ formatCurrency(Number(data[f] ?? 0)) }}</span>
      </label>
      <div v-if="partsReadonly !== null" class="text-sm">
        <span class="block text-xs text-slate-500">Chi phí phụ tùng, vật tư (từ phiếu xuất phụ tùng)</span>
        <span class="block font-medium">{{ formatCurrency(partsReadonly) }}</span>
      </div>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Bên chịu chi phí</span>
        <select v-if="data.can_edit_costs" v-model="form.cost_bearer" class="form-input w-full" aria-label="Bên chịu chi phí">
          <option v-for="b in COST_BEARERS" :key="b" :value="b">{{ b }}</option>
        </select>
        <span v-else class="block font-medium">{{ data.cost_bearer || '—' }}</span>
      </label>
      <div v-if="showTotal" class="text-sm">
        <span class="block text-xs text-slate-500">{{ FIELD_LABEL[totalField] || 'Tổng chi phí' }}</span>
        <span class="block font-semibold">
          {{ formatCurrency(data.can_edit_costs ? liveTotal : Number(data[totalField] ?? 0)) }}
        </span>
      </div>
      <p class="text-xs text-slate-500 sm:col-span-2">
        <template v-if="data.can_edit_costs">
          Chi phí do bệnh viện chịu được ghi vào sổ chi phí vòng đời khi phiếu hoàn thành.
        </template>
        <template v-else>Phiếu đã hoàn thành hoặc bạn không có quyền sửa — chi phí chỉ xem.</template>
      </p>
      <div v-if="data.can_edit_costs" class="sm:col-span-2">
        <button type="submit" class="btn-primary text-sm" :disabled="costs.saving.value">Lưu chi phí</button>
      </div>
    </form>
  </section>
</template>
