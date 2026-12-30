// Copyright (c) 2026, AssetCore Team
//
// Bấm tên hệ thống để về trang chủ. Vùng cuộn là <main> của AppLayout chứ không phải
// window, nên scrollBehavior của router không tác động tới; phải tự đưa về đầu.
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export const HOME_PATH = '/dashboard'
export const MAIN_ID = 'app-main'

/** Nằm trong key của RouterView: tăng lên thì trang chủ dựng lại và tải số liệu mới. */
export const homeRefresh = ref(0)

export function scrollMainToTop(): void {
  const main = document.getElementById(MAIN_ID)
  if (main) main.scrollTop = 0
}

export function useGoHome() {
  const route = useRoute()
  const router = useRouter()

  const isHome = computed(() => route.path === HOME_PATH)

  /** Đang ở trang chủ thì đường dẫn không đổi: về đầu và tải lại để cú bấm luôn có tác dụng. */
  function goHome(): void {
    if (isHome.value) {
      scrollMainToTop()
      homeRefresh.value += 1
      return
    }
    void router.push(HOME_PATH)
  }

  return { goHome, isHome }
}
