<template>
  <section class="rounded-lg border border-neutral-200 bg-white p-4" data-testid="decision-items">
    <div class="mb-3 flex flex-wrap items-start justify-between gap-2">
      <div>
        <h3 class="text-base font-semibold text-neutral-900">3. Hàng hoá và phân nhóm theo TT 57/2025/TT-BYT</h3>
        <p class="text-sm text-neutral-600">
          Bắt buộc với gói thầu có kế hoạch lựa chọn nhà thầu được duyệt từ ngày áp dụng TT 57.
          Mỗi dòng ghi nhóm, căn cứ phân nhóm và loại tài liệu chứng minh tiêu chuẩn kỹ thuật.
        </p>
      </div>
      <button v-if="editable" type="button" data-testid="item-add"
              class="rounded-md border border-emerald-600 px-3 py-1.5 text-sm font-medium text-emerald-700 hover:bg-emerald-50 focus-visible:ring-2 focus-visible:ring-emerald-500"
              @click="addRow">
        + Thêm dòng hàng hoá
      </button>
    </div>

    <p v-if="!rows.length" class="rounded-md bg-neutral-50 p-3 text-sm text-neutral-600" data-testid="items-empty">
      Chưa có dòng hàng hoá nào.
      <template v-if="editable">Bấm «Thêm dòng hàng hoá» để khai báo nhóm TT 57.</template>
    </p>

    <!-- Chỉ đọc: quyết định đã trình ký / không có quyền ghi -->
    <div v-else-if="!editable" class="overflow-x-auto">
      <table class="w-full text-left text-sm">
        <thead class="border-b border-neutral-200 text-neutral-600">
          <tr>
            <th class="py-2 pr-3">STT</th><th class="py-2 pr-3">Hàng hoá</th><th class="py-2 pr-3">Số lượng</th>
            <th class="py-2 pr-3">Hình thức</th><th class="py-2 pr-3">Nhóm</th>
            <th class="py-2 pr-3">Tài liệu chứng minh</th><th class="py-2 pr-3">Căn cứ phân nhóm</th>
            <th class="py-2">Văn bản phân nhóm</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in rows" :key="r._key" class="border-b border-neutral-100 align-top">
            <td class="py-2 pr-3">{{ i + 1 }}</td>
            <td class="py-2 pr-3">
              {{ r.item_description }}
              <div v-if="r.technical_standards" class="text-xs text-neutral-500">{{ r.technical_standards }}</div>
              <div v-if="r.byt_device_class" class="text-xs text-neutral-500">Loại TTBYT {{ r.byt_device_class }}</div>
            </td>
            <td class="py-2 pr-3">{{ r.quantity ?? 1 }}</td>
            <td class="py-2 pr-3">{{ r.contract_model || '—' }}</td>
            <td class="py-2 pr-3">{{ r.tt57_group || '—' }}</td>
            <td class="py-2 pr-3">{{ r.standard_evidence_type || '—' }}</td>
            <td class="py-2 pr-3 whitespace-pre-line">{{ r.group_justification || '—' }}</td>
            <td class="py-2">
              <a v-if="r.grouping_doc" :href="r.grouping_doc" target="_blank" rel="noopener"
                 class="text-emerald-700 hover:underline" data-testid="item-grouping-doc-link">Xem tệp</a>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Sửa được: mỗi dòng một khối có nhãn rõ ràng -->
    <form v-else class="space-y-3" @submit.prevent="emit('save', payload())">
      <fieldset v-for="(r, i) in rows" :key="r._key" class="rounded-md border border-neutral-200 p-3"
                data-testid="item-row">
        <legend class="px-1 text-sm font-semibold text-neutral-800">Dòng {{ i + 1 }}</legend>
        <div class="grid grid-cols-1 gap-3 md:grid-cols-6">
          <label class="md:col-span-3 text-sm">Tên hàng hoá <span class="text-red-600">*</span>
            <input v-model="r.item_description" required type="text" class="form-input mt-1 w-full" />
          </label>
          <label class="text-sm">Số lượng
            <input v-model.number="r.quantity" type="number" min="1" class="form-input mt-1 w-full" />
          </label>
          <label class="md:col-span-2 text-sm">Hình thức hợp đồng
            <select v-model="r.contract_model" class="form-input mt-1 w-full">
              <option value="">— Chọn —</option>
              <option v-for="o in PROCUREMENT_CONTRACT_MODEL_OPTIONS" :key="o" :value="o">{{ o }}</option>
            </select>
          </label>
          <label class="md:col-span-2 text-sm">Nhóm TT 57 <span class="text-red-600">*</span>
            <select v-model="r.tt57_group" required class="form-input mt-1 w-full" data-testid="item-group"
                    @change="onGroupChange(r)">
              <option value="">— Chọn nhóm —</option>
              <option v-for="o in TT57_GROUP_OPTIONS" :key="o" :value="o">{{ o }}</option>
            </select>
          </label>
          <label class="md:col-span-2 text-sm">Tài liệu chứng minh tiêu chuẩn
            <span v-if="needsEvidence(r)" class="text-red-600">*</span>
            <select v-model="r.standard_evidence_type" :disabled="!needsEvidence(r)" :required="needsEvidence(r)"
                    class="form-input mt-1 w-full" data-testid="item-evidence">
              <option value="">{{ needsEvidence(r) ? '— Chọn —' : 'Không áp dụng' }}</option>
              <option v-for="o in evidenceOptions(r)" :key="o" :value="o">{{ o }}</option>
            </select>
          </label>
          <label class="md:col-span-2 text-sm">Tiêu chuẩn kỹ thuật áp dụng
            <input v-model="r.technical_standards" type="text" class="form-input mt-1 w-full"
                   placeholder="VD: ISO 13485, IEC 60601-1" />
          </label>
          <label class="md:col-span-6 text-sm">Căn cứ phân nhóm <span class="text-red-600">*</span>
            <textarea v-model="r.group_justification" required rows="2" class="form-input mt-1 w-full"
                      placeholder="Nêu điều khoản TT 57 / cơ quan tham chiếu làm căn cứ xếp nhóm" />
          </label>
          <div class="md:col-span-6 text-sm" data-testid="item-grouping-doc">
            <FileUploadField v-if="decisionName" :model-value="r.grouping_doc || ''"
                             @update:model-value="(v: string) => (r.grouping_doc = v)"
                             doctype="IMM Procurement Item" fieldname="grouping_doc"
                             parent-doctype="IMM Procurement Decision" :docname="decisionName"
                             label="Văn bản phân nhóm được duyệt"
                             hint="Tải văn bản phân nhóm đã được duyệt (pdf, ảnh — tối đa 10MB). Bấm «Lưu hàng hoá» để ghi vào dòng." />
            <p v-if="r.byt_device_class" class="mt-1 text-xs text-neutral-500">Loại TTBYT theo model: {{ r.byt_device_class }}</p>
          </div>
        </div>
        <div class="mt-2 flex justify-end">
          <button type="button" :aria-label="`Xoá dòng ${i + 1}`"
                  class="rounded-md px-2 py-1 text-sm text-red-700 hover:bg-red-50 focus-visible:ring-2 focus-visible:ring-emerald-500"
                  @click="rows.splice(i, 1)">
            Xoá dòng
          </button>
        </div>
      </fieldset>
      <div class="flex justify-end">
        <button type="submit" :disabled="saving" data-testid="items-save"
                class="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50 focus-visible:ring-2 focus-visible:ring-emerald-500">
          {{ saving ? 'Đang lưu...' : 'Lưu hàng hoá' }}
        </button>
      </div>
    </form>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { ProcurementItem } from '@/types/imm03'
import FileUploadField from '@/components/common/FileUploadField.vue'
import {
  TT57_GROUP_OPTIONS, TT57_EVIDENCE_BY_GROUP, TT57_UNGROUPED, PROCUREMENT_CONTRACT_MODEL_OPTIONS,
} from '@/constants/labels'

/**
 * Bảng dòng hàng hoá TT 57 — presentational: nhận `items`, giữ bản nháp cục bộ,
 * phát `save(rows)`. KHÔNG tự gọi API; luật phân nhóm do BE `validate_decision` chốt.
 */
const props = defineProps<{
  items: ProcurementItem[]; editable: boolean; saving?: boolean
  /** Mã quyết định — cần để gắn tệp phân nhóm tải lên (P1 #25). */
  decisionName?: string
}>()
const emit = defineEmits<{ save: [rows: ProcurementItem[]] }>()

type DraftRow = ProcurementItem & { _key: number }
let _seq = 0
const rows = ref<DraftRow[]>([])

// Khoá render = bộ đếm cục bộ (dòng mới chưa có `name`), KHÔNG dùng `row.name`.
watch(() => props.items, (items) => {
  rows.value = (items || []).map(it => ({ ...it, _key: ++_seq }))
}, { immediate: true, deep: true })

function addRow(): void {
  rows.value.push({
    _key: ++_seq, item_description: '', quantity: 1, contract_model: '',
    tt57_group: '', standard_evidence_type: '', technical_standards: '', group_justification: '',
  })
}

function needsEvidence(r: ProcurementItem): boolean {
  return Boolean(r.tt57_group) && r.tt57_group !== TT57_UNGROUPED
}

function evidenceOptions(r: ProcurementItem): readonly string[] {
  return (r.tt57_group && TT57_EVIDENCE_BY_GROUP[r.tt57_group]) || []
}

// Đổi nhóm làm loại tài liệu cũ không còn hợp lệ → xoá để người dùng chọn lại.
function onGroupChange(r: ProcurementItem): void {
  if (r.standard_evidence_type && !evidenceOptions(r).includes(r.standard_evidence_type)) {
    r.standard_evidence_type = ''
  }
}

function payload(): ProcurementItem[] {
  return rows.value.map(({ _key: _omit, ...rest }) => rest)
}
</script>
