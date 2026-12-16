<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 BR-14-16 — Phụ tùng thu hồi của hồ sơ xử lý tài sản.
//
// Mỗi dòng có phiếu nhập kho (`stock_entry_ref`) ⇒ liên kết mở phiếu. Dòng «Nhập kho dùng
// tiếp» chưa có phiếu (thường do khoa có nhiều kho, BE không đoán kho) ⇒ nút «Lập phiếu nhập
// kho» chỉ khi BE trả `parts_receipt.can_create = 1`; người dùng chọn kho từ danh sách BE.
//
// Nhập/sửa danh sách (nút «Nhập phụ tùng» / «Sửa») khi BE trả `can_edit = 1` — lưu qua
// `update_decommission({recovered_parts})` (BE ghi đè cả bảng). Đã có dòng lập phiếu nhập kho
// ⇒ khoá sửa (ghi đè sẽ làm mất liên kết phiếu). Options Select lấy từ `recovered_part_meta`.
import { computed, ref } from 'vue'
import { useApi } from '@/composables/useApi'
import BaseModal from '@/components/common/BaseModal.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import LinkSearch from '@/components/common/LinkSearch.vue'
import {
  createPartsReceipt, listPartsReceiptWarehouses, updateDecommission,
  type PartsReceiptInfo, type ReceiptWarehouse, type RecoveredPart,
} from '@/api/imm14'

const props = defineProps<{
  name: string
  parts?: RecoveredPart[]
  receipt?: PartsReceiptInfo
  canEdit?: number
  partMeta?: { condition?: string[]; handling?: string[] }
}>()
const emit = defineEmits<{ created: [movement: string]; saved: [] }>()

// ── Nhập / sửa danh sách phụ tùng thu hồi ─────────────────────────────────────
interface PartDraft {
  spare_part: string
  part_description: string
  qty: number | null
  condition: string
  estimated_value: number | null
  handling: string
}
const hasReceipt = computed(() => (props.parts ?? []).some((p) => !!p.stock_entry_ref))
const canEditParts = computed(() => props.canEdit === 1 && !hasReceipt.value)
const showCard = computed(() => !!props.parts?.length || canEditParts.value)
const conditionOptions = computed(() => props.partMeta?.condition ?? [])
const handlingOptions = computed(() => props.partMeta?.handling ?? [])

const editOpen = ref(false)
const editError = ref('')
const editSaving = ref(false)
const drafts = ref<PartDraft[]>([])

function blankDraft(): PartDraft {
  return {
    spare_part: '', part_description: '', qty: 1,
    condition: conditionOptions.value[0] ?? '', estimated_value: null,
    handling: handlingOptions.value[0] ?? '',
  }
}

function startEdit(): void {
  editError.value = ''
  drafts.value = (props.parts ?? []).map((p) => ({
    spare_part: p.spare_part ?? '', part_description: p.part_description ?? '',
    qty: p.qty ?? 1, condition: p.condition ?? '', estimated_value: p.estimated_value ?? null,
    handling: p.handling ?? '',
  }))
  if (!drafts.value.length) drafts.value.push(blankDraft())
  editOpen.value = true
}

/** Lỗi nhập theo dòng — kiểm tra sớm cho rõ, BE vẫn là nơi kiểm tra cuối. */
function rowError(d: PartDraft): string {
  if (!d.spare_part && !d.part_description.trim()) return 'Chọn mã phụ tùng hoặc nhập mô tả.'
  if (!d.qty || d.qty <= 0) return 'Số lượng phải lớn hơn 0.'
  return ''
}
const draftsValid = computed(() => drafts.value.every((d) => !rowError(d)))

async function saveParts(): Promise<void> {
  editError.value = ''
  if (!draftsValid.value) {
    editError.value = 'Kiểm tra lại các dòng phụ tùng đang báo lỗi.'
    return
  }
  editSaving.value = true
  const rows = drafts.value.map((d) => ({
    spare_part: d.spare_part || null, part_description: d.part_description.trim() || null,
    qty: d.qty, condition: d.condition || null, estimated_value: d.estimated_value,
    handling: d.handling || null,
  }))
  const res = await api.run(() => updateDecommission(props.name, { recovered_parts: rows }),
    { silentSuccess: true, silentError: true })
  editSaving.value = false
  if (!res) {
    editError.value = api.lastError.value?.message || 'Không lưu được phụ tùng thu hồi.'
    return
  }
  editOpen.value = false
  emit('saved')
}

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
  <div v-if="showCard" class="card p-5 mb-5" data-testid="decom-recovered-parts">
    <div class="flex items-center justify-between gap-3 mb-3">
      <h3 class="text-sm font-semibold text-slate-700">Phụ tùng thu hồi</h3>
      <div class="flex flex-wrap gap-2">
        <button
          v-if="canEditParts" type="button" class="btn-ghost text-sm"
          data-testid="decom-parts-edit" @click="startEdit"
        >{{ parts?.length ? 'Sửa' : 'Nhập phụ tùng' }}</button>
        <button
          v-if="receipt?.can_create === 1" type="button" class="btn-secondary text-sm"
          data-testid="decom-parts-receipt-create" @click="startReceipt"
        >Lập phiếu nhập kho ({{ receipt.pending }} dòng)</button>
      </div>
    </div>
    <p v-if="!parts?.length" class="text-sm text-slate-400" data-testid="decom-parts-empty">
      Chưa ghi phụ tùng thu hồi nào.
    </p>
    <div v-else class="overflow-x-auto">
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

    <BaseModal
      v-if="editOpen" title="Phụ tùng thu hồi" size="xl" :error="editError"
      @close="editOpen = false"
    >
      <div class="space-y-3" data-testid="decom-parts-editor">
        <div
          v-for="(d, i) in drafts" :key="i"
          class="grid gap-3 rounded border border-slate-200 p-3 sm:grid-cols-6" data-testid="decom-parts-draft"
        >
          <div class="flex flex-col gap-1 sm:col-span-3">
            <span class="text-sm text-slate-600">Mã phụ tùng</span>
            <LinkSearch v-model="d.spare_part" doctype="AC Spare Part" placeholder="Tìm phụ tùng trong danh mục" />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-3">
            <label :for="`decom-part-desc-${i}`" class="text-sm text-slate-600">Mô tả (khi chưa có mã)</label>
            <input
              :id="`decom-part-desc-${i}`" v-model="d.part_description" type="text" class="form-input w-full"
              data-testid="decom-parts-desc"
            >
          </div>
          <div class="flex flex-col gap-1">
            <label :for="`decom-part-qty-${i}`" class="text-sm text-slate-600">Số lượng</label>
            <input
              :id="`decom-part-qty-${i}`" v-model.number="d.qty" type="number" min="0" step="any"
              class="form-input w-full" data-testid="decom-parts-qty"
            >
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label :for="`decom-part-cond-${i}`" class="text-sm text-slate-600">Tình trạng</label>
            <select :id="`decom-part-cond-${i}`" v-model="d.condition" class="form-input w-full">
              <option value="">— Chưa chọn —</option>
              <option v-for="o in conditionOptions" :key="o" :value="o">{{ o }}</option>
            </select>
          </div>
          <div class="flex flex-col gap-1">
            <label :for="`decom-part-val-${i}`" class="text-sm text-slate-600">Giá trị ước tính</label>
            <CurrencyInput :id="`decom-part-val-${i}`" v-model="d.estimated_value" />
          </div>
          <div class="flex flex-col gap-1 sm:col-span-2">
            <label :for="`decom-part-handling-${i}`" class="text-sm text-slate-600">Xử lý</label>
            <select
              :id="`decom-part-handling-${i}`" v-model="d.handling" class="form-input w-full"
              data-testid="decom-parts-handling"
            >
              <option value="">— Chưa chọn —</option>
              <option v-for="o in handlingOptions" :key="o" :value="o">{{ o }}</option>
            </select>
          </div>
          <div class="flex items-end justify-between gap-2 sm:col-span-6">
            <p class="text-xs text-red-600">{{ rowError(d) }}</p>
            <button
              type="button" class="btn-ghost text-sm text-red-600" data-testid="decom-parts-remove"
              @click="drafts.splice(i, 1)"
            >Xoá dòng</button>
          </div>
          <p
            v-if="d.handling === 'Nhập kho dùng tiếp' && !d.spare_part"
            class="text-xs text-amber-700 sm:col-span-6"
          >Nhập kho dùng tiếp cần chọn mã phụ tùng trong danh mục để lập phiếu nhập kho.</p>
        </div>
        <button
          type="button" class="btn-secondary text-sm" data-testid="decom-parts-add"
          @click="drafts.push(blankDraft())"
        >+ Thêm dòng</button>
      </div>
      <template #footer>
        <button type="button" class="btn-ghost text-sm" @click="editOpen = false">Huỷ</button>
        <button
          type="button" class="btn-primary text-sm" :disabled="editSaving"
          data-testid="decom-parts-save" @click="saveParts"
        >Lưu</button>
      </template>
    </BaseModal>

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
