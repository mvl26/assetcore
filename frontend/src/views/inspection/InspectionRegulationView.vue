<script setup lang="ts">
// IMM-11 P1-E2 — Danh mục phải kiểm định (I-08/I-09, 06 §P1-E2.2.3).
// Sửa chỉ hiện cho người có `inspection.write`; server kiểm quyền ghi DocType cấu hình.
import { computed, onMounted, ref } from 'vue'
import { listRegulations, saveRegulation } from '@/api/imm11'
import type { InspectionDeadlineRule, InspectionRegulation } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { useCapabilities } from '@/composables/useCapabilities'
import { useModal } from '@/composables/useModal'
import { useToast } from '@/composables/useToast'
import { formatDate } from '@/utils/formatters'
import { INSPECTION_DEADLINE_TYPE_OPTIONS, INSPECTION_REGIME_OPTIONS } from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'

const { can } = useCapabilities()
const modal = useModal()
const toast = useToast()

const rows = ref<InspectionRegulation[]>([])
const loading = ref(false)
const error = ref('')
const editing = ref<InspectionRegulation | null>(null)
const originalTo = ref<string | null>(null)
const saveError = ref('')
const busy = ref(false)

const anyEffective = computed(() => rows.value.some((r) => r.is_effective))

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    rows.value = await listRegulations()
  } catch (e) {
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

function edit(r: InspectionRegulation): void {
  editing.value = JSON.parse(JSON.stringify(r)) as InspectionRegulation
  originalTo.value = r.effective_to ?? null
  saveError.value = ''
}

function addRule(): void {
  editing.value?.deadline_rule.push({
    deadline_type: 'Trước khi đưa vào sử dụng', legal_reference: '',
  } as InspectionDeadlineRule)
}

async function save(): Promise<void> {
  if (!editing.value) return
  if (editing.value.effective_to && editing.value.effective_to !== originalTo.value) {
    const ok = await modal.confirm({
      title: 'Đặt ngày hết hiệu lực',
      body: 'Sau khi lưu, các thiết bị thuộc loại này sẽ không còn bị khoá vì lý do kiểm định. '
        + 'Hồ sơ kiểm định cũ vẫn giữ nguyên.',
      confirmText: 'Lưu', cancelText: 'Huỷ',
    })
    if (!ok) return
  }
  busy.value = true
  saveError.value = ''
  try {
    await saveRegulation(editing.value)
    toast.success('Đã lưu danh mục phải kiểm định')
    editing.value = null
    await load()
  } catch (e) {
    saveError.value = toApiError(e).message
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page-container" data-testid="inspection-regulations">
    <PageHeader title="Danh mục phải kiểm định"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection/dashboard' }, { label: 'Danh mục' }]" />

    <div v-if="loading" class="card p-6">Đang tải…</div>
    <div v-else-if="error" class="card p-6 text-red-700" role="alert">{{ error }}
      <button class="btn-ghost text-sm ml-2" @click="load">Thử lại</button>
    </div>
    <template v-else>
      <p v-if="!anyEffective" class="card p-4 mb-4 text-gray-500" data-testid="reg-none-effective">
        Hiện không có loại thiết bị nào phải kiểm định đang có hiệu lực.
      </p>
      <div class="card overflow-x-auto">
        <table class="table w-full text-sm">
          <thead>
            <tr><th>Mã</th><th>Loại thiết bị</th><th>Chế độ</th><th>Căn cứ pháp lý</th><th>Chu kỳ</th>
              <th>Hiệu lực</th><th class="text-right">Model</th><th class="text-right">Thiết bị</th><th /></tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.name" data-testid="reg-row">
              <td class="font-mono">{{ r.code }}</td>
              <td>{{ r.device_type_name }}</td>
              <td>{{ r.regime }}</td>
              <td>{{ r.legal_reference }}</td>
              <td>
                <template v-if="r.cycle_months">{{ r.cycle_months }} tháng <span class="text-gray-400">({{ r.cycle_source }})</span></template>
                <span v-else class="text-amber-700" data-testid="no-cycle">
                  Chưa cấu hình chu kỳ (chờ quy trình kiểm định của Bộ Y tế) — hạn lấy theo giấy chứng nhận
                </span>
                <p v-if="r.cycle_history?.length" class="text-xs text-gray-500 mt-1" data-testid="cycle-history">
                  Sửa lần cuối {{ formatDate(r.cycle_history[0].at) }} bởi {{ r.cycle_history[0].by_name || r.cycle_history[0].by }}
                </p>
              </td>
              <td>
                {{ formatDate(r.effective_from) }} – {{ r.effective_to ? formatDate(r.effective_to) : '…' }}
                <span class="badge ml-1" :class="r.is_effective ? 'bg-green-100 text-green-700' : 'bg-gray-200 text-gray-600'">
                  {{ r.is_effective ? 'Đang hiệu lực' : 'Hết hiệu lực' }}
                </span>
              </td>
              <td class="text-right">{{ r.model_count ?? 0 }}</td>
              <td class="text-right">{{ r.asset_count ?? 0 }}</td>
              <td><button v-if="can('inspection.write')" class="btn-ghost text-xs" data-testid="btn-edit" @click="edit(r)">Sửa</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <!-- Ngăn sửa -->
    <aside v-if="editing" class="card p-4 mt-4" aria-label="Sửa danh mục" data-testid="reg-drawer">
      <h3 class="font-semibold mb-3">Sửa {{ editing.code }}</h3>
      <div class="grid md:grid-cols-2 gap-3">
        <label class="form-group"><span class="form-label">Loại thiết bị</span>
          <input v-model="editing.device_type_name" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Chế độ</span>
          <select v-model="editing.regime" class="form-select">
            <option v-for="o in INSPECTION_REGIME_OPTIONS" :key="o" :value="o">{{ o }}</option>
          </select></label>
        <label class="form-group"><span class="form-label">Căn cứ pháp lý</span>
          <input v-model="editing.legal_reference" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Quy trình kiểm định</span>
          <input v-model="editing.inspection_procedure_ref" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Chu kỳ (tháng)</span>
          <input v-model.number="editing.cycle_months" type="number" min="1" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Căn cứ chu kỳ (số quyết định)</span>
          <input v-model="editing.cycle_source" class="form-input" placeholder="Bắt buộc khi có chu kỳ" /></label>
        <p class="text-xs text-gray-500 md:col-span-2">
          Để trống chu kỳ khi Bộ Y tế chưa ban hành quy trình — hệ thống không tự tính hạn, chỉ lấy hạn ghi trên giấy chứng nhận.
          Mỗi lần sửa được lưu vết (người sửa, thời điểm, giá trị cũ → mới).
        </p>
        <ul v-if="editing.cycle_history?.length" class="text-xs text-gray-600 md:col-span-2" data-testid="cycle-history-list">
          <li v-for="(h, i) in editing.cycle_history" :key="i">
            {{ formatDate(h.at) }} · {{ h.by_name || h.by }} · {{ h.field === 'cycle_months' ? 'Chu kỳ' : 'Căn cứ' }}:
            {{ h.old ?? '—' }} → {{ h.new ?? '—' }}
          </li>
        </ul>
        <label class="form-group"><span class="form-label">Mốc nhắc (ngày)</span>
          <input v-model="editing.reminder_days" class="form-input" placeholder="60,30,7" /></label>
        <label class="form-group"><span class="form-label">Lập kế hoạch trước (ngày)</span>
          <input v-model.number="editing.plan_lead_days" type="number" min="0" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Hiệu lực từ</span>
          <input v-model="editing.effective_from" type="date" class="form-input" /></label>
        <label class="form-group"><span class="form-label">Hiệu lực đến</span>
          <input v-model="editing.effective_to" type="date" class="form-input" data-testid="inp-effective-to" /></label>
      </div>
      <h4 class="font-semibold mt-3 mb-2">Lộ trình theo ngày nghiệm thu</h4>
      <table class="table w-full text-sm">
        <thead><tr><th>Từ ngày</th><th>Đến ngày</th><th>Loại hạn</th><th>Ngày cố định</th><th>Căn cứ pháp lý</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in editing.deadline_rule" :key="i">
            <td><input v-model="r.purchased_from" type="date" class="form-input" aria-label="Từ ngày nghiệm thu" /></td>
            <td><input v-model="r.purchased_to" type="date" class="form-input" aria-label="Đến ngày nghiệm thu" /></td>
            <td><select v-model="r.deadline_type" class="form-select" aria-label="Loại hạn">
              <option v-for="o in INSPECTION_DEADLINE_TYPE_OPTIONS" :key="o" :value="o">{{ o }}</option>
            </select></td>
            <td><input v-model="r.fixed_deadline" type="date" class="form-input" aria-label="Ngày cố định" /></td>
            <td><input v-model="r.legal_reference" class="form-input" aria-label="Căn cứ pháp lý của dòng" /></td>
          </tr>
        </tbody>
      </table>
      <button class="btn-ghost text-sm mt-2" @click="addRule">+ Thêm dòng lộ trình</button>
      <p v-if="saveError" class="text-red-700 text-sm mt-2" role="alert">{{ saveError }}</p>
      <div class="flex gap-2 mt-3">
        <button class="btn-primary" :disabled="busy" data-testid="btn-reg-save" @click="save">Lưu</button>
        <button class="btn-ghost" @click="editing = null">Đóng</button>
      </div>
    </aside>
  </div>
</template>
