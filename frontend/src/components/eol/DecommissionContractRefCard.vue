<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 BR-14-32 — Gói thầu / hợp đồng liên quan của hồ sơ xử lý tài sản.
//
// `contract_ref` là Dynamic Link (AC Purchase | IMM Procurement Decision). Nút «Sửa» chỉ
// hiện khi BE trả `can_edit = 1` (cùng kiểm tra allow_edit theo trạng thái với
// update_decommission) — KHÔNG suy quyền từ workflow_state ở FE.
import { computed, ref, watch } from 'vue'
import { useApi } from '@/composables/useApi'
import BaseModal from '@/components/common/BaseModal.vue'
import {
  searchContractRefs, updateDecommission,
  type ContractRefDoctype, type ContractRefOption,
} from '@/api/imm14'

const props = defineProps<{
  name: string
  contractRefDoctype?: string | null
  contractRef?: string | null
  canEdit?: number
}>()
const emit = defineEmits<{ saved: [] }>()

const DOCTYPE_LABELS: Record<ContractRefDoctype, string> = {
  'AC Purchase': 'Đơn mua hàng',
  'IMM Procurement Decision': 'Quyết định mua sắm',
}

const api = useApi()
const open = ref(false)
const error = ref('')
const saving = ref(false)
const doctype = ref<ContractRefDoctype>('AC Purchase')
const query = ref('')
const options = ref<ContractRefOption[]>([])
const picked = ref<ContractRefOption | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null

const currentLabel = computed(() => {
  const dt = props.contractRefDoctype as ContractRefDoctype | undefined
  return dt && DOCTYPE_LABELS[dt] ? DOCTYPE_LABELS[dt] : ''
})

async function search(): Promise<void> {
  const res = await api.run(() => searchContractRefs(doctype.value, query.value.trim()),
    { silentSuccess: true, silentError: true })
  if (res) options.value = res
  else error.value = api.lastError.value?.message || 'Không tìm được chứng từ.'
}

function startEdit(): void {
  error.value = ''
  doctype.value = (props.contractRefDoctype as ContractRefDoctype) || 'AC Purchase'
  query.value = ''
  picked.value = props.contractRef
    ? { value: props.contractRef, label: props.contractRef, description: '' }
    : null
  open.value = true
  void search()
}

watch(doctype, () => {
  if (!open.value) return
  picked.value = null
  void search()
})
watch(query, () => {
  if (!open.value) return
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => void search(), 300)
})

async function save(clear = false): Promise<void> {
  saving.value = true
  error.value = ''
  const values = clear
    ? { contract_ref_doctype: '', contract_ref: '' }
    : { contract_ref_doctype: doctype.value, contract_ref: picked.value?.value ?? '' }
  const res = await api.run(() => updateDecommission(props.name, values),
    { silentSuccess: true, silentError: true })
  saving.value = false
  if (!res) {
    error.value = api.lastError.value?.message || 'Không lưu được.'
    return
  }
  open.value = false
  emit('saved')
}
</script>

<template>
  <div class="card p-5 mb-5" data-testid="decom-contract-ref">
    <div class="flex items-center justify-between gap-3">
      <h3 class="text-sm font-semibold text-slate-700">Gói thầu / hợp đồng liên quan</h3>
      <button
        v-if="canEdit === 1" type="button" class="btn-ghost text-sm"
        data-testid="decom-contract-ref-edit" @click="startEdit"
      >Sửa</button>
    </div>
    <p class="mt-2 text-sm text-slate-700" data-testid="decom-contract-ref-value">
      <template v-if="contractRef">{{ currentLabel }} <strong>{{ contractRef }}</strong></template>
      <span v-else class="text-slate-400">Chưa gắn</span>
    </p>

    <BaseModal v-if="open" title="Gói thầu / hợp đồng liên quan" :error="error" @close="open = false">
      <div class="space-y-4">
        <div class="flex flex-col gap-1">
          <label for="decom-contract-dt" class="text-sm text-slate-600">Loại chứng từ</label>
          <select id="decom-contract-dt" v-model="doctype" class="form-input w-full" data-testid="decom-contract-ref-doctype">
            <option v-for="(label, key) in DOCTYPE_LABELS" :key="key" :value="key">{{ label }}</option>
          </select>
        </div>
        <div class="flex flex-col gap-1">
          <label for="decom-contract-q" class="text-sm text-slate-600">Tìm theo số hiệu</label>
          <input id="decom-contract-q" v-model="query" type="search" class="form-input w-full" data-testid="decom-contract-ref-query">
        </div>
        <ul class="max-h-60 divide-y divide-slate-100 overflow-auto rounded border border-slate-200" role="listbox" data-testid="decom-contract-ref-options">
          <li v-for="o in options" :key="o.value">
            <button
              type="button" role="option" :aria-selected="picked?.value === o.value"
              class="w-full px-3 py-2 text-left text-sm hover:bg-slate-50"
              :class="picked?.value === o.value ? 'bg-blue-50' : ''" @click="picked = o"
            >
              <span class="font-medium text-slate-700">{{ o.label }}</span>
              <span v-if="o.description" class="block text-xs text-slate-500">{{ o.description }}</span>
            </button>
          </li>
          <li v-if="!options.length" class="px-3 py-2 text-sm text-slate-400">Không có chứng từ phù hợp.</li>
        </ul>
      </div>
      <template #footer>
        <button type="button" class="btn-ghost text-sm" @click="open = false">Huỷ</button>
        <button
          v-if="contractRef" type="button" class="btn-secondary text-sm" :disabled="saving"
          data-testid="decom-contract-ref-clear" @click="save(true)"
        >Bỏ gắn</button>
        <button
          type="button" class="btn-primary text-sm" :disabled="saving || !picked"
          data-testid="decom-contract-ref-save" @click="save()"
        >Lưu</button>
      </template>
    </BaseModal>
  </div>
</template>
