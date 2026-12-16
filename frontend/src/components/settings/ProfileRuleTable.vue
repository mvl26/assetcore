<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Bảng con sửa được của «Hồ sơ bệnh viện» (ngày lễ, hạn nộp báo cáo, phân cấp thẩm quyền).
// Presentational: nhận cột + dòng qua props, phát `update:rows`; không tự gọi API.
// Lựa chọn Select đọc từ BE (`options`), không chép cứng ở FE.
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import { formatDate } from '@/utils/formatters'
import type { ProfileTableRow } from '@/types/hospitalProfile'

export interface RuleColumn {
  key: string
  label: string
  type: 'text' | 'number' | 'date' | 'select' | 'check' | 'currency' | 'file' | 'readonly-date'
  options?: string[]
  required?: boolean
}

const props = defineProps<{
  columns: RuleColumn[]
  rows: ProfileTableRow[]
  editable: boolean
  emptyText: string
  addLabel: string
}>()
const emit = defineEmits<{ (e: 'update:rows', v: ProfileTableRow[]): void }>()

function setCell(i: number, key: string, value: unknown): void {
  const next = props.rows.map((r, idx) => (idx === i ? { ...r, [key]: value as never } : r))
  emit('update:rows', next)
}
function addRow(): void {
  const blank: ProfileTableRow = {}
  for (const c of props.columns) {
    if (c.type === 'check') blank[c.key] = 1
    else if (c.type === 'select') blank[c.key] = c.options?.[0] ?? ''
  }
  emit('update:rows', [...props.rows, blank])
}
function removeRow(i: number): void {
  emit('update:rows', props.rows.filter((_r, idx) => idx !== i))
}
function text(v: unknown): string {
  return v === null || v === undefined ? '' : String(v)
}
</script>

<template>
  <div>
    <p v-if="!rows.length" class="rounded border border-dashed border-slate-200 p-3 text-sm text-slate-500">{{ emptyText }}</p>
    <div v-else class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th v-for="c in columns" :key="c.key">{{ c.label }}</th>
            <th v-if="editable"><span class="sr-only">Thao tác</span></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in rows" :key="r.name || `new-${i}`">
            <td v-for="c in columns" :key="c.key">
              <template v-if="c.type === 'file'">
                <a v-if="r[c.key]" :href="text(r[c.key])" target="_blank" rel="noopener" class="text-emerald-700 underline">Xem tệp</a>
                <span v-else class="text-slate-400">—</span>
              </template>
              <template v-else-if="c.type === 'readonly-date'">{{ r[c.key] ? formatDate(text(r[c.key])) : '—' }}</template>
              <template v-else-if="!editable">
                <span v-if="c.type === 'check'">{{ Number(r[c.key]) ? 'Có' : 'Không' }}</span>
                <span v-else-if="c.type === 'date'">{{ r[c.key] ? formatDate(text(r[c.key])) : '—' }}</span>
                <span v-else-if="c.type === 'currency'">{{ r[c.key] != null && r[c.key] !== '' ? Number(r[c.key]).toLocaleString('vi-VN') : '—' }}</span>
                <span v-else>{{ text(r[c.key]) || '—' }}</span>
              </template>
              <select v-else-if="c.type === 'select'" :value="text(r[c.key])" class="form-input w-full" :aria-label="c.label"
                      @change="setCell(i, c.key, ($event.target as HTMLSelectElement).value)">
                <option v-for="o in c.options || []" :key="o" :value="o">{{ o }}</option>
              </select>
              <input v-else-if="c.type === 'check'" type="checkbox" :checked="!!Number(r[c.key])" :aria-label="c.label"
                     @change="setCell(i, c.key, ($event.target as HTMLInputElement).checked ? 1 : 0)" />
              <DateInput v-else-if="c.type === 'date'" :model-value="text(r[c.key])" :required="c.required"
                         @update:model-value="setCell(i, c.key, $event || null)" />
              <CurrencyInput v-else-if="c.type === 'currency'" :model-value="r[c.key] == null || r[c.key] === '' ? null : Number(r[c.key])"
                             :aria-label="c.label" @update:model-value="setCell(i, c.key, $event)" />
              <input v-else-if="c.type === 'number'" type="number" :value="text(r[c.key])" class="form-input w-24" :aria-label="c.label"
                     :required="c.required" @input="setCell(i, c.key, ($event.target as HTMLInputElement).value === '' ? null : Number(($event.target as HTMLInputElement).value))" />
              <input v-else :value="text(r[c.key])" class="form-input w-full" :aria-label="c.label" :required="c.required"
                     @input="setCell(i, c.key, ($event.target as HTMLInputElement).value)" />
            </td>
            <td v-if="editable">
              <button type="button" class="btn-ghost text-xs" :aria-label="`Xoá dòng ${i + 1}`" @click="removeRow(i)">Xoá</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <button v-if="editable" type="button" class="btn-ghost mt-2 text-sm" @click="addRow">+ {{ addLabel }}</button>
  </div>
</template>
