<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// #30 (§10.1, BR-00-59) — khoá ngừng sử dụng theo nguồn trên màn chi tiết tài sản.
// Mỗi nguồn (sự cố, sửa chữa, hiệu chuẩn, kiểm định, thu hồi, chờ thanh lý, khoá tay) là
// một khoá; thiết bị chỉ hoạt động lại khi mọi khoá đã gỡ. Nhãn nguồn và lý do do server
// trả (SSoT `services/asset_hold.py` + `HoldReason`) — FE không dịch lại mã.
import { computed } from 'vue'
import { formatDateTime } from '@/utils/formatters'
import type { AssetServiceHold } from '@/types/imm00'

const props = defineProps<{ holds: AssetServiceHold[] }>()

const active = computed(() => props.holds.filter(h => h.is_active))
const released = computed(() => props.holds.filter(h => !h.is_active))
</script>

<template>
  <section class="card p-4" data-testid="asset-service-holds" aria-labelledby="asset-holds-title">
    <h3 id="asset-holds-title" class="text-sm font-semibold text-slate-700 mb-1">Khoá ngừng sử dụng</h3>
    <p v-if="active.length" class="text-xs text-slate-500 mb-3">
      Thiết bị chỉ hoạt động lại khi mọi khoá dưới đây đã được gỡ.
    </p>
    <p v-else class="text-xs text-slate-500 mb-3" data-testid="asset-holds-none-active">
      Không có khoá nào đang hiệu lực.
    </p>

    <ul v-if="active.length" class="space-y-2" data-testid="asset-holds-active">
      <li v-for="h in active" :key="h.name" class="rounded border border-red-200 bg-red-50 p-3 text-sm"
        data-testid="asset-hold-row">
        <div class="flex flex-wrap items-center gap-2">
          <span class="rounded bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800" data-testid="asset-hold-reason">
            {{ h.reason_label }}
          </span>
          <span class="text-slate-700">{{ h.source_label }}: <b>{{ h.source_name }}</b></span>
        </div>
        <p v-if="h.reason" class="mt-1 text-slate-600">{{ h.reason }}</p>
        <p class="mt-1 text-xs text-slate-500">
          Đặt lúc {{ formatDateTime(h.placed_at) || '—' }}<template v-if="h.placed_by"> · {{ h.placed_by }}</template>
        </p>
      </li>
    </ul>

    <details v-if="released.length" class="mt-3 text-sm" data-testid="asset-holds-history">
      <summary class="cursor-pointer text-slate-600">Lịch sử khoá đã gỡ ({{ released.length }})</summary>
      <ul class="mt-2 space-y-2">
        <li v-for="h in released" :key="h.name" class="rounded border border-slate-200 p-3" data-testid="asset-hold-released">
          <div class="flex flex-wrap items-center gap-2">
            <span class="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">{{ h.reason_label }}</span>
            <span class="text-slate-700">{{ h.source_label }}: {{ h.source_name }}</span>
          </div>
          <p class="mt-1 text-xs text-slate-500">
            {{ formatDateTime(h.placed_at) || '—' }} → gỡ {{ formatDateTime(h.released_at) || '—' }}
            <template v-if="h.released_by"> · {{ h.released_by }}</template>
            <template v-if="h.release_note"> · {{ h.release_note }}</template>
          </p>
        </li>
      </ul>
    </details>
  </section>
</template>
