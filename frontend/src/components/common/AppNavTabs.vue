<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Điều hướng ngang trên thanh trên (màn ≥ lg). Mỗi nhóm chức năng là một thẻ; nhóm
// nhiều mục mở bảng chọn. Thẻ không đủ chỗ thì ẩn khỏi hàng, và «Tất cả chức năng»
// luôn liệt kê ĐỦ mọi nhóm người dùng được cấp quyền ⇒ không chức năng nào mất lối vào.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { onClickOutside, onKeyStroke, useResizeObserver } from '@vueuse/core'
import { useAppNav } from '@/composables/useAppNav'
import { useGoHome } from '@/composables/useGoHome'
import type { SidebarGroup } from '@/constants/sidebarNav'

const ALL = '__all__'

const router = useRouter()
const route = useRoute()
const { navGroups, activeItemPath, activeGroupTitle: navActiveGroup, isPinned, togglePin } = useAppNav()
// Ở trang chủ, dấu «đang ở đây» nằm trên tên hệ thống nên không tô thẻ nào.
const { isHome } = useGoHome()
const activeGroupTitle = computed(() => (isHome.value ? null : navActiveGroup.value))

const root = ref<HTMLElement | null>(null)
const row = ref<HTMLElement | null>(null)
const allButton = ref<HTMLElement | null>(null)
/** Tiêu đề nhóm đang mở bảng chọn, `ALL` cho bảng tất cả chức năng. */
const openKey = ref<string | null>(null)
const menuLeft = ref(0)
/** Số thẻ nằm trọn trên hàng đầu; phần rớt hàng bị ẩn hẳn khỏi thứ tự phím Tab. */
const fitCount = ref(Number.POSITIVE_INFINITY)
let trigger: HTMLElement | null = null

const openGroup = computed<SidebarGroup | null>(
  () => navGroups.value.find((g) => g.title === openKey.value) ?? null,
)
const activeHidden = computed(() =>
  !isHome.value && navGroups.value.findIndex((g) => g.title === activeGroupTitle.value) >= fitCount.value,
)

function measure(): void {
  const tabs = row.value ? (Array.from(row.value.children) as HTMLElement[]) : []
  if (!tabs.length) return
  const top = tabs[0].offsetTop
  const wrapped = tabs.findIndex((t) => t.offsetTop > top)
  fitCount.value = wrapped === -1 ? tabs.length : wrapped
}
onMounted(measure)
useResizeObserver(row, measure)
watch(navGroups, () => { void nextTick(measure) })

function close(): void { openKey.value = null }
function onTab(group: SidebarGroup, e: MouseEvent): void {
  if (group.items.length === 1) {
    close()
    void router.push(group.items[0].path)
    return
  }
  if (openKey.value === group.title) { close(); return }
  trigger = e.currentTarget as HTMLElement
  const max = Math.max(0, window.innerWidth - (root.value?.getBoundingClientRect().left ?? 0) - 300)
  menuLeft.value = Math.min(trigger.offsetLeft, max)
  openKey.value = group.title
}
function toggleAll(): void {
  trigger = allButton.value
  openKey.value = openKey.value === ALL ? null : ALL
}
function go(path: string): void {
  close()
  void router.push(path)
}
onClickOutside(root, close)
onKeyStroke('Escape', () => {
  if (!openKey.value) return
  close()
  trigger?.focus()
})
watch(() => route.path, close)
</script>

<template>
  <nav ref="root" class="nav-root" aria-label="Chức năng chính" data-testid="app-nav-tabs">
    <div ref="row" class="nav-row">
      <button
        v-for="(group, i) in navGroups"
        :key="group.title"
        type="button"
        class="nav-tab"
        :class="{ 'is-active': group.title === activeGroupTitle, 'is-hidden': i >= fitCount }"
        :aria-current="group.title === activeGroupTitle ? 'true' : undefined"
        :aria-expanded="group.items.length > 1 ? openKey === group.title : undefined"
        :title="group.title"
        @click="onTab(group, $event)"
      >
        {{ group.tab ?? group.title }}
      </button>
    </div>
    <button
      v-if="navGroups.length"
      ref="allButton"
      type="button"
      class="nav-tab nav-all"
      :class="{ 'is-active': activeHidden }"
      :aria-expanded="openKey === ALL"
      data-testid="nav-all"
      @click="toggleAll"
    >
      Tất cả chức năng
    </button>

    <div v-if="openGroup" class="nav-menu" :style="{ left: `${menuLeft}px` }" data-testid="nav-menu">
      <p class="nav-menu-title">{{ openGroup.title }}</p>
      <button
        v-for="item in openGroup.items"
        :key="item.path"
        type="button"
        class="nav-link"
        :class="{ 'is-current': item.path === activeItemPath }"
        :aria-current="item.path === activeItemPath ? 'page' : undefined"
        @click="go(item.path)"
      >
        {{ item.label }}
      </button>
    </div>

    <div v-else-if="openKey === ALL" class="nav-menu nav-menu-all" data-testid="nav-menu-all">
      <section v-for="group in navGroups" :key="group.title" class="nav-section">
        <div class="flex items-start justify-between gap-2">
          <h2 class="nav-menu-title">{{ group.title }}</h2>
          <button
            type="button"
            class="nav-pin"
            :aria-pressed="isPinned(group.title)"
            :aria-label="`${isPinned(group.title) ? 'Bỏ ghim' : 'Ghim'} nhóm ${group.title}`"
            @click="togglePin(group.title)"
          >
            {{ isPinned(group.title) ? 'Bỏ ghim' : 'Ghim' }}
          </button>
        </div>
        <button
          v-for="item in group.items"
          :key="item.path"
          type="button"
          class="nav-link"
          :class="{ 'is-current': item.path === activeItemPath }"
          :aria-current="item.path === activeItemPath ? 'page' : undefined"
          @click="go(item.path)"
        >
          {{ item.label }}
        </button>
      </section>
    </div>
  </nav>
</template>

<style scoped>
.nav-root { position: relative; display: flex; flex: 1 1 0; min-width: 0; height: 100%; }
/* flex-wrap + chiều cao cố định: thẻ không đủ chỗ rớt xuống hàng hai và bị cắt */
.nav-row { display: flex; flex-wrap: wrap; flex: 0 1 auto; min-width: 0; height: 100%; overflow: hidden; }
.nav-tab {
  height: var(--topbar-height);
  padding: 0 0.8rem;
  font-size: 0.9375rem;
  font-weight: 500;
  color: var(--shell-text);
  white-space: nowrap;
  border-bottom: 3px solid transparent;
  border-top: 3px solid transparent;
}
.nav-tab:hover { background: var(--shell-bg-strong); color: #ffffff; }
.nav-tab.is-active { color: #ffffff; font-weight: 600; border-bottom-color: var(--shell-accent); }
.nav-tab.is-hidden { visibility: hidden; }
.nav-tab[aria-expanded='true'] { background: var(--shell-bg-strong); color: #ffffff; }
.nav-tab:focus-visible { box-shadow: inset 0 0 0 2px var(--shell-accent); }
.nav-all { flex-shrink: 0; }
.nav-menu {
  position: absolute;
  top: 100%;
  z-index: 50;
  width: 290px;
  max-height: calc(100vh - var(--topbar-height) - 1rem);
  overflow-y: auto;
  padding: 0.75rem 0.5rem;
  background: var(--color-surface);
  border: 1px solid var(--color-border-strong);
  border-radius: 0 0 var(--radius-card) var(--radius-card);
  box-shadow: 0 12px 28px -8px rgba(30, 38, 45, 0.28);
}
.nav-menu-all {
  position: fixed;
  top: var(--topbar-height);
  left: 0;
  right: 0;
  width: auto;
  padding: 1.25rem 1.5rem;
  columns: 4 230px;
  column-gap: 1.5rem;
  border-width: 0 0 1px;
  border-radius: 0;
}
.nav-section { break-inside: avoid; margin-bottom: 1.25rem; }
.nav-menu-title { padding: 0.25rem 0.6rem; font-size: 0.875rem; font-weight: 600; color: var(--color-text-secondary); }
.nav-link {
  display: block;
  width: 100%;
  min-height: 40px;
  padding: 0.45rem 0.6rem;
  text-align: left;
  font-size: 0.9375rem;
  line-height: 1.35;
  color: var(--color-text-primary);
  border-radius: 6px;
}
.nav-link:hover { background: var(--color-bg); }
.nav-link.is-current { background: var(--ac-color-info-50); color: var(--ac-color-info-700); font-weight: 600; }
.nav-pin { flex-shrink: 0; padding: 0.25rem 0.5rem; font-size: 0.8125rem; color: var(--color-primary); border-radius: 6px; }
.nav-pin:hover { text-decoration: underline; }
</style>
