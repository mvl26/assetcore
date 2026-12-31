// Copyright (c) 2026, AssetCore Team
//
// Trạng thái ngăn kéo điều hướng trên màn hẹp (< lg). Màn rộng dùng thanh ngang
// (AppNavTabs) nên không còn khái niệm thu gọn hay bề rộng thanh bên.
import { ref } from 'vue'

const mobileOpen = ref(false)

export function useSidebar() {
  function openMobile(): void { mobileOpen.value = true }
  function closeMobile(): void { mobileOpen.value = false }

  return { mobileOpen, openMobile, closeMobile }
}
