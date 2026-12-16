// Copyright (c) 2026, AssetCore Team
// C5 — tạo danh mục (api.createAssetCategory) ⇒ cache masterData của DocType đó bị bỏ ⇒
// ô chọn tải lại và thấy danh mục mới ngay, không cần tải lại trang. Lỗi ghi ⇒ giữ cache.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('@/api/helpers', () => ({ frappeGet: vi.fn(), frappePost: vi.fn() }))
import { frappeGet, frappePost } from '@/api/helpers'
import { useMasterDataStore } from '@/stores/masterData'
import { createAssetCategory } from '@/api/imm00'

describe('masterData — bỏ cache khi danh mục được ghi', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('tạo danh mục ⇒ lần fetch sau lấy lại danh sách có bản ghi mới', async () => {
    vi.mocked(frappeGet).mockResolvedValueOnce([{ value: 'CAT-1', label: 'Máy thở' }] as never)
    const store = useMasterDataStore()
    await store.fetchDoctype('AC Asset Category')
    await store.fetchFiltered('AC Asset Category', { is_group: 0 })
    expect(store.getItems('AC Asset Category').map(i => i.id)).toEqual(['CAT-1'])

    vi.mocked(frappePost).mockResolvedValueOnce({ name: 'CAT-2' } as never)
    await createAssetCategory({ category_name: 'Monitor' })
    expect(store.getItems('AC Asset Category')).toEqual([])
    expect(store.getFilteredItems('AC Asset Category', { is_group: 0 })).toEqual([])

    vi.mocked(frappeGet).mockResolvedValueOnce(
      [{ value: 'CAT-1', label: 'Máy thở' }, { value: 'CAT-2', label: 'Monitor' }] as never)
    await store.fetchDoctype('AC Asset Category')
    expect(store.getItemById('AC Asset Category', 'CAT-2')?.name).toBe('Monitor')
  })

  it('ghi lỗi ⇒ không bỏ cache; DocType khác không bị ảnh hưởng', async () => {
    vi.mocked(frappeGet)
      .mockResolvedValueOnce([{ value: 'CAT-1', label: 'Máy thở' }] as never)
      .mockResolvedValueOnce([{ value: 'DEP-1', label: 'Khoa ICU' }] as never)
    const store = useMasterDataStore()
    await store.fetchDoctype('AC Asset Category')
    await store.fetchDoctype('AC Department')
    vi.mocked(frappePost).mockRejectedValueOnce(new Error('403'))
    await expect(createAssetCategory({ category_name: 'X' })).rejects.toThrow('403')
    expect(store.getItems('AC Asset Category')).toHaveLength(1)
    vi.mocked(frappePost).mockResolvedValueOnce({ name: 'CAT-3' } as never)
    await createAssetCategory({ category_name: 'Y' })
    expect(store.getItems('AC Department')).toHaveLength(1)
  })
})
