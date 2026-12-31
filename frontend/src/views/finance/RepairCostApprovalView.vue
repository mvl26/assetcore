<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Duyệt chi sửa chữa và hạn mức theo vai trò (IMM-09, G6-15).
import { computed, ref } from 'vue'
import BasePagination from '@/components/common/BasePagination.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import DateInput from '@/components/common/DateInput.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PageState from '@/components/common/PageState.vue'
import RepairCostDecision from '@/components/finance/RepairCostDecision.vue'
import { listApprovalLimits, listRepairCostRequests, saveApprovalLimit, type ApprovalLimit } from '@/api/finance'
import { useApi } from '@/composables/useApi'
import { useCapabilities } from '@/composables/useCapabilities'
import { useLoad } from '@/composables/useLoad'
import { approverRoleLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'

const api = useApi()
const { can } = useCapabilities()
const canLimit = computed(() => can('approval_limit.write'))
const STATUSES = ['Chờ duyệt', 'Đã duyệt', 'Từ chối'] as const
const status = ref<string>('Chờ duyệt')
const page = ref(1)
const { data, loading, error, reload } = useLoad(() => listRepairCostRequests(status.value, page.value))
const limits = useLoad(listApprovalLimits)

function pick(s: string): void { status.value = s; page.value = 1; void reload() }
function go(p: number): void { page.value = p; void reload() }

const form = ref<(Partial<ApprovalLimit> & { role: string; unlimited: number }) | null>(null)
function edit(l?: ApprovalLimit): void {
  form.value = l
    ? { ...l, effective_to: l.effective_to ?? '' }
    : { role: '', unlimited: 0, max_amount: undefined, legal_reference: '', effective_from: '', effective_to: '' }
}
async function save(): Promise<void> {
  const ok = await api.run(() => saveApprovalLimit({ ...form.value }), { successMessage: 'Đã lưu hạn mức' })
  if (!ok) return
  form.value = null
  await Promise.all([limits.reload(), reload()])
}
</script>

<template>
  <PageState :loading="loading && !data" :error="error" @retry="reload">
    <template #header><PageHeader title="Duyệt chi sửa chữa" subtitle="Phiếu sửa vượt mức tự quyết phải được duyệt trước khi hoàn thành." /></template>
    <template v-if="data">
      <p v-if="!data.enabled" class="card mb-4 text-base">Chưa khai hạn mức nào nên chưa phiếu sửa nào phải xin duyệt chi.</p>
      <div class="mb-4 flex flex-wrap gap-2" role="group" aria-label="Lọc theo trạng thái">
        <button v-for="s in STATUSES" :key="s" type="button" class="btn-secondary" :aria-pressed="status === s" @click="pick(s)">{{ s }}</button>
      </div>
      <p v-if="!data.items.length" class="card text-base">Không có yêu cầu nào {{ status.toLowerCase() }}.</p>
      <RepairCostDecision v-for="r in data.items" :key="r.name" class="card mb-3" :request="r" show-repair @decided="reload" />
      <BasePagination v-if="data.pagination.total_pages > 1" :pagination="data.pagination" @page-change="go" />

      <section class="card mt-6" aria-labelledby="limit-title">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 id="limit-title" class="text-lg font-semibold">Hạn mức theo vai trò</h2>
          <button v-if="canLimit && !form" type="button" class="btn-secondary" @click="edit()">Thêm hạn mức</button>
        </div>
        <p v-if="limits.error.value" role="alert" class="mt-2 text-base text-danger-700">{{ limits.error.value }}</p>
        <p v-else-if="!limits.data.value?.items.length" class="mt-2 text-base text-slate-600">{{ limits.loading.value ? 'Đang tải…' : 'Chưa có hạn mức.' }}</p>
        <ul v-else class="mt-2 divide-y divide-slate-200 text-base">
          <li v-for="l in limits.data.value.items" :key="l.name" class="flex flex-wrap items-center justify-between gap-3 py-2.5">
            <div>
              <p class="font-medium">{{ approverRoleLabel(l.role) }}</p>
              <p class="text-sm text-slate-600">Từ {{ formatDate(l.effective_from) }}{{ l.effective_to ? ` đến ${formatDate(l.effective_to)}` : '' }}, căn cứ {{ l.legal_reference }}</p>
            </div>
            <div class="flex items-center gap-3">
              <span class="font-semibold">{{ l.unlimited ? 'Không giới hạn' : `Tới ${formatCurrency(l.max_amount)}` }}</span>
              <button v-if="canLimit" type="button" class="btn-secondary" :aria-label="`Sửa hạn mức ${approverRoleLabel(l.role)}`" @click="edit(l)">Sửa</button>
            </div>
          </li>
        </ul>

        <form v-if="form" class="mt-4 grid gap-4 border-t border-slate-200 pt-4 sm:grid-cols-2" @submit.prevent="save">
          <div>
            <label for="al-role" class="form-label">Vai trò</label>
            <select id="al-role" v-model="form.role" class="form-select" required>
              <option value="" disabled>Chọn vai trò</option>
              <option v-for="r in limits.data.value?.roles ?? []" :key="r" :value="r">{{ approverRoleLabel(r) }}</option>
            </select>
          </div>
          <div>
            <label for="al-max" class="form-label">Được duyệt tới</label>
            <CurrencyInput id="al-max" class="form-input w-full" v-model="form.max_amount" :disabled="Boolean(form.unlimited)" />
            <label class="mt-2 flex items-center gap-2 text-base"><input v-model="form.unlimited" type="checkbox" :true-value="1" :false-value="0"> Không giới hạn</label>
          </div>
          <div class="sm:col-span-2"><label for="al-ref" class="form-label">Căn cứ (số quyết định, quy chế chi tiêu)</label><input id="al-ref" v-model="form.legal_reference" class="form-input" required></div>
          <div><label for="al-from" class="form-label">Hiệu lực từ</label><DateInput class="form-input w-full" id="al-from" v-model="form.effective_from" /></div>
          <div><label for="al-to" class="form-label">Hiệu lực đến</label><DateInput class="form-input w-full" id="al-to" v-model="form.effective_to" /></div>
          <div class="flex gap-2 sm:col-span-2">
            <button type="submit" class="btn-primary" :disabled="!form.role || !form.effective_from || (!form.unlimited && !form.max_amount) || api.loading.value">Lưu hạn mức</button>
            <button type="button" class="btn-secondary" @click="form = null">Bỏ</button>
          </div>
        </form>
      </section>
    </template>
  </PageState>
</template>

<style scoped>
.btn-secondary[aria-pressed='true'] { font-weight: 600; background: var(--ac-color-info-50); border-color: var(--color-primary); }
</style>
