<script setup lang="ts">
// AppSidebar — ngăn kéo điều hướng cho màn hẹp (< lg); màn rộng dùng AppNavTabs.
// Hai nơi lấy chung useAppNav ⇒ cùng tập chức năng, cùng quyền, cùng thứ tự ghim.
// Spec: docs/architecture/FE_Persona_Navigation.md
import { computed, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { onKeyStroke } from '@vueuse/core'
import { useSidebar } from '@/composables/useSidebar'
import { useGoHome } from '@/composables/useGoHome'
import { useAppNav } from '@/composables/useAppNav'
import { APP_VERSION_FULL_LABEL } from '@/constants/appVersion'
import type { SidebarGroup } from '@/constants/sidebarNav'
import {
  GROUPS_STORAGE_KEY,
  readClosedGroups,
  toggleClosedGroup,
  isGroupOpen,
  defaultClosedGroups,
} from '@/constants/sidebarGroups'

const router = useRouter()
const route  = useRoute()
const { mobileOpen, closeMobile } = useSidebar()
const { goHome } = useGoHome()
const {
  primaryPersona, baseGroups, navGroups, activeItemPath, activeGroupTitle,
  pinnedTitles, isPinned, togglePin,
} = useAppNav()

// ─── Icons ────────────────────────────────────────────────────────────────────
const SZ = 'fill="none" stroke="currentColor" stroke-width="1.7" viewBox="0 0 24 24" class="w-[18px] h-[18px]"'
const ICONS: Record<string, string> = {
  grid:      `<svg ${SZ}><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>`,
  device:    `<svg ${SZ}><rect x="2" y="4" width="20" height="14" rx="2"/><path stroke-linecap="round" d="M8 20h8M12 18v2"/></svg>`,
  template:  `<svg ${SZ}><rect x="3" y="3" width="18" height="18" rx="2"/><path stroke-linecap="round" d="M3 9h18M9 21V9"/></svg>`,
  transfer:  `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M7 16V4m0 0L3 8m4-4l4 4M17 8v12m0 0l4-4m-4 4l-4-4"/></svg>`,
  trending:  `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M22 17l-8.5-8.5-5 5L2 7"/><path stroke-linecap="round" stroke-linejoin="round" d="M16 17h6v-6"/></svg>`,
  cart:      `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2 9m12-9l2 9m-9-4h4"/></svg>`,
  clipboard: `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4"/></svg>`,
  chart:     `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"/></svg>`,
  wrench:    `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/></svg>`,
  calendar:  `<svg ${SZ}><rect x="3" y="4" width="18" height="18" rx="2"/><path stroke-linecap="round" d="M16 2v4M8 2v4M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01"/></svg>`,
  list:      `<svg ${SZ}><path stroke-linecap="round" d="M9 5h11M9 12h11M9 19h11"/><circle cx="4" cy="5" r="1.2" fill="currentColor"/><circle cx="4" cy="12" r="1.2" fill="currentColor"/><circle cx="4" cy="19" r="1.2" fill="currentColor"/></svg>`,
  tool:      `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M14.7 6.3l4 4-9 9-4-4 9-9zM13 8l3 3M5 15l4 4M3 21h6"/></svg>`,
  code:      `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"/></svg>`,
  gauge:     `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M12 2a10 10 0 100 20 10 10 0 000-20zm0 0v4M4.22 4.22l2.83 2.83M2 12h4m13.78-7.78l-2.83 2.83M22 12h-4"/><path stroke-linecap="round" d="M12 12l3-4"/></svg>`,
  alert:     `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/></svg>`,
  shield:    `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
  log:       `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2M9 12h.01M9 16h.01M13 12h3M13 16h3"/></svg>`,
  folder:    `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V7z"/></svg>`,
  inbox:     `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0H4m8-5l-3 3m0 0l3 3m-3-3h6"/></svg>`,
  box:       `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/><path stroke-linecap="round" stroke-linejoin="round" d="M3.27 6.96L12 12.01l8.73-5.05M12 22.08V12"/></svg>`,
  cog:       `<svg ${SZ}><circle cx="12" cy="12" r="3"/><path stroke-linecap="round" stroke-linejoin="round" d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-2 2 2 2 0 01-2-2v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 01-2-2 2 2 0 012-2h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 012-2 2 2 0 012 2v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 012 2 2 2 0 01-2 2h-.09a1.65 1.65 0 00-1.51 1z"/></svg>`,
  arrows:    `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M8 7h12m0 0l-4-4m4 4l-4 4M4 17h12M4 17l4-4M4 17l4 4"/></svg>`,
  warehouse: `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 21h18M3 10h18M5 6l7-3 7 3M4 10v11M20 10v11"/><rect x="9" y="14" width="6" height="7" rx="0.5"/></svg>`,
  uom:       `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 7h18M3 12h18M3 17h18"/><path stroke-linecap="round" d="M7 5v4M11 5v4M15 5v4M19 5v4M7 15v4M11 15v4M15 15v4M19 15v4"/></svg>`,
  building:  `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 21h18M3 10h18M5 6l7-3 7 3M4 10v11M20 10v11M8 14v3M12 14v3M16 14v3"/></svg>`,
  contract:  `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6M9 16h4M5 4h14a2 2 0 012 2v14a2 2 0 01-2 2H5a2 2 0 01-2-2V6a2 2 0 012-2z"/></svg>`,
  clock:     `<svg ${SZ}><circle cx="12" cy="12" r="10"/><path stroke-linecap="round" d="M12 6v6l4 2"/></svg>`,
  database:  `<svg ${SZ}><ellipse cx="12" cy="5" rx="9" ry="3"/><path stroke-linecap="round" d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path stroke-linecap="round" d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`,
  users:     `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path stroke-linecap="round" stroke-linejoin="round" d="M23 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75"/></svg>`,
  qr:        `<svg ${SZ}><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path stroke-linecap="round" d="M14 14h2m3 0h1M14 17h1M17 17h1M20 17v1M14 20h3M18 20h2"/><rect x="5" y="5" width="3" height="3" fill="currentColor"/><rect x="16" y="5" width="3" height="3" fill="currentColor"/><rect x="5" y="16" width="3" height="3" fill="currentColor"/></svg>`,
  home:      `<svg ${SZ}><path stroke-linecap="round" stroke-linejoin="round" d="M3 12l9-9 9 9M5 10v10a1 1 0 001 1h4v-6h4v6h4a1 1 0 001-1V10"/></svg>`,
}

// Header KHÔNG hiển thị nhãn persona (Core Doc §7.sexies.1): tên hệ thống tĩnh;
// primaryPersona chỉ tô màu biểu tượng.
const BRAND_TITLE = 'AssetCore'
const personaColor = computed<string>(() => primaryPersona.value?.color ?? '#0b7468')

// ─── Nhóm thu gọn được (Core Doc §7.bis + ADR-IMM00-CMDK D7) ──────────────────
// Nhóm ít dùng đóng sẵn khi người dùng CHƯA tự chỉnh; nhóm ghim và nhóm đang mở
// luôn hiện.
const closedGroups = ref<string[]>(
  localStorage.getItem(GROUPS_STORAGE_KEY) !== null
    ? readClosedGroups()
    : defaultClosedGroups(baseGroups.value, pinnedTitles.value),
)
function groupOpen(group: SidebarGroup): boolean {
  return isPinned(group.title) || isGroupOpen(group, closedGroups.value, activeGroupTitle.value)
}
function toggleGroup(group: SidebarGroup): void {
  closedGroups.value = toggleClosedGroup(group.title)
}

function go(path: string): void {
  closeMobile()
  void router.push(path)
}
watch(() => route.path, closeMobile)
onKeyStroke('Escape', () => { if (mobileOpen.value) closeMobile() })
</script>

<template>
  <!-- v-if: ngăn kéo đóng thì không còn trong thứ tự phím Tab -->
  <Transition name="drawer">
    <aside v-if="mobileOpen" class="drawer lg:hidden" aria-label="Chức năng">
      <div class="drawer-head">
        <button type="button" class="drawer-brand" title="Về trang chủ" @click="closeMobile(); goHome()">
          <span class="drawer-logo" :style="{ background: personaColor }" v-html="ICONS.home" />
          <span>{{ BRAND_TITLE }}</span>
        </button>
        <button type="button" class="drawer-close" aria-label="Đóng menu" @click="closeMobile">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <nav class="flex-1 overflow-y-auto py-2" aria-label="Chức năng chính">
        <p v-if="!navGroups.length" class="px-4 py-6 text-sm text-slate-500">
          Chưa có chức năng nào được phân quyền. Liên hệ quản trị viên nếu cần truy cập.
        </p>
        <section v-for="group in navGroups" :key="group.title">
          <div class="flex items-center">
            <button
              type="button"
              class="group-toggle"
              :aria-expanded="groupOpen(group)"
              @click="toggleGroup(group)"
            >
              <span>{{ group.title }}</span>
              <svg
                class="w-4 h-4 shrink-0 transition-transform"
                :class="groupOpen(group) ? '' : '-rotate-90'"
                fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"
              >
                <path stroke-linecap="round" stroke-linejoin="round" d="M19 9l-7 7-7-7" />
              </svg>
            </button>
            <button
              type="button"
              class="group-pin"
              :aria-pressed="isPinned(group.title)"
              :aria-label="`${isPinned(group.title) ? 'Bỏ ghim' : 'Ghim'} nhóm ${group.title}`"
              @click="togglePin(group.title)"
            >
              {{ isPinned(group.title) ? 'Bỏ ghim' : 'Ghim' }}
            </button>
          </div>
          <div v-show="groupOpen(group)">
            <button
              v-for="item in group.items"
              :key="item.path"
              type="button"
              class="drawer-link"
              :class="{ 'is-current': item.path === activeItemPath }"
              :aria-current="item.path === activeItemPath ? 'page' : undefined"
              @click="go(item.path)"
            >
              <span class="shrink-0" v-html="ICONS[item.icon] || ICONS.grid" />
              <span>{{ item.label }}</span>
            </button>
          </div>
        </section>
      </nav>

      <p data-testid="sidebar-app-version" class="drawer-foot">{{ APP_VERSION_FULL_LABEL }}</p>
    </aside>
  </Transition>
</template>

<style scoped>
.drawer {
  position: fixed; inset: 0 auto 0 0; z-index: 40;
  display: flex; flex-direction: column;
  width: min(20rem, 88vw);
  background: var(--color-surface);
  border-right: 1px solid var(--color-border-strong);
}
@media (min-width: 1024px) { .drawer { display: none; } }
.drawer-head {
  display: flex; align-items: center; justify-content: space-between; flex-shrink: 0;
  height: var(--topbar-height); padding: 0 0.5rem 0 0.75rem;
  background: var(--shell-bg); color: #ffffff;
}
.drawer-brand { display: flex; align-items: center; gap: 0.6rem; min-height: 44px; font-size: 1.0625rem; font-weight: 700; }
.drawer-logo { display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: 8px; color: #ffffff; }
.drawer-close { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 8px; }
.drawer-close:hover { background: var(--shell-bg-strong); }
.group-toggle {
  display: flex; flex: 1; align-items: center; justify-content: space-between; gap: 0.5rem;
  min-width: 0; min-height: 44px; padding: 0.25rem 0.5rem 0.25rem 1rem;
  text-align: left; font-size: 0.875rem; font-weight: 600; color: var(--color-text-secondary);
}
.group-pin { min-height: 44px; padding: 0 0.9rem 0 0.4rem; font-size: 0.8125rem; color: var(--color-primary); }
.drawer-link {
  display: flex; align-items: center; gap: 0.75rem; width: 100%; min-height: 44px;
  padding: 0.5rem 1rem; text-align: left; font-size: 0.9375rem; line-height: 1.35;
  color: var(--color-text-primary); border-left: 3px solid transparent;
}
.drawer-link:hover { background: var(--color-bg); }
.drawer-link.is-current {
  background: var(--ac-color-info-50); color: var(--ac-color-info-700);
  border-left-color: var(--color-primary); font-weight: 600;
}
.drawer-foot {
  flex-shrink: 0; padding: 0.75rem 1rem; font-size: 0.8125rem;
  color: var(--color-text-secondary); border-top: 1px solid var(--color-border);
}
.drawer-enter-active, .drawer-leave-active { transition: transform 0.2s ease; }
.drawer-enter-from, .drawer-leave-to { transform: translateX(-100%); }
@media (prefers-reduced-motion: reduce) {
  .drawer-enter-active, .drawer-leave-active { transition: none; }
}
</style>
