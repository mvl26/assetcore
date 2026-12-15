// Copyright (c) 2026, AssetCore Team
// P1-E5 §P1-E5.3b — đọc/ghi chi phí trên CHÍNH phiếu nguồn (PM / sửa chữa / hiệu chuẩn / kiểm định).
// Composable thay vì Pinia store: khối chi phí nhúng vào 4 màn chi tiết sẵn có, trạng thái là
// cục bộ từng phiếu (không chia sẻ giữa màn) ⇒ không kéo theo phụ thuộc Pinia vào các màn đó.
import { ref } from 'vue'
import { getSourceCosts, setSourceCosts } from '@/api/finance'
import { ApiError, toApiError } from '@/api/errors'
import type { CostSourceDoctype, SourceCosts } from '@/types/finance'

/** Trạng thái + 2 hành động cho khối «Chi phí» của một phiếu nguồn. */
export function useSourceCosts() {
  const saving = ref(false)
  const lastApiError = ref<ApiError | null>(null)

  async function run<T>(fn: () => Promise<T>): Promise<T | null> {
    saving.value = true
    lastApiError.value = null
    try { return await fn() }
    catch (e: unknown) { lastApiError.value = toApiError(e); return null }
    finally { saving.value = false }
  }

  /** F-13 — chi phí hiện có + ô được phép nhập; null khi lỗi (xem `lastApiError`). */
  const load = (doctype: CostSourceDoctype, name: string): Promise<SourceCosts | null> =>
    run(() => getSourceCosts(doctype, name))

  /** F-14 — ghi chi phí; null khi lỗi (xem `lastApiError`). */
  const save = (doctype: CostSourceDoctype, name: string, costs: Record<string, unknown>) =>
    run(() => setSourceCosts(doctype, name, costs))

  return { saving, lastApiError, load, save }
}
