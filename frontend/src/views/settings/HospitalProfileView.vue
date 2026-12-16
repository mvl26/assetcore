<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1 §11.1 — «Hồ sơ bệnh viện» (việc #7 bản đối chiếu P1, docs/imm-00/06 §P1-HP).
// Xem cho mọi người có `hospital_profile.read`; sửa khi BE trả `can_edit` (cap
// `hospital_profile.write` ⇒ DocPerm ghi của IMM Hospital Profile). Lựa chọn Select lấy từ BE.
import { computed, onMounted, ref, watch } from 'vue'
import { useHospitalProfileStore } from '@/stores/hospitalProfile'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import ErrorState from '@/components/ui/ErrorState.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import ProfileRuleTable, { type RuleColumn } from '@/components/settings/ProfileRuleTable.vue'
import type {
  HospitalProfileValues, ProfileTableKey, ProfileTableRow,
} from '@/types/hospitalProfile'

const store = useHospitalProfileStore()
const notify = useNotify()

const values = ref<HospitalProfileValues>({})
const tables = ref<Record<ProfileTableKey, ProfileTableRow[]>>({
  holidays: [], report_deadlines: [], disposal_authority_rules: [], donation_authority_rules: [],
})
const canEdit = computed(() => !!store.profile?.can_edit)
const opts = (key: string): string[] => store.profile?.options[key] ?? []

watch(() => store.profile, (p) => {
  if (!p) return
  values.value = { ...p.values }
  for (const k of Object.keys(tables.value) as ProfileTableKey[]) {
    tables.value[k] = (p.tables[k] ?? []).map(r => ({ ...r }))
  }
}, { immediate: true })

const MISSING_LABEL: Record<string, string> = {
  ownership_type: 'Loại hình sở hữu', accounting_regime: 'Chế độ kế toán', governing_body: 'Cơ quan chủ quản',
}
const missingText = computed(() => (store.profile?.missing ?? []).map(f => MISSING_LABEL[f] ?? f).join(', '))

// ── Trường đơn: khai báo theo nhóm, kiểu ô theo nguồn ──────────────────────────
type FieldDef = { key: keyof HospitalProfileValues; label: string; type: 'text' | 'select' | 'check'; hint?: string }
const SECTIONS: { title: string; hint?: string; fields: FieldDef[] }[] = [
  { title: 'Loại hình bệnh viện và cơ quan chủ quản', fields: [
    { key: 'ownership_type', label: 'Loại hình sở hữu', type: 'select' },
    { key: 'public_asset_rules_apply', label: 'Áp dụng quy định tài sản công (NĐ 186/2025)', type: 'check',
      hint: 'Tự bật khi chọn Công lập; có thể chỉnh tay.' },
    { key: 'governing_body', label: 'Cơ quan chủ quản', type: 'text' },
    { key: 'governing_level', label: 'Cấp cơ quan chủ quản', type: 'select' },
    { key: 'autonomy_level', label: 'Mức tự chủ tài chính', type: 'select' },
  ] },
  { title: 'Chế độ kế toán', fields: [
    { key: 'accounting_regime', label: 'Chế độ kế toán', type: 'select' },
    { key: 'company', label: 'Công ty kế toán (ERPNext)', type: 'text', hint: 'Để trống nếu chưa nối kế toán ERPNext.' },
  ] },
  { title: 'Tài chính & kê khai', fields: [
    { key: 'norm_check_enabled', label: 'Kiểm tra định mức TT 10/2026 khi lập đề xuất', type: 'check' },
    { key: 'wear_posting_frequency', label: 'Tần suất ghi sổ hao mòn', type: 'select' },
    { key: 'pause_wear_when_out_of_service', label: 'Dừng tính hao mòn khi ngừng sử dụng', type: 'check' },
    { key: 'erpnext_posting_enabled', label: 'Bật bút toán sang ERPNext', type: 'check' },
  ] },
]

function display(f: FieldDef): string {
  const v = values.value[f.key]
  if (f.type === 'check') return Number(v) ? 'Có' : 'Không'
  return v ? String(v) : '—'
}

// ── Bảng con ───────────────────────────────────────────────────────────────────
const holidayCols = computed<RuleColumn[]>(() => [
  { key: 'holiday_date', label: 'Ngày', type: 'date', required: true },
  { key: 'description', label: 'Mô tả', type: 'text' },
  { key: 'legal_reference', label: 'Căn cứ', type: 'text' },
])
const deadlineCols = computed<RuleColumn[]>(() => [
  { key: 'report_code', label: 'Mã báo cáo', type: 'text', required: true },
  { key: 'report_name', label: 'Tên báo cáo', type: 'text', required: true },
  { key: 'frequency', label: 'Kỳ nộp', type: 'select', options: opts('report_deadlines.frequency') },
  { key: 'due_month', label: 'Tháng (kỳ Năm)', type: 'number' },
  { key: 'due_day', label: 'Ngày', type: 'number', required: true },
  { key: 'remind_days_before', label: 'Nhắc trước (ngày)', type: 'number' },
  { key: 'notify_role', label: 'Vai trò nhận nhắc', type: 'text' },
  { key: 'legal_reference', label: 'Căn cứ', type: 'text' },
  { key: 'is_active', label: 'Áp dụng', type: 'check' },
  { key: 'last_reminded_for', label: 'Đã nhắc cho hạn', type: 'readonly-date' },
])
const disposalCols = computed<RuleColumn[]>(() => [
  { key: 'disposal_type', label: 'Hình thức', type: 'select', options: opts('disposal_authority_rules.disposal_type') },
  { key: 'min_original_cost', label: 'Nguyên giá từ', type: 'currency' },
  { key: 'max_original_cost', label: 'Nguyên giá đến', type: 'currency' },
  { key: 'authority_level', label: 'Thẩm quyền', type: 'select', options: opts('disposal_authority_rules.authority_level') },
  { key: 'legal_reference', label: 'Căn cứ', type: 'text', required: true },
  { key: 'effective_from', label: 'Hiệu lực từ', type: 'date', required: true },
  { key: 'effective_to', label: 'Hiệu lực đến', type: 'date' },
  { key: 'decision_file', label: 'Quyết định', type: 'file' },
])
const donationCols = computed<RuleColumn[]>(() => [
  { key: 'donation_form', label: 'Hình thức', type: 'select', options: opts('donation_authority_rules.donation_form') },
  { key: 'min_value', label: 'Giá trị từ', type: 'currency' },
  { key: 'max_value', label: 'Giá trị đến', type: 'currency' },
  { key: 'authority_level', label: 'Thẩm quyền', type: 'select', options: opts('donation_authority_rules.authority_level') },
  { key: 'legal_reference', label: 'Căn cứ', type: 'text', required: true },
  { key: 'effective_from', label: 'Hiệu lực từ', type: 'date', required: true },
  { key: 'effective_to', label: 'Hiệu lực đến', type: 'date' },
  { key: 'decision_file', label: 'Quyết định', type: 'file' },
])

/** Kiểm tra của app (form `novalidate`): ô bắt buộc trong bảng con còn trống ⇒ báo tiếng
 *  Việt theo bảng + dòng, thay bong bóng trình duyệt "Please fill out this field.". */
const TABLE_TITLE: Record<ProfileTableKey, string> = {
  holidays: 'Ngày nghỉ', report_deadlines: 'Hạn nộp báo cáo',
  disposal_authority_rules: 'Thẩm quyền thanh lý', donation_authority_rules: 'Thẩm quyền tiếp nhận tài trợ',
}
function missingCells(): string[] {
  const cols: Record<ProfileTableKey, RuleColumn[]> = {
    holidays: holidayCols.value, report_deadlines: deadlineCols.value,
    disposal_authority_rules: disposalCols.value, donation_authority_rules: donationCols.value,
  }
  const out: string[] = []
  for (const k of Object.keys(cols) as ProfileTableKey[]) {
    tables.value[k].forEach((r, i) => {
      const empty = cols[k].filter(c => c.required && (r[c.key] === null || r[c.key] === undefined
        || String(r[c.key]).trim() === '')).map(c => c.label)
      if (empty.length) out.push(`${TABLE_TITLE[k]} dòng ${i + 1}: ${empty.join(', ')}`)
    })
  }
  return out
}
const formError = ref('')
async function save(): Promise<void> {
  const missing = missingCells()
  formError.value = missing.length ? `Vui lòng nhập đủ — ${missing.join('; ')}.` : ''
  if (missing.length) return
  const res = await store.save({ values: values.value, tables: tables.value, modified: store.profile?.modified ?? null })
  if (res) notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'hồ sơ bệnh viện' } })
  else notify.fromError(store.lastApiError)
}

onMounted(() => store.fetch())
</script>

<template>
  <div class="mx-auto max-w-6xl p-4">
    <PageHeader title="Hồ sơ bệnh viện"
                subtitle="Cấu hình dùng chung để các phân hệ áp đúng quy định: loại hình, chế độ kế toán, phân cấp thẩm quyền, lịch nghỉ, hạn nộp báo cáo." />

    <SkeletonLoader v-if="store.loading && !store.profile" />
    <ErrorState v-else-if="store.error" :message="store.error" @retry="store.fetch()" />
    <form v-else-if="store.profile" class="space-y-4" data-testid="hospital-profile-form" novalidate @submit.prevent="save">
      <p v-if="!store.profile.is_complete" class="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" data-testid="profile-incomplete">
        Hồ sơ chưa đủ — còn thiếu: {{ missingText }}. Kiểm kê, thanh lý, tài trợ và kê khai tài chính sẽ bị chặn cho tới khi khai đủ.
      </p>

      <section v-for="s in SECTIONS" :key="s.title" class="rounded-lg border border-slate-200 bg-white p-4">
        <h2 class="mb-3 text-base font-semibold text-slate-800">{{ s.title }}</h2>
        <div class="grid gap-3 sm:grid-cols-2">
          <div v-for="f in s.fields" :key="f.key" class="text-sm">
            <label :for="`hp-${f.key}`" class="block text-xs text-slate-500">{{ f.label }}</label>
            <template v-if="canEdit">
              <select v-if="f.type === 'select'" :id="`hp-${f.key}`" v-model="values[f.key]" class="form-input w-full">
                <option value="">— Chưa chọn —</option>
                <option v-for="o in opts(f.key)" :key="o" :value="o">{{ o }}</option>
              </select>
              <input v-else-if="f.type === 'check'" :id="`hp-${f.key}`" type="checkbox" :checked="!!Number(values[f.key])"
                     @change="values[f.key] = (($event.target as HTMLInputElement).checked ? 1 : 0) as never" />
              <input v-else :id="`hp-${f.key}`" v-model="values[f.key]" class="form-input w-full" />
            </template>
            <p v-else :id="`hp-${f.key}`" class="font-medium text-slate-800">{{ display(f) }}</p>
            <p v-if="f.hint" class="text-xs text-slate-400">{{ f.hint }}</p>
          </div>
        </div>
      </section>

      <section class="rounded-lg border border-slate-200 bg-white p-4">
        <h2 class="mb-1 text-base font-semibold text-slate-800">Lịch nghỉ lễ</h2>
        <p class="mb-3 text-xs text-slate-500">Dùng để tính hạn theo ngày làm việc (nghỉ Thứ Bảy, Chủ nhật và các ngày dưới đây).</p>
        <ProfileRuleTable v-model:rows="tables.holidays" :columns="holidayCols" :editable="canEdit"
                          empty-text="Chưa khai ngày nghỉ lễ nào." add-label="Thêm ngày nghỉ" />
      </section>

      <section class="rounded-lg border border-slate-200 bg-white p-4" data-testid="report-deadlines">
        <h2 class="mb-1 text-base font-semibold text-slate-800">Hạn nộp báo cáo</h2>
        <p class="mb-3 text-xs text-slate-500">
          Hạn nộp kê khai do kế toán và cơ quan chủ quản xác nhận — hệ thống không tự đặt hạn. Bảng trống thì không gửi nhắc.
          Kỳ Năm dùng tháng + ngày; kỳ Quý nhắc theo ngày của tháng đầu quý; kỳ Tháng nhắc hằng tháng.
        </p>
        <ProfileRuleTable v-model:rows="tables.report_deadlines" :columns="deadlineCols" :editable="canEdit"
                          empty-text="Chưa khai hạn nộp báo cáo nào." add-label="Thêm hạn nộp" />
      </section>

      <section class="rounded-lg border border-slate-200 bg-white p-4">
        <h2 class="mb-3 text-base font-semibold text-slate-800">Phân cấp thẩm quyền xử lý tài sản</h2>
        <div class="mb-3 text-sm">
          <label for="hp-default_proceeds_handling" class="block text-xs text-slate-500">Xử lý tiền thu mặc định</label>
          <select v-if="canEdit" id="hp-default_proceeds_handling" v-model="values.default_proceeds_handling" class="form-input w-full sm:w-1/2">
            <option value="">— Chưa chọn —</option>
            <option v-for="o in opts('default_proceeds_handling')" :key="o" :value="o">{{ o }}</option>
          </select>
          <p v-else id="hp-default_proceeds_handling" class="font-medium">{{ values.default_proceeds_handling || '—' }}</p>
        </div>
        <ProfileRuleTable v-model:rows="tables.disposal_authority_rules" :columns="disposalCols" :editable="canEdit"
                          empty-text="Chưa khai phân cấp thẩm quyền thanh lý (bệnh viện khai khi triển khai)." add-label="Thêm mức thẩm quyền" />
      </section>

      <section class="rounded-lg border border-slate-200 bg-white p-4">
        <h2 class="mb-3 text-base font-semibold text-slate-800">Thẩm quyền tiếp nhận tài trợ</h2>
        <ProfileRuleTable v-model:rows="tables.donation_authority_rules" :columns="donationCols" :editable="canEdit"
                          empty-text="Chưa khai thẩm quyền tiếp nhận tài trợ." add-label="Thêm mức thẩm quyền" />
        <p v-if="canEdit" class="mt-2 text-xs text-slate-400">Tệp quyết định đính kèm qua bản ghi gốc; dòng đã có giữ nguyên tệp khi lưu.</p>
      </section>

      <p v-if="formError" class="text-sm text-danger-600" role="alert" data-testid="hospital-profile-form-error">{{ formError }}</p>
      <div v-if="canEdit" class="flex justify-end">
        <button type="submit" class="btn-primary" :disabled="store.saving">Lưu hồ sơ</button>
      </div>
    </form>
  </div>
</template>
