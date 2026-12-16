<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 BR-14-16 — Phụ tùng thu hồi của hồ sơ xử lý tài sản.
//
// Mỗi dòng có phiếu nhập kho (`stock_entry_ref`) ⇒ liên kết mở phiếu. Dòng «Nhập kho dùng
// tiếp» chưa có phiếu (thường do khoa có nhiều kho, BE không đoán kho) ⇒ nút «Lập phiếu nhập
// kho» chỉ khi BE trả `parts_receipt.can_create = 1`; người dùng chọn kho từ danh sách BE.
import { ref } from 'vue'
import { useApi } from '@/composables/useApi'
import BaseModal from '@/components/common/BaseModal.vue'
import {
  createPartsReceipt, listPartsReceiptWarehouses,
  type PartsReceiptInfo, type ReceiptWarehouse, type RecoveredPart,
} from '@/api/imm14'

const props = defineProps<{
  name: string
  parts?: RecoveredPart[]
  receipt?: PartsReceiptInfo
}>()
const emit = defineEmits<{ created: [movement: string] }>()

const api = useApi()
const open = ref(false)
const error = ref('')
const saving = ref(false)
const warehouses = ref<ReceiptWarehouse[]>([])
const warehouse = ref('')

async function startReceipt(): Promise<void> {
  error.value = ''
  warehouse.value = ''
  warehouses.value = []
  open.value = true
  const res = await api.run(() => listPartsReceiptWarehouses(props.name),
    { silentSuccess: true, silentError: true })
  if (!res) {
    error.value = api.lastError.value?.message || 'Không tải được danh sách kho.'
    return
  }
  warehouses.value = res
  if (res.length === 1) warehouse.value = res[0].name
}

async function submit(): Promise<void> {
  saving.value = true
  error.value = ''
  const res = await api.run(() => createPartsReceipt(props.name, warehouse.value),
    { silentSuccess: true, silentError: true })
  saving.value = false
  if (!res?.stock_movement) {
    error.value = api.lastError.value?.message || 'Không lập được phiếu nhập kho.'
    return
  }
  open.value = false
  emit('created', res.stock_movement)
}
</script>

<template>
  <div v-if="parts?.length" class="card p-5 mb-5" data-testid="decom-recovered-parts">
    <div class="flex items-center justify-between gap-3 mb-3">
      <h3 class="text-sm font-semibold text-slate-700">Phụ tùng thu hồi</h3>
      <button
        v-if="receipt?.can_create === 1" type="button" class="btn-secondary text-sm"
        data-testid="decom-parts-receipt-create" @click="startReceipt"
      >Lập phiếu nhập kho ({{ receipt.pending }} dòng)</button>
    </div>
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="text-left text-slate-400">
          <tr>
            <th class="py-1 pr-3 font-normal">Phụ tùng</th>
            <th class="py-1 pr-3 font-normal">Số lượng</th>
            <th class="py-1 pr-3 font-normal">Tình trạng</th>
            <th class="py-1 pr-3 font-normal">Xử lý</th>
            <th class="py-1 font-normal">Phiếu nhập kho</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(p, i) in parts" :key="p.name || i" class="border-t border-slate-100" data-testid="decom-part-row">
            <td class="py-1.5 pr-3 text-slate-700">{{ p.part_description || p.spare_part || '—' }}</td>
            <td class="py-1.5 pr-3 text-slate-700">{{ p.qty ?? '—' }}</td>
            <td class="py-1.5 pr-3 text-slate-700">{{ p.condition || '—' }}</td>
            <td class="py-1.5 pr-3 text-slate-700">{{ p.handling || '—' }}</td>
            <td class="py-1.5 text-slate-700">
              <RouterLink
                v-if="p.stock_entry_ref" :to="{ name: 'StockMovementDetail', params: { name: p.stock_entry_ref } }"
                class="text-blue-700 hover:underline" data-testid="decom-part-receipt-link"
              >{{ p.stock_entry_ref }}</RouterLink>
              <span v-else class="text-slate-400">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <BaseModal v-if="open" title="Lập phiếu nhập kho phụ tùng thu hồi" :error="error" @close="open = false">
      <div class="flex flex-col gap-1">
        <label for="decom-receipt-wh" class="text-sm text-slate-600">Kho nhận</label>
        <select id="decom-receipt-wh" v-model="warehouse" class="form-input w-full" data-testid="decom-parts-receipt-warehouse">
          <option value="" disabled>Chọn kho</option>
          <option v-for="w in warehouses" :key="w.name" :value="w.name">{{ w.label }}</option>
        </select>
        <p class="text-xs text-slate-500">Phiếu được lập ở trạng thái nháp; thủ kho kiểm đếm rồi mới duyệt.</p>
      </div>
      <template #footer>
        <button type="button" class="btn-ghost text-sm" @click="open = false">Huỷ</button>
        <button
          type="button" class="btn-primary text-sm" :disabled="saving || !warehouse"
          data-testid="decom-parts-receipt-submit" @click="submit"
        >Lập phiếu</button>
      </template>
    </BaseModal>
  </div>
</template>
