<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-09) — Chọn hướng xử lý một dòng chênh lệch. Chỉ liệt kê hướng hợp lệ do
// server trả (`allowed_resolutions`, BR-05-E3-14). Lỗi chặn hiện TRONG hộp thoại.
import { computed, reactive, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import type { StocktakeLine } from '@/types/imm05'

const props = defineProps<{ line: StocktakeLine; busy?: boolean; error?: string | null }>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', resolution: string, note: string, payload: Record<string, unknown>): void
}>()

/** Hướng xử lý bắt buộc ghi chú giải trình (khớp BE `_NOTE_REQUIRED`). */
const NOTE_REQUIRED = ['Cập nhật tình trạng', 'Tài sản của bên khác', 'Tìm thấy sau']
const HINT: Record<string, string> = {
  'Cập nhật vị trí': 'Hệ thống lập phiếu điều chuyển nội bộ đến khoa thực tế, chờ duyệt.',
  'Cập nhật tình trạng': 'Đổi trạng thái thiết bị theo tình trạng thực tế (Tốt hoặc cần sửa ⇒ Đang hoạt động; Hỏng, không sử dụng, chờ thanh lý ⇒ Ngừng sử dụng), có ghi vết. Đưa vào sửa chữa vẫn lập phiếu sửa chữa riêng; ghi rõ lý do.',
  'Ghi tăng tài sản': 'Tạo hồ sơ thiết bị (nháp) với nguồn «Phát hiện thừa khi kiểm kê»; kế toán duyệt sau.',
  'Tài sản của bên khác': 'Thiết bị đặt, mượn, thuê của bên thứ ba — không ghi tăng sổ.',
  'Lập hồ sơ thiếu mất': 'Tạo hồ sơ tài sản bị mất để điều tra, trình cấp có thẩm quyền.',
  'Tìm thấy sau': 'Hội đồng xác nhận thiết bị đã được tìm thấy; ghi rõ nơi tìm thấy.',
}

const resolution = ref(props.line.allowed_resolutions?.[0] ?? '')
const note = ref('')
const extra = reactive({ asset_name: props.line.surplus_description || '', asset_category: '', placed_agreement: '' })

const needsNote = computed(() => NOTE_REQUIRED.includes(resolution.value))
const isRecordAsset = computed(() => resolution.value === 'Ghi tăng tài sản')
const ready = computed(() => !!resolution.value
  && (!needsNote.value || !!note.value.trim())
  && (!isRecordAsset.value || (!!extra.asset_name.trim() && !!extra.asset_category)))

function submit(): void {
  const payload: Record<string, unknown> = {}
  if (isRecordAsset.value) {
    payload.asset_name = extra.asset_name.trim()
    payload.asset_category = extra.asset_category
  }
  if (resolution.value === 'Tài sản của bên khác' && extra.placed_agreement.trim()) {
    payload.placed_agreement = extra.placed_agreement.trim()
  }
  emit('confirm', resolution.value, note.value.trim(), payload)
}
</script>

<template>
  <BaseModal title="Xử lý chênh lệch kiểm kê" size="md" :error="props.error" @close="emit('close')">
    <p class="mb-2 text-sm">
      <span class="font-medium">{{ line.asset_name || line.surplus_description || 'Thiết bị không có trong sổ' }}</span>
      <span class="text-slate-500"> — chênh lệch «{{ line.discrepancy_type }}»</span>
    </p>
    <fieldset class="mb-2">
      <legend class="text-sm font-medium">Hướng xử lý *</legend>
      <label v-for="r in line.allowed_resolutions" :key="r" class="mt-1 flex items-start gap-2 text-sm">
        <input v-model="resolution" type="radio" name="stk-resolution" :value="r" class="mt-1" />
        <span>{{ r }}<span class="block text-xs text-slate-500">{{ HINT[r] }}</span></span>
      </label>
    </fieldset>
    <template v-if="isRecordAsset">
      <label class="mb-2 block text-sm">Tên thiết bị *
        <input v-model="extra.asset_name" aria-label="Tên thiết bị ghi tăng" class="form-input w-full" />
      </label>
      <div class="mb-2 text-sm">Nhóm thiết bị *
        <SmartSelect id="stk-resolve-category" v-model="extra.asset_category" doctype="AC Asset Category" />
      </div>
    </template>
    <label v-if="resolution === 'Tài sản của bên khác'" class="mb-2 block text-sm">Số hợp đồng đặt, mượn (nếu có)
      <input v-model="extra.placed_agreement" aria-label="Mã hợp đồng đặt, mượn" class="form-input w-full" />
    </label>
    <label class="block text-sm" for="stk-resolve-note">Ghi chú giải trình<span v-if="needsNote"> *</span>
      <textarea id="stk-resolve-note" v-model="note" rows="2" class="form-input w-full" />
    </label>
    <template #footer>
      <button class="btn-ghost text-sm" @click="emit('close')">Huỷ</button>
      <button class="btn-primary text-sm" :disabled="busy || !ready" @click="submit">Xác nhận</button>
    </template>
  </BaseModal>
</template>
