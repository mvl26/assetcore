<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-11) — Xem / in biên bản kiểm kê (HTML server dựng theo mẫu của chế độ kế
// toán). Hiển thị trong iframe `sandbox` (không chạy script) — in bằng chính khung đó.
import { ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import type { StocktakeMinutes } from '@/types/imm05'

const props = defineProps<{ minutes: StocktakeMinutes; departmentLabel?: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()
const frame = ref<HTMLIFrameElement | null>(null)
const printError = ref<string | null>(null)

function print(): void {
  printError.value = null
  try {
    const win = frame.value?.contentWindow
    if (!win) throw new Error('no frame')
    win.print()
  } catch {
    printError.value = 'Trình duyệt chưa sẵn sàng để in biên bản — đợi biên bản hiện đủ rồi thử lại.'
  }
}
</script>

<template>
  <BaseModal :title="`Biên bản kiểm kê — ${departmentLabel || 'Toàn viện'}`" size="xl" :error="printError" @close="emit('close')">
    <p class="mb-2 text-xs text-slate-500">
      Mẫu {{ props.minutes.template.form_no || props.minutes.template.report_name }}
      <template v-if="props.minutes.template.version"> · phiên bản {{ props.minutes.template.version }}</template>
      · {{ props.minutes.row_count }} dòng. Thiết bị của bên thứ ba chỉ tính số lượng, không tính giá trị.
    </p>
    <iframe
      ref="frame" :srcdoc="props.minutes.html" sandbox="allow-same-origin allow-modals"
      title="Biên bản kiểm kê" class="h-[60vh] w-full rounded border border-slate-200 bg-white" />
    <template #footer>
      <button class="btn-ghost text-sm" @click="emit('close')">Đóng</button>
      <button class="btn-primary text-sm" @click="print">In biên bản</button>
    </template>
  </BaseModal>
</template>
