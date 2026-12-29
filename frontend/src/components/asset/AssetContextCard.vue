<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Thông tin máy ở cột phải của mọi phiếu: máy nào, ở đâu, còn bảo hành không, sắp đến
// hạn gì. Chỉ đọc, chỉ để tra. Không xem được máy (thiếu quyền, máy đã gỡ) ⇒ ẩn hẳn,
// không làm phiếu đang mở báo lỗi theo.
import { computed, ref, watch } from 'vue'
import { getAsset } from '@/api/imm00'
import type { AcAsset } from '@/types/imm00'
import { lifecycleStatusLabel } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const props = defineProps<{ asset?: string | null }>()

const data = ref<AcAsset | null>(null)
let seq = 0
watch(() => props.asset, async (name) => {
  const mine = ++seq
  data.value = null
  if (!name) return
  try {
    const res = await getAsset(name)
    if (mine === seq) data.value = res ?? null
  } catch {
    if (mine === seq) data.value = null
  }
}, { immediate: true })

interface Row { label: string; value: string; bad?: boolean }
const rows = computed<Row[]>(() => {
  const a = data.value
  if (!a) return []
  return [
    { label: 'Tình trạng', value: a.lifecycle_status ? lifecycleStatusLabel(a.lifecycle_status) : '' },
    { label: 'Khoa', value: a.department_name || '' },
    { label: 'Vị trí', value: a.location_name || '' },
    { label: 'Loại máy', value: a.device_model_name || '' },
    { label: 'Số máy', value: a.manufacturer_sn || '' },
    {
      label: 'Bảo hành', bad: Boolean(a.warranty_expired),
      value: a.warranty_expiry_date ? `${a.warranty_expired ? 'Hết từ' : 'Đến'} ${formatDate(a.warranty_expiry_date)}` : '',
    },
    { label: 'Bảo trì kế tiếp', value: a.next_pm_date ? formatDate(a.next_pm_date) : '', bad: Boolean(a.pm_overdue) },
    { label: 'Hiệu chuẩn kế tiếp', value: a.next_calibration_date ? formatDate(a.next_calibration_date) : '', bad: Boolean(a.calibration_overdue) },
  ].filter((r) => r.value)
})
</script>

<template>
  <section v-if="data" class="card" aria-labelledby="asset-context-title" data-testid="asset-context">
    <h2 id="asset-context-title" class="text-lg font-semibold text-slate-900">{{ data.asset_name || data.name }}</h2>
    <dl class="mt-3 divide-y divide-slate-200">
      <div v-for="r in rows" :key="r.label" class="flex justify-between gap-4 py-2 text-base">
        <dt class="shrink-0 text-slate-600">{{ r.label }}</dt>
        <dd class="min-w-0 break-words text-right font-medium" :class="r.bad ? 'text-danger-700' : 'text-slate-900'">
          {{ r.value }}<span v-if="r.bad && !r.value.startsWith('Hết')">, đã quá hạn</span>
        </dd>
      </div>
    </dl>
    <router-link :to="`/assets/${data.name}`" class="mt-3 inline-flex min-h-[44px] items-center text-base font-semibold text-brand-600 hover:underline">
      Mở hồ sơ máy
    </router-link>
  </section>
</template>
