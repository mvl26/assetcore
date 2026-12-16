<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 RP-E4-02 — Widget hạn xử lý tài sản: số hồ sơ đang mở và số quá hạn theo
// từng mốc pháp lý (quyết định 20 ngày làm việc, thực hiện 30 ngày, ghi giảm 30 ngày —
// NĐ 186/2025 Đ29). Số liệu do BE `get_disposal_deadline_widget` tính; FE chỉ hiển thị.
import { computed, onMounted, ref } from 'vue'
import { useApi } from '@/composables/useApi'
import { getDisposalDeadlineWidget, type DisposalDeadlineWidget } from '@/api/imm14'

const emit = defineEmits<{ 'show-overdue': [] }>()

const api = useApi()
const data = ref<DisposalDeadlineWidget | null>(null)
const loading = ref(true)
const failed = ref(false)

const MILESTONES: ReadonlyArray<[keyof DisposalDeadlineWidget['overdue'], string]> = [
  ['decision', 'Quá hạn quyết định'],
  ['execution', 'Quá hạn thực hiện'],
  ['writeoff', 'Quá hạn ghi giảm'],
]

const overdueTotal = computed(() => {
  const o = data.value?.overdue
  return o ? o.decision + o.execution + o.writeoff : 0
})

async function load(): Promise<void> {
  loading.value = true
  failed.value = false
  const res = await api.run(() => getDisposalDeadlineWidget(), {
    silentSuccess: true,
    silentError: true,
  })
  data.value = res ?? null
  failed.value = !res
  loading.value = false
}

onMounted(load)
defineExpose({ load })
</script>

<template>
  <section class="card mb-4 p-4" aria-labelledby="disposal-deadline-title" data-testid="disposal-deadline-widget">
    <h2 id="disposal-deadline-title" class="text-sm font-medium text-slate-700">Hạn xử lý hồ sơ</h2>
    <div v-if="loading" class="mt-2 h-10 animate-pulse rounded bg-slate-100" aria-busy="true" data-testid="deadline-loading" />
    <p v-else-if="failed" class="mt-2 text-sm text-slate-500" data-testid="deadline-error">
      Không tải được số liệu hạn xử lý.
      <button type="button" class="btn-ghost ml-1 text-sm" @click="load">Thử lại</button>
    </p>
    <div v-else-if="data" class="mt-2 flex flex-wrap items-center gap-3 text-sm">
      <span data-testid="deadline-open">Đang mở: <strong>{{ data.open_total }}</strong></span>
      <span
        v-for="[key, label] in MILESTONES"
        :key="key"
        :data-testid="`deadline-${key}`"
        :class="data.overdue[key] ? 'rounded bg-red-50 px-2 py-0.5 text-red-700' : 'text-slate-500'"
      >{{ label }}: <strong>{{ data.overdue[key] }}</strong></span>
      <button
        v-if="overdueTotal"
        type="button"
        class="btn-ghost text-sm"
        data-testid="deadline-show-overdue"
        @click="emit('show-overdue')"
      >Xem hồ sơ quá hạn</button>
    </div>
  </section>
</template>
