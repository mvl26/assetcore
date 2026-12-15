<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3 (S-05) — Bảng dòng kiểm kê (presentational). Nút «Xử lý» / «Duyệt điều chỉnh»
// do cờ server lái (`can_resolve`, `can_approve_adjustment`) + dữ liệu dòng (`allowed_resolutions`).
import type { StocktakeLine } from '@/types/imm05'
import { discrepancyClass } from '@/constants/labels'
import { formatCurrency } from '@/utils/formatters'

const props = defineProps<{
  lines: StocktakeLine[]
  /** `discrepancy` ⇒ hiện giá trị sổ, hướng xử lý, kế toán duyệt. */
  mode: 'all' | 'discrepancy'
  canResolve?: boolean
  canApprove?: boolean
  busy?: boolean
}>()
const emit = defineEmits<{ resolve: [line: StocktakeLine]; approve: [line: StocktakeLine] }>()

/** BR-05-E3-20 — chỉ hướng xử lý làm đổi giá trị sổ mới chờ kế toán duyệt. */
const VALUE_ADJUSTMENTS = ['Ghi tăng tài sản', 'Lập hồ sơ thiếu mất']

function showResolve(l: StocktakeLine): boolean {
  return !!props.canResolve && !l.resolution && (l.allowed_resolutions?.length ?? 0) > 0
}
function showApprove(l: StocktakeLine): boolean {
  return !!props.canApprove && !!l.resolution && VALUE_ADJUSTMENTS.includes(l.resolution) && !l.accounting_approved
}
function label(l: StocktakeLine): string {
  return l.asset_name || l.surplus_description || 'Thiết bị không có trong sổ'
}
</script>

<template>
  <div class="overflow-x-auto">
    <table class="data-table" data-testid="stk-lines-table">
      <thead>
        <tr>
          <th>Thiết bị</th><th>Khoa theo sổ</th><th>Khoa thực tế</th><th>Kết quả</th><th>Chênh lệch</th>
          <th>Tình trạng</th>
          <template v-if="mode === 'discrepancy'">
            <th class="num">Nguyên giá</th><th class="num">Còn lại</th><th>Hướng xử lý</th><th>Kế toán</th>
          </template>
          <th v-else class="num">Số lần quét</th>
          <th><span class="sr-only">Thao tác</span></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="l in lines" :key="l.name">
          <td>
            <div class="font-medium">{{ label(l) }}</div>
            <div class="text-xs text-slate-500">
              {{ l.asset_code || l.surplus_serial || '' }}
              <span v-if="l.is_third_party" class="ml-1 rounded bg-slate-100 px-1">Bên thứ ba</span>
            </div>
          </td>
          <td>{{ l.book_department_name || l.book_department || '—' }}</td>
          <td>{{ l.actual_department_name || l.actual_department || '—' }}</td>
          <td>{{ l.scan_status }}</td>
          <td>
            <span class="rounded px-2 py-0.5 text-xs font-medium" :class="discrepancyClass(l.discrepancy_type)">
              {{ l.discrepancy_type || 'Không' }}
            </span>
          </td>
          <td>{{ l.actual_condition || '—' }}</td>
          <template v-if="mode === 'discrepancy'">
            <td class="num">{{ l.asset ? formatCurrency(l.book_value) : '—' }}</td>
            <td class="num">{{ l.asset ? formatCurrency(l.book_residual_value) : '—' }}</td>
            <td>
              <span v-if="l.resolution">{{ l.resolution }}</span>
              <span v-else class="text-amber-700">Chưa xử lý</span>
              <div v-if="l.resolution_ref" class="text-xs text-slate-500">
                <router-link
                  v-if="l.resolution_ref_doctype === 'IMM Asset Loss Case'"
                  :to="{ name: 'AssetLossCaseDetail', params: { id: l.resolution_ref } }"
                  class="text-emerald-700 underline">Mở hồ sơ thiếu mất</router-link>
                <span v-else>Chứng từ: {{ l.resolution_ref }}</span>
              </div>
            </td>
            <td>{{ l.accounting_approved ? 'Đã duyệt' : '—' }}</td>
          </template>
          <td v-else class="num">{{ l.scan_count || 0 }}</td>
          <td class="whitespace-nowrap">
            <button
              v-if="showResolve(l)" class="btn-secondary text-xs" :disabled="busy"
              :aria-label="`Xử lý chênh lệch: ${label(l)}`" @click="emit('resolve', l)">Xử lý</button>
            <button
              v-if="showApprove(l)" class="btn-secondary ml-1 text-xs" :disabled="busy"
              :aria-label="`Duyệt điều chỉnh: ${label(l)}`" @click="emit('approve', l)">Duyệt điều chỉnh</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
