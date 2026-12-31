<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Nút quét tem máy lớn ngay trong luồng báo hỏng; đọc được mã thì trả mã, không rời màn.
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { useQrCameraScanner } from '@/composables/useQrCameraScanner'
import { extractAssetToken } from '@/utils/qrToken'

defineProps<{ busy: boolean }>()
const emit = defineEmits<{ token: [string] }>()

const video = ref<HTMLVideoElement | null>(null)
const wrongCode = ref(false)
const scanner = useQrCameraScanner({ onDetect })
const supported = scanner.isSupported()

function onDetect(raw: string): void {
  const token = extractAssetToken(raw)
  wrongCode.value = !token
  if (token) emit('token', token)
}
async function toggle(): Promise<void> {
  if (scanner.active.value) return scanner.stop()
  wrongCode.value = false
  await nextTick()
  if (video.value) await scanner.start(video.value)
}
onBeforeUnmount(() => scanner.stop())

const ERROR_TEXT: Record<string, string> = {
  denied: 'Điện thoại chưa cho phép dùng máy ảnh. Cho phép trong cài đặt trình duyệt, hoặc tìm máy theo tên bên dưới.',
  notfound: 'Không thấy máy ảnh trên thiết bị này. Tìm máy theo tên bên dưới.',
}
</script>

<template>
  <div>
    <video
      v-show="scanner.active.value"
      ref="video"
      class="mb-3 aspect-square w-full rounded-card bg-slate-900 object-cover"
      aria-label="Khung máy ảnh để quét tem máy"
      muted
      playsinline
    />
    <button v-if="supported" type="button" class="scan" :disabled="busy || scanner.starting.value" @click="toggle">
      <svg aria-hidden="true" class="h-9 w-9" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" d="M4 8V5a1 1 0 011-1h3m8 0h3a1 1 0 011 1v3m0 8v3a1 1 0 01-1 1h-3m-8 0H5a1 1 0 01-1-1v-3m3-4h10" />
      </svg>
      <span>{{ busy ? 'Đang tìm máy…' : scanner.starting.value ? 'Đang mở máy ảnh…' : scanner.active.value ? 'Dừng quét' : 'Quét tem trên máy' }}</span>
    </button>
    <p v-if="scanner.active.value" class="mt-2 text-center text-base text-slate-600">Đưa mã trên tem vào giữa khung.</p>
    <p v-if="wrongCode" role="alert" class="mt-2 text-base text-danger-500">Mã này không phải tem thiết bị. Bấm quét lại.</p>
    <p v-if="!supported || scanner.error.value" role="alert" class="mt-2 text-base text-slate-700">
      {{ ERROR_TEXT[scanner.error.value] ?? 'Trình duyệt này không mở được máy ảnh. Tìm máy theo tên bên dưới.' }}
    </p>
  </div>
</template>

<style scoped>
.scan {
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.5rem;
  width: 100%; min-height: 132px; font-size: 1.25rem; font-weight: 600;
  color: #ffffff; background: var(--color-primary); border-radius: var(--radius-card);
}
.scan:hover { background: #095c53; }
.scan:focus-visible { outline: none; box-shadow: 0 0 0 3px #ffffff, 0 0 0 6px var(--color-primary); }
.scan:disabled { opacity: 0.6; }
</style>
