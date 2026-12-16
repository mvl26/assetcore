<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 BR-14-21/22/23 — Thông tin nguồn bức xạ của hồ sơ xử lý tài sản.
//
// Vì sao có thẻ này: BR-14-22 chặn ngay ở bước gửi hội đồng (bán / phá dỡ thiết bị bức xạ
// khi chưa có văn bản thông báo cơ quan quản lý), nhưng hộp thoại của bước không có ô văn bản
// ⇒ hồ sơ kẹt. Thẻ cho nhập/sửa qua `update_decommission` TRƯỚC khi chuyển bước.
//
// Nhãn + options lấy từ `field_meta` BE (không chép schema). Tệp tải lên qua FileUploadField
// (không có ô gõ đường dẫn). Nút «Sửa» chỉ khi BE trả `can_edit = 1`.
import { computed, ref } from 'vue'
import { useApi } from '@/composables/useApi'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import { fileNameFromUrl } from '@/api/files'
import { updateDecommission, type DecommissionFieldMeta } from '@/api/imm14'
import { formatDate } from '@/utils/formatters'

/** Thứ tự hiển thị — khớp `RADIATION_INFO_FIELDS` (services/imm14.py). */
const FIELDS = [
  'radiation_source_type', 'source_serial', 'source_activity', 'radiation_action',
  'receiving_org', 'receiving_org_license_no', 'regulator_notification_date',
  'regulator_notification_file', 'license_amendment_file',
] as const
type RadField = typeof FIELDS[number]

const props = defineProps<{
  name: string
  record: Record<string, unknown>
  fieldMeta?: Record<string, DecommissionFieldMeta>
  canEdit?: number
}>()
const emit = defineEmits<{ saved: [] }>()

const api = useApi()
const open = ref(false)
const saving = ref(false)
const error = ref('')
const form = ref<Record<RadField, string>>(Object.fromEntries(FIELDS.map((f) => [f, ''])) as Record<RadField, string>)

/** Chỉ hiện trường BE có meta (BE chỉ trả khi hồ sơ là thiết bị bức xạ). */
const fields = computed(() => FIELDS.filter((f) => props.fieldMeta?.[f]))
const labelOf = (f: RadField): string => props.fieldMeta?.[f]?.label ?? f
const typeOf = (f: RadField): string => props.fieldMeta?.[f]?.fieldtype ?? 'Data'
const optionsOf = (f: RadField): string[] => {
  const o = props.fieldMeta?.[f]?.options
  return Array.isArray(o) ? o : []
}

function display(f: RadField): string {
  const v = props.record[f]
  if (v === null || v === undefined || v === '') return '—'
  if (typeOf(f) === 'Date') return formatDate(String(v)) || '—'
  if (typeOf(f) === 'Attach') return fileNameFromUrl(String(v))
  return String(v)
}

function startEdit(): void {
  error.value = ''
  for (const f of FIELDS) {
    const v = props.record[f]
    form.value[f] = v === null || v === undefined ? '' : String(v)
  }
  open.value = true
}

async function save(): Promise<void> {
  const values: Record<string, string> = {}
  for (const f of fields.value) {
    const before = props.record[f] ?? ''
    if (form.value[f] !== String(before)) values[f] = form.value[f]
  }
  if (!Object.keys(values).length) {
    open.value = false
    return
  }
  saving.value = true
  error.value = ''
  const res = await api.run(() => updateDecommission(props.name, values),
    { silentSuccess: true, silentError: true })
  saving.value = false
  if (!res) {
    error.value = api.lastError.value?.message || 'Không lưu được thông tin bức xạ.'
    return
  }
  open.value = false
  emit('saved')
}
</script>

<template>
  <div v-if="fields.length" class="card p-5 mb-5" data-testid="decom-radiation">
    <div class="flex items-center justify-between gap-3 mb-3">
      <h3 class="text-sm font-semibold text-slate-700">Thông tin nguồn bức xạ</h3>
      <button
        v-if="canEdit === 1" type="button" class="btn-ghost text-sm"
        data-testid="decom-radiation-edit" @click="startEdit"
      >Sửa</button>
    </div>
    <dl class="grid gap-x-6 gap-y-4 sm:grid-cols-3 text-sm">
      <div v-for="f in fields" :key="f" :data-testid="`decom-radiation-${f}`">
        <dt class="text-slate-400 mb-0.5">{{ labelOf(f) }}</dt>
        <dd class="text-slate-700 break-words">
          <a
            v-if="typeOf(f) === 'Attach' && record[f]" :href="String(record[f])" target="_blank"
            rel="noopener" class="text-blue-700 hover:underline"
          >{{ display(f) }}</a>
          <template v-else>{{ display(f) }}</template>
        </dd>
      </div>
    </dl>
    <p v-if="!record.regulator_notification_file" class="mt-3 text-xs text-amber-700" data-testid="decom-radiation-hint">
      Bán hoặc phá dỡ thiết bị bức xạ cần văn bản thông báo cơ quan quản lý an toàn bức xạ trước khi gửi hội đồng.
    </p>

    <BaseModal v-if="open" title="Thông tin nguồn bức xạ" size="lg" :error="error" @close="open = false">
      <div class="grid gap-4 sm:grid-cols-2">
        <template v-for="f in fields" :key="f">
          <FileUploadField
            v-if="typeOf(f) === 'Attach'" v-model="form[f]" class="sm:col-span-2"
            doctype="Asset Decommission" :fieldname="f" :docname="name" :label="labelOf(f)"
            :data-testid="`decom-radiation-input-${f}`"
          />
          <div v-else class="flex flex-col gap-1">
            <label :for="`decom-rad-${f}`" class="text-sm text-slate-600">{{ labelOf(f) }}</label>
            <select
              v-if="typeOf(f) === 'Select'" :id="`decom-rad-${f}`" v-model="form[f]"
              class="form-input w-full" :data-testid="`decom-radiation-input-${f}`"
            >
              <option value="">— Chưa chọn —</option>
              <option v-for="o in optionsOf(f)" :key="o" :value="o">{{ o }}</option>
            </select>
            <DateInput
              v-else-if="typeOf(f) === 'Date'" :id="`decom-rad-${f}`" v-model="form[f]"
              :data-testid="`decom-radiation-input-${f}`"
            />
            <input
              v-else :id="`decom-rad-${f}`" v-model="form[f]" type="text" class="form-input w-full"
              :data-testid="`decom-radiation-input-${f}`"
            >
          </div>
        </template>
      </div>
      <template #footer>
        <button type="button" class="btn-ghost text-sm" @click="open = false">Huỷ</button>
        <button
          type="button" class="btn-primary text-sm" :disabled="saving"
          data-testid="decom-radiation-save" @click="save"
        >Lưu</button>
      </template>
    </BaseModal>
  </div>
</template>
