<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// An toàn bức xạ (IMM-06): ai đang quá liều, quá hạn khám, hết hạn chứng chỉ. Ngưỡng do
// máy chủ trả từ tham số pháp lý; màn này không tự đặt con số nào.
import { computed, reactive, ref } from 'vue'
import PageHeader from '@/components/common/PageHeader.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { useApi } from '@/composables/useApi'
import { useCapabilities } from '@/composables/useCapabilities'
import { useLoad } from '@/composables/useLoad'
import { formatDate } from '@/utils/formatters'
import { getRadWorker, listRadWorkers, recordRadDose, saveRadWorker, type RadWorker } from '@/api/radiation'

const api = useApi()
const { can } = useCapabilities()
const canWrite = computed(() => can('radiation.write'))
const showLeft = ref(false)
const { data, loading, error, reload } = useLoad(() => listRadWorkers(showLeft.value ? 1 : 0))
const attention = computed(() => data.value?.items.filter((w) => w.issues.length).length ?? 0)

const person = ref<RadWorker | null>(null)
const now = new Date()
const dose = reactive({ year: now.getFullYear(), quarter: Math.floor(now.getMonth() / 3) + 1, dose_msv: null as number | null, reading_date: '' })
async function open(name: string): Promise<void> {
  person.value = await api.run(() => getRadWorker(name))
  dose.dose_msv = null
}
async function addDose(): Promise<void> {
  if (!person.value || dose.dose_msv === null) return
  const got = await api.run(() => recordRadDose({ name: person.value!.name, ...dose, dose_msv: Number(dose.dose_msv) }), { successMessage: 'Đã ghi liều' })
  if (!got) return
  person.value = got
  dose.dose_msv = null
  await reload()
}

type Form = Record<'name' | 'full_name' | 'department' | 'job_title' | 'dosimeter_no' | 'status' | 'certificate_no' | 'certificate_expiry' | 'last_health_check' | 'apron_checked_on', string>
const form = ref<Form | null>(null)
function edit(w?: RadWorker): void {
  form.value = {
    name: w?.name ?? '', full_name: w?.full_name ?? '', department: w?.department ?? '', job_title: w?.job_title ?? '',
    dosimeter_no: w?.dosimeter_no ?? '', status: w?.status ?? 'Đang làm', certificate_no: w?.certificate_no ?? '',
    certificate_expiry: w?.certificate_expiry ?? '', last_health_check: w?.last_health_check ?? '', apron_checked_on: w?.apron_checked_on ?? '',
  }
  person.value = null
}
async function save(): Promise<void> {
  const ok = await api.run(() => saveRadWorker({ ...form.value }), { successMessage: 'Đã lưu hồ sơ' })
  if (!ok) return
  form.value = null
  await reload()
}
</script>

<template>
  <ListPageShell
    :loading="loading && !data" :error-message="error" :is-empty="!data?.items.length"
    empty-title="Chưa có nhân viên bức xạ nào" empty-hint="Thêm người đeo liều kế để theo dõi liều, chứng chỉ và lịch khám." @retry="reload"
  >
    <template #header>
      <PageHeader title="Nhân viên bức xạ, liều kế" :subtitle="data ? `Giới hạn ${data.limits.year_limit} mSv một năm, cảnh báo từ ${data.limits.year_warn} mSv, khám sức khỏe ${data.limits.health_months} tháng một lần.` : ''">
        <template #actions><button v-if="canWrite" type="button" class="btn-primary" @click="edit()">Thêm người</button></template>
      </PageHeader>
    </template>
    <template #filters>
      <label class="mb-3 flex items-center gap-2 text-base"><input v-model="showLeft" type="checkbox" @change="reload"> Hiện cả người đã nghỉ</label>
    </template>
    <template #empty-action><button v-if="canWrite" type="button" class="btn-primary" @click="edit()">Thêm người đầu tiên</button></template>

    <template #toolbar>
      <p class="mb-3 text-base font-semibold">{{ attention ? `${attention} người cần xử lý` : 'Không có ai cần xử lý' }}</p>
    </template>
    <div>
      <table class="data-table">
        <thead><tr><th>Họ tên</th><th>Khoa</th><th>Số liều kế</th><th class="num">Liều năm {{ data?.year }}</th><th>Cần xử lý</th></tr></thead>
        <tbody>
          <tr v-for="w in data?.items" :key="w.name">
            <td>
              <button type="button" class="text-left font-medium text-brand-600 underline" @click="open(w.name)">{{ w.full_name }}</button>
              <span class="block text-sm text-slate-600">{{ w.job_title }}{{ w.status === 'Đã nghỉ' ? ' (đã nghỉ)' : '' }}</span>
            </td>
            <td>{{ w.department_name }}</td>
            <td>{{ w.dosimeter_no }}</td>
            <td class="num">{{ w.year_dose.toLocaleString('vi-VN') }} mSv</td>
            <td>
              <span v-for="i in w.issues" :key="i.text" :class="['mr-1 inline-block rounded px-2 py-0.5 text-sm font-semibold', i.level === 'danger' ? 'bg-danger-50 text-danger-700' : 'bg-warning-50 text-warning-700']">{{ i.text }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </ListPageShell>

  <BaseModal v-if="person" :title="person.full_name" size="lg" :error="api.lastError.value?.message" @close="person = null">
    <dl class="grid grid-cols-[11rem_1fr] gap-y-1 text-base">
      <dt class="text-slate-600">Khoa</dt><dd>{{ person.department_name }}</dd>
      <dt class="text-slate-600">Số liều kế</dt><dd>{{ person.dosimeter_no }}</dd>
      <dt class="text-slate-600">Chứng chỉ</dt><dd>{{ person.certificate_no || 'Chưa ghi' }}{{ person.certificate_expiry ? `, hết hạn ${formatDate(person.certificate_expiry)}` : '' }}</dd>
      <dt class="text-slate-600">Khám sức khỏe</dt><dd>{{ person.last_health_check ? formatDate(person.last_health_check) : 'Chưa ghi' }}</dd>
      <dt class="text-slate-600">Kiểm tra áo chì</dt><dd>{{ person.apron_checked_on ? formatDate(person.apron_checked_on) : 'Chưa ghi' }}</dd>
      <dt class="text-slate-600">Liều năm {{ person.year }}</dt><dd class="font-semibold">{{ person.year_dose.toLocaleString('vi-VN') }} trên {{ person.limits.year_limit }} mSv</dd>
    </dl>
    <h3 class="mb-2 mt-5 text-lg font-semibold">Liều từng quý</h3>
    <p v-if="!person.doses.length" class="text-base text-slate-600">Chưa có số đọc nào.</p>
    <ul v-else class="divide-y divide-slate-200 text-base">
      <li v-for="d in [...person.doses].reverse()" :key="`${d.year}-${d.quarter}`" class="flex justify-between py-1.5"><span>Quý {{ d.quarter }}/{{ d.year }}</span><span>{{ d.dose_msv.toLocaleString('vi-VN') }} mSv</span></li>
    </ul>
    <form v-if="person.can_edit" class="mt-4 grid grid-cols-2 items-end gap-3 sm:grid-cols-[4.5rem_6rem_1fr_1.4fr]" @submit.prevent="addDose">
      <div><label for="rd-q" class="form-label">Quý</label><select id="rd-q" v-model.number="dose.quarter" class="form-select"><option v-for="q in 4" :key="q" :value="q">{{ q }}</option></select></div>
      <div><label for="rd-y" class="form-label">Năm</label><input id="rd-y" v-model.number="dose.year" type="number" min="1990" class="form-input"></div>
      <div><label for="rd-d" class="form-label">Liều, mSv</label><input id="rd-d" v-model.number="dose.dose_msv" type="number" min="0" step="0.001" class="form-input" required></div>
      <div><label for="rd-r" class="form-label">Ngày đọc</label><DateInput class="form-input w-full" id="rd-r" v-model="dose.reading_date" /></div>
      <button type="submit" class="btn-primary col-span-full justify-self-end" :disabled="api.loading.value">Ghi liều</button>
    </form>
    <template #footer>
      <button v-if="person.can_edit" type="button" class="btn-secondary" @click="edit(person)">Sửa hồ sơ</button>
      <button type="button" class="btn-secondary" @click="person = null">Đóng</button>
    </template>
  </BaseModal>

  <BaseModal v-if="form" :title="form.name ? 'Sửa hồ sơ' : 'Thêm nhân viên bức xạ'" size="lg" :error="api.lastError.value?.message" @close="form = null">
    <form id="rw-form" class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <div><label for="rw-n" class="form-label">Họ tên</label><input id="rw-n" v-model="form.full_name" class="form-input" required></div>
      <div><label for="rw-dep" class="form-label">Khoa, phòng</label><SmartSelect id="rw-dep" v-model="form.department" doctype="AC Department" placeholder="Chọn khoa" /></div>
      <div><label for="rw-job" class="form-label">Công việc</label><input id="rw-job" v-model="form.job_title" class="form-input"></div>
      <div><label for="rw-no" class="form-label">Số liều kế</label><input id="rw-no" v-model="form.dosimeter_no" class="form-input" required></div>
      <div><label for="rw-c" class="form-label">Số chứng chỉ</label><input id="rw-c" v-model="form.certificate_no" class="form-input"></div>
      <div><label for="rw-ce" class="form-label">Chứng chỉ hết hạn</label><DateInput class="form-input w-full" id="rw-ce" v-model="form.certificate_expiry" /></div>
      <div><label for="rw-h" class="form-label">Khám sức khỏe gần nhất</label><DateInput class="form-input w-full" id="rw-h" v-model="form.last_health_check" /></div>
      <div><label for="rw-a" class="form-label">Kiểm tra áo chì gần nhất</label><DateInput class="form-input w-full" id="rw-a" v-model="form.apron_checked_on" /></div>
      <div><label for="rw-s" class="form-label">Tình trạng</label><select id="rw-s" v-model="form.status" class="form-select"><option value="Đang làm">Đang làm</option><option value="Đã nghỉ">Đã nghỉ</option></select></div>
    </form>
    <template #footer>
      <button type="button" class="btn-secondary" @click="form = null">Bỏ</button>
      <button type="submit" form="rw-form" class="btn-primary" :disabled="!form.department || api.loading.value">Lưu hồ sơ</button>
    </template>
  </BaseModal>
</template>
