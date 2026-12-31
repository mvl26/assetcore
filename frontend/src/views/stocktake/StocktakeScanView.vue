<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3.2 (S-06, S-07) — Màn QUÉT kiểm kê, mobile-first (một cột, nút ≥ 44px).
//  • Ngữ cảnh quét (khoa thực tế bắt buộc, vị trí, tình trạng) giữ giữa các lần quét (localStorage).
//  • Camera QR qua `useQrCameraScanner` (BarcodeDetector, dự phòng jsQR); ô nhập tay luôn có.
//  • `not_found` ⇒ form dòng THỪA (ảnh + mô tả bắt buộc). Ngoài phạm vi ⇒ «Ghi như dòng thừa».
//  • Vào màn ⇒ ghi `localStorage.ac_active_stocktake` để QrResolveView chuyển nhãn QR sang đây.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useStocktakeStore } from '@/stores/imm05'
import { useNotify } from '@/composables/useNotify'
import { useQrCameraScanner } from '@/composables/useQrCameraScanner'
import { MSG } from '@/locales/messages'
import SmartSelect from '@/components/common/SmartSelect.vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import { STOCKTAKE_CONDITIONS, discrepancyClass, stocktakeStateLabel } from '@/constants/labels'
import { ACTIVE_STOCKTAKE_KEY, STOCKTAKE_SCAN_CTX_KEY } from '@/constants/stocktake'
import type { StocktakeLine } from '@/types/imm05'

const CTX_KEY = STOCKTAKE_SCAN_CTX_KEY

const props = defineProps<{ id: string }>()
const store = useStocktakeStore()
const route = useRoute()
const router = useRouter()
const notify = useNotify()

const doc = computed(() => store.current)
const loadError = ref('')
const loading = ref(true)
const locked = ref(false)

// ── Ngữ cảnh quét ──
function readCtx(): { department: string; location: string; condition: string } {
  try {
    const raw = JSON.parse(localStorage.getItem(CTX_KEY) || '{}') as Record<string, string>
    if (raw.stocktake === props.id) {
      return { department: raw.department || '', location: raw.location || '', condition: raw.condition || 'Tốt' }
    }
  } catch { /* bỏ qua ngữ cảnh hỏng */ }
  return { department: '', location: '', condition: 'Tốt' }
}
const ctx = reactive(readCtx())
function saveCtx(): void {
  localStorage.setItem(CTX_KEY, JSON.stringify({ stocktake: props.id, ...ctx }))
}

// ── Quét ──
const code = ref('')
/** Mã điền sẵn từ nhãn QR (?code=) — giữ method QR nếu người dùng không sửa. */
const qrPrefill = ref('')
const busy = computed(() => store.saving)
type Outcome =
  | { kind: 'found'; line: StocktakeLine; duplicate: boolean }
  | { kind: 'not_found'; code: string }
  | { kind: 'out_of_scope'; code: string; message: string }
  | { kind: 'error'; message: string }
const outcome = ref<Outcome | null>(null)
const recent = ref<StocktakeLine[]>([])
const deptError = ref('')

async function submit(raw: string, method: 'QR' | 'Nhập tay'): Promise<void> {
  const value = raw.trim()
  if (!value) return
  if (!ctx.department) {
    deptError.value = 'Chọn khoa thực tế trước khi quét.'
    code.value = value
    return
  }
  deptError.value = ''
  saveCtx()
  const res = await store.scan(props.id, {
    code: value, department: ctx.department, location: ctx.location || undefined,
    condition: ctx.condition, method,
  })
  if (!res) {
    const err = store.lastApiError
    if (err?.messageCode === MSG.IMM05_STK_ASSET_OUT_OF_SCOPE) {
      outcome.value = { kind: 'out_of_scope', code: value, message: err.message }
    } else if (err?.messageCode === MSG.IMM05_STK_NOT_OPEN) {
      locked.value = true
      outcome.value = { kind: 'error', message: err.message }
    } else {
      outcome.value = { kind: 'error', message: err?.message || 'Không ghi nhận được. Thử lại.' }
    }
    return
  }
  code.value = ''
  if (res.result === 'found') {
    outcome.value = { kind: 'found', line: res.line, duplicate: !!res.duplicate }
    recent.value = [res.line, ...recent.value.filter(l => l.name !== res.line.name)].slice(0, 10)
    if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') navigator.vibrate(60)
    store.refreshOne(props.id)
  } else {
    outcome.value = { kind: 'not_found', code: res.code || value }
    openSurplus(res.code || value)
  }
}

/** Đổi tình trạng của lần quét vừa rồi — gửi lại S-06 với tình trạng mới. */
async function rescanCondition(line: StocktakeLine, condition: string): Promise<void> {
  ctx.condition = condition
  await submit(line.asset_code || line.asset || '', 'Nhập tay')
}

// ── Dòng thừa (S-07) ──
const surplus = reactive({ open: false, code: '', description: '', serial: '', photo: '' })
const surplusError = ref('')
function openSurplus(c: string): void {
  Object.assign(surplus, { open: true, code: c, description: '', serial: '', photo: '' })
  surplusError.value = ''
}
const surplusReady = computed(() => !!surplus.photo && !!surplus.description.trim() && !!ctx.department)
async function saveSurplus(): Promise<void> {
  if (!surplus.photo) { surplusError.value = 'Chụp ảnh thiết bị (bắt buộc).'; return }
  if (!surplus.description.trim()) { surplusError.value = 'Nhập mô tả thiết bị (bắt buộc).'; return }
  if (!ctx.department) { surplusError.value = 'Chọn khoa thực tế.'; return }
  surplusError.value = ''
  const res = await store.recordSurplus(props.id, {
    photo: surplus.photo, surplus_description: surplus.description.trim(),
    serial: surplus.serial.trim() || undefined, code: surplus.code || undefined,
    department: ctx.department, location: ctx.location || undefined, condition: ctx.condition,
    method: 'Nhập tay',
  })
  if (!res) {
    surplusError.value = store.lastApiError?.message || 'Không ghi được dòng thừa.'
    return
  }
  surplus.open = false
  outcome.value = null
  recent.value = [res.line, ...recent.value].slice(0, 10)
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'dòng thiết bị thừa' } })
  store.refreshOne(props.id)
}

// ── Camera ──
const video = ref<HTMLVideoElement | null>(null)
const scanner = useQrCameraScanner({ onDetect: (raw) => { submit(raw, 'QR') } })
const cameraSupported = scanner.isSupported()
async function startCamera(): Promise<void> {
  await nextTick()
  if (video.value) await scanner.start(video.value)
}
const CAMERA_ERROR: Record<string, string> = {
  denied: 'Chưa được cấp quyền camera — cho phép trong cài đặt trình duyệt hoặc nhập mã bằng tay.',
  notfound: 'Không tìm thấy camera trên thiết bị — nhập mã bằng tay.',
  unsupported: 'Trình duyệt không hỗ trợ quét bằng camera — nhập mã bằng tay.',
  unknown: 'Không mở được camera — nhập mã bằng tay.',
}

// ── Tiến độ khoa đang chọn ──
const deptProgress = computed(() => doc.value?.progress_by_department?.find(p => p.department === ctx.department) ?? null)

function finishOnDevice(): void {
  localStorage.removeItem(ACTIVE_STOCKTAKE_KEY)
  scanner.stop()
  router.push({ name: 'StocktakeDetail', params: { id: props.id } })
}

/** Nạp phiên (S-02) — dùng cho lần vào màn và nút «Thử lại». */
async function load(): Promise<boolean> {
  loading.value = true
  loadError.value = ''
  locked.value = false
  const d = await store.fetchOne(props.id)
  loading.value = false
  if (!d) {
    loadError.value = store.lastApiError?.message || 'Không tải được phiên kiểm kê.'
    return false
  }
  if (!d.can_scan) {
    locked.value = true
    return false
  }
  return true
}

onMounted(async () => {
  localStorage.setItem(ACTIVE_STOCKTAKE_KEY, props.id)
  if (!(await load())) return
  const q = route.query.code
  // Không tự ghi nhận từ tham số URL (chống CSRF qua link): điền sẵn, người dùng bấm «Ghi nhận».
  if (typeof q === 'string' && q) { code.value = q; qrPrefill.value = q }
})
onBeforeUnmount(() => scanner.stop())
</script>

<template>
  <div class="page-container mx-auto max-w-md animate-fade-in space-y-3" data-testid="stk-scan">
    <header>
      <router-link :to="{ name: 'StocktakeDetail', params: { id: props.id } }" class="text-sm text-emerald-700 underline">
        ← Về phiên kiểm kê
      </router-link>
      <h1 class="text-2xl sm:text-3xl font-bold text-slate-900 break-words">{{ doc?.title || 'Quét kiểm kê' }}</h1>
      <p v-if="deptProgress" class="text-sm text-slate-600" data-testid="stk-scan-progress">
        Đã quét {{ deptProgress.checked }} / {{ deptProgress.total }} tại khoa đang chọn
      </p>
    </header>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="stk-scan-loading">
      <div class="h-4 w-2/3 animate-pulse rounded bg-slate-200" />
      <div class="h-11 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang tải phiên kiểm kê…</span>
    </div>

    <div v-else-if="loadError" class="card p-4 text-sm text-red-700" role="alert" data-testid="stk-scan-error">
      {{ loadError }}
      <button class="btn-primary mt-2 min-h-11 w-full" @click="load">Thử lại</button>
      <button class="btn-secondary mt-2 min-h-11 w-full" @click="router.push({ name: 'StocktakeList' })">Về danh sách phiên</button>
    </div>

    <div v-else-if="locked" class="card p-4 text-sm" role="alert" data-testid="stk-scan-locked">
      <p class="font-medium text-amber-800">Phiên không mở quét</p>
      <p class="text-slate-600">
        Phiên đang ở trạng thái «{{ stocktakeStateLabel(doc?.workflow_state) }}» — chỉ quét được khi phiên đang kiểm kê hoặc đối chiếu.
      </p>
      <router-link :to="{ name: 'StocktakeDetail', params: { id: props.id } }" class="btn-secondary mt-2 inline-flex min-h-11 w-full items-center justify-center">
        Quay lại chi tiết phiên
      </router-link>
    </div>

    <template v-else>
      <section class="card space-y-2 p-3" aria-label="Ngữ cảnh quét">
        <div class="text-sm">Khoa thực tế *
          <SmartSelect id="stk-scan-dept" v-model="ctx.department" doctype="AC Department" placeholder="Chọn khoa…" @update:model-value="saveCtx" />
          <span v-if="deptError" class="text-xs text-red-700" role="alert">{{ deptError }}</span>
        </div>
        <div class="text-sm">Vị trí (tuỳ chọn)
          <SmartSelect id="stk-scan-loc" v-model="ctx.location" doctype="AC Location" placeholder="Phòng / vị trí…" @update:model-value="saveCtx" />
        </div>
        <label class="block text-sm">Tình trạng thực tế
          <select v-model="ctx.condition" class="form-input min-h-11 w-full" aria-label="Tình trạng thực tế" @change="saveCtx">
            <option v-for="c in STOCKTAKE_CONDITIONS" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
      </section>

      <section class="card space-y-2 p-3" aria-label="Quét mã">
        <template v-if="cameraSupported">
          <video v-show="scanner.active.value" ref="video" class="w-full rounded bg-black" playsinline muted />
          <button
            v-if="!scanner.active.value" class="btn-primary min-h-11 w-full" :disabled="scanner.starting.value"
            @click="startCamera">
            {{ scanner.starting.value ? 'Đang mở camera…' : 'Quét bằng camera' }}
          </button>
          <button v-else class="btn-secondary min-h-11 w-full" @click="scanner.stop()">Tắt camera</button>
          <p v-if="scanner.error.value" class="text-xs text-amber-800" role="alert">{{ CAMERA_ERROR[scanner.error.value] }}</p>
        </template>
        <form class="flex gap-2" @submit.prevent="submit(code, qrPrefill && code === qrPrefill ? 'QR' : 'Nhập tay')">
          <input
            id="stk-scan-code" v-model="code" class="form-input min-h-11 flex-1" autocomplete="off"
            aria-label="Mã tài sản, số serial hoặc mã nhãn QR" placeholder="Mã tài sản / serial / mã QR" />
          <button type="submit" class="btn-primary min-h-11 px-4" :disabled="busy || !code.trim()">Ghi nhận</button>
        </form>
      </section>

      <section v-if="outcome" class="card p-3 text-sm" aria-live="polite" data-testid="stk-scan-result">
        <template v-if="outcome.kind === 'found'">
          <p class="font-medium text-emerald-800">{{ outcome.duplicate ? 'Đã quét trước đó — cập nhật lại' : 'Đã ghi nhận' }}</p>
          <p class="font-medium">{{ outcome.line.asset_name }}</p>
          <p class="text-xs text-slate-500">{{ outcome.line.asset_code }} · khoa theo sổ: {{ outcome.line.book_department_name || outcome.line.book_department || '—' }}</p>
          <p v-if="outcome.line.discrepancy_type && outcome.line.discrepancy_type !== 'Không'" class="mt-1">
            <span class="rounded px-2 py-0.5 text-xs font-medium" :class="discrepancyClass(outcome.line.discrepancy_type)">
              {{ outcome.line.discrepancy_type }}
            </span>
          </p>
          <p v-if="outcome.line.scan_count > 1" class="text-xs text-slate-500">Đã quét {{ outcome.line.scan_count }} lần</p>
          <label class="mt-2 block text-xs">Đổi tình trạng của lần quét này
            <select
              class="form-input min-h-11 w-full" :value="outcome.line.actual_condition || ctx.condition"
              aria-label="Đổi tình trạng lần quét vừa rồi"
              @change="rescanCondition((outcome as { line: StocktakeLine }).line, ($event.target as HTMLSelectElement).value)">
              <option v-for="c in STOCKTAKE_CONDITIONS" :key="c" :value="c">{{ c }}</option>
            </select>
          </label>
        </template>
        <template v-else-if="outcome.kind === 'out_of_scope'">
          <p class="font-medium text-amber-800">Thiết bị ngoài phạm vi phiên</p>
          <p>{{ outcome.message }}</p>
          <button class="btn-secondary mt-2 min-h-11 w-full" @click="openSurplus((outcome as { code: string }).code)">Ghi như dòng thừa</button>
        </template>
        <template v-else-if="outcome.kind === 'not_found'">
          <p class="font-medium text-amber-800">Không tìm thấy mã «{{ outcome.code }}» trong sổ</p>
          <p class="text-slate-600">Ghi nhận thiết bị này là dòng thừa — chụp ảnh bắt buộc.</p>
        </template>
        <p v-else class="text-red-700" role="alert">{{ outcome.message }}</p>
      </section>

      <section v-if="surplus.open" class="card space-y-2 p-3" aria-label="Ghi dòng thừa" data-testid="stk-surplus-form">
        <h2 class="text-sm font-medium">Ghi nhận thiết bị thừa</h2>
        <FileUploadField
          v-model="surplus.photo" doctype="IMM Asset Stocktake Line" fieldname="photo" image
          label="Ảnh thiết bị (bắt buộc)" hint="Chụp toàn cảnh thiết bị và nhãn máy nếu có." />
        <label class="block text-sm" for="stk-surplus-desc">Mô tả thiết bị *
          <textarea id="stk-surplus-desc" v-model="surplus.description" rows="2" class="form-input w-full" placeholder="Tên, hãng, model, đặc điểm nhận dạng" />
        </label>
        <label class="block text-sm" for="stk-surplus-serial">Số serial
          <input id="stk-surplus-serial" v-model="surplus.serial" class="form-input min-h-11 w-full" />
        </label>
        <p v-if="surplusError" class="text-xs text-red-700" role="alert">{{ surplusError }}</p>
        <div class="flex gap-2">
          <button class="btn-ghost min-h-11 flex-1" @click="surplus.open = false">Huỷ</button>
          <button class="btn-primary min-h-11 flex-1" :disabled="busy || !surplusReady" @click="saveSurplus">Ghi dòng thừa</button>
        </div>
      </section>

      <section v-if="recent.length" class="card p-3" aria-label="Vừa quét">
        <h2 class="mb-1 text-sm font-medium">Vừa quét</h2>
        <ul class="divide-y divide-slate-100 text-sm">
          <li v-for="l in recent" :key="l.name" class="py-1">
            {{ l.asset_name || l.surplus_description }}
            <span class="text-xs text-slate-500">· {{ l.scan_status }}<template v-if="l.discrepancy_type && l.discrepancy_type !== 'Không'"> · {{ l.discrepancy_type }}</template></span>
          </li>
        </ul>
      </section>

      <button class="btn-ghost min-h-11 w-full text-sm" @click="finishOnDevice">Kết thúc quét trên máy này</button>
    </template>
  </div>
</template>
