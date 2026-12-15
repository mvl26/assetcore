<script setup lang="ts">
// P1-E1 / NT-12 — Chi tiết bản chấm điểm EM + nút workflow (docs/imm-08 06 §P1-E1.2).
// Nút = `allowed_actions` server trả (GATE-8: KHÔNG tự suy theo trạng thái). Không có nút
// Xoá cho bản đã duyệt/đã thay thế (BR-08-28). Cảnh báo BR-08-26 không chặn duyệt.
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  approveEmScoring, getEmScoring, returnEmScoring, submitEmScoring,
  type EmScoringDetail, type EmWarning,
} from '@/api/imm08'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { useAuthStore } from '@/stores/auth'
import {
  BYT_DEVICE_CLASS_LABEL, EM_FUNCTION_SCORE_LABEL, EM_HISTORY_FACTOR_LABEL,
  EM_MAINTENANCE_SCORE_LABEL, EM_RISK_SCORE_LABEL, EM_STATE_CLASS, emStateLabel,
} from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const name = computed(() => route.params.id as string)

const doc = ref<EmScoringDetail | null>(null)
const loading = ref(true)
/** Lỗi nạp bản ghi — phân loại 404/403/mạng qua SSoT `useDetailAccess` (AC-UX-072). */
const loadErr = ref<unknown>(null)
const access = useDetailAccess(() => loadErr.value)
const busy = ref(false)
const actionError = ref('')
const notice = ref('')
const approvalWarnings = ref<EmWarning[]>([])
const showReturn = ref(false)
const returnReason = ref('')

const actions = computed(() => (doc.value?.allowed_actions || []).map(a => a.action))
const canEdit = computed(() => doc.value?.workflow_state === 'Draft' && auth.can('pm.write'))
const hasActions = computed(() => canEdit.value || actions.value.length > 0)
const warnings = computed(() => (approvalWarnings.value.length ? approvalWarnings.value : doc.value?.warnings) || [])

async function load() {
  loadErr.value = null   // DÒNG ĐẦU — xoá lỗi lượt trước (INV-UX4-7)
  loading.value = true
  try {
    doc.value = await getEmScoring(name.value)
  } catch (e: unknown) {
    loadErr.value = e
    doc.value = null
  } finally { loading.value = false }
}

async function run(fn: () => Promise<string | void>, done: string): Promise<boolean> {
  busy.value = true
  actionError.value = ''
  notice.value = ''
  try {
    const msg = await fn()
    notice.value = msg || done
    await load()
  } catch (e) {
    actionError.value = (e as Error).message || 'Thao tác thất bại'
    return false
  } finally {
    busy.value = false
  }
  return true
}

function doSubmit() {
  run(async () => { await submitEmScoring(name.value) }, 'Đã gửi duyệt.')
}
function doApprove() {
  run(async () => {
    const res = await approveEmScoring(name.value)
    approvalWarnings.value = res.warnings || []
    return `Đã duyệt. Cập nhật ${res.assets_updated} thiết bị, ${res.pm_schedules_updated} lịch bảo trì.`
  }, 'Đã duyệt.')
}
async function doReturn() {
  if (!returnReason.value.trim()) return
  const ok = await run(async () => { await returnEmScoring(name.value, returnReason.value.trim()) },
    'Đã trả lại người chấm.')
  if (ok) { showReturn.value = false; returnReason.value = '' }
}

onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="loading && !doc"
    :error-kind="access.kind.value"
    :error-message="access.message.value"
    :doc="doc"
    entity-label="bản chấm điểm EM"
    :record-id="name"
    back-label="Về danh sách chấm điểm EM"
    @retry="load()"
    @back="router.push('/pm/em-scorings')">
    <template #title>
    <PageHeader
      back-to="/pm/em-scorings"
      :title="`Chấm điểm EM — ${name}`"
      :breadcrumb="[{ label: 'Chấm điểm EM', to: '/pm/em-scorings' }, { label: name }]"
    />
    </template>

    <!-- Panel thao tác chỉ render ở trạng thái content (INV-UX4-5); nút theo allowed_actions (GATE-8). -->
    <template v-if="hasActions" #actions>
        <button v-if="canEdit" class="btn-secondary" data-testid="em-edit" @click="router.push(`/pm/em-scorings/${name}/edit`)">Sửa</button>
        <button v-if="actions.includes('Gửi duyệt')" class="btn-primary" :disabled="busy" data-testid="em-action-submit" @click="doSubmit">Gửi duyệt</button>
        <button v-if="actions.includes('Trả lại')" class="btn-secondary" :disabled="busy" data-testid="em-action-return" @click="showReturn = true">Trả lại</button>
        <button v-if="actions.includes('Phê duyệt')" class="btn-primary" :disabled="busy" data-testid="em-action-approve" @click="doApprove">Duyệt</button>
    </template>

    <template v-if="doc">
      <div v-if="actionError" class="bg-red-50 text-red-700 p-3 rounded-lg text-sm" data-testid="em-action-error">{{ actionError }}</div>
      <div v-if="notice" class="bg-green-50 text-green-700 p-3 rounded-lg text-sm">{{ notice }}</div>
      <div
        v-for="w in warnings"
        :key="w.code"
        class="bg-amber-50 border border-amber-200 text-amber-800 p-3 rounded-lg text-sm"
        data-testid="em-warning"
      >
        <b>{{ w.title }}:</b> {{ w.message }}
      </div>
      <div v-if="doc.workflow_state === 'Draft' && doc.return_reason" class="bg-orange-50 text-orange-800 p-3 rounded-lg text-sm">
        Bị trả lại: {{ doc.return_reason }}
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div class="card p-4 lg:col-span-2 space-y-3">
          <div class="flex items-center justify-between">
            <h3 class="text-sm font-semibold text-slate-700">Kết quả chấm điểm</h3>
            <span :class="['text-xs px-2 py-0.5 rounded-full', EM_STATE_CLASS[doc.workflow_state] || 'bg-gray-100']" data-testid="em-state">
              {{ emStateLabel(doc.workflow_state) }}
            </span>
          </div>
          <div class="flex flex-wrap gap-6 items-end">
            <div><div class="text-xs text-slate-400">Điểm EM</div><div class="text-3xl font-bold" data-testid="em-number">{{ doc.em_number }}</div></div>
            <div>
              <div class="text-xs text-slate-400">Chương trình</div>
              <div :class="doc.in_ipm_program ? 'text-green-700' : 'text-amber-700'">
                {{ doc.in_ipm_program ? 'Thuộc chương trình IPM' : 'Chỉ sửa khi hỏng' }}
              </div>
            </div>
            <div><div class="text-xs text-slate-400">Chu kỳ đề xuất</div><div>{{ doc.suggested_ipm_months || '—' }} tháng</div></div>
            <div><div class="text-xs text-slate-400">Chu kỳ duyệt</div><div class="font-semibold">{{ doc.approved_ipm_months || '—' }} tháng</div></div>
          </div>
          <dl class="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2 text-sm pt-2 border-t">
            <div class="flex justify-between"><dt class="text-slate-400">Chức năng</dt><dd>{{ EM_FUNCTION_SCORE_LABEL[doc.function_score] || doc.function_score }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Rủi ro</dt><dd>{{ EM_RISK_SCORE_LABEL[doc.risk_score] || doc.risk_score }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Yêu cầu bảo trì</dt><dd>{{ EM_MAINTENANCE_SCORE_LABEL[doc.maintenance_score] || doc.maintenance_score }}</dd></div>
            <div class="flex justify-between"><dt class="text-slate-400">Lịch sử hỏng</dt><dd>{{ EM_HISTORY_FACTOR_LABEL[doc.history_factor] || doc.history_factor }} <span class="text-xs text-slate-400">({{ doc.history_source }})</span></dd></div>
            <div v-if="doc.deviation_reason" class="md:col-span-2"><dt class="text-slate-400">Lý do chênh lệch</dt><dd>{{ doc.deviation_reason }}</dd></div>
            <div v-if="doc.notes" class="md:col-span-2"><dt class="text-slate-400">Ghi chú</dt><dd class="whitespace-pre-line">{{ doc.notes }}</dd></div>
          </dl>
        </div>

        <div class="card p-4 space-y-2 text-sm">
          <h3 class="text-sm font-semibold text-slate-700">Model & phê duyệt</h3>
          <div class="flex justify-between"><span class="text-slate-400">Model</span>
            <router-link :to="`/device-models/${doc.device_model}`" class="text-blue-600 hover:underline">{{ doc.model_name || doc.device_model }}</router-link>
          </div>
          <div class="flex justify-between"><span class="text-slate-400">Loại TTBYT</span><span>{{ BYT_DEVICE_CLASS_LABEL[doc.byt_device_class] || 'Chưa phân loại' }}</span></div>
          <div class="flex justify-between"><span class="text-slate-400">Số thiết bị</span><span>{{ doc.asset_count }}</span></div>
          <div class="flex justify-between"><span class="text-slate-400">Người chấm</span><span>{{ doc.scored_by_name || doc.scored_by || '—' }}</span></div>
          <div class="flex justify-between"><span class="text-slate-400">Người duyệt</span><span>{{ doc.approved_by_name || doc.approved_by || '—' }}</span></div>
          <div class="flex justify-between"><span class="text-slate-400">Ngày duyệt</span><span>{{ doc.approved_on ? formatDate(doc.approved_on) : '—' }}</span></div>
          <div class="flex justify-between"><span class="text-slate-400">Hiệu lực đến</span><span>{{ doc.valid_until ? formatDate(doc.valid_until) : '—' }}</span></div>
          <div v-if="doc.superseded_by" class="flex justify-between"><span class="text-slate-400">Thay thế bởi</span>
            <router-link :to="`/pm/em-scorings/${doc.superseded_by}`" class="text-blue-600 hover:underline">{{ doc.superseded_by }}</router-link>
          </div>
          <h4 class="text-xs font-semibold text-slate-500 pt-3">Các bản khác của model</h4>
          <p v-if="!doc.history.length" class="text-xs text-slate-400">Chưa có.</p>
          <ul class="space-y-1">
            <li v-for="h in doc.history" :key="h.name" class="flex justify-between text-xs">
              <router-link :to="`/pm/em-scorings/${h.name}`" class="text-blue-600 hover:underline font-mono">{{ h.name }}</router-link>
              <span>EM {{ h.em_number }} · {{ emStateLabel(h.workflow_state) }}</span>
            </li>
          </ul>
        </div>
      </div>
    </template>

    <BaseModal v-if="showReturn" title="Trả lại bản chấm điểm" size="md" :error="actionError" @close="showReturn = false">
      <textarea v-model="returnReason" rows="3" class="form-input w-full" placeholder="Lý do trả lại (bắt buộc)" data-testid="em-return-reason" />
      <template #footer>
        <button class="btn-secondary" @click="showReturn = false">Huỷ</button>
        <button class="btn-primary" :disabled="!returnReason.trim() || busy" data-testid="em-return-confirm" @click="doReturn">Trả lại</button>
      </template>
    </BaseModal>
  </DetailPageShell>
</template>
