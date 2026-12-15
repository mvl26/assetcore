<template>
  <DetailPageShell
    :loading="loading"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="store.currentSpec"
    entity-label="hồ sơ yêu cầu kỹ thuật"
    :record-id="specId"
    back-label="Về danh sách hồ sơ yêu cầu kỹ thuật"
    @retry="loadSpec()"
    @back="router.push('/tech-specs')">
    <template #title>
      <div class="page-header">
        <div>
          <h1>{{ store.currentSpec?.name || specId }} <span v-if="store.currentSpec" class="muted">phiên bản {{ store.currentSpec.version }}</span></h1>
          <div v-if="store.currentSpec" class="meta">
            Mẫu {{ (store.currentSpec as any).device_model_name || store.currentSpec.device_model_ref }} ·
            Số lượng {{ store.currentSpec.quantity }} ·
            Đề xuất {{ store.currentSpec.source_needs_request }} ·
            Kế hoạch {{ store.currentSpec.source_plan }}
          </div>
        </div>
        <button class="btn btn-outline" @click="$router.back()">← Quay lại</button>
      </div>
    </template>

    <!-- CTA vòng đời — CHỈ tồn tại ở trạng thái content (AC-UX-053). -->
    <template #actions>
      <!-- CTA workflow TRUNG GIAN server-driven (GATE-8 / LL-FE-51): 1 nút / mỗi
           action do BE emit `allowed_actions` (spec_allowed_actions đã lọc theo vai
           trò). Nhãn = action tiếng Việt trực tiếp. ZERO so-sánh `workflow_state ===`.
           Cụm tự ẩn khi `allowed_actions` rỗng/vắng (v-for trên `|| []`). 2 cạnh
           'Phê duyệt spec'/'Rút spec' KHÔNG ở đây → nút lock/withdraw dưới xử lý. -->
      <button v-for="a in store.currentSpec?.allowed_actions || []" :key="a"
              :data-testid="`cta-wf-${slug(a)}`" class="btn btn-outline" @click="onWf(a)">
        {{ a }}
      </button>
      <button v-if="canLock" data-testid="cta-lock" class="btn btn-success" @click="doLock">Chốt hồ sơ</button>
      <button v-if="canWithdraw" data-testid="cta-withdraw" class="btn btn-danger" @click="doWithdraw">Rút hồ sơ</button>
      <button v-if="canReissue" data-testid="cta-reissue" class="btn btn-primary" @click="doReissue">Phát hành lại (phiên bản mới)</button>
    </template>

    <template v-if="store.currentSpec">
    <div class="stepper">
      <span v-for="(s, i) in WORKFLOW_STATES" :key="s" :class="['step', stepClass(s, i)]">
        {{ stateLabel(s) }}
      </span>
    </div>

    <div v-if="store.error" class="alert alert-danger">
      <strong>Lỗi:</strong> {{ store.error }}
      <button class="alert-close" @click="store.clearError()">×</button>
    </div>

    <div class="tabs">
      <button v-for="t in TABS" :key="t.id" :class="['tab', { active: tab === t.id }]" @click="tab = t.id">
        {{ t.label }}
      </button>
    </div>

    <!-- Thẻ: Tổng quan -->
    <section v-show="tab === 'overview'" class="tab-content">
      <div class="grid-2col">
        <div class="card">
          <h3>Thông tin hồ sơ</h3>
          <dl>
            <dt>Kế hoạch nguồn:</dt><dd>{{ store.currentSpec.source_plan }}</dd>
            <dt>Đề xuất nhu cầu:</dt><dd>{{ store.currentSpec.source_needs_request }}</dd>
            <dt>Mẫu thiết bị:</dt><dd>{{ (store.currentSpec as any).device_model_name || store.currentSpec.device_model_ref }}</dd>
            <dt>Nhóm thiết bị:</dt><dd>{{ (store.currentSpec as any).device_category_name || store.currentSpec.device_category || '—' }}</dd>
            <dt>Số lượng:</dt><dd>{{ store.currentSpec.quantity }}</dd>
            <dt>Phiên bản:</dt><dd>{{ store.currentSpec.version }}</dd>
            <dt v-if="store.currentSpec.parent_spec">Hồ sơ gốc (đã rút):</dt>
            <dd v-if="store.currentSpec.parent_spec">{{ store.currentSpec.parent_spec }}</dd>
          </dl>
        </div>
        <div class="card">
          <h3>Tình trạng phê duyệt</h3>
          <dl>
            <dt>Trạng thái:</dt>
            <dd><span class="badge">{{ stateLabel(store.currentSpec.workflow_state) }}</span></dd>
            <dt>Người duyệt:</dt><dd>{{ store.currentSpec.approver || '—' }}</dd>
            <dt>Ngày duyệt:</dt><dd>{{ formatVnDate(store.currentSpec.approval_date) }}</dd>
            <dt v-if="store.currentSpec.workflow_state === 'Withdrawn'">Lý do rút:</dt>
            <dd v-if="store.currentSpec.workflow_state === 'Withdrawn'">
              {{ store.currentSpec.withdrawal_reason }}
            </dd>
          </dl>
        </div>
      </div>
      <!-- P1-E5 / E6b — định mức + hình thức hợp đồng dự kiến -->
      <TechSpecNormPanel
        class="mt-4"
        :spec="store.currentSpec"
        :editable="(store.currentSpec.docstatus ?? 0) === 0"
        @saved="store.fetchOne(store.currentSpec.name!)"
      />
    </section>

    <!-- Thẻ: Yêu cầu kỹ thuật -->
    <section v-show="tab === 'req'" class="tab-content">
      <div class="card">
        <h3>
          Yêu cầu kỹ thuật
          ({{ store.currentSpec.total_mandatory || 0 }} bắt buộc ·
          {{ store.currentSpec.total_optional || 0 }} tùy chọn)
        </h3>
        <RequirementTable
          :spec-name="store.currentSpec.name!"
          :rows="(store.currentSpec.requirements || []) as any"
          :editable="store.currentSpec.docstatus === 0"
          @refresh="store.fetchOne(store.currentSpec.name!)"
        />
      </div>
    </section>

    <!-- Thẻ: Benchmark -->
    <section v-show="tab === 'benchmark'" class="tab-content">
      <div class="card">
        <h3>So sánh thị trường</h3>
        <p class="muted">
          Nhập ≥ 3 ứng viên (mã, tên, hãng, giá). Hệ thống sẽ gợi ý ứng viên có
          weighted_score cao nhất theo `weighting_scheme`.
        </p>
        <table class="data-table">
          <thead>
            <tr><th>Mẫu máy</th><th>Hãng sản xuất</th><th class="num">Giá ước tính (VND)</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="(c, i) in benchmarkDraft" :key="i">
              <td><input v-model="c.model" placeholder="Mẫu máy" /></td>
              <td><input v-model="c.manufacturer" placeholder="Philips / GE / Mindray" /></td>
              <td class="num"><CurrencyInput v-model="c.price_estimate" aria-label="Giá ước tính" class="form-input w-full" /></td>
              <td><button class="btn-icon" @click="benchmarkDraft.splice(i, 1)">×</button></td>
            </tr>
            <tr v-if="!benchmarkDraft.length">
              <td colspan="5" class="muted text-center">Chưa có ứng viên nào.</td>
            </tr>
          </tbody>
        </table>
        <div class="actions">
          <button class="btn btn-outline" @click="addBenchmarkRow">+ Thêm ứng viên</button>
          <button class="btn btn-primary" :disabled="benchmarkDraft.length < 3 || benchmarkBusy"
                  @click="doSubmitBenchmark">
            {{ benchmarkBusy ? 'Đang gửi...' : 'Gửi so sánh thị trường' }}
          </button>
        </div>
      </div>
    </section>

    <!-- Thẻ: Lock-in Risk -->
    <section v-show="tab === 'lockin-action'" class="tab-content">
      <div class="card">
        <h3>Đánh giá rủi ro phụ thuộc (nhập)</h3>
        <p class="muted">5 hạng mục mặc định: Giao thức, Vật tư tiêu hao, Phần mềm, Linh kiện, Dịch vụ.</p>
        <table class="data-table">
          <thead>
            <tr><th>Hạng mục</th><th class="num">Điểm (1-5)</th><th>Ghi chú</th></tr>
          </thead>
          <tbody>
            <tr v-for="(it, i) in lockInDraft" :key="i">
              <td><input v-model="it.dimension" /></td>
              <td class="num"><input v-model.number="it.score" type="number" min="1" max="5" /></td>
              <td><input v-model="it.rationale" placeholder="Lý giải..." /></td>
            </tr>
          </tbody>
        </table>
        <div class="form-row">
          <label>Ngưỡng:
            <input v-model.number="lockInThreshold" type="number" step="0.1" min="0" max="5" />
          </label>
          <label>Phương án giảm thiểu:
            <input v-model="lockInMitigation" placeholder="Phương án giảm thiểu" />
          </label>
        </div>
        <div class="actions">
          <button class="btn btn-primary" :disabled="lockInBusy" @click="doSubmitLockIn">
            {{ lockInBusy ? 'Đang gửi...' : 'Gửi đánh giá rủi ro' }}
          </button>
        </div>
      </div>
    </section>

    <!-- Thẻ: Hạ tầng -->
    <section v-show="tab === 'infra'" class="tab-content">
      <div class="card">
        <h3>
          Tương thích hạ tầng —
          {{ infraStatusLabel(store.currentSpec.infra_status_overall) || '—' }}
        </h3>
        <div class="infra-grid">
          <div v-for="d in store.currentSpec.infra_compat" :key="d.idx"
               :class="['infra-card', infraClass(d.compatibility_status)]">
            <h4>{{ infraDomainLabel(d.domain) }}</h4>
            <span class="status">{{ infraStatusLabel(d.compatibility_status) }}</span>
            <p v-if="d.required_state" class="meta">Yêu cầu: {{ d.required_state }}</p>
            <p v-if="d.upgrade_cost_estimate" class="meta">
              Chi phí dự kiến: {{ formatVnd(d.upgrade_cost_estimate) }}
            </p>
          </div>
        </div>
      </div>
    </section>

    <!-- Thẻ: Phụ thuộc nhà cung cấp -->
    <section v-show="tab === 'lockin'" class="tab-content">
      <div class="card">
        <h3>Đánh giá rủi ro phụ thuộc nhà cung cấp</h3>
        <div class="score-display" v-if="store.currentSpec.lock_in_score != null">
          <span class="score-value" :class="lockClass(store.currentSpec.lock_in_score)">
            {{ store.currentSpec.lock_in_score.toFixed(4) }}
          </span>
          <span class="score-label">/ 5 điểm (mục tiêu ≤ 2,5)</span>
        </div>
        <p v-else class="muted">Chưa có đánh giá rủi ro phụ thuộc nhà cung cấp.</p>
        <div v-if="store.currentSpec.mitigation_plan" class="mitigation">
          <h4>Phương án giảm thiểu rủi ro</h4>
          <p>{{ store.currentSpec.mitigation_plan }}</p>
        </div>
      </div>
    </section>

    </template>
  </DetailPageShell>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useImm02Store } from '@/stores/imm02'
import type { SpecState } from '@/types/imm02'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import {
  stateLabel, formatVnd, formatVnDate,
  infraDomainLabel, infraStatusLabel,
} from '@/utils/wave2Labels'
import RequirementTable from '@/components/tech-specs/RequirementTable.vue'
import TechSpecNormPanel from '@/components/tech-specs/TechSpecNormPanel.vue'
import { submitBenchmark, submitLockInAssessment } from '@/api/imm02'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'

const props = defineProps<{ id: string }>()
const route = useRoute()
const router = useRouter()
const store = useImm02Store()
const notify = useNotify()

// ── Lượt NẠP hồ sơ (lô 2, nhóm N4) ────────────────────────────────────────────
// `onMounted` cũ gọi `store.fetchOne(...)` **không có catch nào**: 404/403/mất mạng đều rơi
// xuống nhánh `v-else` in «Không có dữ liệu» — đúng thể loại *lỗi giả dạng rỗng* đã diệt ở
// lớp danh sách. `stores/imm02` chỉ giữ `error` dạng CHUỖI ⇒ không phân loại được kind, nên
// view tự `try/catch` và giữ ref lỗi của riêng nó (KHÔNG sửa `stores/`, §13.3).
const loading = ref(true)                      // INV-UX4-8 — chống nháy 404 một nhịp
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

const specId = computed<string>(() => props.id || (route.params.id as string))

async function loadSpec(): Promise<void> {
  loadError.value = null                       // INV-UX4-7 — xoá lỗi ở DÒNG ĐẦU
  loading.value = true
  try {
    await store.fetchOne(specId.value)
  } catch (e: unknown) {
    loadError.value = e
  } finally {
    loading.value = false
  }
}

// data-testid ổn định cho nút CTA workflow: bỏ dấu tiếng Việt + kebab-case.
// 'Gửi rà soát' → 'gui-ra-soat'. Chỉ dùng cho testid, KHÔNG là value gửi BE.
function slug(s: string): string {
  return s
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd').replace(/Đ/g, 'D')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
}

// Bấm 1 nút CTA workflow → transition qua store (server là guard THẬT), refetch;
// phản hồi qua notify contract (success toast / lỗi = fromError render registry).
async function onWf(action: string) {
  const ok = await store.transitionWorkflow(props.id, action)
  if (ok) notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `hồ sơ ${props.id}` } })
  else notify.fromError(store.lastApiError)
}

type TabId = 'overview' | 'req' | 'infra' | 'lockin' | 'benchmark' | 'lockin-action'
const TABS: { id: TabId; label: string }[] = [
  { id: 'overview',      label: '1. Tổng quan' },
  { id: 'req',           label: '2. Yêu cầu kỹ thuật' },
  { id: 'infra',         label: '3. Tương thích hạ tầng' },
  { id: 'benchmark',     label: '4. So sánh thị trường' },
  { id: 'lockin-action', label: '5. Đánh giá rủi ro' },
  { id: 'lockin',        label: '6. Phụ thuộc nhà cung cấp (xem)' },
]
const tab = ref<TabId>('overview')

const WORKFLOW_STATES: SpecState[] = [
  'Draft', 'Reviewing', 'Benchmarked', 'Risk Assessed', 'Pending Approval', 'Locked',
]

// CTA gating server-driven (GATE-8 / LL-FE-51): đọc DUY NHẤT cờ do get_tech_spec
// DERIVE từ (guard-state THỰC ∧ vai trò duyệt). ZERO so-sánh-trạng-thái hardcode ở đây —
// nút ẩn (v-if) khi cờ false / vắng (default false → không lỗi console khi field vắng).
// Guard THẬT nằm ở BE (_require_spec_approver + state) → FE chỉ ẩn/hiện, không nới quyền.
const canLock = computed(() => store.currentSpec?.can_lock === true)
const canWithdraw = computed(() => store.currentSpec?.can_withdraw === true)
const canReissue = computed(() => store.currentSpec?.can_reissue === true)

function stepClass(_s: SpecState, i: number): string {
  const cur = store.currentSpec?.workflow_state
  if (!cur || cur === 'Withdrawn') return ''
  const ci = WORKFLOW_STATES.indexOf(cur)
  if (i < ci) return 'done'
  if (i === ci) return 'active'
  return ''
}
function infraClass(s: string): string {
  return ({
    'Compatible': 'ok', 'N/A': 'na',
    'Need Upgrade': 'warn', 'Need Major Upgrade': 'danger',
  } as Record<string, string>)[s] || ''
}
function lockClass(s: number): string {
  if (s > 3.5) return 'danger'; if (s > 2.5) return 'warn'; return 'ok'
}

async function doLock() {
  if (!store.currentSpec?.name) return
  const approver = globalThis.prompt('Tài khoản người chốt hồ sơ:', 'admin@example.com')
  if (!approver) return
  await store.lock(store.currentSpec.name, approver, 'Đã chốt qua giao diện')
  await store.fetchOne(store.currentSpec.name)
}
async function doWithdraw() {
  if (!store.currentSpec?.name) return
  const reason = globalThis.prompt('Lý do rút hồ sơ:')
  if (!reason) return
  await store.withdraw(store.currentSpec.name, reason)
  await store.fetchOne(store.currentSpec.name)
}
// ── Benchmark (FE-02-02) ──
interface BenchmarkCandidate {
  model: string
  manufacturer: string
  price_estimate?: number
}
const benchmarkDraft = ref<BenchmarkCandidate[]>([])
const benchmarkBusy = ref(false)
function addBenchmarkRow() {
  benchmarkDraft.value.push({ model: '', manufacturer: '', price_estimate: 0 })
}
async function doSubmitBenchmark() {
  if (!store.currentSpec?.name || benchmarkDraft.value.length < 3) return
  benchmarkBusy.value = true
  try {
    await submitBenchmark(
      store.currentSpec.name,
      benchmarkDraft.value as unknown as Record<string, unknown>[],
    )
    benchmarkDraft.value = []
    await store.fetchOne(store.currentSpec.name)
  } finally {
    benchmarkBusy.value = false
  }
}

// ── Lock-in Risk submit (FE-02-02) ──
interface LockInItem { dimension: string; score: number; rationale?: string }
const lockInDraft = ref<LockInItem[]>([
  { dimension: 'Protocol Standard', score: 2 },
  { dimension: 'Consumable Source', score: 2 },
  { dimension: 'Software License',  score: 2 },
  { dimension: 'Parts Source',      score: 2 },
  { dimension: 'Service Tooling',   score: 2 },
])
const lockInThreshold = ref<number>(2.5)
const lockInMitigation = ref<string>('')
const lockInBusy = ref(false)
async function doSubmitLockIn() {
  if (!store.currentSpec?.name) return
  lockInBusy.value = true
  try {
    await submitLockInAssessment(
      store.currentSpec.name,
      lockInDraft.value as unknown as Record<string, unknown>[],
      lockInThreshold.value,
      lockInMitigation.value,
    )
    await store.fetchOne(store.currentSpec.name)
  } finally {
    lockInBusy.value = false
  }
}

async function doReissue() {
  if (!store.currentSpec?.name) return
  const res = await store.reissue(store.currentSpec.name)
  router.push({ name: 'TechSpecDetail', params: { id: res.name } })
}

onMounted(loadSpec)
</script>

<style scoped>
.tech-spec-detail { padding: 1.5rem; }
.page-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 1rem; }
.meta { color: #6b7280; font-size: 0.85rem; }
.muted { color: #6b7280; }
.stepper { display: flex; gap: 0.5rem; margin: 1rem 0 1.5rem; flex-wrap: wrap; }
.step { padding: 0.4rem 0.9rem; border-radius: 999px; background: #f3f4f6; color: #6b7280; font-size: 0.8rem; }
.step.done { background: #d1fae5; color: #065f46; }
.step.active { background: #2563eb; color: white; font-weight: 600; }
.tabs { display: flex; gap: 0.25rem; border-bottom: 2px solid #e5e7eb; margin-bottom: 1rem; }
.tab { padding: 0.6rem 1.2rem; border: none; background: none; cursor: pointer; font-weight: 500; color: #6b7280; border-bottom: 2px solid transparent; margin-bottom: -2px; }
.tab.active { color: #2563eb; border-bottom-color: #2563eb; }
.grid-2col { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
.card { background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1rem; margin-bottom: 1rem; }
.card h3 { margin: 0 0 0.75rem; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 0.5rem 1rem; margin: 0; }
dl dt { color: #6b7280; }
dl dd { margin: 0; font-weight: 500; }
.data-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.data-table th, .data-table td { padding: 0.5rem 0.75rem; text-align: left; border-bottom: 1px solid #f1f5f9; }
.data-table th { background: #f9fafb; font-weight: 600; }
.data-table .num { text-align: right; }
.data-table .center { text-align: center; }
.text-center { text-align: center; }
.infra-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; }
.infra-card { padding: 1rem; border-radius: 8px; border: 1px solid #e5e7eb; background: white; }
.infra-card h4 { margin: 0 0 0.5rem; }
.infra-card .status { font-weight: 600; }
.infra-card.ok { border-left: 4px solid #10b981; }
.infra-card.warn { border-left: 4px solid #f59e0b; }
.infra-card.danger { border-left: 4px solid #ef4444; background: #fef2f2; }
.infra-card.na { opacity: 0.6; }
.score-display { font-size: 2.5rem; font-weight: 700; padding: 1rem; }
.score-value.danger { color: #b91c1c; }
.score-value.warn { color: #c2410c; }
.score-value.ok { color: #065f46; }
.score-label { font-size: 1rem; color: #6b7280; font-weight: 400; margin-left: 0.5rem; }
.mitigation { margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #f1f5f9; }
.action-bar { position: sticky; bottom: 0; background: white; padding: 0.75rem 1rem; margin-top: 1rem; border-top: 1px solid #e5e7eb; display: flex; gap: 0.5rem; justify-content: flex-end; }
.alert { background: #fef2f2; border: 1px solid #fca5a5; padding: 0.75rem 1rem; border-radius: 6px; margin-bottom: 1rem; display: flex; justify-content: space-between; }
.alert-close { background: none; border: none; cursor: pointer; }
.btn { padding: 0.5rem 1rem; border-radius: 6px; border: 1px solid #d1d5db; background: white; cursor: pointer; }
.btn-primary { background: #2563eb; color: white; border-color: #2563eb; }
.btn-success { background: #10b981; color: white; border-color: #10b981; }
.btn-danger { background: #ef4444; color: white; border-color: #ef4444; }
.btn-outline { background: white; color: #2563eb; border-color: #2563eb; }
.loading { padding: 3rem; text-align: center; color: #6b7280; }
.badge { display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; background: #e5e7eb; }
code { font-family: ui-monospace, monospace; background: #f3f4f6; padding: 0.1rem 0.3rem; border-radius: 4px; }
.actions { display: flex; gap: 0.5rem; padding-top: 0.75rem; }
.form-row { display: flex; gap: 1rem; padding-top: 0.5rem; }
.form-row label { display: flex; gap: 0.5rem; align-items: center; font-size: 0.85rem; color: #475569; }
.form-row input { padding: 0.3rem 0.5rem; border: 1px solid #d1d5db; border-radius: 4px; }
.btn-icon { background: none; border: none; cursor: pointer; color: #6b7280; font-size: 1rem; }
.btn-icon:hover { color: #b91c1c; }
</style>
