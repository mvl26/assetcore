<script setup lang="ts">
// IMM-10 P1-E8 — Chi tiết thông báo thu hồi (06 §P1-E8.2).
// Nút workflow lấy NGUYÊN từ `allowed_actions[]` của server; cờ `can_*` do server tính.
// Cập nhật từng dòng thiết bị qua `RecallActionEditor` (dùng chung với màn của khoa).
import { computed, onMounted, ref, watch } from 'vue'
import type { DetailTab } from '@/components/common/DetailTabBar.vue'
import { useRoute, useRouter } from 'vue-router'
import { useRecallStore } from '@/stores/imm10'
import type { RecallAction, RecallAllowedAction, RecallNoticeInput } from '@/api/imm10'
import { getRecallPrint, getRecallResultReport, type RecallPrintCode } from '@/api/imm10'
import type { RecallResultReport } from '@/api/imm10'
import { toApiError } from '@/api/errors'
import { useModal } from '@/composables/useModal'
import { useToast } from '@/composables/useToast'
import { formatDate } from '@/utils/formatters'
import {
  RECALL_DEADLINE_STATUS_CLASS, recallActionStatusClass, recallSourceLabel, recallStateClass,
  recallStateLabel,
} from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import RecallActionEditor from '@/components/compliance/RecallActionEditor.vue'
import ReportPrintModal from '@/components/common/ReportPrintModal.vue'

/** Chỉ mở liên kết tới tệp đã tải lên hệ thống — chặn `javascript:` / URL lạ từ dữ liệu. */
function safeFileHref(url?: string | null): string {
  return url && /^\/(private\/)?files\//.test(url) ? url : ''
}

const props = defineProps<{ id?: string }>()
const route = useRoute()
const router = useRouter()
const store = useRecallStore()
const modal = useModal()
const toast = useToast()

const name = computed(() => props.id || (route.params.id as string) || '')
const doc = computed(() => store.current)
/** Lỗi nạp bản ghi — phân loại 404/403/mạng qua SSoT `useDetailAccess` (AC-UX-072). */
const access = useDetailAccess(() => store.detailApiError)
const busy = ref(false)
const formError = ref('')
const tab = ref<string>('actions')
/** Thanh tab qua SSoT `DetailTabBar` (AC-UX-069) — shell vẽ, view chỉ khai. */
const tabs = computed<DetailTab[]>(() => [
  { key: 'actions', label: 'Thiết bị bị ảnh hưởng', badge: doc.value?.actions.length ?? 0 },
  { key: 'unmatched', label: 'Serial không tìm thấy', badge: doc.value?.unmatched_serials.length ?? 0 },
  { key: 'report', label: 'Báo cáo kết quả' },
])
watch(tab, (t) => { if (t === 'report') void openReport() })
const editing = ref<string>('')
const newAsset = ref('')
const report = ref<RecallResultReport | null>(null)

/** Bước cần dữ liệu kèm: Không áp dụng (bằng chứng) / Đóng (tệp báo cáo kết quả). */
const pending = ref<RecallAllowedAction | null>(null)
const extra = ref<RecallNoticeInput>({})

const models = computed(() => (doc.value?.affected_models || [])
  .map((m) => (m.udi_di ? `${m.model_name || m.device_model} (UDI-DI ${m.udi_di})` : (m.model_name || m.device_model)))
  .join(', ') || doc.value?.device_model || '—')

async function load(): Promise<void> {
  formError.value = ''
  await store.fetchDetail(name.value)
}

function showError(e: unknown): void {
  formError.value = toApiError(e).message
}

async function runAction(a: RecallAllowedAction): Promise<void> {
  formError.value = ''
  if (a.action === 'not_applicable' || (a.action === 'close' && doc.value?.report_required)) {
    pending.value = a
    extra.value = {
      not_applicable_evidence: doc.value?.not_applicable_evidence || '',
      not_applicable_file: doc.value?.not_applicable_file || '',
      report_file: doc.value?.report_file || '',
    }
    return
  }
  if (a.action === 'activate') {
    const ok = await modal.confirm({
      title: 'Kích hoạt thông báo thu hồi',
      body: doc.value?.auto_block
        ? `Hệ thống sẽ tạm ngừng sử dụng ${doc.value.matched_count} thiết bị khớp và báo cho các khoa. Tiếp tục?`
        : 'Hệ thống sẽ báo cho các khoa có thiết bị khớp. Tiếp tục?',
      confirmText: 'Kích hoạt', cancelText: 'Huỷ', tone: 'critical',
    })
    if (!ok) return
  }
  await doTransition(a, {})
}

async function doTransition(a: RecallAllowedAction, data: RecallNoticeInput): Promise<void> {
  busy.value = true
  try {
    await store.transition(name.value, a.action, data)
    toast.success(`Đã thực hiện: ${a.label}`)
    pending.value = null
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function confirmPending(): Promise<void> {
  if (!pending.value) return
  const a = pending.value
  const data: RecallNoticeInput = a.action === 'not_applicable'
    ? { not_applicable_evidence: extra.value.not_applicable_evidence, not_applicable_file: extra.value.not_applicable_file }
    : { report_file: extra.value.report_file }
  await doTransition(a, data)
}

async function match(): Promise<void> {
  busy.value = true
  formError.value = ''
  try {
    const r = await store.match(name.value)
    toast.success(`Đối chiếu xong: khớp ${r.matched}, thêm mới ${r.created}, gỡ ${r.removed}`
      + (r.unmatched_serials.length ? `, ${r.unmatched_serials.length} serial không tìm thấy` : ''))
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function addAsset(): Promise<void> {
  if (!newAsset.value) return
  busy.value = true
  formError.value = ''
  try {
    await store.addAction(name.value, newAsset.value)
    toast.success(`Đã thêm thiết bị ${newAsset.value}`)
    newAsset.value = ''
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

/** Khoá tay (BR-10-24) — lý do nhập ngay dưới dòng. */
const blockFor = ref('')
const blockReason = ref('')

async function confirmBlock(row: RecallAction): Promise<void> {
  const reason = blockReason.value.trim()
  if (!reason) {
    formError.value = 'Nhập lý do khoá sử dụng'
    return
  }
  busy.value = true
  try {
    await store.blockAction(row.name, reason)
    toast.success(`Đã khoá sử dụng ${row.asset_name || row.asset}`)
    blockFor.value = ''
    blockReason.value = ''
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function onSaved(): Promise<void> {
  editing.value = ''
  await load()
}

async function openReport(): Promise<void> {
  try {
    report.value = await getRecallResultReport(name.value)
  } catch (e) {
    showError(e)
  }
}

// #19 — bản in qua mẫu chung (IMM Report Template): danh sách theo khoa / báo cáo kết quả.
const printing = ref<{ title: string; code: RecallPrintCode; department: string } | null>(null)
function openPrint(code: RecallPrintCode, department = '', departmentName = ''): void {
  const title = code === 'RECALL_RESULT'
    ? 'Báo cáo kết quả thực hiện thu hồi'
    : `Danh sách thiết bị bị ảnh hưởng — ${departmentName || 'toàn viện'}`
  printing.value = { title, code, department }
}
function printLoader() {
  const p = printing.value!
  return getRecallPrint(name.value, p.code, p.department)
}

onMounted(load)
</script>

<template>
  <DetailPageShell
    :loading="store.detailLoading && !doc"
    :error-kind="access.kind.value"
    :error-message="access.message.value"
    :doc="doc"
    entity-label="thông báo thu hồi"
    :record-id="name"
    back-label="Về danh sách thu hồi"
    :tabs="doc ? tabs : []"
    v-model:active-tab="tab"
    data-testid="recall-detail"
    @retry="load()"
    @back="router.push('/recalls')">
    <template #title>
      <PageHeader :title="doc ? `${doc.name} · ${doc.title}` : 'Thông báo thu hồi'" back-to="/recalls"
        :breadcrumb="[{ label: 'IMM-10 · Thu hồi', to: '/recalls' }, { label: name }]" />
    </template>

    <template v-if="doc" #actions>
      <div class="ml-auto flex flex-wrap gap-2" data-testid="workflow-actions">
            <button v-if="doc.can_edit" class="btn-ghost" data-testid="btn-edit"
              @click="router.push(`/recalls/${doc.name}/edit`)">Sửa</button>
            <button v-if="doc.can_match" class="btn-ghost" :disabled="busy" data-testid="btn-match" @click="match">
              {{ doc.match_run_on ? 'Đối chiếu lại' : 'Đối chiếu thiết bị' }}
            </button>
            <button v-for="a in doc.allowed_actions" :key="a.action" class="btn-primary" :disabled="busy"
              :data-testid="`action-${a.action}`" @click="runAction(a)">
              {{ a.label }}
            </button>
          </div>
    </template>

    <template v-if="doc">
      <div class="card p-4 mb-4">
        <div class="flex flex-wrap items-center gap-3 mb-3">
          <span class="badge" :class="recallStateClass(doc.workflow_state)" data-testid="state-badge">
            {{ recallStateLabel(doc.workflow_state) }}
          </span>
          <span>{{ doc.notice_type || 'Thu hồi' }}</span>
        </div>
        <dl class="grid md:grid-cols-3 gap-x-6 gap-y-1 text-sm">
          <div><dt class="inline text-gray-500">Nguồn: </dt><dd class="inline">{{ recallSourceLabel(doc.source) }}</dd></div>
          <div><dt class="inline text-gray-500">Số văn bản: </dt><dd class="inline">{{ doc.reference_no || '—' }}</dd></div>
          <div>
            <dt class="inline text-gray-500">QĐ Bộ Y tế: </dt>
            <dd class="inline">{{ doc.byt_decision_no || '—' }}
              <a v-if="safeFileHref(doc.byt_decision_file)" class="link ml-1" :href="safeFileHref(doc.byt_decision_file)" target="_blank" rel="noopener">[tệp]</a>
            </dd>
          </div>
          <div class="md:col-span-2"><dt class="inline text-gray-500">Model: </dt><dd class="inline" data-testid="models">{{ models }}</dd></div>
          <div><dt class="inline text-gray-500">Hành động: </dt><dd class="inline">{{ doc.required_action || '—' }}</dd></div>
          <div><dt class="inline text-gray-500">Ngày phát hành: </dt><dd class="inline">{{ formatDate(doc.published_date) }}</dd></div>
          <div><dt class="inline text-gray-500">Hạn xử lý: </dt><dd class="inline">{{ formatDate(doc.action_deadline) }}</dd></div>
          <div><dt class="inline text-gray-500">Hạn báo cáo: </dt><dd class="inline">{{ formatDate(doc.report_due_date) }}</dd></div>
          <div data-testid="counts">
            <dt class="inline text-gray-500">Khớp: </dt>
            <dd class="inline">{{ doc.matched_count || 0 }} thiết bị · đã đóng {{ doc.closed_count || 0 }}</dd>
          </div>
          <div><dt class="inline text-gray-500">Đối chiếu lần cuối: </dt><dd class="inline">{{ formatDate(doc.match_run_on) }}</dd></div>
        </dl>
        <p v-if="doc.action_required" class="text-sm mt-2 whitespace-pre-line">{{ doc.action_required }}</p>
      </div>

      <div v-if="formError" class="card p-3 mb-4 bg-red-50 text-red-700" role="alert" data-testid="form-error">
        {{ formError }}
      </div>

      <div v-if="pending" class="card p-4 mb-4" data-testid="pending-box">
        <template v-if="pending.action === 'not_applicable'">
          <label class="form-label" for="na-ev">Căn cứ không áp dụng *</label>
          <textarea id="na-ev" v-model="extra.not_applicable_evidence" class="form-input w-full" rows="2" />
          <FileUploadField v-model="extra.not_applicable_file as string" doctype="IMM Recall Notice"
            fieldname="not_applicable_file" :docname="doc.name" label="Tệp căn cứ" />
        </template>
        <template v-else>
          <FileUploadField v-model="extra.report_file as string" doctype="IMM Recall Notice"
            fieldname="report_file" :docname="doc.name" label="Báo cáo kết quả (tệp) *" />
        </template>
        <div class="flex gap-2 mt-2">
          <button class="btn-primary" :disabled="busy" data-testid="btn-pending-ok" @click="confirmPending">
            {{ pending.label }}
          </button>
          <button class="btn-ghost" @click="pending = null">Đóng</button>
        </div>
      </div>


      <div v-if="tab === 'actions'" class="card p-0 overflow-x-auto">
        <table class="table w-full text-sm" data-testid="action-table">
          <thead>
            <tr>
              <th>Thiết bị</th><th>Khoa</th><th>Căn cứ khớp</th><th>Trạng thái</th><th>Hạn</th>
              <th>Bằng chứng</th><th></th>
            </tr>
          </thead>
          <tbody>
            <template v-for="r in doc.actions" :key="r.name">
              <tr data-testid="action-row">
                <td>
                  <a class="link" @click="router.push(`/assets/${r.asset}`)">{{ r.asset_name || r.asset }}</a>
                  <span class="text-gray-400"> ({{ r.asset }})</span>
                  <span v-if="r.is_blocked" class="badge bg-red-100 text-red-700 ml-1">Tạm ngừng sử dụng</span>
                </td>
                <td>{{ r.department_name || '—' }}</td>
                <td>
                  {{ r.match_basis }}
                  <span v-if="r.needs_manual_check" class="badge bg-amber-100 text-amber-700 ml-1"
                    data-testid="manual-check">Cần kiểm tra tay</span>
                </td>
                <td><span class="badge" :class="recallActionStatusClass(r.action_status)">{{ r.action_status }}</span></td>
                <td>
                  {{ formatDate(r.action_deadline) }}
                  <span v-if="r.deadline_status" :class="RECALL_DEADLINE_STATUS_CLASS[r.deadline_status]">
                    · {{ r.deadline_status }}
                  </span>
                </td>
                <td>
                  <a v-if="safeFileHref(r.evidence)" class="link" :href="safeFileHref(r.evidence)" target="_blank" rel="noopener">Xem</a>
                  <span v-else>—</span>
                </td>
                <td class="whitespace-nowrap">
                  <button v-if="r.is_open && doc.can_match" class="btn-ghost text-xs" data-testid="btn-update-row"
                    @click="editing = editing === r.name ? '' : r.name">Cập nhật</button>
                  <button v-if="doc.can_block && r.is_open && !r.is_blocked" class="btn-ghost text-xs text-red-700"
                    data-testid="btn-block" @click="blockFor = r.name; blockReason = ''">Khoá sử dụng</button>
                </td>
              </tr>
              <tr v-if="blockFor === r.name" data-testid="block-box">
                <td colspan="7" class="bg-red-50">
                  <div class="flex gap-2 items-center">
                    <input v-model="blockReason" class="form-input flex-1" placeholder="Lý do tạm ngừng sử dụng *" />
                    <button class="btn-primary text-sm" :disabled="busy" data-testid="btn-block-ok"
                      @click="confirmBlock(r)">Khoá</button>
                    <button class="btn-ghost text-sm" @click="blockFor = ''">Huỷ</button>
                  </div>
                </td>
              </tr>
              <tr v-if="editing === r.name">
                <td colspan="7" class="bg-gray-50">
                  <RecallActionEditor :row="r" :required-action="doc.required_action || ''"
                    @saved="onSaved" @cancel="editing = ''" />
                </td>
              </tr>
            </template>
          </tbody>
        </table>
        <p v-if="!doc.actions.length" class="p-4 text-gray-500 text-sm">
          Chưa có thiết bị. Bấm "Đối chiếu thiết bị" để tìm thiết bị khớp trong sổ.
        </p>
        <div v-if="doc.can_add_action" class="flex gap-2 p-3 items-end" data-testid="add-asset">
          <div class="w-80">
            <SmartSelect v-model="newAsset" doctype="AC Asset" placeholder="Thêm tay thiết bị..." />
          </div>
          <button class="btn-ghost text-sm" :disabled="busy || !newAsset" @click="addAsset">Thêm thiết bị</button>
        </div>
      </div>

      <div v-else-if="tab === 'unmatched'" class="card p-4" data-testid="unmatched">
        <p v-if="!doc.unmatched_serials.length" class="text-gray-500 text-sm">Mọi serial trong thông báo đều có trong sổ.</p>
        <ul v-else class="font-mono text-sm columns-3">
          <li v-for="s in doc.unmatched_serials" :key="s">{{ s }}</li>
        </ul>
      </div>

      <div v-else class="card p-4" data-testid="report">
        <template v-if="report">
          <div class="mb-3 flex flex-wrap gap-2" data-testid="recall-print-actions">
            <button type="button" class="btn-ghost text-sm" data-testid="recall-print-by-dept"
              @click="openPrint('RECALL_AFFECTED_BY_DEPT')">In danh sách theo khoa</button>
            <button type="button" class="btn-primary text-sm" data-testid="recall-print-result"
              @click="openPrint('RECALL_RESULT')">In / xuất báo cáo kết quả</button>
          </div>
          <div class="grid grid-cols-2 md:grid-cols-5 gap-3 text-sm mb-4">
            <div>Bị ảnh hưởng: <b>{{ report.summary.affected }}</b></div>
            <div>Đã cách ly: <b>{{ report.summary.isolated }}</b></div>
            <div>Đã khắc phục: <b>{{ report.summary.fixed }}</b></div>
            <div>Đã trả lại: <b>{{ report.summary.returned }}</b></div>
            <div>Không bị ảnh hưởng: <b>{{ report.summary.not_affected }}</b></div>
            <div>Chờ xử lý: <b>{{ report.summary.pending }}</b></div>
            <div>Đúng hạn: <b>{{ report.summary.on_time }}</b></div>
            <div>Trễ / quá hạn: <b>{{ report.summary.late }}</b></div>
            <div>TB ngày xử lý: <b>{{ report.summary.avg_processing_days ?? '—' }}</b></div>
          </div>
          <table class="table w-full text-sm">
            <thead><tr><th>Khoa</th><th>Tổng</th><th>Còn mở</th><th>Đã đóng</th><th></th></tr></thead>
            <tbody>
              <tr v-for="d in report.by_department" :key="d.department">
                <td>{{ d.department_name || '—' }}</td><td>{{ d.total }}</td><td>{{ d.open }}</td><td>{{ d.closed }}</td>
                <td class="text-right">
                  <button v-if="d.department" type="button" class="text-xs text-blue-700 hover:underline"
                    :data-testid="`recall-print-dept-${d.department}`"
                    @click="openPrint('RECALL_AFFECTED_BY_DEPT', d.department, d.department_name)">In bản gửi khoa</button>
                </td>
              </tr>
            </tbody>
          </table>
        </template>
        <p v-else class="text-gray-500 text-sm">Đang tải báo cáo…</p>
      </div>
      <ReportPrintModal v-if="printing" :title="printing.title" :loader="printLoader" @close="printing = null" />
    </template>
  </DetailPageShell>
</template>
