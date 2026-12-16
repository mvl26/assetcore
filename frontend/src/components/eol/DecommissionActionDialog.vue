<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 P1-E4 — hộp thoại nhập trường của 1 bước workflow xử lý tài sản.
//
// Presentational: dựng ô nhập 100% từ `field_meta` BE trả (nhãn VI, kiểu, options) —
// KHÔNG chép schema DocType sang FE. Attach ⇒ FileUploadField (không gõ đường dẫn,
// GATE-9); Date ⇒ DateInput (dd/mm/yyyy); người ⇒ ApproverSelect context="user".
// BE là nơi kiểm tra cuối (thiếu trường ⇒ lỗi hiện inline, hộp thoại không đóng).
import { reactive, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import type { DecommissionAction, DecommissionFieldMeta } from '@/api/imm14'

const props = defineProps<{
  action: DecommissionAction
  fieldMeta: Record<string, DecommissionFieldMeta>
  docname: string
  /** Giá trị hiện có của hồ sơ — điền sẵn. */
  current: Record<string, unknown>
  busy?: boolean
  error?: string | null
}>()

const emit = defineEmits<{
  close: []
  submit: [values: Record<string, unknown>]
}>()

const values = reactive<Record<string, unknown>>({})

const NUMERIC = new Set(['Currency', 'Float', 'Int', 'Percent'])
const TEXTAREA = new Set(['Small Text', 'Text', 'Long Text', 'Text Editor'])
const USER_FIELDS = new Set(['responsible'])

function fields(): string[] {
  return props.action.required_fields.filter((f) => props.fieldMeta[f])
}

function reset(): void {
  for (const k of Object.keys(values)) delete values[k]
  for (const f of fields()) {
    const cur = props.current[f]
    const t = props.fieldMeta[f].fieldtype
    values[f] = t === 'Check' ? Boolean(cur) : (cur ?? '')
  }
}
watch(() => props.action.action, reset, { immediate: true })

function kind(f: string): string {
  const t = props.fieldMeta[f].fieldtype
  if (USER_FIELDS.has(f)) return 'user'
  if (t === 'Attach' || t === 'Attach Image') return 'file'
  if (t === 'Date') return 'date'
  if (t === 'Check') return 'check'
  if (t === 'Select') return 'select'
  if (NUMERIC.has(t)) return 'number'
  if (TEXTAREA.has(t)) return 'textarea'
  return 'text'
}

function str(f: string): string {
  const v = values[f]
  return v === null || v === undefined ? '' : String(v)
}

function selectOptions(f: string): string[] {
  const o = props.fieldMeta[f].options
  return Array.isArray(o) ? o : []
}

function onSubmit(): void {
  const out: Record<string, unknown> = {}
  for (const f of fields()) {
    const v = values[f]
    if (kind(f) === 'check') out[f] = v ? 1 : 0
    else if (kind(f) === 'number') out[f] = v === '' || v === null ? null : Number(v)
    else out[f] = v
  }
  emit('submit', out)
}
</script>

<template>
  <BaseModal :title="action.label" size="lg" :error="error" @close="emit('close')">
    <form class="space-y-4" data-testid="decom-action-form" @submit.prevent="onSubmit">
      <p v-if="!fields().length" class="text-sm text-slate-500">
        Bước này không cần nhập thêm thông tin. Bấm xác nhận để tiếp tục.
      </p>
      <div v-for="f in fields()" :key="f" class="flex flex-col gap-1">
        <template v-if="kind(f) === 'file'">
          <FileUploadField
            :model-value="str(f)"
            @update:model-value="(v: string) => (values[f] = v)"
            doctype="Asset Decommission"
            :fieldname="f"
            :docname="docname"
            :label="fieldMeta[f].label"
          />
        </template>
        <template v-else-if="kind(f) === 'check'">
          <label class="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              :id="`decom-f-${f}`"
              v-model="values[f]"
              type="checkbox"
              class="rounded border-slate-300 focus-visible:ring-2 focus-visible:ring-emerald-500"
            />
            {{ fieldMeta[f].label }}
          </label>
        </template>
        <template v-else>
          <label :for="`decom-f-${f}`" class="text-sm text-slate-600">{{ fieldMeta[f].label }}</label>
          <ApproverSelect
            v-if="kind(f) === 'user'"
            :id="`decom-f-${f}`"
            :model-value="str(f)"
            context="user"
            @update:model-value="(v: string) => (values[f] = v)"
          />
          <DateInput
            v-else-if="kind(f) === 'date'"
            :id="`decom-f-${f}`"
            :model-value="str(f)"
            @update:model-value="(v: string) => (values[f] = v)"
          />
          <select
            v-else-if="kind(f) === 'select'"
            :id="`decom-f-${f}`"
            v-model="values[f]"
            class="form-input w-full"
          >
            <option value="">— Chọn —</option>
            <option v-for="o in selectOptions(f)" :key="o" :value="o">{{ o }}</option>
          </select>
          <input
            v-else-if="kind(f) === 'number'"
            :id="`decom-f-${f}`"
            v-model="values[f]"
            type="number"
            min="0"
            step="any"
            class="form-input w-full"
          />
          <textarea
            v-else-if="kind(f) === 'textarea'"
            :id="`decom-f-${f}`"
            :value="str(f)"
            rows="3"
            @input="values[f] = ($event.target as HTMLTextAreaElement).value"
            class="form-input w-full"
          />
          <input
            v-else
            :id="`decom-f-${f}`"
            v-model="values[f]"
            type="text"
            class="form-input w-full"
          />
        </template>
      </div>
    </form>
    <template #footer>
      <button type="button" class="btn-secondary text-sm" @click="emit('close')">Huỷ</button>
      <button
        type="button"
        class="btn-primary text-sm focus-visible:ring-2 focus-visible:ring-emerald-500"
        data-testid="decom-action-submit"
        :disabled="busy"
        @click="onSubmit"
      >{{ action.label }}</button>
    </template>
  </BaseModal>
</template>
