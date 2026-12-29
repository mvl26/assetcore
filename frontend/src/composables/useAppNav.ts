// Copyright (c) 2026, AssetCore Team
//
// useAppNav — nguồn điều hướng dùng CHUNG cho thanh trên (màn rộng) và ngăn kéo
// (màn hẹp). Tách khỏi AppSidebar.vue để hai nơi không bao giờ lệch nhau về tập
// chức năng, thứ tự ghim hay mục đang mở.
//
// KHÔNG đụng RBAC: danh sách vẫn do buildSidebarGroupsForRoles lọc theo quyền
// thật (docs/architecture/FE_Persona_Navigation.md §7.ter); ở đây chỉ sắp thứ tự
// và suy ra mục đang mở từ route.
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { usePersona } from '@/composables/usePersona'
import { useCapabilities } from '@/composables/useCapabilities'
import { useAuthStore } from '@/stores/auth'
import { SUPERUSER_ROLES } from '@/constants/personas'
import { buildSidebarGroupsForRoles, type NavItem, type SidebarGroup } from '@/constants/sidebarNav'
import { orderGroupsWithPins, readPinnedGroups, togglePinnedGroup } from '@/constants/sidebarGroups'

/** Màn con không nằm dưới đường dẫn của mục cha trên thanh điều hướng. */
const NAME_TO_PATH: Record<string, string> = {
  IncidentDetail: '/incidents/list',
  IncidentCreate: '/incidents/list',
  RCADetail:      '/incidents/list',
  CMCreate:       '/cm/work-orders',
  CMDiagnose:     '/cm/work-orders',
  CMParts:        '/cm/work-orders',
  CMChecklist:    '/cm/work-orders',
}

// Trạng thái ghim dùng chung giữa hai nơi hiển thị ⇒ ghim ở đâu cũng thấy ngay.
const pinnedTitles = ref<string[]>(readPinnedGroups())

export function useAppNav() {
  const route = useRoute()
  const auth = useAuthStore()
  const { can } = useCapabilities()
  const { personas, primaryPersona } = usePersona()

  const isSuperuser = computed(() => auth.hasAnyRole(SUPERUSER_ROLES))
  const baseGroups = computed<SidebarGroup[]>(() =>
    buildSidebarGroupsForRoles(personas.value, can, isSuperuser.value),
  )
  const navGroups = computed<SidebarGroup[]>(() =>
    orderGroupsWithPins(baseGroups.value, pinnedTitles.value),
  )
  const navItems = computed<NavItem[]>(() => navGroups.value.flatMap((g) => g.items))

  /** Mục đang mở: khớp tiền tố dài nhất. */
  const activeItemPath = computed<string>(() => {
    const name = route.name as string | undefined
    if (name && NAME_TO_PATH[name]) return NAME_TO_PATH[name]
    const p = route.path
    let best = ''
    for (const it of navItems.value) {
      if ((p === it.path || p.startsWith(it.path + '/')) && it.path.length > best.length) best = it.path
    }
    return best
  })
  const activeGroupTitle = computed<string | null>(() => {
    const p = activeItemPath.value
    if (!p) return null
    return navGroups.value.find((g) => g.items.some((it) => it.path === p))?.title ?? null
  })

  function isPinned(title: string): boolean {
    return pinnedTitles.value.includes(title)
  }
  function togglePin(title: string): void {
    pinnedTitles.value = togglePinnedGroup(title)
  }

  return {
    primaryPersona, baseGroups, navGroups, navItems,
    activeItemPath, activeGroupTitle, pinnedTitles, isPinned, togglePin,
  }
}
