<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Dải nhắc còn báo hỏng nằm trong máy chưa gửi được. Không có gì chờ thì không hiện.
import { onMounted } from 'vue'
import { useNotify } from '@/composables/useNotify'
import { useOfflineReports } from '@/composables/useOfflineReports'
import { formatDateTime } from '@/utils/formatters'

const notify = useNotify()
const { pending, sending, lastSent, flush, discard, start } = useOfflineReports()
onMounted(start)

async function drop(id: string, label: string): Promise<void> {
  const ok = await notify.confirm({
    title: 'Bỏ báo hỏng này?', body: `Báo hỏng ${label} chưa gửi đi. Bỏ rồi không lấy lại được.`,
    confirmText: 'Bỏ báo hỏng', cancelText: 'Giữ lại', tone: 'error',
  })
  if (ok) await discard(id)
}
</script>

<template>
  <section v-if="pending.length" class="border-b border-warning-700 bg-warning-50 px-4 py-3 text-base text-slate-900" role="status" data-testid="offline-reports">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="font-semibold">Còn {{ pending.length }} báo hỏng chưa gửi được</p>
      <button type="button" class="btn-secondary" :disabled="sending" @click="flush">{{ sending ? 'Đang gửi…' : 'Gửi ngay' }}</button>
    </div>
    <ul class="mt-1">
      <li v-for="r in pending" :key="r.id" class="flex flex-wrap items-center gap-x-3">
        <span>{{ r.label }}, {{ formatDateTime(new Date(r.createdAt).toISOString()) }}{{ r.created ? `, đã có số ${r.created}, còn ${r.photos.length} ảnh` : '' }}</span>
        <span v-if="r.error" class="text-danger-700">{{ r.error }}</span>
        <button type="button" class="min-h-[44px] underline" :aria-label="`Bỏ báo hỏng ${r.label}`" @click="drop(r.id, r.label)">Bỏ</button>
      </li>
    </ul>
  </section>
  <p v-else-if="lastSent.length" class="flex items-center justify-between bg-success-50 px-4 py-2 text-base text-success-700" role="status">
    Đã gửi báo hỏng lưu lúc mất mạng: {{ lastSent.join(', ') }}
    <button type="button" class="min-h-[44px] underline" @click="lastSent = []">Đóng</button>
  </p>
</template>
