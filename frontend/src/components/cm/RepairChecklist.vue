<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Kiểm tra sau sửa: cùng một danh mục cho lúc đang đo (nhập được) và lúc xem lại.
import type { RepairChecklistRow } from '@/api/imm09'
import type { ChecklistPatch } from '@/composables/useRepairForm'
import { repairTestCategoryLabel, resultLabel } from '@/constants/labels'

const props = defineProps<{
  rows: RepairChecklistRow[]
  editable: boolean
  /** Mục máy chủ báo còn thiếu ảnh bằng chứng (NĐ98) */
  missingPhotoIdxs: number[]
  uploadingIdx: number | null
  photoErrors: Record<number, string>
}>()
const emit = defineEmits<{ update: [number, ChecklistPatch]; photo: [number, File] }>()

const RESULTS = ['Pass', 'Fail', 'N/A'] as const
const ACTIVE: Record<string, string> = {
  Pass: 'bg-success-500 text-white',
  Fail: 'bg-danger-500 text-white',
  'N/A': 'bg-slate-600 text-white',
}
const TEXT: Record<string, string> = { Pass: 'text-success-500', Fail: 'text-danger-500', 'N/A': 'text-slate-600' }

function isMissingPhoto(idx: number): boolean { return props.missingPhotoIdxs.includes(Number(idx)) }
function valueOf(e: Event): string { return (e.target as HTMLInputElement).value }
function onFile(idx: number, e: Event): void {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('photo', idx, file)
  input.value = '' // chọn lại đúng tệp vừa lỗi vẫn kích hoạt sự kiện
}
</script>

<template>
  <ul class="divide-y divide-slate-200" data-testid="repair-checklist">
    <li v-for="item in rows" :id="`repair-check-${item.idx}`" :key="item.idx" tabindex="-1" class="py-3 first:pt-0 last:pb-0">
      <div class="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div class="min-w-0 flex-1 basis-60">
          <p class="text-base text-slate-900">{{ item.test_description }}</p>
          <p class="text-sm text-slate-500">
            {{ repairTestCategoryLabel(item.test_category) }}<template v-if="item.expected_value"> · Yêu cầu: {{ item.expected_value }}</template>
          </p>
        </div>
        <div v-if="editable" class="flex rounded-card border border-slate-400 overflow-hidden" role="group" :aria-label="`Kết quả: ${item.test_description}`">
          <button
            v-for="r in RESULTS"
            :key="r"
            type="button"
            class="min-h-[44px] px-3 text-sm font-medium border-l border-slate-300 first:border-l-0"
            :class="item.result === r ? ACTIVE[r] : 'bg-white text-slate-700 hover:bg-slate-50'"
            :aria-pressed="item.result === r"
            @click="emit('update', item.idx, { result: r })"
          >
            {{ resultLabel(r) }}
          </button>
        </div>
        <span v-else class="text-sm font-semibold" :class="item.result ? TEXT[item.result] : 'text-slate-500'">
          {{ item.result ? resultLabel(item.result) : 'Chưa kiểm tra' }}
        </span>
      </div>

      <div v-if="editable" class="mt-2 flex flex-wrap items-center gap-2">
        <input
          type="text"
          class="form-input w-40 flex-none text-sm"
          placeholder="Số đo"
          :aria-label="`Số đo: ${item.test_description}`"
          :value="item.measured_value ?? ''"
          @change="emit('update', item.idx, { measured_value: valueOf($event) })"
        >
        <input
          type="text"
          class="form-input flex-1 basis-40 w-auto text-sm"
          placeholder="Ghi chú"
          :aria-label="`Ghi chú: ${item.test_description}`"
          :value="item.notes ?? ''"
          @change="emit('update', item.idx, { notes: valueOf($event) })"
        >
        <label v-if="!item.photo" class="photo-btn">
          {{ uploadingIdx === item.idx ? 'Đang tải ảnh…' : 'Thêm ảnh' }}
          <input
            type="file"
            accept="image/*"
            class="sr-only"
            :aria-label="`Thêm ảnh: ${item.test_description}`"
            :disabled="uploadingIdx !== null"
            @change="onFile(item.idx, $event)"
          >
        </label>
      </div>
      <p v-else-if="item.measured_value || item.notes" class="mt-1 text-sm text-slate-600">
        <template v-if="item.measured_value">Số đo: {{ item.measured_value }}. </template>{{ item.notes }}
      </p>

      <p v-if="photoErrors[item.idx]" role="alert" class="mt-1 text-sm text-danger-500">{{ photoErrors[item.idx] }}</p>
      <span
        v-if="isMissingPhoto(item.idx)"
        data-testid="cm-evidence-missing-chip"
        class="mt-2 inline-block rounded bg-warning-50 px-2 py-0.5 text-sm font-medium text-warning-700"
      >
        Chưa có ảnh bằng chứng
      </span>
      <a
        v-if="item.photo"
        :href="item.photo"
        target="_blank"
        rel="noopener"
        class="mt-2 inline-block rounded-card border border-slate-200 overflow-hidden"
        :aria-label="`Xem ảnh: ${item.test_description}`"
      >
        <img :src="item.photo" :alt="`Ảnh bằng chứng: ${item.test_description}`" class="h-20 w-20 object-cover" loading="lazy">
      </a>
    </li>
  </ul>
</template>

<style scoped>
.photo-btn {
  position: relative; /* giữ ô chọn tệp ẩn trong nhãn, không kéo dài trang */
  display: inline-flex; align-items: center; min-height: 44px; padding: 0 0.9rem; cursor: pointer;
  font-size: 0.9375rem; font-weight: 500; color: var(--color-primary);
  border: 1px solid var(--color-primary); border-radius: var(--radius-btn);
}
.photo-btn:hover { background: var(--ac-color-info-50); }
.photo-btn:focus-within { box-shadow: 0 0 0 3px rgba(11, 116, 104, 0.35); }
</style>
