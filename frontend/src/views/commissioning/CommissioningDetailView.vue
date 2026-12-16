<script setup lang="ts">
import { ref, watch, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useCommissioningStore } from '@/stores/imm04'
import { useImm05Store } from '@/stores/imm05'
import { usePermissions } from '@/composables/usePermissions'
import { useToast } from '@/composables/useToast'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import CommissioningForm from '@/components/commissioning/CommissioningForm.vue'
import ApprovalPanel from '@/components/commissioning/ApprovalPanel.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { type DetailTab } from '@/components/common/DetailTabBar.vue'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { getGateStatus } from '@/api/imm04'
import type { GateStatus } from '@/api/imm04'
import { gateStatusErrorMessage } from '@/components/commissioning/gateStatusError'
import { COMMISSIONING_SOURCE_DONATION, donationStateLabel, dossierStatusLabel } from '@/constants/labels'
import type { AssetDossierDocItem } from '@/api/imm05'

const props  = defineProps<{ id: string }>()
const router = useRouter()
const route  = useRoute()
const store  = useCommissioningStore()
const imm05  = useImm05Store()
const perms  = usePermissions()
const toast  = useToast()
const notify = useNotify()

// ─── Edit mode ───────────────────────────────────────────────────────────────
const editMode = ref(false)

function enterEdit() { editMode.value = true }
function cancelEdit() {
  editMode.value = false
  store.clearError()
}

// ─── Confirm modal ───────────────────────────────────────────────────────────
type ConfirmIntent = 'delete' | 'cancel'
const confirmIntent  = ref<ConfirmIntent | null>(null)
const confirmPending = ref(false)

function openConfirm(intent: ConfirmIntent) { confirmIntent.value = intent }
function closeConfirm() { confirmIntent.value = null }

const confirmConfig = computed(() => {
  if (confirmIntent.value === 'delete') return {
    title:   'Xóa phiếu lắp đặt',
    message: `Phiếu ${props.id} sẽ bị xóa vĩnh viễn và không thể khôi phục. Bạn có chắc chắn?`,
    confirm: 'Xóa phiếu',
    variant: 'red' as const,
  }
  return {
    title:   'Hủy phiếu đã duyệt',
    message: `Phiếu ${props.id} sẽ chuyển sang trạng thái Đã hủy (docstatus = 2). Không thể hoàn tác. Tiếp tục?`,
    confirm: 'Hủy phiếu',
    variant: 'red' as const,
  }
})

async function executeConfirm() {
  confirmPending.value = true
  if (confirmIntent.value === 'delete') {
    const ok = await store.deleteDoc(props.id)
    confirmPending.value = false
    closeConfirm()
    if (ok) {
      toast.success('Đã xóa phiếu thành công.')
      router.push('/commissioning')
    } else {
      notify.fromError(store.lastApiError)
    }
  } else if (confirmIntent.value === 'cancel') {
    const ok = await store.cancelDoc(props.id)
    confirmPending.value = false
    closeConfirm()
    if (ok) {
      toast.success('Đã hủy phiếu thành công.')
    } else {
      notify.fromError(store.lastApiError)
    }
  }
}

// ─── Toolbar computed ────────────────────────────────────────────────────────
const isDraft     = computed(() => (store.currentDoc?.docstatus ?? -1) === 0)
const isSubmitted = computed(() => (store.currentDoc?.docstatus ?? -1) === 1)
const isCancelled = computed(() => (store.currentDoc?.docstatus ?? -1) === 2)
const canCancel   = computed(() => isSubmitted.value && (perms.isAdmin.value || perms.isQA.value))

// ─── Tabs ────────────────────────────────────────────────────────────────────
// Tab của màn này THEO ROUTE, không theo state cục bộ: mỗi tab là một URL riêng nên
// deep-link và nút Back của trình duyệt đều chạy. Vì vậy `activeTab` phải giữ nguyên
// dạng `computed` đọc `route.name` — đổi sang `ref` là mất cả hai (ADR-UX-20 / N3),
// và cũng là lý do BẮT BUỘC dùng `:model-value` + handler thay vì `v-model`
// (computed không có setter).
const activeTab = computed(() => {
  if (route.name === 'CommissioningNC')       return 'nc'
  if (route.name === 'CommissioningTimeline') return 'timeline'
  return 'detail'
})

// Markup thanh tab do SSoT `DetailTabBar` vẽ (AC-UX-068). `badge` = số phiếu không phù
// hợp còn MỞ; SSoT không render phần tử nào khi giá trị là 0 ⇒ hành vi y hệt
// `v-if="store.openNcCount > 0"` của bản tự chế cũ, nhưng nay có role/aria + cuộn ngang.
const COMMISSIONING_TABS = computed<DetailTab[]>(() => [
  { key: 'detail',   label: 'Chi tiết phiếu' },
  { key: 'nc',       label: 'Không phù hợp', badge: store.openNcCount },
  { key: 'timeline', label: 'Lịch sử' },
])

function onTabSelect(key: string): void {
  const target: Record<string, string> = {
    detail:   `/commissioning/${props.id}`,
    nc:       `/commissioning/${props.id}/nc`,
    timeline: `/commissioning/${props.id}/timeline`,
  }
  const to = target[key]
  if (to) void router.push(to)
}

// ─── compliance ───────────────────────────────────────────────────────
const imm05DocStatus   = ref<string | null>(null)
const imm05Pct         = ref(0)
const imm05Missing     = ref<string[]>([])
const imm05Expired     = ref<string[]>([])
const imm05Expiring    = ref<string[]>([])
const imm05ReqTotal    = ref<number | null>(null)
const imm05ReqSatisfied = ref<number | null>(null)
const imm05Hidden      = ref(0)
/** Dòng hồ sơ đã LỌC QUYỀN của server, nhóm theo `doc_category` (AC-CR-81). */
const imm05Documents   = ref<Record<string, AssetDossierDocItem[]>>({})
/** `is_compliant` của server (0|1); `null` = chưa tải xong / BE chưa có CR-75. */
const imm05CompliantFlag = ref<number | null>(null)
const finalAsset       = computed(() => store.currentDoc?.final_asset ?? null)
// CR-75: quyết định bằng khoá SỐ `is_compliant`, KHÔNG so chuỗi `document_status`
// (so chuỗi làm nhánh `Expiring_Soon` chết và báo đỏ nhầm khi BE phát 'Complete').
// `null` = chưa biết ⇒ vẫn coi hợp lệ để không nháy đỏ giả (06 §4.4 điểm 1).
const imm05IsCompliant = computed(
  () => imm05CompliantFlag.value === null || Number(imm05CompliantFlag.value) === 1,
)

async function fetchImm05Status(asset: string) {
  await imm05.fetchAssetDocuments(asset)
  imm05DocStatus.value    = imm05.assetDocumentStatus || null
  imm05Pct.value          = imm05.assetCompletenessPct
  imm05Missing.value      = imm05.missingRequired
  imm05Expired.value      = imm05.assetExpiredRequired
  imm05Expiring.value     = imm05.assetExpiringRequired
  imm05ReqTotal.value     = imm05.assetRequiredTotal
  imm05ReqSatisfied.value = imm05.assetRequiredSatisfied
  imm05Hidden.value       = imm05.assetHiddenCount
  imm05CompliantFlag.value = imm05.assetIsCompliant
  imm05Documents.value    = imm05.assetDocuments
}

// ─── Gate status ─────────────────────────────────────────────────────────────
const defaultGateStatus: GateStatus = {
  g01_docs: false, g01_waived: false, g02_facility: false, g03_baseline: false,
  g04_radiation: false, g05_nc: false, g06_approver: false,
}
const gateStatus  = ref<GateStatus>({ ...defaultGateStatus })
/** CR-76 — thông báo tiếng Việt khi không đọc được trạng thái cổng (rỗng = bình thường). */
const gateError   = ref<string | null>(null)
const panelSaving = ref(false)

async function loadGateStatus() {
  try {
    gateStatus.value = await getGateStatus(props.id)
    gateError.value = null
  } catch (e: unknown) {
    // Backend gác quyền 3 lớp và trả 403/404 TRONG envelope trên HTTP-200 ⇒ không
    // có chuyện đăng xuất ở đây; chỉ thay 6 thẻ cổng bằng một câu tiếng Việt.
    gateStatus.value = { ...defaultGateStatus }
    gateError.value = gateStatusErrorMessage(e)
  }
}

// Lỗi của LƯỢT NẠP (lô 2, nhóm N4). Trước đây lỗi này đi `toast` — một dải chữ tự tắt —
// rồi để lại một trang có thanh tab nhưng KHÔNG có nội dung, không phân loại được 403/404.
// `stores/imm04` chỉ giữ `error` dạng CHUỖI ⇒ view tự bắt và giữ ref riêng (KHÔNG sửa `stores/`).
const loadError = ref<unknown>(null)
const { kind: loadKind, message: loadMsg } = useDetailAccess(() => loadError.value)

// Lớp phủ chờ CHỈ dành cho hành động (lưu/chuyển trạng thái), không phải lượt nạp trang.
const processing = computed(() => store.loading && !!store.currentDoc)

async function load() {
  loadError.value = null                         // INV-UX4-7 — xoá lỗi ở DÒNG ĐẦU
  editMode.value = false
  try {
    await store.fetchDetail(props.id)
  } catch (e: unknown) {
    loadError.value = e
  }
  // `stores/imm04` NUỐT lỗi thành chuỗi ⇒ ưu tiên `lastApiError` (còn nguyên kind).
  if (!store.currentDoc && store.error) {
    loadError.value = store.lastApiError ?? new Error(store.error)
  }
  // Trạng thái CỔNG là dữ liệu PHỤ: lỗi ở đây KHÔNG được thay cả màn (nó đã có
  // `gateError` riêng) — vì vậy tách khỏi lượt nạp chính, không `Promise.all` chung.
  await loadGateStatus()
}

// CR-54 §1 — deadlock board_approver: đưa người ký BGĐ đã chọn vào chính lượt
// transition (1 call) cho action dẫn tới 'Clinical Release'. BE bỏ qua param với
// action không phát hành (backward-compat) → truyền vô điều kiện là an toàn.
function boardApproverForTransition(): string | undefined {
  return store.currentDoc?.board_approver || undefined
}

async function handleTransition(action: string) {
  const ok = await store.transitionState(props.id, action, boardApproverForTransition())
  if (ok) {
    toast.success('Đã chuyển trạng thái thành công.')
    await loadGateStatus()
  } else {
    notify.fromError(store.lastApiError)
  }
}

async function handleTransitionFromPanel(action: string) {
  panelSaving.value = true
  const ok = await store.transitionState(props.id, action, boardApproverForTransition())
  panelSaving.value = false
  if (ok) {
    toast.success('Đã chuyển trạng thái thành công.')
    await Promise.all([store.fetchDetail(props.id), loadGateStatus()])
  } else {
    notify.fromError(store.lastApiError)
  }
}

async function handleFieldUpdate(field: string, value: unknown) {
  const ok = await store.saveDoc(props.id, { [field]: value })
  if (ok) {
    await Promise.all([store.fetchDetail(props.id), loadGateStatus()])
  } else {
    notify.fromError(store.lastApiError)
  }
}

async function handleSubmit() {
  const ok = await store.submitDoc(props.id)
  if (ok) {
    notify.show({ code: MSG.IMM04_SUBMIT_SUCCESS, ctx: { name: props.id } })
    await load()
  } else {
    notify.fromError(store.lastApiError)
  }
}

function handleSaved() {
  editMode.value = false
  toast.success('Đã lưu thay đổi thành công.')
}

// P1-E7 — phiếu sinh từ đề nghị tài trợ (BE `_serialize_commissioning.source_type`).
const isDonationSource = computed(() => store.currentDoc?.source_type === COMMISSIONING_SOURCE_DONATION)
/** BR-04-46 — bên tặng chưa bàn giao (offer chưa «Received in Hospital» / «Closed»). */
const awaitingHandover = computed(() => {
  const st = store.currentDoc?.donation_offer_state || ''
  return isDonationSource.value && !!st && !['Received in Hospital', 'Closed'].includes(st)
})

onMounted(load)
watch(() => props.id, load)
watch(finalAsset, (asset) => { if (asset) fetchImm05Status(asset) }, { immediate: true })
</script>

<template>
  <DetailPageShell
    :loading="store.loading && !store.currentDoc"
    :error-kind="loadKind"
    :error-message="loadMsg"
    :doc="store.currentDoc"
    entity-label="phiếu tiếp nhận — lắp đặt"
    :record-id="props.id"
    back-label="Về danh sách tiếp nhận"
    :tabs="COMMISSIONING_TABS"
    :active-tab="activeTab"
    @update:active-tab="onTabSelect"
    @retry="load()"
    @back="router.push('/commissioning')">
    <template #title>
<!-- Toast notifications -->
    <Teleport to="body">
      <div class="fixed top-4 right-4 z-[60] flex flex-col gap-2 pointer-events-none">
        <TransitionGroup
          enter-active-class="transition duration-300 ease-out"
          enter-from-class="opacity-0 translate-x-4"
          enter-to-class="opacity-100 translate-x-0"
          leave-active-class="transition duration-200 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0 translate-x-4"
        >
          <div
            v-for="t in toast.toasts.value"
            :key="t.id"
            class="pointer-events-auto flex items-start gap-3 px-4 py-3 rounded-xl shadow-lg text-sm max-w-sm"
            :class="{
              'bg-green-600 text-white': t.type === 'success',
              'bg-red-600 text-white': t.type === 'error',
              'bg-amber-500 text-white': t.type === 'warning',
              'bg-slate-800 text-white': t.type === 'info',
            }"
          >
            <svg v-if="t.type === 'success'" class="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
            </svg>
            <svg v-else-if="t.type === 'error'" class="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
            <svg v-else class="w-4 h-4 mt-0.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span class="flex-1">{{ t.message }}</span>
          </div>
        </TransitionGroup>
      </div>
    </Teleport>

    <!-- Confirm Modal -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        enter-to-class="opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0"
      >
        <div
v-if="confirmIntent"
             class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4"
             @mousedown.self="closeConfirm">
          <div class="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6">
            <div class="flex items-start gap-4">
              <div class="w-10 h-10 rounded-full bg-red-100 flex items-center justify-center shrink-0">
                <svg class="w-5 h-5 text-red-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path
stroke-linecap="round" stroke-linejoin="round"
                        d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
              </div>
              <div>
                <h3 class="text-base font-semibold text-slate-900 mb-1">{{ confirmConfig.title }}</h3>
                <p class="text-sm text-slate-600">{{ confirmConfig.message }}</p>
              </div>
            </div>
            <div class="flex gap-3 mt-6 justify-end">
              <button class="btn-ghost" :disabled="confirmPending" @click="closeConfirm">Không, giữ lại</button>
              <button
                class="btn text-white"
                :class="confirmConfig.variant === 'red' ? 'bg-red-600 hover:bg-red-700' : 'bg-amber-600 hover:bg-amber-700'"
                :disabled="confirmPending"
                @click="executeConfirm"
              >
                <svg v-if="confirmPending" class="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
                  <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                </svg>
                {{ confirmPending ? 'Đang xử lý...' : confirmConfig.confirm }}
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>

    <PageHeader
      :title="id"
      subtitle="Phiếu Tiếp nhận và lắp đặt"
      :back-to="'/commissioning'"
      back-label="← Danh sách"
      :breadcrumb="[
        { label: 'IMM-04 · Tiếp nhận', to: '/commissioning' },
        { label: 'Danh sách', to: '/commissioning' },
        { label: id },
      ]"
    >
      <template #actions>
        <StatusBadge v-if="store.currentDoc" :state="store.currentDoc.workflow_state" size="md" />
      </template>
    </PageHeader>

    <!-- ── ACTION TOOLBAR ─────────────────────────────────────────────────── -->
    <div v-if="store.currentDoc" class="flex flex-wrap items-center justify-between gap-3 mb-5">
<!-- Left: context label -->
      <div class="flex items-center gap-2 text-sm">
        <template v-if="editMode">
          <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 text-xs font-semibold">
            <svg class="w-3 h-3" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path
stroke-linecap="round" stroke-linejoin="round"
                    d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
            </svg>
            Chế độ chỉnh sửa
          </span>
        </template>
        <template v-else-if="isCancelled">
          <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-gray-100 text-gray-500 text-xs font-semibold">
            Phiếu đã hủy — Chỉ đọc
          </span>
        </template>
      </div>

      <!-- Right: action buttons -->
      <div class="flex flex-wrap items-center gap-2">
<!-- DRAFT (docstatus=0): Edit / Delete -->
        <template v-if="isDraft && !editMode">
          <button class="btn-secondary flex items-center gap-1.5" @click="enterEdit">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path
stroke-linecap="round" stroke-linejoin="round"
                    d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
            </svg>
            Sửa
          </button>
          <button
            class="btn flex items-center gap-1.5 bg-red-50 text-red-700 border border-red-200 hover:bg-red-100"
            @click="openConfirm('delete')"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path
stroke-linecap="round" stroke-linejoin="round"
                    d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
            Xóa phiếu
          </button>
        </template>

        <!-- DRAFT + editMode: Cancel edit -->
        <template v-if="isDraft && editMode">
          <button class="btn-ghost flex items-center gap-1.5" @click="cancelEdit">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
            Hủy bỏ
          </button>
        </template>

        <!-- SUBMITTED (docstatus=1): Cancel document (role-gated) -->
        <template v-if="canCancel">
          <button
            class="btn flex items-center gap-1.5 bg-red-50 text-red-700 border border-red-200 hover:bg-red-100"
            @click="openConfirm('cancel')"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path
stroke-linecap="round" stroke-linejoin="round"
                    d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636" />
            </svg>
            Hủy phiếu
          </button>
        </template>
</div>
    </div>

    <!-- P1-E7 (ADR-IMM04-E7-02, BR-04-46) — nguồn phiếu: tài trợ ⇒ thẻ liên kết đề nghị +
         cảnh báo khi bên tặng CHƯA bàn giao (phiếu chưa được rời nháp). -->
    <div
      v-if="isDonationSource && store.currentDoc"
      class="mb-5 flex flex-wrap items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-sm"
      data-testid="commissioning-donation-source"
    >
      <span class="font-semibold text-teal-800">Nguồn: Tài trợ, viện trợ, tặng cho</span>
      <router-link
        v-if="store.currentDoc.donation_offer"
        :to="{ name: 'DonationOfferDetail', params: { id: store.currentDoc.donation_offer } }"
        class="font-mono text-emerald-700 underline"
      >{{ store.currentDoc.donation_offer }}</router-link>
      <span v-if="store.currentDoc.donation_offer_state" class="text-xs text-teal-700">
        ({{ donationStateLabel(store.currentDoc.donation_offer_state) }})
      </span>
      <span v-if="awaitingHandover" class="w-full text-amber-700" role="status" data-testid="commissioning-awaiting-handover">
        Chờ bàn giao từ bên tặng — phiếu chỉ được rời nháp khi đề nghị tài trợ đã xác nhận bàn giao.
      </span>
    </div>

    <!-- compliance banner -->
    <Transition
      enter-active-class="transition duration-300 ease-out"
      enter-from-class="opacity-0 -translate-y-1"
      enter-to-class="opacity-100 translate-y-0"
    >
      <div
        v-if="finalAsset && !imm05IsCompliant"
        class="flex items-center gap-3 px-4 py-3 rounded-xl border mb-5 text-sm"
        style="background: #fff7ed; border-color: #fed7aa"
      >
        <svg class="w-4 h-4 text-amber-600 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
        <div class="flex-1">
          <span class="font-semibold text-amber-800">Hồ sơ pháp lý:</span>
          <span class="text-amber-700 ml-1">
            <!-- Nhãn TIẾNG VIỆT (LL-FE-53) + % THẬT kèm mẫu số, không in enum EN -->
            {{ dossierStatusLabel(imm05DocStatus) }} — {{ imm05Pct }}% đầy đủ<span
              v-if="imm05ReqTotal !== null && imm05ReqSatisfied !== null"
            > ({{ imm05ReqSatisfied }}/{{ imm05ReqTotal }} loại bắt buộc)</span>.
            <span v-if="imm05Expired.length">
              Hết hạn: {{ imm05Expired.slice(0, 2).join(', ') }}
              <span v-if="imm05Expired.length > 2"> +{{ imm05Expired.length - 2 }} hồ sơ khác</span>.
            </span>
            <span v-if="imm05Missing.length">
              Thiếu: {{ imm05Missing.slice(0, 2).join(', ') }}
              <span v-if="imm05Missing.length > 2"> +{{ imm05Missing.length - 2 }} hồ sơ khác</span>.
            </span>
          </span>
        </div>
        <button
class="text-xs font-semibold text-amber-600 hover:text-amber-800 transition-colors shrink-0"
                @click="router.push(`/documents?asset=${finalAsset}`)">
          Quản lý hồ sơ →
        </button>
      </div>
    </Transition>

    </template>

    <!-- Thanh tab HOISTING lên prop shell (ADR-UX-25). Tab của màn này đi THEO ROUTE:
         `activeTab` là `computed` từ `route.name` (không setter) ⇒ dùng cặp
         `:active-tab` + `@update:active-tab`, TUYỆT ĐỐI KHÔNG `v-model` (bẫy 13.9.2).
         Bấm tab vẫn ĐẨY ROUTE qua `onTabSelect` — không sinh state tab cục bộ. -->
    <template v-if="store.currentDoc">
<!-- Inline error (after load) -->
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0 -translate-y-1"
        enter-to-class="opacity-100 translate-y-0"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0"
      >
        <div v-if="store.error" class="alert-error mb-5">
          <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
                  d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span class="flex-1 text-sm">{{ store.error }}</span>
          <button class="text-red-400 hover:text-red-600 transition-colors" @click="store.clearError">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
      </Transition>

      <!-- Lớp phủ ĐANG XỬ LÝ (lưu / chuyển trạng thái) — KHÁC trạng thái TẢI trang.
           `store.loading` phục vụ CẢ HAI việc; ở đây phải giao thêm điều kiện «đã có phiếu»,
           nếu không lượt nạp đầu tiên cũng bật lớp phủ và ta có hai bộ máy trạng thái tải
           cùng chạy — đúng thứ `DetailPageShell` sinh ra để dẹp (INV-UX4L2-5). -->
      <div
v-if="processing"
           class="fixed inset-0 z-50 flex items-center justify-center"
           style="background: rgba(15,23,42,0.25)">
        <div class="bg-white rounded-xl px-6 py-4 shadow-dropdown flex items-center gap-3">
          <svg class="w-5 h-5 text-brand-600 animate-spin" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
          </svg>
          <span class="text-sm font-medium text-slate-700">Đang xử lý...</span>
        </div>
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <!-- Main form — takes 2/3 on wide screens -->
        <div class="xl:col-span-2">
          <CommissioningForm
            :doc="store.currentDoc"
            :edit-mode="editMode"
            :imm05-doc-status="imm05DocStatus"
            :imm05-pct="imm05Pct"
            :imm05-missing="imm05Missing"
            :imm05-is-compliant="imm05IsCompliant"
            :imm05-compliant-flag="imm05CompliantFlag"
            :imm05-expired-required="imm05Expired"
            :imm05-expiring-required="imm05Expiring"
            :imm05-required-total="imm05ReqTotal"
            :imm05-required-satisfied="imm05ReqSatisfied"
            :imm05-hidden-count="imm05Hidden"
            :imm05-documents="imm05Documents"
            :g04-applicable="gateStatus.g04_applicable"
            @transition="handleTransition"
            @submit="handleSubmit"
            @saved="handleSaved"
            @baseline-submitted="loadGateStatus"
            @refresh-imm05="finalAsset ? fetchImm05Status(finalAsset) : undefined"
          />
        </div>

        <!-- Approval panel — sidebar on wide screens -->
        <div class="xl:col-span-1">
          <ApprovalPanel
            :doc="store.currentDoc"
            :gate-status="gateStatus"
            :gate-error="gateError"
            :saving="panelSaving"
            @transition="handleTransitionFromPanel"
            @update-field="handleFieldUpdate"
            @refresh="load"
          />
        </div>
      </div>
    </template>
  </DetailPageShell>
</template>
