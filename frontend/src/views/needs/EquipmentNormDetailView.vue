<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-01 §P1-E5 (N-04…N-06, N-09) — Quyết định định mức: nhập/sửa, ban hành, công khai.
// Nút chuyển trạng thái theo `allowed_transitions` từ BE (LL-FE-51), không hardcode state.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useImm01Store } from '@/stores/imm01'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import { normPublicExportUrl } from '@/api/imm01'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { normStateClass, normStateLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'
import type { EquipmentNormLine, EquipmentNormPayload } from '@/types/imm01'

const props = defineProps<{ id?: string }>()
const store = useImm01Store()
const router = useRouter()
const { can } = useCapabilities()
const notify = useNotify()

const DT = 'IMM Equipment Norm'
const isNew = computed(() => !props.id)
const doc = computed(() => (isNew.value ? null : store.currentNorm))
const editable = computed(() => isNew.value || !!doc.value?.can_edit)

interface NormForm {
  decision_no: string; decision_date: string; issued_by: string; decision_file: string
  legal_reference: string; valid_from: string; valid_to: string
  published_on: string; publication_url: string; lines: EquipmentNormLine[]
}
const form = reactive<NormForm>({
  decision_no: '', decision_date: '', issued_by: '', decision_file: '',
  legal_reference: 'TT 10/2026/TT-BYT', valid_from: '', valid_to: '',
  published_on: '', publication_url: '', lines: [],
})
const saving = ref(false)
const acting = ref<string | null>(null)
const confirmAction = ref<string | null>(null)
const actionError = ref('')
// Lượt NẠP do VIEW giữ (AC-UX-044) + lỗi nạp riêng — lỗi lưu/chuyển KHÔNG làm trắng trang.
const loading = ref(false)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

function fillForm(): void {
  const d = doc.value
  if (!d) return
  Object.assign(form, {
    decision_no: d.decision_no || '', decision_date: d.decision_date || '',
    issued_by: d.issued_by || '', decision_file: d.decision_file || '',
    legal_reference: d.legal_reference || '', valid_from: d.valid_from || '',
    valid_to: d.valid_to || '', published_on: d.published_on || '',
    publication_url: d.publication_url || '',
    lines: d.lines.map(l => ({ ...l })),
  })
}

async function load(): Promise<void> {
  loadError.value = null
  loading.value = true
  try {
    await store.ensureTypeOptions()
    if (props.id) {
      const res = await store.fetchNorm(props.id)
      if (res) fillForm()
      else loadError.value = store.lastApiError
    } else if (form.lines.length === 0) {
      addLine()
    }
  } finally {
    loading.value = false
  }
}

function openConfirm(action: string): void {
  actionError.value = ''
  confirmAction.value = action
}

function addLine(): void {
  form.lines.push({ equipment_type: '', department: '', max_quantity: 1, max_unit_price: null, basis_note: '' })
}

function removeLine(i: number): void {
  form.lines.splice(i, 1)
}

function payload(): EquipmentNormPayload {
  return {
    decision_no: form.decision_no, decision_date: form.decision_date || null,
    issued_by: form.issued_by || null, decision_file: form.decision_file || null,
    legal_reference: form.legal_reference || null, valid_from: form.valid_from,
    valid_to: form.valid_to || null,
    lines: form.lines.map(l => ({
      equipment_type: l.equipment_type, department: l.department || null,
      max_quantity: Number(l.max_quantity) || 0, max_unit_price: l.max_unit_price || null,
      basis_note: l.basis_note || null,
    })),
  }
}

async function save(): Promise<void> {
  saving.value = true
  const res = await store.saveNorm(props.id || null, payload())
  saving.value = false
  if (!res) {
    notify.fromError(store.lastApiError)
    return
  }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'quyết định định mức' } })
  if (isNew.value) {
    router.replace({ name: 'EquipmentNormDetail', params: { id: res.name } })
  } else {
    fillForm()
  }
}

async function savePublication(): Promise<boolean> {
  if (!props.id) return false
  const res = await store.saveNorm(props.id, {
    published_on: form.published_on || null, publication_url: form.publication_url || null,
  })
  return !!res
}

async function runAction(action: string): Promise<void> {
  if (!props.id) return
  actionError.value = ''
  acting.value = action
  // «Công khai» cần ngày + nơi công khai (BR-01-20) — lưu trước khi chuyển.
  const ok = action !== 'Công khai' || (await savePublication())
  const res = ok ? await store.applyNormAction(props.id, action) : null
  acting.value = null
  if (!res) {
    // Lỗi hiện NGAY TRONG hộp thoại (lớp phủ che banner trang) — hộp thoại giữ nguyên.
    actionError.value = store.lastApiError?.message || 'Không thực hiện được thao tác.'
    return
  }
  confirmAction.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `trạng thái «${normStateLabel(res.workflow_state)}»` } })
  await store.fetchNorm(props.id)
  fillForm()
}

function exportPublic(): void {
  if (props.id) window.open(normPublicExportUrl(props.id), '_blank')
}

watch(() => props.id, load)
onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="isNew ? form : doc"
    entity-label="quyết định định mức"
    :record-id="props.id"
    back-label="Về danh sách định mức"
    @retry="load()"
    @back="router.push({ name: 'EquipmentNormList' })">
    <template #title>
    <PageHeader :back-to="{ name: 'EquipmentNormList' }" back-label="← Danh sách định mức"
      :title="isNew ? 'Nhập quyết định định mức' : `Quyết định ${doc?.decision_no || props.id}`"
      subtitle="TT 10/2026/TT-BYT — định mức là số lượng tối đa theo chủng loại, theo khoa hoặc toàn viện.">
      <template #actions>
        <span v-if="doc" class="rounded px-2 py-0.5 text-xs font-medium" :class="normStateClass(doc.workflow_state)">
          {{ normStateLabel(doc.workflow_state) }}
        </span>
        <button v-if="doc && ['Issued', 'Published'].includes(doc.workflow_state)" class="btn-ghost text-sm" @click="exportPublic">
          Xuất bản công khai (.xlsx)
        </button>
      </template>
    </PageHeader>
    </template>

    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
        <button v-if="editable && (isNew ? can('norm.create') : can('norm.write'))" class="btn-primary text-sm"
          :disabled="saving" @click="save">
          {{ saving ? 'Đang lưu…' : 'Lưu' }}
        </button>
        <button v-for="t in doc?.allowed_transitions || []" :key="t.action" class="btn-secondary text-sm"
          :disabled="!!acting" @click="openConfirm(t.action)">
          {{ acting === t.action ? 'Đang xử lý…' : t.action }}
        </button>
      </div>
    </template>

      <div v-if="doc?.overlaps?.length" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" role="status">
        Khi ban hành, các quyết định sau có dòng trùng chủng loại và khoa sẽ chuyển sang «Đã bị thay thế»:
        <ul class="mt-1 list-disc pl-5">
          <li v-for="o in doc.overlaps" :key="`${o.norm}-${o.equipment_type}-${o.department}`">
            {{ o.decision_no }} — {{ store.typeName(o.equipment_type) }}
          </li>
        </ul>
      </div>
      <div v-if="doc?.superseded_by" class="mb-3 rounded border border-slate-200 bg-slate-50 p-3 text-sm">
        Đã bị thay thế bởi
        <router-link :to="{ name: 'EquipmentNormDetail', params: { id: doc.superseded_by } }" class="text-emerald-700 underline">
          quyết định mới
        </router-link>.
      </div>

      <section class="card mb-4 grid gap-3 p-4 sm:grid-cols-2">
        <label class="text-sm">Số quyết định *
          <input v-model="form.decision_no" class="form-input w-full" :disabled="!editable" />
        </label>
        <label class="text-sm">Ngày quyết định
          <DateInput v-model="form.decision_date" :disabled="!editable" />
        </label>
        <label class="text-sm">Người ký / cơ quan ban hành
          <input v-model="form.issued_by" class="form-input w-full" :disabled="!editable" />
        </label>
        <label class="text-sm">Căn cứ pháp lý
          <input v-model="form.legal_reference" class="form-input w-full" :disabled="!editable" />
        </label>
        <label class="text-sm">Hiệu lực từ ngày *
          <DateInput v-model="form.valid_from" :disabled="!editable" />
        </label>
        <label class="text-sm">Hiệu lực đến ngày
          <DateInput v-model="form.valid_to" :disabled="!editable" />
          <span class="block text-xs text-slate-500">Bỏ trống: hệ thống tính theo thời hạn mặc định trong tham số pháp lý.</span>
        </label>
        <div class="sm:col-span-2">
          <FileUploadField v-model="form.decision_file" :doctype="DT" fieldname="decision_file"
            :docname="props.id || ''" label="Tệp quyết định đã ký (bắt buộc để ban hành)" :disabled="!editable" />
        </div>
      </section>

      <section class="card mb-4 p-4">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="text-sm font-semibold">Dòng định mức ({{ form.lines.length }})</h2>
          <button v-if="editable" class="btn-ghost text-sm" @click="addLine">+ Thêm dòng</button>
        </div>
        <p v-if="form.lines.length === 0" class="text-sm text-slate-500">Chưa có dòng nào.</p>
        <div v-else class="overflow-x-auto">
          <table class="data-table">
            <thead>
              <tr>
                <th>Chủng loại *</th><th>Khoa (trống = toàn viện)</th><th class="num">Số lượng tối đa *</th>
                <th class="num">Đơn giá tối đa</th><th>Căn cứ</th><th v-if="editable"></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(l, i) in form.lines" :key="i">
                <td>
                  <!-- C10: bảng tự co cột ⇒ ô chọn bị bóp, cắt chữ tên chủng loại; giữ bề rộng tối thiểu + title đủ tên. -->
                  <select v-if="editable" v-model="l.equipment_type" class="form-input w-full min-w-[16rem]" data-testid="norm-line-type"
                    :title="l.equipment_type ? store.typeName(l.equipment_type) : ''" :aria-label="`Chủng loại dòng ${i + 1}`">
                    <option value="" disabled>— Chọn —</option>
                    <option v-for="t in store.typeOptions" :key="t.name" :value="t.name">{{ t.type_name }}</option>
                  </select>
                  <span v-else>{{ l.equipment_type_name || store.typeName(l.equipment_type) }}</span>
                </td>
                <td>
                  <SmartSelect v-if="editable" v-model="l.department" doctype="AC Department" placeholder="Toàn viện" />
                  <span v-else>{{ l.department ? (l.department_name || l.department) : 'Toàn viện' }}</span>
                </td>
                <td class="num">
                  <input v-if="editable" v-model.number="l.max_quantity" type="number" min="1" class="form-input w-24 text-right"
                    :aria-label="`Số lượng tối đa dòng ${i + 1}`" />
                  <span v-else>{{ l.max_quantity }}</span>
                </td>
                <td class="num">
                  <CurrencyInput v-if="editable" v-model="l.max_unit_price" :aria-label="`Đơn giá tối đa dòng ${i + 1}`" />
                  <span v-else>{{ l.max_unit_price ? formatCurrency(l.max_unit_price) : '—' }}</span>
                </td>
                <td>
                  <input v-if="editable" v-model="l.basis_note" class="form-input w-full" :aria-label="`Căn cứ dòng ${i + 1}`" />
                  <span v-else>{{ l.basis_note || '—' }}</span>
                </td>
                <td v-if="editable">
                  <button class="text-sm text-red-600 hover:underline" :aria-label="`Xoá dòng ${i + 1}`" @click="removeLine(i)">Xoá</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="doc && (doc.can_publish_edit || doc.workflow_state === 'Published')" class="card mb-4 grid gap-3 p-4 sm:grid-cols-2">
        <h2 class="text-sm font-semibold sm:col-span-2">Công khai (TT 10/2026/TT-BYT)</h2>
        <label class="text-sm">Ngày công khai
          <DateInput v-model="form.published_on" :disabled="!doc.can_publish_edit" />
        </label>
        <label class="text-sm">Nơi công khai (đường dẫn trang thông tin)
          <input v-model="form.publication_url" type="url" class="form-input w-full" :disabled="!doc.can_publish_edit" />
        </label>
        <p v-if="doc.workflow_state === 'Published'" class="text-xs text-slate-500 sm:col-span-2">
          Đã công khai ngày {{ formatDate(doc.published_on) }}.
        </p>
      </section>

      <p v-if="doc && !isNew && !(doc.allowed_transitions || []).length && ['Draft', 'Pending Approval', 'Issued'].includes(doc.workflow_state)"
        class="mt-2 text-right text-xs text-slate-500">
        Bạn không có quyền chuyển trạng thái quyết định này — liên hệ Trưởng phòng quản lý định mức.
      </p>

    <BaseModal v-if="confirmAction" :title="`Xác nhận: ${confirmAction}`" size="sm" :error="actionError" @close="confirmAction = null">
      <p class="text-sm">Thực hiện «{{ confirmAction }}» cho quyết định {{ doc?.decision_no }}?</p>
      <template #footer>
        <button class="btn-ghost text-sm" @click="confirmAction = null">Huỷ</button>
        <button class="btn-primary text-sm" :disabled="!!acting" @click="runAction(confirmAction)">Đồng ý</button>
      </template>
    </BaseModal>
  </DetailPageShell>
</template>
