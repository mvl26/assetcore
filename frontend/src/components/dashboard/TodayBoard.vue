<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// «Hôm nay»: việc đang chờ chính người đăng nhập, xuyên mọi phân hệ. Máy chủ quyết
// việc nào là của tôi (services/today.py); ở đây chỉ lọc theo nhóm và mở đúng phiếu.
import { computed, ref } from 'vue'
import { useMyDay } from '@/composables/useDashboard'
import type { DayTask } from '@/api/dashboard'

const PAGE = 12

const { data, isLoading, isFetching, dataUpdatedAt, error, refetch } = useMyDay()

const group = ref('')
const expanded = ref(false)

const headline = computed(() => {
  const d = data.value
  if (!d) return 'Việc hôm nay'
  if (d.needs_department) return 'Chưa biết anh chị phụ trách khoa nào'
  if (!d.total) return 'Không còn việc nào đang chờ'
  const late = d.late ? `, ${d.late} việc đã trễ hạn` : ''
  return `${d.total}${d.truncated ? '+' : ''} việc đang chờ${late}`
})
const today = computed(() => {
  const d = data.value ? new Date(`${data.value.date}T00:00:00`) : new Date()
  const s = d.toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' })
  return s.charAt(0).toUpperCase() + s.slice(1)
})
const freshness = computed(() => {
  if (isFetching.value) return 'Đang cập nhật…'
  return dataUpdatedAt.value ? `Cập nhật lúc ${new Date(dataUpdatedAt.value).toLocaleTimeString('vi-VN')}` : ''
})
const filtered = computed(() => (data.value?.items ?? []).filter((i) => !group.value || i.group === group.value))
const shown = computed(() => (expanded.value ? filtered.value : filtered.value.slice(0, PAGE)))
const groupLabel = computed<Record<string, string>>(() =>
  Object.fromEntries((data.value?.groups ?? []).map((g) => [g.key, g.label])),
)

function pick(key: string): void {
  group.value = group.value === key ? '' : key
  expanded.value = false
}
function subject(t: DayTask): string {
  return t.asset_name || t.title || t.asset || t.name
}
function dueText(t: DayTask): string {
  if (t.late_days) return `Trễ ${t.late_days} ngày`
  if (!t.due) return ''
  if (t.due === data.value?.date) return 'Hạn hôm nay'
  const [y, m, d] = t.due.split('-')
  return `Hạn ${d}/${m}/${y}`
}
</script>

<template>
  <section aria-labelledby="today-title">
    <header class="mb-4">
      <h1 id="today-title" class="text-3xl font-bold text-slate-900">{{ headline }}</h1>
      <p class="mt-1 text-base text-slate-600">
        {{ today }}<span v-if="freshness" role="status"> · {{ freshness }}</span>
      </p>
    </header>

    <div v-if="isLoading" class="space-y-2" aria-busy="true" aria-label="Đang tải việc hôm nay">
      <div v-for="i in 4" :key="i" class="h-16 animate-pulse rounded-card bg-slate-200" />
    </div>

    <div v-else-if="error" role="alert" class="card flex flex-wrap items-center gap-3">
      <p class="flex-1 text-base text-danger-700">Không tải được việc hôm nay. Kiểm tra mạng rồi thử lại.</p>
      <button type="button" class="btn-secondary" @click="refetch()">Thử lại</button>
    </div>

    <p v-else-if="data?.needs_department" class="card text-base text-slate-700">
      Nhờ quản trị viên gắn khoa cho tài khoản này để thấy việc của khoa.
    </p>
    <p v-else-if="!data?.total" class="card text-base text-slate-700">
      Phiếu mới đến lượt anh chị xử lý sẽ hiện ở đây.
    </p>

    <template v-else>
      <div v-if="data.groups.length > 1" class="mb-3 flex flex-wrap gap-2" role="group" aria-label="Lọc theo loại việc">
        <button
          v-for="g in data.groups"
          :key="g.key"
          type="button"
          :aria-pressed="group === g.key"
          :class="['chip', group === g.key && 'chip-on']"
          @click="pick(g.key)"
        >
          {{ g.label }} <span class="tabular-nums">{{ g.count }}</span>
        </button>
      </div>

      <ul class="card divide-y divide-slate-200 !p-0">
        <li v-for="t in shown" :key="`${t.doctype}:${t.name}`">
          <router-link :to="t.route" class="task">
            <span class="min-w-0 flex-1">
              <span class="block text-base font-semibold text-slate-900">{{ t.action }}</span>
              <span class="block truncate text-base text-slate-700">{{ subject(t) }}</span>
              <span class="block text-sm text-slate-600">
                {{ [groupLabel[t.group], t.department_name, t.assigned_to_me ? 'Giao cho tôi' : ''].filter(Boolean).join(' · ') }}
              </span>
            </span>
            <span class="flex shrink-0 flex-col items-end gap-1 text-sm">
              <span v-if="t.urgent" class="rounded bg-danger-50 px-2 py-0.5 font-semibold text-danger-700">Gấp</span>
              <span v-if="dueText(t)" :class="t.late_days ? 'font-semibold text-danger-700' : 'text-slate-600'">{{ dueText(t) }}</span>
            </span>
          </router-link>
        </li>
      </ul>
      <button v-if="filtered.length > shown.length" type="button" class="btn-secondary mt-3" @click="expanded = true">
        Xem thêm {{ filtered.length - shown.length }} việc
      </button>
      <p v-if="data.truncated" class="mt-2 text-sm text-slate-600">
        Có loại phiếu quá nhiều nên danh sách chưa đủ. Mở danh sách của phân hệ đó để xem hết.
      </p>
    </template>
  </section>
</template>

<style scoped>
.task { display: flex; align-items: flex-start; gap: 1rem; min-height: 64px; padding: 0.75rem 1.25rem; }
.task:hover { background: #f1f5f7; }
.task:focus-visible { outline: none; box-shadow: inset 0 0 0 3px var(--shell-accent); }
.chip {
  min-height: 40px; padding: 0 0.875rem; font-size: 0.9375rem; font-weight: 600;
  color: #37474f; background: #ffffff; border: 1px solid #c3ced4; border-radius: var(--radius-btn);
}
.chip:hover { background: #f1f5f7; }
.chip-on { color: #ffffff; background: var(--shell-bg); border-color: var(--shell-bg); }
.chip:focus-visible { outline: none; box-shadow: 0 0 0 3px var(--shell-accent); }
@media (max-width: 639px) { .task { padding-inline: 0.875rem; } }
</style>
