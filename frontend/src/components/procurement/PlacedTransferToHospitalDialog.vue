<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b (P-07, BR-03-21) — «Chuyển giao cho bệnh viện»: ngày + tệp biên bản,
// giá trị từng thiết bị đang dùng, xác nhận của kế toán. Lỗi chặn hiện trong hộp thoại.
import { computed, reactive, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import type { PlacedAgreementAssetLine, PlacedHandoverValue } from '@/types/imm03'

const props = defineProps<{
  agreement: string
  lines: PlacedAgreementAssetLine[]
  busy?: boolean
  error?: string | null
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', date: string, minutes: string, values: PlacedHandoverValue[], confirmed: boolean): void
}>()

const date = ref(new Date().toISOString().slice(0, 10))
const minutes = ref('')
const confirmed = ref(false)
const values = reactive<Record<string, number | null>>(
  Object.fromEntries(props.lines.map(l => [l.asset, null])),
)
const ready = computed(() => !!date.value && !!minutes.value && confirmed.value
  && props.lines.every(l => (values[l.asset] ?? 0) > 0))

function submit(): void {
  emit('confirm', date.value, minutes.value,
    props.lines.map(l => ({ asset: l.asset, handover_value: Number(values[l.asset]) || 0 })),
    confirmed.value)
}
</script>

<template>
  <BaseModal title="Chuyển giao thiết bị cho bệnh viện" size="lg" :error="props.error" @close="emit('close')">
    <div class="grid gap-3 text-sm sm:grid-cols-2">
      <label>Ngày biên bản bàn giao *
        <DateInput v-model="date" />
      </label>
      <div>
        <FileUploadField
v-model="minutes" doctype="IMM Placed Equipment Agreement" fieldname="handover_minutes"
          :docname="props.agreement" label="Tệp biên bản bàn giao *" />
      </div>
    </div>
    <table class="data-table mt-3">
      <thead><tr><th>Thiết bị</th><th class="num">Giá trị ghi nhận (VND) *</th></tr></thead>
      <tbody>
        <tr v-for="l in props.lines" :key="l.asset">
          <td>{{ l.asset_name || l.asset }}<span class="block text-xs text-slate-400">{{ l.asset }}</span></td>
          <td class="num">
            <CurrencyInput v-model="values[l.asset]" :aria-label="`Giá trị chuyển giao ${l.asset_name || l.asset}`" />
          </td>
        </tr>
      </tbody>
    </table>
    <p class="mt-2 text-xs text-slate-500">
      Sau chuyển giao, thiết bị thành tài sản của bệnh viện: nguyên giá = giá trị ghi nhận, khấu hao tính từ ngày biên bản.
    </p>
    <label class="mt-3 flex items-start gap-2 text-sm">
      <input v-model="confirmed" type="checkbox" class="mt-0.5" />
      <span>Kế toán đã kiểm tra biên bản và xác nhận giá trị ghi nhận tài sản.</span>
    </label>
    <template #footer>
      <button class="btn-ghost text-sm" @click="emit('close')">Huỷ</button>
      <button class="btn-primary text-sm" :disabled="!ready || props.busy" @click="submit">
        {{ props.busy ? 'Đang xử lý…' : 'Xác nhận chuyển giao' }}
      </button>
    </template>
  </BaseModal>
</template>
