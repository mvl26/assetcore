<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Kế hoạch thay máy (IMM-13): máy chủ gợi ý máy nên thay và nói rõ vì sao; người lập
// chọn máy, ghi dự kiến chi, duyệt, rồi tạo đề nghị mua từng máy.
import { computed, ref, watch } from 'vue'
import PageHeader from '@/components/common/PageHeader.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import PageState from '@/components/common/PageState.vue'
import { useApi } from '@/composables/useApi'
import { useLoad } from '@/composables/useLoad'
import { useNotify } from '@/composables/useNotify'
import { formatCurrency } from '@/utils/formatters'
import {
  approveReplacementPlan, createReplacementRequest, getReplacementPlan, listReplacementCandidates,
  saveReplacementPlan, type PlanItem, type ReplacementCandidate, type ReplacementPlan,
} from '@/api/planning'

const api = useApi()
const notify = useNotify()
const year = ref(new Date().getFullYear() + 1)
const years = computed(() => [-1, 0, 1, 2].map((d) => new Date().getFullYear() + d))
const plan = useLoad(() => getReplacementPlan(year.value))
const cand = useLoad(listReplacementCandidates)
const items = ref<PlanItem[]>([])
const dirty = ref(false)
watch(plan.data, (p) => { items.value = (p?.items ?? []).map((i) => ({ ...i })); dirty.value = false })

const picked = computed(() => new Set(items.value.map((i) => i.asset)))
const total = computed(() => items.value.reduce((s, i) => s + (i.estimated_cost || 0), 0))
const noCost = computed(() => items.value.filter((i) => !i.estimated_cost).length)

function add(c: ReplacementCandidate): void {
  items.value.push({ asset: c.asset, asset_name: c.asset_name, reasons: c.reasons.join('; '), score: c.score, estimated_cost: c.price, needs_request: '' })
  dirty.value = true
}
function drop(asset: string): void {
  items.value = items.value.filter((i) => i.asset !== asset)
  dirty.value = true
}
function use(p: ReplacementPlan | null): void { if (p) plan.data.value = p }
async function save(): Promise<void> {
  use(await api.run(() => saveReplacementPlan(year.value, items.value), { successMessage: `Đã lưu kế hoạch ${year.value}` }))
}
async function approve(): Promise<void> {
  const ok = await notify.confirm({
    title: `Duyệt kế hoạch thay máy ${year.value}?`,
    body: `${items.value.length} máy, dự kiến ${formatCurrency(total.value)}. Duyệt xong không sửa danh sách được nữa.`,
    confirmText: 'Duyệt kế hoạch', cancelText: 'Xem lại',
  })
  if (ok) use(await api.run(() => approveReplacementPlan(year.value), { successMessage: 'Đã duyệt kế hoạch' }))
}
async function request(i: PlanItem): Promise<void> {
  const got = await api.run(() => createReplacementRequest(year.value, i.asset), { successMessage: `Đã tạo đề nghị mua thay ${i.asset_name}` })
  if (got) await plan.reload()
}
</script>

<template>
  <PageState :loading="plan.loading.value && !plan.data.value" :error="plan.error.value" @retry="plan.reload">
    <template #header>
      <PageHeader title="Kế hoạch thay máy" subtitle="Dựa trên tuổi máy, tiền sửa đã bỏ ra và số lần hỏng.">
        <template #actions>
          <label for="rp-year" class="text-base">Năm</label>
          <select id="rp-year" v-model.number="year" class="form-select w-auto" @change="plan.reload">
            <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
          </select>
        </template>
      </PageHeader>
    </template>

    <section class="card" aria-labelledby="rp-plan">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="rp-plan" class="text-lg font-semibold">Máy sẽ thay năm {{ year }}</h2>
        <p class="text-base">{{ plan.data.value?.status === 'Đã duyệt' ? `Đã duyệt${plan.data.value.approved_by_name ? `, ${plan.data.value.approved_by_name}` : ''}` : dirty ? 'Chưa lưu thay đổi' : 'Bản nháp' }}</p>
      </div>
      <p v-if="!items.length" class="mt-2 text-base text-slate-600">Chưa chọn máy nào. Chọn từ danh sách gợi ý bên dưới.</p>
      <ul v-else class="mt-3 divide-y divide-slate-200">
        <li v-for="i in items" :key="i.asset" class="flex flex-wrap items-center gap-3 py-3">
          <div class="min-w-[14rem] flex-1">
            <router-link :to="`/assets/${i.asset}`" class="text-base font-semibold text-brand-600 underline">{{ i.asset_name }}</router-link>
            <p class="text-base text-slate-600">{{ i.reasons }}</p>
          </div>
          <template v-if="plan.data.value?.can_edit">
            <CurrencyInput v-model="i.estimated_cost" class="form-input w-44 text-right" :aria-label="`Dự kiến chi cho ${i.asset_name}`" @change="dirty = true" />
            <button type="button" class="btn-secondary" @click="drop(i.asset)">Bỏ khỏi kế hoạch</button>
          </template>
          <template v-else>
            <span class="text-base font-semibold">{{ formatCurrency(i.estimated_cost) }}</span>
            <router-link v-if="i.needs_request" :to="`/needs-requests/${i.needs_request}`" class="text-base text-brand-600 underline">Đề nghị mua {{ i.needs_request }}</router-link>
            <button v-else-if="plan.data.value?.can_create_needs" type="button" class="btn-secondary" :disabled="api.loading.value" @click="request(i)">Tạo đề nghị mua</button>
          </template>
        </li>
      </ul>
      <div class="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-300 pt-3">
        <p class="text-lg font-semibold">Tổng dự kiến {{ formatCurrency(total) }}</p>
        <div v-if="plan.data.value?.can_edit" class="flex flex-wrap items-center gap-2">
          <span v-if="noCost" class="text-base text-warning-700">Còn {{ noCost }} máy chưa có số tiền.</span>
          <button type="button" class="btn-secondary" :disabled="!dirty || api.loading.value" @click="save">Lưu nháp</button>
          <button v-if="plan.data.value.can_approve" type="button" class="btn-primary" :disabled="dirty || Boolean(noCost) || api.loading.value" @click="approve">Duyệt kế hoạch</button>
        </div>
      </div>
    </section>

    <section class="mt-6" aria-labelledby="rp-cand">
      <h2 id="rp-cand" class="text-lg font-semibold">Máy nên xem xét thay</h2>
      <p v-if="cand.error.value" role="alert" class="mt-2 text-base text-danger-700">{{ cand.error.value }} <button type="button" class="btn-secondary ml-2" @click="cand.reload">Thử lại</button></p>
      <template v-else-if="cand.data.value">
        <p class="mb-3 text-base text-slate-600">
          {{ cand.data.value.total }} trên {{ cand.data.value.assets }} máy có ít nhất một dấu hiệu.
          <template v-if="cand.data.value.missing_age">{{ cand.data.value.missing_age }} máy thiếu ngày đưa vào dùng hoặc tuổi thọ nên chưa xét được theo tuổi.</template>
        </p>
        <div v-if="cand.data.value.items.length" class="table-wrapper overflow-x-auto">
          <table class="data-table">
            <thead><tr><th>Máy</th><th>Khoa</th><th class="num">Tuổi</th><th class="num">Tiền sửa</th><th>Vì sao nên thay</th><th></th></tr></thead>
            <tbody>
              <tr v-for="c in cand.data.value.items" :key="c.asset">
                <td class="font-medium">{{ c.asset_name }}<span class="block text-sm text-slate-600">{{ c.asset }}</span></td>
                <td>{{ c.department_name }}</td>
                <td class="num">{{ c.age_years === null ? 'Chưa rõ' : `${c.age_years.toLocaleString('vi-VN')} năm` }}</td>
                <td class="num">{{ formatCurrency(c.repair_cost) }}</td>
                <td>{{ c.reasons.join('; ') }}</td>
                <td><button v-if="plan.data.value?.can_edit && !picked.has(c.asset)" type="button" class="btn-secondary whitespace-nowrap" :aria-label="`Đưa ${c.asset_name} vào kế hoạch`" @click="add(c)">Đưa vào kế hoạch</button><span v-else-if="picked.has(c.asset)" class="text-base text-slate-600">Đã chọn</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <p v-else class="text-base text-slate-600">Đang tính…</p>
    </section>
  </PageState>
</template>
