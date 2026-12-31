// Copyright (c) 2026, AssetCore Team
// useLoad — nạp dữ liệu một màn: data + loading + error + reload. Lượt nạp cũ về sau
// lượt mới thì bị bỏ, nên đổi bộ lọc nhanh không hiện nhầm dữ liệu.
import { onMounted, ref, shallowRef, type Ref, type ShallowRef } from 'vue'
import { toApiError } from '@/api/errors'

export function useLoad<T>(fn: () => Promise<T>): {
  data: ShallowRef<T | null>; loading: Ref<boolean>; error: Ref<string>; reload: () => Promise<void>
} {
  const data = shallowRef<T | null>(null)
  const loading = ref(true)
  const error = ref('')
  let turn = 0

  async function reload(): Promise<void> {
    const mine = ++turn
    loading.value = true
    error.value = ''
    try {
      const got = await fn()
      if (mine === turn) data.value = got
    } catch (e: unknown) {
      if (mine === turn) error.value = toApiError(e).message
    } finally {
      if (mine === turn) loading.value = false
    }
  }

  onMounted(reload)
  return { data, loading, error, reload }
}
