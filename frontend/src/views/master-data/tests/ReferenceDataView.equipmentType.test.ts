// P1-E5 — hộp thoại sửa danh mục tài sản có ô «Chủng loại định mức»
// (AC Asset Category.default_equipment_type). Thiếu ô này ⇒ đề xuất nhu cầu theo danh mục
// chưa có model không xác định được định mức (IMM01-EQUIPMENT-TYPE-REQUIRED).
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

const listAssetCategoriesSpy = vi.fn()
const getAssetCategorySpy = vi.fn()
const updateSpy = vi.fn()

vi.mock('@/api/imm00', () => ({
  listLocations: () => Promise.resolve([]),
  getLocation: vi.fn(),
  createLocation: vi.fn(),
  updateLocation: vi.fn(),
  deleteLocation: vi.fn(),
  listDepartments: () => Promise.resolve([]),
  getDepartment: vi.fn(),
  createDepartment: vi.fn(),
  updateDepartment: vi.fn(),
  deleteDepartment: vi.fn(),
  listAssetCategories: () => listAssetCategoriesSpy(),
  getAssetCategory: (...a: unknown[]) => getAssetCategorySpy(...a),
  createAssetCategory: vi.fn(),
  updateAssetCategory: (...a: unknown[]) => updateSpy(...a),
  deleteAssetCategory: vi.fn(),
  bulkRegenerateScheduleByCategory: vi.fn(),
}))

// importData + axios are imported by the view but unused on this path.
vi.mock('@/api/importData', () => ({
  previewRefImport: vi.fn(), importRefData: vi.fn(), buildErrorReport: vi.fn(),
  getExportUrl: () => '', getTemplateUrl: () => '', initImportFolders: vi.fn(),
}))
vi.mock('@/api/axios', () => ({
  default: { get: vi.fn().mockResolvedValue({ data: { message: null } }) },
}))

const toastSuccess = vi.fn()
const toastError = vi.fn()
vi.mock('@/composables/useToast', () => ({
  useToast: () => ({ success: toastSuccess, error: toastError, info: vi.fn() }),
}))

vi.mock('@/api/imm01', () => ({
  listEquipmentTypes: () => Promise.resolve({
    items: [
      { name: 'ET-MAY-THO', type_code: 'MAY-THO', type_name: 'Máy thở', is_active: 1 },
      { name: 'ET-SIEU-AM', type_code: 'SIEU-AM', type_name: 'Máy siêu âm', is_active: 1 },
    ],
    total: 2,
  }),
}))

import ReferenceDataView from '@/views/master-data/ReferenceDataView.vue'

const CATEGORY = { name: 'CAT-0001', category_name: 'Máy thở', category_code: 'VENT', is_active: 1 }
const stubs = { SmartSelect: true, ApproverSelect: true, teleport: true }

async function openCategoryEdit(doc: Record<string, unknown>) {
  listAssetCategoriesSpy.mockResolvedValue([CATEGORY])
  getAssetCategorySpy.mockResolvedValue(doc)
  const w = mount(ReferenceDataView, { global: { stubs } })
  await flushPromises()
  await w.findAll('button').find(b => b.text() === 'Danh mục tài sản')!.trigger('click')
  await flushPromises()
  await w.findAll('button').find(b => b.text() === 'Sửa')!.trigger('click')
  await flushPromises()
  return w
}

describe('ReferenceDataView — chủng loại định mức của danh mục', () => {
  beforeEach(() => { updateSpy.mockReset().mockResolvedValue({ name: 'CAT-0001' }) })

  it('hiện ô chọn chủng loại, điền sẵn giá trị đang lưu, nhãn tiếng Việt', async () => {
    const w = await openCategoryEdit({ ...CATEGORY, default_equipment_type: 'ET-SIEU-AM' })
    const sel = w.find('[data-testid="ref-cat-equipment-type"]')
    expect(sel.exists()).toBe(true)
    expect((sel.element as HTMLSelectElement).value).toBe('ET-SIEU-AM')
    expect(sel.text()).toContain('MAY-THO — Máy thở')
  })

  it('chọn chủng loại rồi lưu ⇒ gửi default_equipment_type', async () => {
    const w = await openCategoryEdit({ ...CATEGORY })
    await w.find('[data-testid="ref-cat-equipment-type"]').setValue('ET-MAY-THO')
    await w.findAll('button').find(b => b.text() === 'Lưu')!.trigger('click')
    await flushPromises()
    expect(updateSpy).toHaveBeenCalledWith('CAT-0001', expect.objectContaining({ default_equipment_type: 'ET-MAY-THO' }))
  })
})
