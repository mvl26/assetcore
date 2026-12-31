<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Các bước của phiếu sửa, theo đúng trạng thái máy chủ đang dùng. Bước đang đứng và
// bước đã qua phân biệt bằng CHỮ/ký hiệu, không chỉ bằng màu.
import { computed, nextTick, ref, watch } from 'vue'
import { cmStatusLabel } from '@/constants/labels'

const props = defineProps<{ status: string; partsHoldHours?: number | null }>()

const FLOW = ['Open', 'Assigned', 'Diagnosing', 'Pending Parts', 'In Repair', 'Pending Inspection', 'Completed']
const STOPPED = ['Cannot Repair', 'Cancelled']

const stopped = computed(() => STOPPED.includes(props.status))
const steps = computed(() => {
  if (stopped.value) return [{ key: props.status, state: 'stopped', note: 'Phiếu dừng tại đây' }]
  const at = FLOW.indexOf(props.status)
  return FLOW.map((key, i) => {
    const state = i < at || props.status === 'Completed' ? 'done' : i === at ? 'current' : 'todo'
    const skipped = key === 'Pending Parts' && state === 'done' && !props.partsHoldHours
    return { key, state: skipped ? 'skipped' : state, note: skipped ? 'Không phải chờ' : '' }
  })
})

// Màn hẹp: danh sách bước cuộn ngang ⇒ kéo bước đang đứng vào tầm nhìn.
const list = ref<HTMLElement | null>(null)
watch(() => props.status, async () => {
  await nextTick()
  const el = list.value
  const now = el?.querySelector<HTMLElement>('[aria-current]')
  if (el && now) el.scrollLeft = now.offsetLeft - 16
}, { immediate: true })

const MARK: Record<string, string> = { done: '✓', skipped: '–', stopped: '!' }
</script>

<template>
  <ol ref="list" class="stepper" aria-label="Các bước của phiếu sửa" data-testid="repair-stepper">
    <li
      v-for="(s, i) in steps"
      :key="s.key"
      :data-state="s.state"
      :aria-current="s.state === 'current' ? 'step' : undefined"
    >
      <span class="mark" aria-hidden="true">{{ MARK[s.state] ?? i + 1 }}</span>
      <span class="min-w-0">
        <span class="block">{{ cmStatusLabel(s.key) }}</span>
        <span v-if="s.note" class="block text-xs font-normal">{{ s.note }}</span>
      </span>
    </li>
  </ol>
</template>

<style scoped>
.stepper { position: relative; display: flex; overflow-x: auto; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-card); }
.stepper li {
  display: flex; flex: 1 0 auto; align-items: center; gap: 0.5rem;
  min-height: 52px; padding: 0.4rem 0.9rem;
  font-size: 0.875rem; line-height: 1.25; color: var(--color-text-secondary);
  border-bottom: 3px solid transparent;
}
.mark {
  display: grid; place-items: center; flex-shrink: 0; width: 1.6rem; height: 1.6rem;
  border: 1px solid var(--color-text-muted); border-radius: 99px; font-size: 0.8125rem;
}
.stepper li[data-state='done'] .mark { background: var(--color-primary); border-color: var(--color-primary); color: #ffffff; }
.stepper li[data-state='current'] { color: var(--color-text-primary); font-weight: 600; background: var(--ac-color-info-50); border-bottom-color: var(--color-primary); }
.stepper li[data-state='current'] .mark { background: var(--shell-bg); border-color: var(--shell-bg); color: #ffffff; }
.stepper li[data-state='stopped'] { color: var(--ac-color-danger-700); font-weight: 600; background: var(--ac-color-danger-50); }
.stepper li[data-state='stopped'] .mark { border-color: currentColor; }
</style>
