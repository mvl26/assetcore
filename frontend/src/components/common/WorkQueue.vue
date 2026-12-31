<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Hàng việc bên trái mọi màn chi tiết: các phiếu CÙNG LOẠI đang chờ tôi, để xử lý
// liền mạch không phải quay về danh sách. Loại phiếu suy từ chính đường dẫn đang mở
// (phần trước mã phiếu) nên không cần khai báo ở từng màn.
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useMyDay } from '@/composables/useDashboard'

const route = useRoute()
const { data } = useMyDay()

const base = computed(() => route.path.slice(0, route.path.lastIndexOf('/') + 1))
const items = computed(() =>
  (data.value?.items ?? []).filter((i) => i.route.slice(0, i.route.lastIndexOf('/') + 1) === base.value),
)
// Chỉ còn đúng phiếu đang mở thì hàng việc không giúp được gì.
const useful = computed(() => items.value.some((i) => i.route !== route.path))
</script>

<template>
  <nav v-if="useful" class="queue" aria-labelledby="work-queue-title" data-testid="work-queue">
    <h2 id="work-queue-title" class="text-lg font-semibold text-slate-900">Đang chờ tôi</h2>
    <p class="text-sm text-slate-600">{{ items.length }} phiếu</p>
    <ul class="mt-3 space-y-2">
      <li v-for="t in items" :key="t.name">
        <router-link
          :to="t.route"
          class="block rounded-card border p-3"
          :class="t.route === route.path ? 'border-brand-600 bg-brand-50' : 'border-slate-200 bg-white hover:border-slate-400'"
        >
          <span class="block text-base font-semibold leading-snug text-slate-900">{{ t.asset_name || t.title || t.name }}</span>
          <span class="block text-sm text-slate-600">{{ t.action }}</span>
          <span v-if="t.late_days" class="block text-sm font-semibold text-danger-700">Trễ {{ t.late_days }} ngày</span>
          <span v-else-if="t.urgent" class="block text-sm font-semibold text-danger-700">Gấp</span>
        </router-link>
      </li>
    </ul>
  </nav>
</template>

<style scoped>
.queue { display: none; }
@media (min-width: 1280px) {
  .queue {
    display: block; flex: 0 0 272px; overflow-y: auto; padding: 1.75rem 0 1.75rem 2rem;
  }
}
</style>
