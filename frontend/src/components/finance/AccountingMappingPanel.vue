<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-11 (OQ-E5-17) — ánh xạ nhóm tài sản × nguồn vốn → tài khoản ERPNext. Lưu được cả khi
// ERPNext chưa cài; có cài thì server trả `account_errors` (tài khoản không tồn tại) để cảnh báo.
import { computed, onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import BaseModal from '@/components/common/BaseModal.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import type { AccountingMapping } from '@/types/finance'

const store = useFinanceStore()
const notify = useNotify()
const canConfigure = computed(() => !!store.accStatus?.can_configure)
const FUNDING = ['NSNN', 'Tài trợ', 'Xã hội hóa', 'BHYT', 'Khác'] as const
const ACCOUNTS: ReadonlyArray<[keyof AccountingMapping, string]> = [
  ['asset_account', 'TK nguyên giá tài sản'],
  ['accumulated_wear_account', 'TK hao mòn luỹ kế'],
  ['wear_expense_account', 'TK chi phí hao mòn'],
  ['offset_account_on_increase', 'TK đối ứng khi ghi tăng'],
  ['donation_offset_account', 'TK đối ứng tài sản tài trợ'],
  ['disposal_loss_account', 'TK giá trị còn lại khi ghi giảm'],
  ['disposal_income_account', 'TK thu thanh lý'],
  ['proceeds_payable_account', 'TK phải nộp số thu thanh lý'],
  ['proceeds_receivable_account', 'TK tiền / phải thu tiền thanh lý'],
  ['surplus_offset_account', 'TK đối ứng tài sản thừa khi kiểm kê'],
]

const dialog = ref(false)
const modalError = ref<string | null>(null)
const form = ref<AccountingMapping>(blank())
const warnings = ref<{ field: string; value: string }[]>([])
function blank(): AccountingMapping {
  return { company: store.accStatus?.company || '', asset_category: '', funding_source: '', is_active: 1 }
}
function openNew(): void { form.value = blank(); warnings.value = []; modalError.value = null; dialog.value = true }
function openEdit(m: AccountingMapping): void { form.value = { ...m }; warnings.value = []; modalError.value = null; dialog.value = true }

async function save(): Promise<void> {
  const res = await store.saveMapping(form.value)
  if (!res) {
    modalError.value = store.lastApiError?.message || 'Không lưu được ánh xạ tài khoản.'
    notify.fromError(store.lastApiError)
    return
  }
  warnings.value = res.account_errors ?? []
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'ánh xạ tài khoản' } })
  if (!warnings.value.length) dialog.value = false
  await store.fetchMappings()
}

const labelOf = (f: string) => ACCOUNTS.find(a => a[0] === f)?.[1] ?? 'Công ty'

onMounted(() => store.fetchMappings())
</script>

<template>
  <section class="space-y-3" data-testid="accounting-mapping-panel">
    <div class="flex justify-end">
      <button v-if="canConfigure" class="btn-primary text-sm" @click="openNew">+ Thêm ánh xạ</button>
    </div>
    <p v-if="!store.mappings.length" class="rounded border border-dashed p-6 text-center text-sm text-slate-500">
      Chưa có ánh xạ tài khoản — bút toán của nhóm tài sản chưa ánh xạ sẽ bị bỏ qua và báo kế toán.
    </p>
    <div v-else class="overflow-x-auto">
      <table class="data-table">
        <thead><tr><th>Nhóm tài sản</th><th>Nguồn vốn</th><th>Công ty</th><th>TK nguyên giá</th><th>TK hao mòn luỹ kế</th><th>TK chi phí hao mòn</th><th>Đang dùng</th><th></th></tr></thead>
        <tbody>
          <tr v-for="m in store.mappings" :key="m.name">
            <td>{{ m.asset_category }}</td>
            <td>{{ m.funding_source || 'Mọi nguồn' }}</td>
            <td>{{ m.company }}</td>
            <td>{{ m.asset_account || '—' }}</td>
            <td>{{ m.accumulated_wear_account || '—' }}</td>
            <td>{{ m.wear_expense_account || '—' }}</td>
            <td>{{ m.is_active ? 'Có' : 'Không' }}</td>
            <td><button v-if="canConfigure" class="btn-ghost text-xs" :aria-label="`Sửa ánh xạ ${m.asset_category}`" @click="openEdit(m)">Sửa</button></td>
          </tr>
        </tbody>
      </table>
    </div>

    <BaseModal v-if="dialog" :title="form.name ? 'Sửa ánh xạ tài khoản' : 'Thêm ánh xạ tài khoản'" :error="modalError" @close="dialog = false">
      <form id="acc-mapping-form" class="grid gap-3 sm:grid-cols-2" @submit.prevent="save">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Công ty (ERPNext)</span>
          <input v-model="form.company" class="form-input w-full" required aria-label="Công ty" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Nhóm tài sản</span>
          <SmartSelect id="acc-mapping-category" v-model="form.asset_category" doctype="AC Asset Category" placeholder="Chọn nhóm" />
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Nguồn vốn</span>
          <select v-model="form.funding_source" class="form-input w-full" aria-label="Nguồn vốn">
            <option value="">Mọi nguồn</option>
            <option v-for="f in FUNDING" :key="f" :value="f">{{ f }}</option>
          </select>
        </label>
        <label class="flex items-center gap-1 text-sm">
          <input v-model="form.is_active" type="checkbox" :true-value="1" :false-value="0" /> Đang dùng
        </label>
        <label v-for="[f, label] in ACCOUNTS" :key="f" class="text-sm">
          <span class="block text-xs text-slate-500">{{ label }}</span>
          <input v-model="(form[f] as string)" class="form-input w-full" :aria-label="label" />
        </label>
      </form>
      <ul v-if="warnings.length" class="mt-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" role="alert">
        <li v-for="w in warnings" :key="w.field">{{ labelOf(w.field) }} «{{ w.value }}» không có trên ERPNext.</li>
      </ul>
      <template #footer>
        <button class="btn-ghost text-sm" @click="dialog = false">Đóng</button>
        <button class="btn-primary text-sm" type="submit" form="acc-mapping-form" :disabled="store.saving">Lưu</button>
      </template>
    </BaseModal>
  </section>
</template>
