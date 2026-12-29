<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Duyệt chi trên phiếu sửa (G6-15). Bệnh viện chưa khai hạn mức ⇒ khối này không hiện.
import { reactive, ref, watch } from 'vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import RepairCostDecision from '@/components/finance/RepairCostDecision.vue'
import { getRepairCostStatus, requestRepairCost, type RepairCostStatus } from '@/api/finance'
import { useApi } from '@/composables/useApi'
import { formatCurrency } from '@/utils/formatters'

const props = defineProps<{ repair: string; version?: unknown }>()
const api = useApi()
const state = ref<RepairCostStatus | null>(null)
const asking = ref(false)
const form = reactive({ amount: null as number | null, reason: '', quotation: '' })

async function load(): Promise<void> {
  const mine = props.repair
  try {
    const got = await getRepairCostStatus(mine)
    if (mine === props.repair) state.value = got
  } catch {
    // Khối phụ: không tải được thì ẩn; máy chủ vẫn chặn đóng phiếu nếu chưa được duyệt.
    state.value = null
  }
}
watch(() => [props.repair, props.version], load, { immediate: true })

function ask(): void {
  asking.value = true
  form.amount = state.value?.cost || null
}
async function send(): Promise<void> {
  const ok = await api.run(() => requestRepairCost(props.repair, form.amount ?? 0, form.reason, form.quotation), { successMessage: 'Đã gửi xin duyệt chi' })
  if (!ok) return
  asking.value = false
  form.reason = ''
  form.quotation = ''
  await load()
}
</script>

<template>
  <section v-if="state?.enabled" class="card" aria-labelledby="repair-cost-title" data-testid="repair-cost-panel">
    <h2 id="repair-cost-title" class="panel-title mb-3 text-lg font-semibold">Duyệt chi</h2>
    <p class="text-base">Bệnh viện phải trả: <b>{{ formatCurrency(state.cost) }}</b></p>
    <p v-if="state.approved_amount" class="text-base">Đã được duyệt tới {{ formatCurrency(state.approved_amount) }}</p>
    <p v-if="state.needs_approval" class="mt-2 rounded-card bg-warning-50 p-3 text-base text-warning-700">Vượt mức bạn tự quyết. Phải được duyệt chi trước khi hoàn thành phiếu.</p>

    <div v-if="state.requests.length" class="mt-3 divide-y divide-slate-200">
      <RepairCostDecision v-for="r in state.requests" :key="r.name" class="py-3" :request="r" @decided="load" />
    </div>

    <button v-if="state.can_request && !asking" type="button" class="btn-secondary mt-3" @click="ask">Xin duyệt chi</button>
    <form v-if="asking" class="mt-3 space-y-3" @submit.prevent="send">
      <div><label for="rcp-amount" class="form-label">Số tiền</label><CurrencyInput id="rcp-amount" class="form-input w-full" v-model="form.amount" /></div>
      <div><label for="rcp-reason" class="form-label">Chi cho việc gì</label><textarea id="rcp-reason" v-model="form.reason" rows="2" class="form-textarea" /></div>
      <FileUploadField v-model="form.quotation" doctype="IMM Repair Cost Approval" fieldname="quotation" label="Báo giá" />
      <div class="flex gap-2">
        <button type="submit" class="btn-primary" :disabled="!form.amount || !form.reason.trim() || api.loading.value">Gửi xin duyệt</button>
        <button type="button" class="btn-secondary" @click="asking = false">Bỏ</button>
      </div>
    </form>
  </section>
</template>
