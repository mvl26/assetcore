// Copyright (c) 2026, AssetCore Team
// P1 #17 — /reports/public-asset-disclosure: ba phần (hình thành · sử dụng · xử lý) theo cột
// mẫu ĐỘNG; số hiệu mẫu chưa xác nhận ⇒ «Chờ xác nhận»; ngoài công lập ⇒ trang giải thích; xuất Excel.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { ApiError, ErrorCode } from '@/api/errors'
import { MSG } from '@/locales/messages'
import type { PublicDisclosureReport, PublicDisclosureSection } from '@/types/imm05'

enableAutoUnmount(afterEach)

const fakeStore = reactive({
  disclosure: null as PublicDisclosureReport | null,
  lastApiError: null as ApiError | null,
  saving: false,
  fetchDisclosure: vi.fn(), exportDisclosure: vi.fn(),
})
vi.mock('@/stores/imm05', () => ({ useStocktakeStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ show: vi.fn(), fromError: vi.fn() }) }))
const saveBlob = vi.fn()
vi.mock('@/utils/saveBlob', () => ({ saveBlob: (...a: unknown[]) => saveBlob(...a) }))

import PublicAssetDisclosureView from '@/views/report/PublicAssetDisclosureView.vue'

function sec(name: string, rows: Record<string, unknown>[], formNo = 'Chờ xác nhận'): PublicDisclosureSection {
  return {
    template: { name: `RPT-${name}`, report_name: `Công khai ${name}`, form_no: formNo, version: '2026.1',
      form_confirmed: formNo !== 'Chờ xác nhận',
      columns: [{ key: 'stt', label: 'STT', fmt: 'Số' }, { key: 'asset_name', label: 'Tên tài sản', fmt: 'Text' },
        { key: 'original_cost', label: 'Nguyên giá', fmt: 'Tiền' }] },
    rows, totals: { original_cost: rows.reduce((s, r) => s + Number(r.original_cost ?? 0), 0) }, count: rows.length,
  }
}
const REPORT: PublicDisclosureReport = {
  period_from: '2025-01-01', period_to: '2025-12-31', legal_basis: 'NĐ 186/2025/NĐ-CP Đ104–Đ105',
  excluded_note: 'Không gồm thiết bị đặt, mượn, thuê của bên thứ ba (BR-03-15).',
  sections: {
    formation: sec('hình thành', [{ stt: 1, asset_name: 'Máy X-quang', original_cost: 1500000000 }]),
    usage: sec('sử dụng', [{ stt: 1, asset_name: 'Máy thở', original_cost: 200000000 }], 'Mẫu 09'),
    disposal: sec('xử lý', []),
  },
}

const stubs = {
  PageHeader: { props: ['title'], template: '<div><h1>{{ title }}</h1><slot name="actions" /></div>' },
  DateInput: true,
  DetailTabBar: { props: ['modelValue', 'tabs'], emits: ['update:modelValue'],
    template: '<div><button v-for="t in tabs" :key="t.key" :data-testid="`tab-${t.key}`" @click="$emit(\'update:modelValue\', t.key)">{{ t.label }}</button></div>' },
}

async function mountView() {
  const w = mount(PublicAssetDisclosureView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/reports/public-asset-disclosure — công khai tài sản công (P1 #17)', () => {
  beforeEach(() => {
    fakeStore.disclosure = null
    fakeStore.lastApiError = null
    fakeStore.fetchDisclosure.mockReset().mockImplementation(async () => { fakeStore.disclosure = REPORT; return REPORT })
    fakeStore.exportDisclosure.mockReset()
    saveBlob.mockReset()
  })

  it('mặc định phần «Hình thành»: cột theo mẫu, dòng tổng, số hiệu «Chờ xác nhận»', async () => {
    const w = await mountView()
    expect(fakeStore.fetchDisclosure).toHaveBeenCalledWith(expect.stringMatching(/-01-01$/), expect.stringMatching(/-12-31$/))
    const table = w.find('[data-testid="disc-table"]').text()
    expect(table).toContain('Tên tài sản')
    expect(table).toContain('Máy X-quang')
    expect(table).toContain('Tổng cộng')
    expect(w.find('[data-testid="disc-form-pending"]').text()).toBe('Chờ xác nhận')
  })

  it('chuyển phần: mẫu đã xác nhận hiện số hiệu; phần rỗng hiện câu riêng', async () => {
    const w = await mountView()
    await w.find('[data-testid="tab-usage"]').trigger('click')
    expect(w.find('[data-testid="disc-template"]').text()).toContain('Mẫu 09')
    expect(w.find('[data-testid="disc-form-pending"]').exists()).toBe(false)
    await w.find('[data-testid="tab-disposal"]').trigger('click')
    expect(w.find('[data-testid="disc-empty"]').text()).toContain('xử lý trong kỳ')
  })

  it('đơn vị ngoài công lập ⇒ trang giải thích, không lỗi đỏ', async () => {
    fakeStore.fetchDisclosure.mockImplementation(async () => {
      fakeStore.lastApiError = new ApiError('Chỉ áp dụng cho đơn vị công lập.', {
        code: ErrorCode.BUSINESS_RULE, messageCode: MSG.IMM05_BC15_NOT_PUBLIC })
      return null
    })
    const w = await mountView()
    expect(w.find('[data-testid="disc-not-public"]').exists()).toBe(true)
    expect(w.find('[data-testid="disc-error"]').exists()).toBe(false)
  })

  it('lỗi khác ⇒ thông báo + «Thử lại» gọi lại', async () => {
    fakeStore.fetchDisclosure.mockImplementation(async () => {
      fakeStore.lastApiError = new ApiError('Máy chủ lỗi', { code: ErrorCode.INTERNAL })
      return null
    })
    const w = await mountView()
    await w.find('[data-testid="disc-error"] button').trigger('click')
    expect(fakeStore.fetchDisclosure).toHaveBeenCalledTimes(2)
  })

  it('xuất Excel lưu tệp server trả', async () => {
    const blob = new Blob(['x'])
    fakeStore.exportDisclosure.mockResolvedValue({ blob, filename: 'cong-khai-tai-san-cong-2025.xlsx' })
    const w = await mountView()
    await w.find('[data-testid="disc-export"]').trigger('click')
    await flushPromises()
    expect(saveBlob).toHaveBeenCalledWith(blob, 'cong-khai-tai-san-cong-2025.xlsx')
  })
})
