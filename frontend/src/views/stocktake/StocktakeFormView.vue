<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-03) — Tạo phiên kiểm kê (Nháp). Phạm vi khoa/nhóm trống = toàn viện.
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import { STOCKTAKE_COMMITTEE_ROLES, STOCKTAKE_TYPES } from '@/constants/labels'
import type { StocktakeCommitteeMember } from '@/types/imm05'
import type { MasterItem } from '@/stores/masterData'

const DT = 'IMM Asset Stocktake'
const store = useStocktakeStore()
const router = useRouter()
const notify = useNotify()

const form = reactive({
  title: '',
  stocktake_type: STOCKTAKE_TYPES[0] as string,
  reference_date: '',
  start_date: '',
  end_date: '',
  decision_no: '',
  decision_file: '',
  notes: '',
})
/** Phạm vi: lưu mã + tên hiển thị (chip), gửi BE chỉ mã. */
const departments = ref<{ value: string; label: string }[]>([])
const categories = ref<{ value: string; label: string }[]>([])
const pickDept = ref('')
const pickCat = ref('')
const committee = ref<StocktakeCommitteeMember[]>([])
const errors = reactive<Record<string, string>>({})

function addChip(list: typeof departments, value: string, label?: string): void {
  if (!value || list.value.some(x => x.value === value)) return
  list.value.push({ value, label: label || value })
}

function onPickDept(item: MasterItem): void {
  addChip(departments, item.id, item.name)
  pickDept.value = ''
}
function onPickCat(item: MasterItem): void {
  addChip(categories, item.id, item.name)
  pickCat.value = ''
}

function addMember(): void {
  committee.value.push({ user: '', committee_role: 'Thành viên hội đồng', department: '' })
}

const canSubmit = computed(() => !!form.title.trim() && !!form.reference_date && !store.saving)

function validate(): boolean {
  for (const k of Object.keys(errors)) delete errors[k]
  if (!form.title.trim()) errors.title = 'Nhập tiêu đề phiên kiểm kê.'
  if (!form.reference_date) errors.reference_date = 'Chọn ngày chốt sổ.'
  if (form.start_date && form.end_date && form.end_date < form.start_date) {
    errors.end_date = 'Ngày kết thúc phải sau ngày bắt đầu.'
  }
  return Object.keys(errors).length === 0
}

async function save(): Promise<void> {
  if (!validate()) return
  const res = await store.create({
    ...form,
    start_date: form.start_date || null,
    end_date: form.end_date || null,
    scope_departments: departments.value.map(d => d.value),
    scope_categories: categories.value.map(c => c.value),
    committee: committee.value.filter(m => m.user || m.full_name).map(m => ({
      user: m.user || null, committee_role: m.committee_role, department: m.department || null,
    })),
  })
  if (!res) {
    notify.fromError(store.lastApiError)
    return
  }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'phiên kiểm kê' } })
  router.replace({ name: 'StocktakeDetail', params: { id: res.name } })
}
</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      :back-to="{ name: 'StocktakeList' }" back-label="← Danh sách phiên kiểm kê"
      title="Tạo phiên kiểm kê"
      subtitle="Phiên ở trạng thái Nháp; Trưởng ban kiểm kê duyệt kế hoạch rồi mới mở quét." />

    <form class="card grid gap-3 p-4 sm:grid-cols-2" novalidate @submit.prevent="save">
      <label class="text-sm sm:col-span-2" for="stk-title">Tiêu đề *
        <input
          id="stk-title" v-model="form.title" class="form-input w-full" :aria-invalid="!!errors.title"
          aria-describedby="stk-title-err" placeholder="VD: Kiểm kê định kỳ năm 2026" />
        <span v-if="errors.title" id="stk-title-err" class="text-xs text-red-700" role="alert">{{ errors.title }}</span>
      </label>
      <label class="text-sm">Loại phiên *
        <select v-model="form.stocktake_type" aria-label="Loại phiên" class="form-input w-full">
          <option v-for="t in STOCKTAKE_TYPES" :key="t" :value="t">{{ t }}</option>
        </select>
      </label>
      <div class="text-sm">Ngày chốt sổ *
        <DateInput v-model="form.reference_date" aria-describedby="stk-ref-err" />
        <span v-if="errors.reference_date" id="stk-ref-err" class="text-xs text-red-700" role="alert">{{ errors.reference_date }}</span>
      </div>
      <div class="text-sm">Từ ngày
        <DateInput v-model="form.start_date" />
      </div>
      <div class="text-sm">Đến ngày
        <DateInput v-model="form.end_date" aria-describedby="stk-end-err" />
        <span v-if="errors.end_date" id="stk-end-err" class="text-xs text-red-700" role="alert">{{ errors.end_date }}</span>
      </div>
      <label class="text-sm">Số quyết định thành lập hội đồng
        <input v-model="form.decision_no" aria-label="Số quyết định" class="form-input w-full" />
      </label>
      <div class="text-sm">
        <FileUploadField v-model="form.decision_file" :doctype="DT" fieldname="decision_file" label="Tệp quyết định thành lập" />
      </div>

      <fieldset class="sm:col-span-2">
        <legend class="text-sm font-medium">Phạm vi khoa (để trống = toàn viện)</legend>
        <div class="mt-1 flex flex-wrap items-center gap-2">
          <span v-for="d in departments" :key="d.value" class="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-xs">
            {{ d.label }}
            <button type="button" class="text-slate-500 hover:text-red-700" :aria-label="`Bỏ khoa ${d.label}`" @click="departments = departments.filter(x => x.value !== d.value)">×</button>
          </span>
          <div class="min-w-56">
            <SmartSelect id="stk-scope-dept" v-model="pickDept" doctype="AC Department" placeholder="Thêm khoa…" @select="onPickDept" />
          </div>
        </div>
      </fieldset>
      <fieldset class="sm:col-span-2">
        <legend class="text-sm font-medium">Phạm vi nhóm thiết bị (để trống = mọi nhóm)</legend>
        <div class="mt-1 flex flex-wrap items-center gap-2">
          <span v-for="c in categories" :key="c.value" class="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-xs">
            {{ c.label }}
            <button type="button" class="text-slate-500 hover:text-red-700" :aria-label="`Bỏ nhóm ${c.label}`" @click="categories = categories.filter(x => x.value !== c.value)">×</button>
          </span>
          <div class="min-w-56">
            <SmartSelect id="stk-scope-cat" v-model="pickCat" doctype="AC Asset Category" placeholder="Thêm nhóm…" @select="onPickCat" />
          </div>
        </div>
      </fieldset>

      <fieldset class="sm:col-span-2">
        <legend class="text-sm font-medium">Hội đồng kiểm kê</legend>
        <div class="overflow-x-auto">
          <table v-if="committee.length" class="data-table mt-1">
            <thead><tr><th>Thành viên</th><th>Vai trò</th><th>Khoa</th><th><span class="sr-only">Thao tác</span></th></tr></thead>
            <tbody>
              <tr v-for="(m, i) in committee" :key="i">
                <td class="min-w-56"><ApproverSelect :id="`stk-member-${i}`" v-model="m.user" context="user" /></td>
                <td>
                  <select v-model="m.committee_role" :aria-label="`Vai trò thành viên ${i + 1}`" class="form-input">
                    <option v-for="r in STOCKTAKE_COMMITTEE_ROLES" :key="r" :value="r">{{ r }}</option>
                  </select>
                </td>
                <td class="min-w-48"><SmartSelect :id="`stk-member-dept-${i}`" v-model="m.department" doctype="AC Department" /></td>
                <td>
                  <button type="button" class="btn-ghost text-sm" :aria-label="`Xoá thành viên ${i + 1}`" @click="committee.splice(i, 1)">Xoá</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <button type="button" class="btn-ghost mt-1 text-sm" @click="addMember">+ Thêm thành viên</button>
      </fieldset>

      <label class="text-sm sm:col-span-2">Ghi chú
        <textarea v-model="form.notes" aria-label="Ghi chú" rows="2" class="form-input w-full" />
      </label>

      <div class="flex justify-end gap-2 sm:col-span-2">
        <router-link :to="{ name: 'StocktakeList' }" class="btn-ghost text-sm">Huỷ</router-link>
        <button type="submit" class="btn-primary text-sm" :disabled="!canSubmit">
          {{ store.saving ? 'Đang lưu…' : 'Tạo phiên' }}
        </button>
      </div>
    </form>
  </div>
</template>
