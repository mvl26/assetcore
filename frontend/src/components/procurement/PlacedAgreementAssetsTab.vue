<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-03 §P1-E6b — tab «Thiết bị» của hợp đồng đặt, mượn: danh sách dòng + gắn thiết bị.
// Presentational: nhận dòng + cờ `canAttach` (server), phát sự kiện `attach` cho view.
import { ref } from 'vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import DateInput from '@/components/common/DateInput.vue'
import { formatCurrency, formatDate } from '@/utils/formatters'
import type { PlacedAgreementAssetLine } from '@/types/imm03'

const props = defineProps<{
  lines: PlacedAgreementAssetLine[]
  canAttach: boolean
  busy?: boolean
  /** Bản nháp: chọn thiết bị trước khi gửi duyệt (không gắn ngay). */
  draft?: boolean
}>()
const emit = defineEmits<{
  (e: 'attach', asset: string, receivedDate: string): void
  (e: 'remove', asset: string): void
}>()

const asset = ref<string | null>(null)
const receivedDate = ref('')

function submit(): void {
  if (!asset.value) return
  emit('attach', asset.value, receivedDate.value)
  asset.value = null
  receivedDate.value = ''
}

const LINE_CLASS: Readonly<Record<string, string>> = {
  'Đang sử dụng': 'bg-emerald-100 text-emerald-800',
  'Đã trả': 'bg-slate-200 text-slate-700',
  'Đã chuyển giao': 'bg-sky-100 text-sky-800',
}
</script>

<template>
  <section class="card p-4" data-testid="placed-assets-tab">
    <div v-if="props.canAttach" class="mb-3 flex flex-wrap items-end gap-2">
      <label class="min-w-64 flex-1 text-sm">
        <span class="block text-xs text-slate-500">Thiết bị</span>
        <SmartSelect
id="placed-attach-asset" v-model="asset" doctype="AC Asset"
          placeholder="Tìm theo tên hoặc số sê-ri…" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Ngày nhận</span>
        <DateInput v-model="receivedDate" />
      </label>
      <button class="btn-primary text-sm" :disabled="!asset || props.busy" @click="submit">
        {{ props.draft ? '+ Thêm vào hợp đồng' : '+ Gắn vào hợp đồng' }}
      </button>
      <p v-if="!props.draft" class="w-full text-xs text-slate-500">
        Thiết bị đã có lịch khấu hao sẽ bị huỷ các kỳ chưa trích; nếu đã trích kỳ nào, kế toán sẽ được báo để điều chỉnh.
      </p>
    </div>

    <p v-if="!props.lines.length" class="text-sm text-slate-500">Chưa có thiết bị nào trong hợp đồng.</p>
    <div v-else class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>Thiết bị</th><th>Số sê-ri</th><th>Ngày nhận</th><th>Trạng thái dòng</th>
            <th>Phiếu trả</th><th class="num">Giá trị chuyển giao</th><th v-if="props.draft"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="l in props.lines" :key="l.name || l.asset">
            <td>
              <router-link :to="{ name: 'AssetDetail', params: { id: l.asset } }" class="font-medium text-emerald-700 hover:underline">
                {{ l.asset_name || l.asset }}
              </router-link>
              <span class="block text-xs text-slate-400">{{ l.asset }}</span>
            </td>
            <td>{{ l.serial_snapshot || '—' }}</td>
            <td>{{ formatDate(l.received_date) }}</td>
            <td>
              <span class="rounded px-2 py-0.5 text-xs font-medium" :class="LINE_CLASS[l.line_status] || 'bg-gray-100 text-gray-600'">
                {{ l.line_status || '—' }}
              </span>
            </td>
            <td>{{ l.return_transfer || '—' }}</td>
            <td class="num">{{ l.handover_value ? formatCurrency(l.handover_value) : '—' }}</td>
            <td v-if="props.draft">
              <button
class="text-sm text-red-600 hover:underline" :aria-label="`Bỏ ${l.asset_name || l.asset} khỏi hợp đồng`"
                @click="emit('remove', l.asset)">
Bỏ
</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
