<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.3 — Khối nhập thông tin đề nghị tài trợ + bảng thiết bị.
// Dùng chung cho màn tạo (`DonationOfferFormView`) và tab «Thông tin» của màn chi tiết
// khi trạng thái còn cho sửa (`editable_fields` chứa `items`, BE `EDITABLE_BY_STATE`).
// Presentational: chỉ sửa model, không gọi API.
import { computed } from 'vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import {
  DONATION_CONDITION_USED, DONATION_FORM_PROGRAM, DONATION_FORMS, DONATION_ITEM_CONDITIONS,
  DONOR_TYPE_CONTRACTOR, DONOR_TYPE_FOREIGN, DONOR_TYPES,
} from '@/constants/labels'
import type { DonationItem } from '@/types/donation'

export interface DonationFormModel {
  donor_name: string
  donor_type: string
  donor_country: string
  donor_contact: string
  contract_ref: string
  donation_form: string
  program_name: string
  linked_needs_request: string
  receiving_department: string
  conditions_attached: string
  items: DonationItem[]
}

const props = withDefaults(defineProps<{
  /** Mã đề nghị khi sửa (để gắn tệp đính kèm); rỗng khi tạo mới. */
  docname?: string
  disabled?: boolean
  /** Lỗi theo trường từ BE (`onFieldError`). */
  fieldErrors?: Record<string, string>
}>(), { docname: '', disabled: false, fieldErrors: () => ({}) })

const form = defineModel<DonationFormModel>({ required: true })

const hasUsed = computed(() => form.value.items.some(i => i.condition === DONATION_CONDITION_USED))

function addItem(): void {
  form.value.items.push({ device_model: '', model_description: '', qty: 1, condition: 'Mới',
    serial_nos: '', registration_no: '', import_permit_no: '', declared_unit_value: null })
}

function removeItem(i: number): void {
  form.value.items.splice(i, 1)
}

const DT_ITEM = 'IMM Donation Item'
const DT_OFFER = 'IMM Donation Offer'
</script>

<template>
  <div class="space-y-4" data-testid="donation-offer-form">
    <section class="card grid gap-3 p-4 sm:grid-cols-2">
      <h3 class="text-sm font-semibold text-slate-800 sm:col-span-2">Bên tặng và hình thức</h3>
      <label class="text-sm">Tên bên tặng *
        <input
v-model="form.donor_name" aria-label="Tên bên tặng" class="form-input w-full" :disabled="props.disabled"
          :aria-describedby="props.fieldErrors.donor_name ? 'don-err-donor-name' : undefined" />
        <span v-if="props.fieldErrors.donor_name" id="don-err-donor-name" class="text-xs text-danger-700">{{ props.fieldErrors.donor_name }}</span>
      </label>
      <label class="text-sm">Loại bên tặng *
        <select v-model="form.donor_type" aria-label="Loại bên tặng" class="form-input w-full" :disabled="props.disabled">
          <option v-for="t in DONOR_TYPES" :key="t" :value="t">{{ t }}</option>
        </select>
      </label>
      <label v-if="form.donor_type === DONOR_TYPE_FOREIGN" class="text-sm">Quốc gia
        <input v-model="form.donor_country" aria-label="Quốc gia bên tặng" class="form-input w-full" :disabled="props.disabled" />
      </label>
      <label v-if="form.donor_type === DONOR_TYPE_CONTRACTOR" class="text-sm">Hợp đồng / đơn mua kèm theo *
        <SmartSelect id="don-contract-ref" v-model="form.contract_ref" doctype="AC Purchase" :disabled="props.disabled" />
      </label>
      <label class="text-sm sm:col-span-2">Đầu mối liên hệ
        <textarea v-model="form.donor_contact" aria-label="Đầu mối liên hệ" rows="2" class="form-input w-full" :disabled="props.disabled" />
      </label>
      <label class="text-sm">Hình thức *
        <select v-model="form.donation_form" aria-label="Hình thức tài trợ" class="form-input w-full" :disabled="props.disabled">
          <option v-for="f in DONATION_FORMS" :key="f" :value="f">{{ f }}</option>
        </select>
      </label>
      <label v-if="form.donation_form === DONATION_FORM_PROGRAM" class="text-sm">Chương trình, dự án
        <input v-model="form.program_name" aria-label="Chương trình, dự án" class="form-input w-full" :disabled="props.disabled" />
      </label>
      <label class="text-sm">Khoa nhận *
        <SmartSelect id="don-department" v-model="form.receiving_department" doctype="AC Department" :disabled="props.disabled" :has-error="!!props.fieldErrors.receiving_department" />
      </label>
      <p v-if="form.linked_needs_request" class="text-sm text-slate-600">
        Nhu cầu liên quan: <span class="font-mono">{{ form.linked_needs_request }}</span>
      </p>
      <label class="text-sm sm:col-span-2">Điều kiện kèm theo
        <textarea v-model="form.conditions_attached" aria-label="Điều kiện kèm theo" rows="2" class="form-input w-full" :disabled="props.disabled" />
      </label>
    </section>

    <section class="card p-4">
      <div class="mb-3 flex items-center justify-between">
        <h3 class="text-sm font-semibold text-slate-800">Thiết bị ({{ form.items.length }})</h3>
        <button v-if="!props.disabled" type="button" class="btn-secondary text-sm" @click="addItem">+ Thêm thiết bị</button>
      </div>
      <p
v-if="hasUsed" class="mb-3 rounded border border-amber-200 bg-amber-50 p-2 text-sm text-amber-800"
        role="status" data-testid="donation-used-warning">
        Thiết bị đã qua sử dụng chỉ được chấp nhận khi có văn bản cho phép của cơ quan có thẩm quyền.
      </p>
      <p v-if="!form.items.length" class="text-sm text-slate-500">Chưa có thiết bị nào — bấm «Thêm thiết bị» để khai báo.</p>
      <div
v-for="(it, i) in form.items" :key="it.name || `new-${i}`"
        class="mb-3 grid gap-2 rounded border border-slate-200 p-3 sm:grid-cols-4" data-testid="donation-item-row">
        <label class="text-sm sm:col-span-2">Model thiết bị
          <SmartSelect :id="`don-item-model-${i}`" v-model="it.device_model" doctype="IMM Device Model" :disabled="props.disabled" />
        </label>
        <label class="text-sm sm:col-span-2">Mô tả (khi chưa có model)
          <input v-model="it.model_description" :aria-label="`Mô tả thiết bị dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <label class="text-sm">Số lượng *
          <input v-model.number="it.qty" type="number" min="1" :aria-label="`Số lượng dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <label class="text-sm">Tình trạng *
          <select v-model="it.condition" :aria-label="`Tình trạng dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled">
            <option v-for="c in DONATION_ITEM_CONDITIONS" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
        <label class="text-sm">Năm sản xuất
          <input v-model.number="it.manufacture_year" type="number" min="1950" :aria-label="`Năm sản xuất dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <label class="text-sm">Giá trị kê khai / chiếc
          <CurrencyInput v-model="it.declared_unit_value" :aria-label="`Giá trị kê khai dòng ${i + 1}`" :disabled="props.disabled" />
        </label>
        <label class="text-sm">Số lưu hành tại Việt Nam
          <input v-model="it.registration_no" :aria-label="`Số lưu hành dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <label class="text-sm">Số giấy phép nhập khẩu
          <input v-model="it.import_permit_no" :aria-label="`Số giấy phép nhập khẩu dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <label class="text-sm sm:col-span-2">Số serial (mỗi dòng một số)
          <textarea v-model="it.serial_nos" rows="2" :aria-label="`Số serial dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
        </label>
        <template v-if="it.condition === DONATION_CONDITION_USED">
          <label class="text-sm">Số năm sử dụng còn lại
            <input v-model.number="it.remaining_life_years" type="number" min="0" :aria-label="`Số năm sử dụng còn lại dòng ${i + 1}`" class="form-input w-full" :disabled="props.disabled" />
          </label>
          <label class="flex items-center gap-2 text-sm">
            <input
type="checkbox" :checked="!!it.decontamination_confirmed" :disabled="props.disabled"
              @change="it.decontamination_confirmed = ($event.target as HTMLInputElement).checked ? 1 : 0" />
            Đã khử nhiễm
          </label>
          <div class="sm:col-span-2">
            <FileUploadField
              :model-value="it.condition_report_file || ''" :doctype="DT_ITEM" fieldname="condition_report_file"
              :parent-doctype="DT_OFFER" :docname="props.docname" label="Biên bản kiểm tra tình trạng (kỹ thuật)"
              :disabled="props.disabled" @update:model-value="(v: string) => (it.condition_report_file = v)" />
          </div>
        </template>
        <p v-if="it.norm_status" class="text-xs text-slate-500 sm:col-span-3">Đối chiếu định mức: {{ it.norm_status }}</p>
        <div v-if="!props.disabled" class="flex items-end justify-end sm:col-span-4">
          <button type="button" class="btn-ghost text-sm text-danger-700" :aria-label="`Xoá thiết bị dòng ${i + 1}`" @click="removeItem(i)">Xoá dòng</button>
        </div>
      </div>
    </section>
  </div>
</template>
