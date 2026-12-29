<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Kiểm tra máy đầu ca (IMM-07): từng máy của khoa, bấm đạt hoặc ghi rõ hỏng gì. Máy
// không đạt thì đi thẳng sang báo hỏng, báo xong phiếu kiểm tra tự nhớ số báo cáo.
import { computed, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeader from '@/components/common/PageHeader.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import BasePagination from '@/components/common/BasePagination.vue'
import PageState from '@/components/common/PageState.vue'
import { useApi } from '@/composables/useApi'
import { useLoad } from '@/composables/useLoad'
import { useCapabilities } from '@/composables/useCapabilities'
import { formatDate } from '@/utils/formatters'
import {
  getShiftBoard, listChecks, listCheckTemplates, recordCheck, saveCheckTemplate,
  type CheckAnswer, type CheckTemplate, type ShiftItem,
} from '@/api/dailyCheck'

const api = useApi()
const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const canRecord = computed(() => can('daily_check.create'))
const canTemplate = computed(() => can('daily_check.template'))

const tab = ref<'shift' | 'log' | 'template'>('shift')
const date = ref(String(route.query.date ?? ''))
const shift = ref(String(route.query.shift ?? ''))
const board = useLoad(() => getShiftBoard(date.value, shift.value))
const page = ref(1)
const log = useLoad(() => listChecks('', page.value))
const templates = useLoad(() => (canTemplate.value ? listCheckTemplates() : Promise.resolve([])))

const openAsset = ref('')
const answers = ref<CheckAnswer[]>([])
const extra = reactive({ hours: 0, note: '' })
const missing = computed(() => answers.value.filter((a) => !a.passed && !a.note.trim()).length)
const left = computed(() => (board.data.value ? board.data.value.items.length - board.data.value.done : 0))

function start(i: ShiftItem): void {
  if (openAsset.value === i.asset) { openAsset.value = ''; return }
  openAsset.value = i.asset
  answers.value = i.checks.map((label) => ({ label, passed: 1, note: '' }))
  extra.hours = 0
  extra.note = ''
}

async function save(i: ShiftItem): Promise<void> {
  const b = board.data.value
  if (!b) return
  const got = await api.run(() => recordCheck({
    asset: i.asset, items: answers.value, check_date: b.date, shift: b.shift,
    run_hours: Number(extra.hours) || 0, note: extra.note,
  }), { successMessage: `Đã ghi ${i.asset_name}` })
  if (!got) return
  openAsset.value = ''
  await Promise.all([board.reload(), log.reload()])
  if (got.result === 'Không đạt') report(i.asset, got.name)
}

function report(asset: string, check: string): void {
  void router.push({ path: '/incidents/new', query: { asset, daily_check: check } })
}

// ── Bảng kiểm theo nhóm thiết bị ─────────────────────────────────────────────
const editing = ref<{ name?: string; template_name: string; asset_category: string; is_active: number; text: string } | null>(null)
function edit(t?: CheckTemplate): void {
  editing.value = t
    ? { name: t.name, template_name: t.template_name, asset_category: t.asset_category, is_active: t.is_active, text: t.checks.join('\n') }
    : { template_name: '', asset_category: '', is_active: 1, text: '' }
}
async function saveTemplate(): Promise<void> {
  const e = editing.value
  if (!e) return
  const checks = e.text.split('\n').map((x) => x.trim()).filter(Boolean)
  const ok = await api.run(() => saveCheckTemplate({ ...e, checks }), { successMessage: 'Đã lưu bảng kiểm' })
  if (!ok) return
  editing.value = null
  await Promise.all([templates.reload(), board.reload()])
}
function goPage(p: number): void { page.value = p; void log.reload() }
</script>

<template>
  <PageState
    :loading="board.loading.value && !board.data.value"
    :error="board.error.value"
    @retry="board.reload"
  >
    <template #header>
      <PageHeader title="Kiểm tra máy đầu ca" subtitle="Xem máy có chạy tốt không trước khi dùng cho người bệnh." />
      <div class="mb-4 flex flex-wrap gap-2" role="group" aria-label="Chọn phần">
        <button type="button" class="btn-secondary" :aria-pressed="tab === 'shift'" @click="tab = 'shift'">Ca này</button>
        <button type="button" class="btn-secondary" :aria-pressed="tab === 'log'" @click="tab = 'log'">Nhật ký dùng máy</button>
        <button v-if="canTemplate" type="button" class="btn-secondary" :aria-pressed="tab === 'template'" @click="tab = 'template'">Bảng kiểm</button>
      </div>
    </template>

    <section v-if="tab === 'shift' && board.data.value" aria-label="Máy cần kiểm tra trong ca">
      <div class="mb-4 flex flex-wrap items-end gap-3">
        <div>
          <label for="dc-date" class="form-label">Ngày</label>
          <DateInput class="form-input w-full" id="dc-date" :model-value="board.data.value.date" @change="date = $event; board.reload()" />
        </div>
        <div>
          <label for="dc-shift" class="form-label">Ca</label>
          <select id="dc-shift" class="form-select" :value="board.data.value.shift" @change="shift = ($event.target as HTMLSelectElement).value; board.reload()">
            <option v-for="s in board.data.value.shifts" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>
        <p v-if="board.data.value.items.length" class="pb-2 text-base font-semibold" aria-live="polite">
          {{ left ? `Còn ${left} trên ${board.data.value.items.length} máy chưa kiểm tra` : 'Đã kiểm tra hết máy của ca này' }}<span v-if="board.data.value.failed" class="text-danger-700">, {{ board.data.value.failed }} máy không đạt</span>
        </p>
      </div>

      <p v-if="board.data.value.needs_department" class="card text-base">Tài khoản này chưa gắn khoa. Nhờ quản trị viên gắn khoa để thấy máy của khoa.</p>
      <p v-else-if="!board.data.value.configured" class="card text-base">
        Chưa có bảng kiểm nào nên chưa có máy phải kiểm tra.
        {{ canTemplate ? 'Mở phần Bảng kiểm để thêm.' : 'Nhờ trưởng xưởng kỹ thuật thêm bảng kiểm cho nhóm máy cần theo dõi.' }}
      </p>
      <p v-else-if="!board.data.value.items.length" class="card text-base">Khoa không có máy nào phải kiểm tra đầu ca.</p>

      <ul v-else class="space-y-3">
        <li v-for="i in board.data.value.items" :key="i.asset" class="card">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="min-w-0">
              <p class="text-lg font-semibold text-slate-900">{{ i.asset_name }}</p>
              <p class="text-base text-slate-600">{{ [i.asset, i.location_name || i.department_name].filter(Boolean).join(' · ') }}</p>
            </div>
            <div class="flex flex-wrap items-center gap-3">
              <span v-if="i.result" :class="['rounded px-2.5 py-1 text-base font-semibold', i.result === 'Đạt' ? 'bg-success-50 text-success-700' : 'bg-danger-50 text-danger-700']">{{ i.result }}</span>
              <router-link v-if="i.incident_report" :to="`/incidents/${i.incident_report}`" class="text-base text-brand-600 underline">Báo cáo {{ i.incident_report }}</router-link>
              <button v-else-if="i.result === 'Không đạt'" type="button" class="btn-primary" @click="report(i.asset, i.check)">Báo hỏng</button>
              <button v-if="!i.result && canRecord" type="button" :class="openAsset === i.asset ? 'btn-secondary' : 'btn-primary'" :aria-expanded="openAsset === i.asset" @click="start(i)">
                {{ openAsset === i.asset ? 'Đóng' : 'Kiểm tra' }}
              </button>
            </div>
          </div>

          <form v-if="openAsset === i.asset" class="mt-4 space-y-4 border-t border-slate-200 pt-4" @submit.prevent="save(i)">
            <fieldset v-for="(a, n) in answers" :key="a.label">
              <legend class="mb-1 text-base font-medium">{{ a.label }}</legend>
              <div class="flex flex-wrap items-center gap-2">
                <button type="button" class="pick" :aria-pressed="a.passed === 1" @click="a.passed = 1; a.note = ''">Đạt</button>
                <button type="button" class="pick pick-bad" :aria-pressed="a.passed === 0" @click="a.passed = 0">Không đạt</button>
                <input v-if="!a.passed" v-model="a.note" type="text" class="form-input min-w-0 flex-1" :aria-label="`${a.label}: máy bị gì`" :data-testid="`note-${n}`" placeholder="Máy bị gì">
              </div>
            </fieldset>
            <div class="grid gap-4 sm:grid-cols-[10rem_1fr]">
              <div>
                <label :for="`h-${i.asset}`" class="form-label">Giờ chạy ca trước</label>
                <input :id="`h-${i.asset}`" v-model.number="extra.hours" type="number" min="0" max="24" step="0.5" class="form-input">
              </div>
              <div>
                <label :for="`n-${i.asset}`" class="form-label">Ghi chú</label>
                <input :id="`n-${i.asset}`" v-model="extra.note" type="text" class="form-input">
              </div>
            </div>
            <p v-if="missing" class="text-base text-danger-700">Còn {{ missing }} mục không đạt chưa ghi máy bị gì.</p>
            <button type="submit" class="btn-primary" :disabled="Boolean(missing) || api.loading.value">Lưu kết quả</button>
          </form>
        </li>
      </ul>
    </section>

    <section v-else-if="tab === 'log'" aria-label="Nhật ký dùng máy">
      <p v-if="log.error.value" role="alert" class="card text-base text-danger-700">{{ log.error.value }} <button type="button" class="btn-secondary ml-3" @click="log.reload">Thử lại</button></p>
      <p v-else-if="!log.data.value?.items.length" class="card text-base">{{ log.loading.value ? 'Đang tải…' : 'Chưa có phiếu kiểm tra nào.' }}</p>
      <div v-else class="table-wrapper overflow-x-auto">
        <table class="data-table">
          <thead><tr><th>Máy</th><th>Ngày, ca</th><th>Kết quả</th><th class="num">Giờ chạy</th><th>Người kiểm tra</th><th>Báo hỏng</th></tr></thead>
          <tbody>
            <tr v-for="r in log.data.value.items" :key="r.name">
              <td><router-link :to="`/assets/${r.asset}`" class="font-medium text-brand-600 underline">{{ r.asset_name }}</router-link></td>
              <td>{{ formatDate(r.check_date) }}, {{ r.shift }}</td>
              <td :class="r.result === 'Đạt' ? 'text-success-700' : 'font-semibold text-danger-700'">{{ r.result }}</td>
              <td class="num">{{ r.run_hours || '' }}</td>
              <td>{{ r.checked_by_name }}</td>
              <td><router-link v-if="r.incident_report" :to="`/incidents/${r.incident_report}`" class="text-brand-600 underline">{{ r.incident_report }}</router-link></td>
            </tr>
          </tbody>
        </table>
      </div>
      <BasePagination v-if="(log.data.value?.pagination.total_pages ?? 0) > 1" :pagination="log.data.value!.pagination" @page-change="goPage" />
    </section>

    <section v-else-if="tab === 'template'" aria-label="Bảng kiểm theo nhóm thiết bị" class="space-y-3">
      <button v-if="!editing" type="button" class="btn-primary" @click="edit()">Thêm bảng kiểm</button>
      <form v-else class="card space-y-4" @submit.prevent="saveTemplate">
        <div class="grid gap-4 sm:grid-cols-2">
          <div>
            <label for="dt-name" class="form-label">Tên bảng kiểm</label>
            <input id="dt-name" v-model="editing.template_name" type="text" class="form-input" required>
          </div>
          <div>
            <label for="dt-cat" class="form-label">Áp dụng cho nhóm thiết bị</label>
            <SmartSelect id="dt-cat" v-model="editing.asset_category" doctype="AC Asset Category" placeholder="Chọn nhóm" />
          </div>
        </div>
        <div>
          <label for="dt-items" class="form-label">Nội dung kiểm tra, mỗi dòng một mục</label>
          <textarea id="dt-items" v-model="editing.text" rows="5" class="form-textarea" required />
        </div>
        <label class="flex items-center gap-2 text-base"><input v-model="editing.is_active" type="checkbox" :true-value="1" :false-value="0"> Đang dùng</label>
        <div class="flex gap-2">
          <button type="submit" class="btn-primary" :disabled="!editing.asset_category || api.loading.value">Lưu bảng kiểm</button>
          <button type="button" class="btn-secondary" @click="editing = null">Bỏ</button>
        </div>
      </form>
      <article v-for="t in templates.data.value ?? []" :key="t.name" class="card flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold">{{ t.template_name }}</h2>
          <p class="text-base text-slate-600">{{ t.category_name }}{{ t.is_active ? '' : ', đã ngừng dùng' }}</p>
          <p class="mt-1 text-base">{{ t.checks.join(', ') }}</p>
        </div>
        <button type="button" class="btn-secondary" @click="edit(t)">Sửa</button>
      </article>
    </section>
  </PageState>
</template>

<style scoped>
.btn-secondary[aria-pressed='true'] { font-weight: 600; background: var(--ac-color-info-50); border-color: var(--color-primary); }
.pick { min-height: 44px; min-width: 96px; padding: 0 1rem; font-size: 1rem; background: var(--color-surface); border: 1px solid var(--color-text-muted); border-radius: var(--radius-btn); }
.pick[aria-pressed='true'] { font-weight: 600; background: var(--ac-color-info-50); border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.pick-bad[aria-pressed='true'] { color: #b42318; background: #fef3f2; border-color: #b42318; box-shadow: inset 0 0 0 1px #b42318; }
.pick:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }
</style>
