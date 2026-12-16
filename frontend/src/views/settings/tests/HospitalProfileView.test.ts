// P1 §11.1 (#7) — /settings/hospital-profile: tải · lỗi + thử lại · chỉ đọc khi không có quyền ·
// sửa + lưu gửi đủ values/tables/modified · banner hồ sơ chưa đủ.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const notify = { show: vi.fn(), fromError: vi.fn() }
const fakeStore = reactive({
  profile: null as null | Record<string, unknown>,
  loading: false,
  saving: false,
  error: null as string | null,
  lastApiError: null,
  fetch: vi.fn(),
  save: vi.fn(),
})
vi.mock('@/stores/hospitalProfile', () => ({ useHospitalProfileStore: () => fakeStore }))
vi.mock('@/composables/useNotify', () => ({ useNotify: () => notify }))

import HospitalProfileView from '@/views/settings/HospitalProfileView.vue'

function profile(over: Record<string, unknown> = {}) {
  return {
    values: { ownership_type: 'Công lập', accounting_regime: 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)',
      governing_body: 'Sở Y tế', public_asset_rules_apply: 1 },
    tables: {
      holidays: [],
      report_deadlines: [{ name: 'r1', report_code: 'BC15_PUBLIC_ASSET', report_name: 'Kê khai tài sản công',
        frequency: 'Năm', due_month: 1, due_day: 31, is_active: 1, last_reminded_for: '2027-01-31' }],
      disposal_authority_rules: [], donation_authority_rules: [],
    },
    options: { ownership_type: ['Công lập', 'Tư nhân'], 'report_deadlines.frequency': ['Năm', 'Quý', 'Tháng'] },
    is_complete: true, missing: [], can_edit: true, modified: '2026-12-16 10:00:00',
    ...over,
  }
}

const stubs = { PageHeader: { template: '<div><slot /></div>' }, FileUploadField: true, DateInput: true }

async function mountView() {
  const w = mount(HospitalProfileView, { global: { stubs } })
  await flushPromises()
  return w
}

describe('/settings/hospital-profile', () => {
  beforeEach(() => {
    fakeStore.profile = null
    fakeStore.error = null
    fakeStore.loading = false
    notify.show.mockReset(); notify.fromError.mockReset()
    fakeStore.fetch.mockReset().mockImplementation(async () => { fakeStore.profile = profile() })
    fakeStore.save.mockReset().mockResolvedValue(profile())
  })

  it('(a) lỗi tải ⇒ thông báo + nút thử lại gọi lại fetch', async () => {
    fakeStore.fetch.mockImplementation(async () => { fakeStore.error = 'Lỗi máy chủ' })
    const w = await mountView()
    expect(w.find('[data-testid="ui-error"]').text()).toContain('Lỗi máy chủ')
    await w.find('[data-testid="ui-error-retry"]').trigger('click')
    expect(fakeStore.fetch).toHaveBeenCalledTimes(2)
  })

  it('(b) có quyền ⇒ sửa được, lưu gửi values + tables + modified và báo thành công', async () => {
    const w = await mountView()
    const sel = w.find('select#hp-ownership_type')
    expect(sel.exists()).toBe(true)
    await sel.setValue('Tư nhân')
    await w.find('[data-testid="hospital-profile-form"]').trigger('submit')
    await flushPromises()
    const payload = fakeStore.save.mock.calls[0][0]
    expect(payload.values.ownership_type).toBe('Tư nhân')
    expect(payload.modified).toBe('2026-12-16 10:00:00')
    expect(payload.tables.report_deadlines[0].report_code).toBe('BC15_PUBLIC_ASSET')
    expect(notify.show).toHaveBeenCalledTimes(1)
  })

  it('(c) lưu lỗi ⇒ notify.fromError', async () => {
    fakeStore.save.mockResolvedValue(null)
    const w = await mountView()
    await w.find('[data-testid="hospital-profile-form"]').trigger('submit')
    await flushPromises()
    expect(notify.fromError).toHaveBeenCalledTimes(1)
  })

  it('(d) không có quyền sửa ⇒ chỉ đọc, không có nút lưu', async () => {
    fakeStore.fetch.mockImplementation(async () => { fakeStore.profile = profile({ can_edit: false }) })
    const w = await mountView()
    expect(w.find('select#hp-ownership_type').exists()).toBe(false)
    expect(w.find('#hp-ownership_type').text()).toBe('Công lập')
    expect(w.findAll('button').some(b => b.text() === 'Lưu hồ sơ')).toBe(false)
    expect(w.find('[data-testid="report-deadlines"]').text()).toContain('Kê khai tài sản công')
  })

  it('(e) hồ sơ chưa đủ ⇒ banner nêu trường còn thiếu bằng tiếng Việt', async () => {
    fakeStore.fetch.mockImplementation(async () => {
      fakeStore.profile = profile({ is_complete: false, missing: ['accounting_regime', 'governing_body'] })
    })
    const w = await mountView()
    expect(w.find('[data-testid="profile-incomplete"]').text()).toContain('Chế độ kế toán, Cơ quan chủ quản')
  })

  it('(f) ô bắt buộc trong bảng con trống ⇒ app báo tiếng Việt, không gọi lưu, form novalidate', async () => {
    fakeStore.fetch.mockImplementation(async () => {
      fakeStore.profile = profile({ tables: { holidays: [], disposal_authority_rules: [], donation_authority_rules: [],
        report_deadlines: [{ name: 'r1', report_code: '', report_name: 'Kê khai', frequency: 'Năm', due_day: 31 }] } })
    })
    const w = await mountView()
    const form = w.find('[data-testid="hospital-profile-form"]')
    expect(form.attributes('novalidate')).toBeDefined()
    await form.trigger('submit')
    await flushPromises()
    expect(fakeStore.save).not.toHaveBeenCalled()
    expect(w.find('[data-testid="hospital-profile-form-error"]').text()).toContain('Hạn nộp báo cáo dòng 1: Mã báo cáo')
  })
})
