<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-05 (BR-00-72, 86) — danh mục «Luật hao mòn TT 141/2025»: thời gian sử dụng, tỷ lệ
// hao mòn năm, căn cứ pháp lý, hiệu lực từ/đến. Nút thêm/sửa lái theo `can_configure` (server).
import { computed, onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import { formatDate } from '@/utils/formatters'
import type { WearRateRule, WearRateRulePayload } from '@/types/finance'

const TT24 = 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)'

const store = useFinanceStore()
const notify = useNotify()
const includeExpired = ref(false)
const canConfigure = computed(() => !!store.rulesMeta?.can_configure)

function load(): Promise<void> {
  return store.fetchRules(includeExpired.value)
}

// ── Thêm / sửa luật ──────────────────────────────────────────────────────────
const dialog = ref(false)
const modalError = ref<string | null>(null)
const form = ref<WearRateRulePayload>(blank())
function blank(): WearRateRulePayload {
  return { rule_code: '', asset_class_name: '', applies_to_regime: TT24, useful_life_years: 5,
    annual_wear_rate: null, legal_reference: 'TT 141/2025/TT-BTC, Phụ lục 1', effective_from: '', effective_to: null, description: '' }
}
function openNew(): void {
  form.value = blank()
  dialog.value = true
}
function openEdit(r: WearRateRule): void {
  form.value = { name: r.name, asset_class_name: r.asset_class_name, applies_to_regime: r.applies_to_regime || TT24,
    useful_life_years: r.useful_life_years, annual_wear_rate: r.annual_wear_rate, legal_reference: r.legal_reference,
    effective_from: r.effective_from, effective_to: r.effective_to ?? null, description: r.description ?? '' }
  dialog.value = true
}
async function save(): Promise<void> {
  modalError.value = null
  const res = await store.saveRule(form.value)
  if (!res) {
    modalError.value = store.lastApiError?.message || 'Không lưu được luật hao mòn.'
    notify.fromError(store.lastApiError)
    return
  }
  dialog.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `luật hao mòn ${res.rule_code}` } })
  await load()
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="store.rulesLoading"
    :error-message="store.rulesError"
    :is-empty="!store.rules.length"
    empty-title="Chưa có luật hao mòn nào"
    empty-hint="Khai báo thời gian sử dụng và tỷ lệ hao mòn theo Phụ lục TT 141/2025, rồi gán cho nhóm tài sản."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Luật hao mòn TT 141/2025"
        subtitle="Áp dụng khi bệnh viện theo chế độ kế toán TT 24/2024 (hành chính, sự nghiệp). Thiếu luật thì không sinh lịch hao mòn.">
        <template #actions>
          <button v-if="canConfigure" class="btn-primary text-sm" @click="openNew">+ Thêm luật hao mòn</button>
        </template>
      </PageHeader>
      <p v-if="store.rulesMeta && !store.rulesMeta.applies" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" data-testid="wear-not-applies">
        Hồ sơ bệnh viện đang theo chế độ «{{ store.rulesMeta.regime || 'chưa khai báo' }}» — lịch khấu hao dùng cấu hình nhóm tài sản, không dùng luật này.
      </p>
    </template>

    <template #filters>
      <label class="mb-3 flex items-center gap-1 text-sm text-slate-600">
        <input v-model="includeExpired" type="checkbox" @change="load" /> Hiện cả luật đã hết hiệu lực
      </label>
    </template>

    <template #empty-action>
      <button v-if="canConfigure" class="btn-primary text-sm" @click="openNew">+ Thêm luật hao mòn đầu tiên</button>
    </template>

    <div class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>Loại tài sản</th><th class="num">Thời gian sử dụng</th><th class="num">Tỷ lệ hao mòn</th>
            <th>Căn cứ</th><th>Hiệu lực</th><th class="num">Nhóm tài sản đang gán</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in store.rules" :key="r.name" :class="r.is_effective === false ? 'text-slate-400' : ''">
            <td>
              <span class="font-medium">{{ r.asset_class_name }}</span>
              <span class="block text-xs text-slate-400">{{ r.rule_code }}</span>
            </td>
            <td class="num">{{ r.useful_life_years }} năm</td>
            <td class="num">{{ r.annual_wear_rate }}%/năm</td>
            <td>{{ r.legal_reference }}</td>
            <td>
              {{ formatDate(r.effective_from) }} – {{ r.effective_to ? formatDate(r.effective_to) : 'nay' }}
              <span v-if="r.is_effective === false" class="block text-xs">Hết hiệu lực</span>
            </td>
            <td class="num">{{ r.category_count ?? 0 }}</td>
            <td>
              <button v-if="canConfigure" class="btn-ghost text-xs" :aria-label="`Sửa luật ${r.rule_code}`" @click="openEdit(r)">Sửa</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </ListPageShell>

  <BaseModal v-if="dialog" :title="form.name ? 'Sửa luật hao mòn' : 'Thêm luật hao mòn'" :error="modalError" @close="dialog = false">
    <form id="wear-rule-form" class="grid gap-3 sm:grid-cols-2" @submit.prevent="save">
      <label v-if="!form.name" class="text-sm">
        <span class="block text-xs text-slate-500">Mã luật</span>
        <input v-model="form.rule_code" class="form-input w-full" required aria-label="Mã luật" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Loại tài sản (theo Phụ lục)</span>
        <input v-model="form.asset_class_name" class="form-input w-full" required aria-label="Loại tài sản" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Thời gian sử dụng (năm)</span>
        <input v-model.number="form.useful_life_years" type="number" min="1" class="form-input w-full" required aria-label="Thời gian sử dụng" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tỷ lệ hao mòn (%/năm) — trống = 100 / số năm</span>
        <input v-model.number="form.annual_wear_rate" type="number" min="0" max="100" step="0.01" class="form-input w-full" aria-label="Tỷ lệ hao mòn" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Căn cứ pháp lý</span>
        <input v-model="form.legal_reference" class="form-input w-full" required aria-label="Căn cứ pháp lý" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Hiệu lực từ</span>
        <DateInput v-model="form.effective_from" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Hiệu lực đến (tuỳ chọn)</span>
        <DateInput v-model="form.effective_to" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Ghi chú</span>
        <input v-model="form.description" class="form-input w-full" aria-label="Ghi chú" />
      </label>
    </form>
    <template #footer>
      <button class="btn-ghost text-sm" @click="dialog = false">Huỷ</button>
      <button class="btn-primary text-sm" type="submit" form="wear-rule-form" :disabled="store.saving">Lưu</button>
    </template>
  </BaseModal>
</template>
