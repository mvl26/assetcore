<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// #30 (IMM-08 QT4, BR-08-25/30/31) — xem trước chu kỳ PM mà resolver duy nhất sẽ dùng cho
// tài sản: chu kỳ (ngày), nguồn được chọn (giá trị nhỏ nhất), các ứng viên, cảnh báo EM.
// `skip` (EM đã duyệt nhưng ngoài chương trình IPM) ⇒ không sinh lịch PM, chỉ sửa khi hỏng.
// Dữ liệu chỉ đọc từ `get_pm_interval_preview`; FE không tự tính chu kỳ.
import { computed, ref, watch } from 'vue'
import { getPmIntervalPreview, type PmIntervalPreview } from '@/api/imm08'
import { toApiError } from '@/api/errors'
import { pmIntervalSourceLabel } from '@/constants/labels'

const props = defineProps<{ asset: string }>()

const data = ref<PmIntervalPreview | null>(null)
const loading = ref(false)
const error = ref('')

const candidates = computed(() =>
  Object.entries(data.value?.candidates ?? {}).filter(([, days]) => Number(days) > 0))

async function load(): Promise<void> {
  data.value = null
  error.value = ''
  if (!props.asset) return
  loading.value = true
  const asset = props.asset
  try {
    const res = await getPmIntervalPreview(asset)
    if (asset === props.asset) data.value = res
  } catch (e) {
    if (asset === props.asset) error.value = toApiError(e).message
  } finally {
    if (asset === props.asset) loading.value = false
  }
}

watch(() => props.asset, load, { immediate: true })
</script>

<template>
  <div v-if="asset" class="mt-2 rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs" data-testid="pm-interval-preview">
    <p class="font-medium text-slate-700">Chu kỳ bảo trì định kỳ áp dụng</p>
    <p v-if="loading" class="text-slate-500" aria-busy="true">Đang tính chu kỳ…</p>
    <p v-else-if="error" class="text-red-700" role="alert">
      {{ error }}
      <button type="button" class="btn-ghost ml-1 text-xs" @click="load">Thử lại</button>
    </p>
    <template v-else-if="data">
      <p v-if="data.skip" class="text-amber-800" role="status" data-testid="pm-interval-skip">
        Không thuộc chương trình IPM — không tạo lịch bảo trì định kỳ, chỉ sửa khi hỏng.
      </p>
      <p v-else data-testid="pm-interval-value">
        <b>{{ data.interval_days ?? '—' }} ngày</b>
        <span class="text-slate-500"> · {{ pmIntervalSourceLabel(data.source) }}</span>
      </p>
      <ul v-if="!data.skip && candidates.length > 1" class="mt-1 text-slate-500" data-testid="pm-interval-candidates">
        <li v-for="[src, days] in candidates" :key="src">{{ pmIntervalSourceLabel(src) }}: {{ days }} ngày</li>
      </ul>
      <p v-if="data.warning && !data.skip" class="mt-1 text-amber-800" role="status" data-testid="pm-interval-warning">
        {{ data.warning }}
      </p>
    </template>
  </div>
</template>
