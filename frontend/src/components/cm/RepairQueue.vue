<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Hàng việc bên trái phiếu sửa: chuyển sang phiếu khác không cần quay về danh sách.
import { onMounted } from 'vue'
import { useRepairQueue, type QueueScope } from '@/composables/useRepairQueue'
import { cmStatusLabel, priorityLabel } from '@/constants/labels'

defineProps<{ currentId: string }>()
const emit = defineEmits<{ open: [string] }>()

const { items, total, scope, loading, error, load } = useRepairQueue()
const SCOPES: { key: QueueScope; label: string }[] = [
  { key: 'mine', label: 'Của tôi' },
  { key: 'all', label: 'Đang mở' },
]

onMounted(() => { void load('mine', true) })
defineExpose({ reload: () => load() })
</script>

<template>
  <section aria-labelledby="repair-queue-title" data-testid="repair-queue">
    <div class="flex items-center justify-between gap-2">
      <h2 id="repair-queue-title" class="text-lg font-semibold text-slate-900">Việc sửa chữa</h2>
      <span v-if="total" class="text-sm text-slate-500">{{ total }} phiếu</span>
    </div>
    <div class="mt-2 grid grid-cols-2 rounded-card border border-slate-400 overflow-hidden" role="group" aria-label="Lọc phiếu">
      <button
        v-for="s in SCOPES"
        :key="s.key"
        type="button"
        class="min-h-[44px] text-sm font-medium"
        :class="scope === s.key ? 'bg-slate-700 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'"
        :aria-pressed="scope === s.key"
        @click="load(s.key)"
      >
        {{ s.label }}
      </button>
    </div>

    <p v-if="error" role="alert" class="mt-3 text-sm text-danger-700">
      {{ error }}
      <button type="button" class="block mt-1 underline min-h-[44px]" @click="load()">Tải lại</button>
    </p>
    <p v-else-if="loading && !items.length" class="mt-3 text-sm text-slate-500">Đang tải…</p>
    <p v-else-if="!items.length" class="mt-3 text-sm text-slate-500">
      {{ scope === 'mine' ? 'Bạn không có phiếu sửa nào đang mở.' : 'Không có phiếu sửa nào đang mở.' }}
    </p>
    <ul v-else class="mt-3 space-y-2">
      <li v-for="w in items" :key="w.name">
        <button
          type="button"
          class="w-full rounded-card border p-3 text-left"
          :class="w.name === currentId ? 'border-brand-600 bg-brand-50' : 'border-slate-200 bg-white hover:border-slate-400'"
          :aria-current="w.name === currentId ? 'page' : undefined"
          @click="w.name !== currentId && emit('open', w.name)"
        >
          <span class="block text-base font-semibold leading-snug text-slate-900">{{ w.asset_name || w.asset_ref }}</span>
          <span v-if="w.department_name" class="block text-sm text-slate-600">{{ w.department_name }}</span>
          <span class="block mt-1 text-sm text-slate-600">{{ cmStatusLabel(w.status) }} · {{ priorityLabel(w.priority) }}</span>
          <span v-if="w.is_sla_breached ?? w.sla_breached" class="block mt-1 text-sm font-semibold text-danger-500">Quá hạn cam kết</span>
        </button>
      </li>
    </ul>
  </section>
</template>
