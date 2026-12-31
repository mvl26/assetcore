<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useMagicKeys } from '@vueuse/core'
import AppSidebar from '@/components/common/AppSidebar.vue'
import AppTopBar from '@/components/common/AppTopBar.vue'
import AppNavTabs from '@/components/common/AppNavTabs.vue'
import CommandPalette from '@/components/common/CommandPalette.vue'
import WorkQueue from '@/components/common/WorkQueue.vue'
import OfflineReportsBar from '@/components/incident/OfflineReportsBar.vue'
import { useSidebar } from '@/composables/useSidebar'
import { MAIN_ID, scrollMainToTop } from '@/composables/useGoHome'
import { useCommandRegistry } from '@/composables/useCommandRegistry'
import { useCommandPaletteStore } from '@/stores/commandPalette'

const route = useRoute()
const { mobileOpen, closeMobile } = useSidebar()

// <main> dùng chung cho mọi trang nên giữ vị trí cuộn cũ nếu không đưa về đầu.
watch(() => route.path, scrollMainToTop, { flush: 'post' })

// ── ⌘K / Ctrl+K (ADR-IMM00-CMDK D4) ─────────────────────────────────────────
// Bind toàn cục qua useMagicKeys (cleanup tự động — KHÔNG addEventListener tay).
// preventDefault chặn browser bookmark/search default. Mount <CommandPalette/> ở
// shell (bao toàn app). Registry inject 1 lần từ useCommandRegistry → store.
const cmdk = useCommandPaletteStore()
const { registry } = useCommandRegistry()
watch(registry, (items) => cmdk.setRegistry(items), { immediate: true })

// useMagicKeys quản lý listener keydown (auto-cleanup, KHÔNG addEventListener tay).
// onEventFired đọc TRỰC TIẾP e.metaKey/e.ctrlKey trên event thật → vừa
// preventDefault (chặn bookmark default) vừa toggle, ổn định mọi nền tảng/jsdom.
useMagicKeys({
  passive: false,
  onEventFired(e) {
    if (e.type !== 'keydown') return
    if (e.key?.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      cmdk.toggle()
    }
  },
})

// Fullscreen routes (meta.fullscreen) ẩn thanh trên + ngăn kéo để chiếm toàn viewport.
// Hiện không route nào dùng (Launcher đã gỡ); giữ làm cơ chế chung cho tương lai.
const fullscreen = computed(() => Boolean(route.meta.fullscreen))

// Màn có mã phiếu trên đường dẫn mới có hàng việc; phiếu sửa đã có hàng việc riêng.
const showQueue = computed(() => Object.keys(route.params ?? {}).length > 0 && !route.path?.startsWith('/cm/work-orders/'))
</script>

<template>
  <!-- Fullscreen mode: render slot only (trang tự quản lý layout) -->
  <template v-if="fullscreen">
    <slot />
  </template>

  <!-- Standard mode: thanh trên (điều hướng ngang ≥ lg, ngăn kéo < lg) + main -->
  <div v-else class="flex h-screen overflow-hidden" style="background: var(--color-bg)">
    <!-- Mobile overlay backdrop -->
    <Transition name="fade">
      <div
        v-if="mobileOpen"
        class="fixed inset-0 z-30 bg-black/50 lg:hidden"
        @click="closeMobile"
      />
    </Transition>

    <!-- Ngăn kéo điều hướng: chỉ dùng dưới lg, nơi thanh ngang không đủ chỗ -->
    <AppSidebar />

    <!-- Main content — min-w-0 cho phép flex item co lại thay vì đẩy layout
         vượt khỏi viewport khi màn hình hẹp hoặc khi bên trong có bảng/grid rộng. -->
    <div class="flex flex-col flex-1 min-w-0 min-h-0">
      <AppTopBar>
        <template #nav>
          <AppNavTabs />
        </template>
      </AppTopBar>
      <div class="flex flex-1 min-h-0" style="margin-top: var(--topbar-height)">
        <WorkQueue v-if="showQueue" />
        <main :id="MAIN_ID" class="flex-1 min-w-0 overflow-auto">
          <OfflineReportsBar />
          <slot />
        </main>
      </div>
    </div>
  </div>

  <!-- Command Palette ⌘K — mount ở shell, bao toàn app (mọi route) -->
  <CommandPalette />
</template>

<style scoped>
.fade-enter-active, .fade-leave-active { transition: opacity 0.2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
