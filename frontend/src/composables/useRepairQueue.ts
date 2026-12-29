// Copyright (c) 2026, AssetCore Team
//
// useRepairQueue — hàng việc bên cạnh phiếu sửa đang mở. Mặc định là phiếu được giao
// cho người đang đăng nhập; người không trực tiếp sửa (danh sách trống) xem các phiếu
// đang mở mà máy chủ cho phép họ thấy.
import { ref } from 'vue'
import { listRepairWorkOrders, type AssetRepair } from '@/api/imm09'
import { toApiError } from '@/api/errors'
import { useAuthStore } from '@/stores/auth'

export type QueueScope = 'mine' | 'all'
const PAGE_SIZE = 15

export function useRepairQueue() {
  const auth = useAuthStore()
  const items = ref<AssetRepair[]>([])
  const total = ref(0)
  const scope = ref<QueueScope>('mine')
  const loading = ref(false)
  const error = ref('')
  let request = 0

  async function fetchScope(next: QueueScope) {
    const filters: Record<string, unknown> = { open: 1 }
    if (next === 'mine') filters.assigned_to = auth.user?.name
    return listRepairWorkOrders(filters, 1, PAGE_SIZE)
  }

  async function load(next: QueueScope = scope.value, fallback = false): Promise<void> {
    if (!auth.user?.name) return
    const current = ++request
    loading.value = true
    error.value = ''
    try {
      let used = next
      let res = await fetchScope(used)
      if (fallback && used === 'mine' && !res.data.length) {
        used = 'all'
        res = await fetchScope(used)
      }
      if (current !== request) return // người dùng đã đổi bộ lọc trong lúc chờ
      items.value = res.data
      total.value = res.pagination.total
      scope.value = used
    } catch (e: unknown) {
      if (current === request) error.value = toApiError(e).message
    } finally {
      if (current === request) loading.value = false
    }
  }

  return { items, total, scope, loading, error, load }
}
