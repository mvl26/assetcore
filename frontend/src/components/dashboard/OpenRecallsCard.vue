<script setup lang="ts">
// P1-E8 (#23) — widget "Thu hồi đang mở" cho dashboard Trưởng phòng VT-TTBYT.
// Nguồn: imm10.get_open_recalls_widget (services/recall.py). Mỗi dòng → chi tiết
// thông báo (§9.7 row-drill); tổng → danh sách /recalls. Tự ẩn khi thiếu recall.read.
import { onMounted, ref } from 'vue'
import { getOpenRecallsWidget, type OpenRecallsWidget } from '@/api/imm10'
import { recallStateLabel, RECALL_STATE_CLASS } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const data = ref<OpenRecallsWidget | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    data.value = await getOpenRecallsWidget()
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => { void load() })
</script>

<template>
  <section class="rounded-xl border border-neutral-200 bg-white" data-testid="open-recalls-card">
    <div class="flex items-center justify-between border-b border-neutral-100 px-4 py-3">
      <h3 class="text-sm font-semibold text-neutral-800">Thu hồi đang mở</h3>
      <RouterLink to="/recalls" class="text-xs text-primary-600 hover:underline">Xem tất cả</RouterLink>
    </div>

    <div v-if="loading && !data" class="p-4 text-sm text-neutral-400">Đang tải…</div>
    <div v-else-if="error" class="flex items-center justify-between p-4 text-sm text-red-600">
      <span>Không tải được danh sách thu hồi: {{ error }}</span>
      <button type="button" class="text-xs underline" @click="load">Thử lại</button>
    </div>
    <template v-else-if="data">
      <div class="grid grid-cols-2 gap-2 p-3 sm:grid-cols-4" data-testid="open-recalls-totals">
        <div class="rounded-lg bg-neutral-50 px-3 py-2">
          <div class="text-xs text-neutral-500">Thông báo</div>
          <div class="text-lg font-semibold text-neutral-800">{{ data.totals.notices }}</div>
        </div>
        <div class="rounded-lg bg-neutral-50 px-3 py-2">
          <div class="text-xs text-neutral-500">Thiết bị chưa xử lý xong</div>
          <div class="text-lg font-semibold text-neutral-800">{{ data.totals.open_actions }}</div>
        </div>
        <div class="rounded-lg bg-red-50 px-3 py-2">
          <div class="text-xs text-red-600">Quá hạn</div>
          <div class="text-lg font-semibold text-red-700">{{ data.totals.overdue_actions }}</div>
        </div>
        <div class="rounded-lg bg-amber-50 px-3 py-2">
          <div class="text-xs text-amber-700">Đang khoá sử dụng</div>
          <div class="text-lg font-semibold text-amber-800">{{ data.totals.blocked_assets }}</div>
        </div>
      </div>
      <p v-if="!data.items.length" class="px-4 pb-4 text-sm text-neutral-500">Không có thông báo thu hồi đang mở.</p>
      <ul v-else class="divide-y divide-neutral-100">
        <li v-for="n in data.items.slice(0, 8)" :key="n.name">
          <RouterLink
            :to="`/recalls/${encodeURIComponent(n.name)}`"
            class="flex items-center justify-between gap-3 px-4 py-2 text-sm hover:bg-neutral-50"
          >
            <span class="min-w-0">
              <span class="block truncate font-medium text-neutral-800">{{ n.title || n.name }}</span>
              <span class="text-xs text-neutral-500">
                Còn {{ n.open_count }}/{{ n.matched_count }} thiết bị
                <template v-if="n.action_deadline"> · hạn {{ formatDate(n.action_deadline) }}</template>
              </span>
            </span>
            <span class="flex shrink-0 items-center gap-2">
              <span v-if="n.overdue_count" class="rounded bg-red-100 px-1.5 py-0.5 text-xs text-red-700">
                {{ n.overdue_count }} quá hạn
              </span>
              <span
                class="rounded px-1.5 py-0.5 text-xs"
                :class="RECALL_STATE_CLASS[n.workflow_state ?? ''] ?? 'bg-neutral-100 text-neutral-600'"
              >{{ recallStateLabel(n.workflow_state) }}</span>
            </span>
          </RouterLink>
        </li>
      </ul>
    </template>
  </section>
</template>
