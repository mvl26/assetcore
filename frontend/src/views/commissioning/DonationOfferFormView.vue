<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.3 (UC-04-E7-01, BR-04-30/31) — Ghi nhận đề nghị tài trợ, viện trợ, tặng cho.
// `?from_needs_request=<mã>` ⇒ BE điền sẵn khoa nhận + model từ nhu cầu (G-E7-06).
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDonationStore } from '@/stores/donation'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DonationOfferForm, { type DonationFormModel } from '@/components/commissioning/DonationOfferForm.vue'
import { DONATION_FORMS, DONOR_TYPES } from '@/constants/labels'

const store = useDonationStore()
const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const notify = useNotify()

const fromNeeds = typeof route.query.from_needs_request === 'string' ? route.query.from_needs_request : ''

const form = ref<DonationFormModel>({
  donor_name: '', donor_type: DONOR_TYPES[0], donor_country: '', donor_contact: '',
  contract_ref: '', donation_form: DONATION_FORMS[0], program_name: '',
  linked_needs_request: fromNeeds, receiving_department: '', conditions_attached: '',
  items: [{ device_model: '', model_description: '', qty: 1, condition: 'Mới' }],
})
const fieldErrors = reactive<Record<string, string>>({})
/** Lỗi lần lưu gần nhất (message thật của BE) — banner có «Thử lại» gửi lại đúng dữ liệu. */
const saveError = ref('')

/** Kiểm tra tối thiểu phía giao diện — BE vẫn là nơi quyết định (BR-04-30). */
const missing = computed(() => {
  const out: string[] = []
  if (!form.value.donor_name.trim()) out.push('tên bên tặng')
  if (!form.value.receiving_department) out.push('khoa nhận')
  if (!form.value.items.length) out.push('ít nhất một thiết bị')
  return out
})

function payload(): Record<string, unknown> {
  const f = form.value
  const out: Record<string, unknown> = {
    donor_name: f.donor_name.trim(), donor_type: f.donor_type, donation_form: f.donation_form,
    receiving_department: f.receiving_department, donor_contact: f.donor_contact,
    conditions_attached: f.conditions_attached,
    items: f.items.map(i => ({
      device_model: i.device_model || null, model_description: i.model_description || '',
      qty: Number(i.qty) || 1, condition: i.condition, manufacture_year: i.manufacture_year || null,
      serial_nos: i.serial_nos || '', registration_no: i.registration_no || '',
      import_permit_no: i.import_permit_no || '', declared_unit_value: i.declared_unit_value || 0,
      remaining_life_years: i.remaining_life_years || null,
      decontamination_confirmed: i.decontamination_confirmed ? 1 : 0,
      condition_report_file: i.condition_report_file || '',
    })),
  }
  if (f.donor_country) out.donor_country = f.donor_country
  if (f.contract_ref) out.contract_ref = f.contract_ref
  if (f.program_name) out.program_name = f.program_name
  return out
}

async function save(): Promise<void> {
  for (const k of Object.keys(fieldErrors)) delete fieldErrors[k]
  saveError.value = ''
  const res = await store.create(payload(), fromNeeds)
  if (!res) {
    const fields = store.lastApiError?.fields
    if (fields) Object.assign(fieldErrors, fields)
    saveError.value = store.lastApiError?.message || 'Không lưu được đề nghị tài trợ.'
    notify.fromError(store.lastApiError)
    return
  }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'đề nghị tài trợ' } })
  router.replace({ name: 'DonationOfferDetail', params: { id: res.name } })
}
</script>

<template>
  <div class="page-container" data-testid="donation-offer-form-view">
    <PageHeader
      :back-to="{ name: 'DonationOfferList' }" back-label="← Danh sách đề nghị tài trợ"
      title="Ghi nhận đề nghị tài trợ, viện trợ, tặng cho"
      subtitle="Sau khi lưu, hệ thống chụp bộ tiêu chí đánh giá từ mẫu mặc định để kỹ thuật chấm." />

    <p v-if="!can('donation.create')" class="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" role="status">
      Bạn chưa được cấp quyền ghi nhận đề nghị tài trợ. Liên hệ quản trị nếu cần.
    </p>
    <template v-else>
      <div
        v-if="saveError" class="mb-3 flex flex-wrap items-center gap-2 rounded border border-danger-500 bg-danger-50 p-3 text-sm text-danger-700"
        role="alert" data-testid="donation-save-error">
        <span class="flex-1">{{ saveError }}</span>
        <button class="btn-secondary text-sm" :disabled="store.saving || missing.length > 0" @click="save">Thử lại</button>
      </div>
      <DonationOfferForm v-model="form" :field-errors="fieldErrors" />
      <div class="mt-4 flex flex-wrap items-center justify-end gap-2">
        <span v-if="missing.length" class="text-xs text-slate-500" data-testid="donation-form-missing">Còn thiếu: {{ missing.join(', ') }}</span>
        <router-link :to="{ name: 'DonationOfferList' }" class="btn-ghost text-sm">Huỷ</router-link>
        <button class="btn-primary text-sm" :disabled="store.saving || missing.length > 0" @click="save">
          {{ store.saving ? 'Đang lưu…' : 'Lưu đề nghị' }}
        </button>
      </div>
    </template>
  </div>
</template>
