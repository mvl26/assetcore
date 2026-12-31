<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Thanh hành động dính đáy màn: bên trái nói còn thiếu gì, bên phải là nút.
// Đặt là phần tử CUỐI trong `.page-container` để dính sát mép dưới.
defineProps<{ label: string }>()
</script>

<template>
  <div class="action-bar" role="region" :aria-label="label">
    <p class="message" aria-live="polite"><slot name="message" /></p>
    <slot />
  </div>
</template>

<style scoped>
.action-bar {
  position: sticky; bottom: 0; z-index: 20;
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem 1.25rem;
  margin: 1.5rem -2rem -1.75rem; padding: 0.75rem 2rem calc(0.75rem + env(safe-area-inset-bottom));
  color: #ffffff; background: var(--shell-bg);
}
.message { flex: 1 1 16rem; min-width: 0; font-size: 1rem; }
.action-bar :slotted(.bar-buttons) { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.action-bar :slotted(button) {
  min-height: 48px; padding: 0 1.25rem; font-size: 1rem; font-weight: 600;
  color: #ffffff; border: 1px solid #c3ced4; border-radius: var(--radius-btn);
}
.action-bar :slotted(button:hover) { background: var(--shell-bg-strong); }
.action-bar :slotted(.bar-main) { color: var(--shell-bg-strong); background: var(--shell-accent); border-color: var(--shell-accent); }
.action-bar :slotted(.bar-main:hover) { background: #67d8c8; }
.action-bar :slotted(button:disabled) { opacity: 0.6; cursor: wait; }
.action-bar :slotted(button:focus-visible) { outline: none; box-shadow: 0 0 0 3px #ffffff; }
@media (max-width: 1023px) { .action-bar { margin-inline: -1.5rem; padding-inline: 1.5rem; } }
@media (max-width: 767px) { .action-bar { margin-bottom: -1.5rem; } }
@media (max-width: 639px) {
  .action-bar { margin-inline: -0.875rem; padding-inline: 0.875rem; gap: 0.5rem; }
  .message { flex-basis: 100%; font-size: 0.9375rem; }
  .action-bar :slotted(.bar-buttons) { width: 100%; }
  .action-bar :slotted(button) { flex: 1 1 auto; padding: 0 0.5rem; font-size: 0.9375rem; }
  .action-bar :slotted(.bar-main) { flex-basis: 100%; font-size: 1.0625rem; }
}
</style>
