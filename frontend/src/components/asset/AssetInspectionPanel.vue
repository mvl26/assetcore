<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// #8 (P1-E2, BR-11-21…31, QT6) — trạng thái + cảnh báo kiểm định pháp lý trên chi tiết tài sản.
// Dữ liệu từ `get_asset_inspection_status` (I-07); màu cảnh báo do server tính
// (`warning`: red = đang bị khoá, yellow = sắp tới hạn / trước mốc lộ trình). FE không so ngày.
// Thiết bị không thuộc danh mục phải kiểm định ⇒ không hiện khối (không gây nhiễu).
import { computed, ref, watch } from 'vue'
import { getAssetInspectionStatus, getInspectionLogPrint, type AssetInspectionStatusInfo } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { assetInspectionStatusClass } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'
import { useCapabilities } from '@/composables/useCapabilities'
import ReportPrintModal from '@/components/common/ReportPrintModal.vue'

const props = defineProps<{ asset: string }>()

const info = ref<AssetInspectionStatusInfo | null>(null)
const error = ref('')
const loading = ref(false)

const applicable = computed(() => !!info.value && (info.value.requires_inspection || !!info.value.regulation))
const WARNING_TEXT: Record<string, string> = {
  red: 'Thiết bị đang bị khoá sử dụng do kiểm định.',
  yellow: 'Sắp tới hạn kiểm định — lập kế hoạch kiểm định sớm.',
}

async function load(): Promise<void> {
  if (!props.asset) return
  loading.value = true
  error.value = ''
  try {
    info.value = await getAssetInspectionStatus(props.asset)
  } catch (e) {
    info.value = null
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

watch(() => props.asset, load, { immediate: true })

// #19 — bản in «Sổ theo dõi kiểm định» qua mẫu chung (cần quyền đọc kiểm định).
const { can } = useCapabilities()
const printOpen = ref(false)
const printLoader = () => getInspectionLogPrint(props.asset)
</script>

<template>
  <section v-if="loading" class="card p-4" aria-busy="true" data-testid="asset-inspection-loading">
    <div class="h-4 w-1/3 animate-pulse rounded bg-slate-200" />
    <span class="sr-only">Đang tải trạng thái kiểm định…</span>
  </section>
  <section v-else-if="error" class="card p-4 text-sm text-red-700" role="alert" data-testid="asset-inspection-error">
    Không tải được trạng thái kiểm định: {{ error }}
    <button type="button" class="btn-ghost ml-1 text-sm" @click="load">Thử lại</button>
  </section>
  <section v-else-if="info && applicable" class="card p-4" data-testid="asset-inspection-panel"
    aria-labelledby="asset-inspection-title">
    <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
      <h3 id="asset-inspection-title" class="text-sm font-semibold text-slate-700">Kiểm định pháp lý</h3>
      <span class="rounded px-2 py-0.5 text-xs font-medium" :class="assetInspectionStatusClass(info.inspection_status)"
        data-testid="asset-inspection-status">{{ info.inspection_status || 'Chưa xác định' }}</span>
    </div>

    <div v-if="info.warning" role="status" data-testid="asset-inspection-warning"
      :class="['mb-3 rounded border px-3 py-2 text-sm', info.warning === 'red'
        ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-800']">
      {{ WARNING_TEXT[info.warning] }}
      <ul v-if="info.lock_reasons.length" class="mt-1 list-disc pl-5 text-xs">
        <li v-for="r in info.lock_reasons" :key="r">{{ r }}</li>
      </ul>
    </div>

    <dl class="grid gap-2 text-sm sm:grid-cols-2">
      <div class="flex justify-between gap-2"><dt class="text-slate-400">Loại thiết bị</dt>
        <dd class="text-right text-slate-800">{{ info.device_type_name || '—' }}</dd></div>
      <div class="flex justify-between gap-2"><dt class="text-slate-400">Căn cứ</dt>
        <dd class="text-right text-slate-800">{{ info.legal_reference || '—' }}</dd></div>
      <div class="flex justify-between gap-2"><dt class="text-slate-400">Hạn pháp lý</dt>
        <dd class="text-right text-slate-800" data-testid="asset-inspection-deadline">
          {{ info.inspection_legal_deadline ? formatDate(info.inspection_legal_deadline) : '—' }}
          <span v-if="info.deadline_type" class="block text-xs text-slate-400">{{ info.deadline_type }}</span>
        </dd></div>
      <div class="flex justify-between gap-2"><dt class="text-slate-400">Kiểm định gần nhất</dt>
        <dd class="text-right text-slate-800">{{ info.last_inspection_date ? formatDate(info.last_inspection_date) : '—' }}</dd></div>
      <div class="flex justify-between gap-2"><dt class="text-slate-400">Hạn kiểm định tiếp theo</dt>
        <dd class="text-right text-slate-800" data-testid="asset-inspection-next">
          {{ info.next_inspection_due ? formatDate(info.next_inspection_due) : '—' }}</dd></div>
    </dl>

    <p class="mt-3 text-sm">
      <RouterLink v-if="info.open_inspection" :to="`/inspection/${encodeURIComponent(info.open_inspection)}`"
        class="text-blue-700 hover:underline" data-testid="asset-inspection-open">
        Phiếu kiểm định đang mở: {{ info.open_inspection }}
      </RouterLink>
      <RouterLink v-else :to="{ path: '/inspection', query: { asset: info.asset } }"
        class="text-blue-700 hover:underline">Xem lịch sử kiểm định</RouterLink>
      <button v-if="can('inspection.read')" type="button" class="ml-3 text-blue-700 hover:underline"
        data-testid="asset-inspection-print" @click="printOpen = true">In sổ theo dõi kiểm định</button>
    </p>
    <ReportPrintModal v-if="printOpen" title="Sổ theo dõi kiểm định" :loader="printLoader" @close="printOpen = false" />
  </section>
</template>
