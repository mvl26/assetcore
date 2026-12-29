<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Ghi chẩn đoán ngay trên phiếu sửa: nguyên nhân, mô tả, có cần phụ tùng, có phải
// sửa chữa lớn hay không.
import { MIN_DIAGNOSIS_LENGTH } from '@/composables/useRepairForm'
import { ROOT_CAUSE_OPTIONS } from '@/constants/labels'

const rootCause = defineModel<string>('rootCause', { required: true })
const diagnosis = defineModel<string>('diagnosis', { required: true })
const needsParts = defineModel<boolean>('needsParts', { required: true })
const majorRepair = defineModel<boolean>('majorRepair', { required: true })
</script>

<template>
  <div class="space-y-5" data-testid="repair-diagnosis-form">
    <fieldset id="repair-root-cause" tabindex="-1">
      <legend class="form-label">Nguyên nhân hỏng</legend>
      <div class="flex flex-wrap gap-2">
        <button
          v-for="o in ROOT_CAUSE_OPTIONS"
          :key="o.value"
          type="button"
          class="min-h-[44px] rounded-card border px-4 text-base"
          :class="rootCause === o.value ? 'border-brand-600 bg-brand-50 font-semibold text-brand-700' : 'border-slate-400 bg-white text-slate-700 hover:bg-slate-50'"
          :aria-pressed="rootCause === o.value"
          @click="rootCause = o.value"
        >
          {{ o.label }}
        </button>
      </div>
    </fieldset>
    <div>
      <label for="repair-diagnosis" class="form-label">Đã tìm ra gì</label>
      <textarea
        id="repair-diagnosis"
        v-model="diagnosis"
        rows="4"
        class="form-textarea"
        placeholder="Bộ phận hỏng, dấu hiệu quan sát được, đã thử những gì"
        aria-describedby="repair-diagnosis-hint"
      />
      <p id="repair-diagnosis-hint" class="mt-1 text-sm text-slate-500">
        Ít nhất {{ MIN_DIAGNOSIS_LENGTH }} ký tự, hiện có {{ diagnosis.trim().length }}.
      </p>
    </div>
    <label class="flex items-start gap-3 py-1 text-base text-slate-800">
      <input v-model="needsParts" type="checkbox" class="mt-1 h-5 w-5 rounded border-slate-400 text-brand-600">
      <span>Phải chờ phụ tùng
        <span class="block text-sm text-slate-500">Phiếu chuyển sang chờ vật tư, đồng hồ cam kết tạm dừng.</span></span>
    </label>
    <label class="flex items-start gap-3 py-1 text-base text-slate-800">
      <input v-model="majorRepair" type="checkbox" class="mt-1 h-5 w-5 rounded border-slate-400 text-brand-600">
      <span>Sửa chữa lớn
        <span class="block text-sm text-slate-500">Thiết bị thuộc danh mục phải kiểm định sẽ bị khóa sử dụng tới khi kiểm định lại đạt.</span></span>
    </label>
  </div>
</template>
