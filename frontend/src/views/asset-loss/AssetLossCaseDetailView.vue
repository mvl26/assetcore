<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (L-02…L-04) — Hồ sơ tài sản bị mất: giá trị sổ, nguyên nhân, người chịu trách
// nhiệm, bồi thường, cấp thẩm quyền, quyết định, ngày ghi giảm sổ, ghi chú tìm thấy.
// Nút workflow theo `allowed_transitions`; sửa theo cờ `can_edit` (GATE-8 / LL-FE-51).
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import AssetContextCard from '@/components/asset/AssetContextCard.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import { LOSS_AUTHORITY_LEVELS, lossCaseStateClass, lossCaseStateLabel } from '@/constants/labels'
import { formatCurrency, formatDate } from '@/utils/formatters'
import type { LossResponsiblePerson } from '@/types/imm05'

const props = defineProps<{ id: string }>()
const store = useStocktakeStore()
const router = useRouter()
const notify = useNotify()

const DT = 'IMM Asset Loss Case'
const doc = computed(() => store.currentLoss)
const state = computed(() => doc.value?.workflow_state || doc.value?.status || 'Draft')
/** Sau «Ghi nhận quyết định» (docstatus 1) BE chỉ còn nhận ngày ghi giảm sổ + tệp quyết định. */
const submitted = computed(() => doc.value?.docstatus === 1)
const canEdit = computed(() => !!doc.value?.can_edit)
const editInvestigation = computed(() => canEdit.value && !submitted.value)

const form = reactive({
  cause: '', compensation_amount: null as number | null, proposal_form_file: '', authority_level: '',
  decision_no: '', decision_date: '', decision_file: '', book_writeoff_date: '', found_note: '',
  responsible_persons: [] as LossResponsiblePerson[],
})

const loading = ref(false)
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

function fillForm(): void {
  const d = doc.value
  if (!d) return
  form.cause = d.cause || ''
  form.compensation_amount = d.compensation_amount ?? null
  form.proposal_form_file = d.proposal_form_file || ''
  form.authority_level = d.authority_level || ''
  form.decision_no = d.decision_no || ''
  form.decision_date = d.decision_date || ''
  form.decision_file = d.decision_file || ''
  form.book_writeoff_date = d.book_writeoff_date || ''
  form.found_note = d.found_note || ''
  form.responsible_persons = (d.responsible_persons || []).map(p => ({ ...p }))
}

async function load(): Promise<void> {
  loadError.value = null
  loading.value = true
  try {
    const res = await store.fetchLoss(props.id)
    if (res) fillForm()
    else loadError.value = store.lastApiError
  } finally {
    loading.value = false
  }
}

function payload(): Record<string, unknown> {
  if (submitted.value) return { book_writeoff_date: form.book_writeoff_date || null, decision_file: form.decision_file || null }
  return {
    ...form,
    compensation_amount: form.compensation_amount ?? null,
    responsible_persons: form.responsible_persons.filter(p => p.person_name?.trim()),
  }
}

async function save(): Promise<void> {
  const res = await store.updateLoss(props.id, payload())
  if (!res) { notify.fromError(store.lastApiError); return }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'hồ sơ tài sản bị mất' } })
  fillForm()
}

function addPerson(): void {
  form.responsible_persons.push({ person_name: '', position: '', liability_amount: null })
}

// ── Workflow ──
const confirmAction = ref<string | null>(null)
const actionError = ref('')
function openConfirm(action: string): void {
  actionError.value = ''
  confirmAction.value = action
}
async function runAction(action: string): Promise<void> {
  actionError.value = ''
  // Lưu thay đổi đang soạn trước khi chuyển (BE kiểm điều kiện trên bản đã lưu).
  if (canEdit.value) {
    const saved = await store.updateLoss(props.id, payload())
    if (!saved) {
      actionError.value = store.lastApiError?.message || 'Không lưu được hồ sơ.'
      return
    }
  }
  const res = await store.transitionLoss(props.id, action)
  if (!res) {
    actionError.value = store.lastApiError?.message || 'Không thực hiện được thao tác.'
    return
  }
  confirmAction.value = null
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `trạng thái «${lossCaseStateLabel(res.workflow_state)}»` } })
  fillForm()
}

const overdue = computed(() => (doc.value?.days_to_deadline ?? 0) < 0)

watch(() => props.id, load)
onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="doc"
    entity-label="hồ sơ tài sản bị mất"
    :record-id="props.id"
    back-label="Về danh sách hồ sơ tài sản bị mất"
    @retry="load()"
    @back="router.push({ name: 'AssetLossCaseList' })">
    <template #title>
      <PageHeader
        :back-to="{ name: 'AssetLossCaseList' }" back-label="← Danh sách hồ sơ tài sản bị mất"
        :title="`Tài sản bị mất: ${doc?.asset_name || doc?.asset || props.id}`"
        :subtitle="doc ? `${doc.department_name || 'Chưa gán khoa'} · phát hiện ${formatDate(doc.discovered_date)}` : ''">
        <template #actions>
          <span v-if="doc" class="rounded px-2 py-0.5 text-xs font-medium" :class="lossCaseStateClass(state)">
            {{ lossCaseStateLabel(state) }}
          </span>
        </template>
      </PageHeader>
    </template>

    <template #side>
      <AssetContextCard :asset="doc?.asset" />
    </template>

    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
      <button v-if="canEdit" class="btn-primary text-sm" :disabled="store.saving" @click="save">
        {{ store.saving ? 'Đang lưu…' : 'Lưu' }}
      </button>
      <button
        v-for="t in doc?.allowed_transitions || []" :key="t.action" class="btn-secondary text-sm"
        :disabled="store.saving" @click="openConfirm(t.action)">
        {{ t.action }}
      </button>
    </div>
    </template>

    <div v-if="doc && overdue" class="mb-3 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="status" data-testid="alc-overdue">
      Quá hạn điều tra {{ -(doc.days_to_deadline ?? 0) }} ngày (hạn {{ formatDate(doc.investigation_deadline) }}).
    </div>

    <template v-if="doc">
      <dl class="card mb-4 grid gap-2 p-4 text-sm sm:grid-cols-3" data-testid="alc-book">
        <div><dt class="text-xs text-slate-500">Mã tài sản</dt><dd>{{ doc.asset }}</dd></div>
        <div><dt class="text-xs text-slate-500">Phiên kiểm kê nguồn</dt>
          <dd>
            <router-link
              v-if="doc.source_stocktake" :to="{ name: 'StocktakeDetail', params: { id: doc.source_stocktake } }"
              class="text-emerald-700 underline">{{ doc.stocktake_title || 'Mở phiên kiểm kê' }}</router-link>
            <span v-else>—</span>
          </dd>
        </div>
        <div><dt class="text-xs text-slate-500">Hạn điều tra</dt><dd>{{ formatDate(doc.investigation_deadline) }}</dd></div>
        <div><dt class="text-xs text-slate-500">Nguyên giá</dt><dd>{{ formatCurrency(doc.book_value) }}</dd></div>
        <div><dt class="text-xs text-slate-500">Hao mòn lũy kế</dt><dd>{{ formatCurrency(doc.book_accumulated_wear) }}</dd></div>
        <div><dt class="text-xs text-slate-500">Giá trị còn lại</dt><dd>{{ formatCurrency(doc.book_residual_value) }}</dd></div>
        <div v-if="doc.writeoff_deadline"><dt class="text-xs text-slate-500">Hạn ghi giảm sổ</dt><dd>{{ formatDate(doc.writeoff_deadline) }}</dd></div>
      </dl>

      <section class="card mb-4 grid gap-3 p-4 sm:grid-cols-2" data-testid="alc-form">
        <label class="text-sm sm:col-span-2" for="alc-cause">Nguyên nhân
          <textarea id="alc-cause" v-model="form.cause" rows="3" class="form-input w-full" :disabled="!editInvestigation" />
        </label>

        <fieldset class="sm:col-span-2">
          <legend class="text-sm font-medium">Người chịu trách nhiệm</legend>
          <div class="overflow-x-auto">
            <table v-if="form.responsible_persons.length" class="data-table mt-1">
              <thead><tr><th>Họ tên</th><th>Chức vụ</th><th class="num">Mức bồi thường</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
              <tbody>
                <tr v-for="(p, i) in form.responsible_persons" :key="i">
                  <td><input v-model="p.person_name" class="form-input w-full" :aria-label="`Họ tên người ${i + 1}`" :disabled="!editInvestigation" /></td>
                  <td><input v-model="p.position" class="form-input w-full" :aria-label="`Chức vụ người ${i + 1}`" :disabled="!editInvestigation" /></td>
                  <td><CurrencyInput v-model="p.liability_amount" :aria-label="`Mức bồi thường người ${i + 1}`" :disabled="!editInvestigation" /></td>
                  <td>
                    <button
                      v-if="editInvestigation" type="button" class="btn-ghost text-sm" :aria-label="`Xoá người ${i + 1}`"
                      @click="form.responsible_persons.splice(i, 1)">Xoá</button>
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-else class="text-sm text-slate-500">
              Chưa có người chịu trách nhiệm.<template v-if="editInvestigation"> Bấm «+ Thêm người» khi đã xác định.</template>
            </p>
          </div>
          <button v-if="editInvestigation" type="button" class="btn-ghost mt-1 text-sm" @click="addPerson">+ Thêm người</button>
        </fieldset>

        <div class="text-sm">Tổng mức bồi thường
          <CurrencyInput id="alc-compensation" v-model="form.compensation_amount" aria-label="Tổng mức bồi thường" :disabled="!editInvestigation" />
        </div>
        <label class="text-sm">Cấp có thẩm quyền quyết định
          <select v-model="form.authority_level" aria-label="Cấp có thẩm quyền" class="form-input w-full" :disabled="!editInvestigation">
            <option value="">—</option>
            <option v-for="a in LOSS_AUTHORITY_LEVELS" :key="a" :value="a">{{ a }}</option>
          </select>
        </label>
        <div class="sm:col-span-2">
          <FileUploadField
            v-model="form.proposal_form_file" :doctype="DT" fieldname="proposal_form_file" :docname="props.id"
            label="Văn bản đề nghị xử lý" :disabled="!editInvestigation" />
        </div>

        <label class="text-sm">Số quyết định
          <input v-model="form.decision_no" aria-label="Số quyết định" class="form-input w-full" :disabled="!editInvestigation" />
        </label>
        <div class="text-sm">Ngày quyết định
          <DateInput v-model="form.decision_date" :disabled="!editInvestigation" />
        </div>
        <div class="sm:col-span-2">
          <FileUploadField
            v-model="form.decision_file" :doctype="DT" fieldname="decision_file" :docname="props.id"
            label="Tệp quyết định xử lý" :disabled="!canEdit" />
        </div>
        <div class="text-sm">Ngày ghi giảm sổ
          <DateInput v-model="form.book_writeoff_date" :disabled="!canEdit || !submitted" />
        </div>
        <label class="text-sm sm:col-span-2" for="alc-found-note">Ghi chú tìm thấy (bắt buộc khi «Đã tìm thấy»)
          <textarea id="alc-found-note" v-model="form.found_note" rows="2" class="form-input w-full" :disabled="!editInvestigation" />
        </label>
      </section>
    </template>


    <BaseModal v-if="confirmAction" :title="`Xác nhận: ${confirmAction}`" size="sm" :error="actionError" @close="confirmAction = null">
      <p class="text-sm">Thực hiện «{{ confirmAction }}» cho hồ sơ {{ doc?.asset_name || doc?.asset }}?</p>
      <p v-if="canEdit" class="mt-2 text-xs text-slate-500">Các thay đổi đang soạn sẽ được lưu trước.</p>
      <template #footer>
        <button class="btn-ghost text-sm" @click="confirmAction = null">Huỷ</button>
        <button class="btn-primary text-sm" :disabled="store.saving" @click="runAction(confirmAction)">Đồng ý</button>
      </template>
    </BaseModal>
  </DetailPageShell>
</template>
