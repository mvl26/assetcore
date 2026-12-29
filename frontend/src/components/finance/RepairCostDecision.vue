<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Một yêu cầu duyệt chi: xem, và duyệt hoặc từ chối nếu máy chủ nói được phép.
import { ref } from 'vue'
import { useApi } from '@/composables/useApi'
import { decideRepairCost, type RepairCostRequest } from '@/api/finance'
import { formatCurrency, formatDateTime } from '@/utils/formatters'

const props = defineProps<{ request: RepairCostRequest; showRepair?: boolean }>()
const emit = defineEmits<{ decided: [] }>()

const api = useApi()
const note = ref('')
async function decide(approve: 0 | 1): Promise<void> {
  const ok = await api.run(() => decideRepairCost(props.request.name, approve, note.value), {
    successMessage: approve ? 'Đã duyệt chi' : 'Đã từ chối',
  })
  if (ok) emit('decided')
}
</script>

<template>
  <article>
    <div class="flex flex-wrap items-baseline justify-between gap-2">
      <p class="text-lg font-semibold">{{ formatCurrency(request.amount) }}</p>
      <span :class="['text-base font-semibold', request.status === 'Từ chối' ? 'text-danger-700' : request.status === 'Đã duyệt' ? 'text-success-700' : 'text-warning-700']">{{ request.status }}</span>
    </div>
    <p v-if="showRepair" class="text-base">
      <router-link :to="`/cm/work-orders/${request.repair}`" class="text-brand-600 underline">{{ request.asset_name }}, phiếu {{ request.repair }}</router-link>
    </p>
    <p class="whitespace-pre-wrap text-base">{{ request.reason }}</p>
    <p class="text-sm text-slate-600">{{ request.requested_by_name }} xin lúc {{ formatDateTime(request.creation) }}</p>
    <p v-if="request.decided_by_name" class="text-sm text-slate-600">{{ request.decided_by_name }} quyết định lúc {{ formatDateTime(request.decided_at) }}<template v-if="request.decision_note">: {{ request.decision_note }}</template></p>
    <a v-if="request.quotation" :href="request.quotation" target="_blank" rel="noopener" class="text-base text-brand-600 underline">Xem báo giá</a>
    <p v-if="request.over_my_limit" class="text-base text-slate-600">Vượt hạn mức của bạn, cần người có hạn mức cao hơn.</p>
    <form v-if="request.can_decide" class="mt-3 space-y-2" @submit.prevent="decide(1)">
      <label :for="`rc-${request.name}`" class="form-label">Ý kiến (bắt buộc khi từ chối)</label>
      <input :id="`rc-${request.name}`" v-model="note" type="text" class="form-input">
      <div class="flex flex-wrap gap-2">
        <button type="submit" class="btn-primary" :disabled="api.loading.value">Duyệt chi</button>
        <button type="button" class="btn-secondary" :disabled="!note.trim() || api.loading.value" @click="decide(0)">Từ chối</button>
      </div>
    </form>
  </article>
</template>
