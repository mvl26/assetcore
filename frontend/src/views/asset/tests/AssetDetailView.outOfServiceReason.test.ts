// Copyright (c) 2026, AssetCore Team
// #30a — «→ Ngừng hoạt động» trên chi tiết tài sản: bắt buộc chọn lý do ngừng sử dụng có cấu
// trúc (HoldReason, nhãn tiếng Việt) và gửi reason_code; tiêu đề hộp thoại hiện nhãn tiếng Việt
// (lỗi cũ: chỉ có ô văn bản, tiêu đề lộ "Under Repair → Out of Service").
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'

// ── Mock router ────────────────────────────────────────────────────────────────
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

// ── Mock store — transition điều khiển được per-test (resolve success / reject 403) ──
// allowed_transitions = server-driven CTA (CR-WF-00-LIFECYCLE-SURFACE): view dựng nút
// →state TỪ field này (đã bỏ bảng TRANSITION_MAP hardcode). Active → 4 CTA (sorted BE),
// KHÔNG Decommissioned. Nút vẫn CHỈ render khi can('asset.write') (gate T6 cô lập).
const currentAsset = {
  name: 'AC-ASSET-2026-00042', asset_name: 'Máy thở Dräger',
  lifecycle_status: 'Active', risk_classification: 'Low',
  allowed_transitions: ['Calibrating', 'Out of Service', 'Under Maintenance', 'Under Repair'],
}
const transitionMock = vi.fn()
vi.mock('@/stores/imm00', () => ({
  useAssetStore: () => ({
    currentAsset, loading: false, error: null,
    fetchOne: vi.fn().mockResolvedValue(undefined),
    transition: transitionMock,
  }),
}))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ user: 'tester' }) }))

// Capability set giả lập per-test.
const canCaps = new Set<string>()
vi.mock('@/composables/useCapabilities', () => ({
  useCapabilities: () => ({
    can: (c: string | readonly string[]) =>
      Array.isArray(c) ? c.some((x) => canCaps.has(x)) : canCaps.has(c as string),
  }),
}))

vi.mock('@/composables/useNotify', () => ({ useNotify: () => ({ fromError: vi.fn(), success: vi.fn() }) }))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ show: vi.fn(), success: vi.fn() }) }))

vi.mock('@/api/imm00', () => ({
  getAssetTimeline: vi.fn().mockResolvedValue({ items: [] }),
  getAssetKpi: vi.fn().mockResolvedValue(null),
  verifyChain: vi.fn().mockResolvedValue(null),
  deleteAsset: vi.fn(),
  getAssetLabelData: vi.fn().mockResolvedValue({}),
  markLabelPrinted: vi.fn(),
  regenerateAssetQrToken: vi.fn(),
  printAssetLabelsPdf: vi.fn(),
  LABEL_PDF_PRESETS: [{ key: 'tem-60x100', label: 'Tem 60×100mm' }],
  LABEL_PDF_PRESET: 'tem-60x100',
  labelPdfPresetLabel: (p: string) => p,
}))
vi.mock('@/api/imm04', () => ({ getCommissioningOrigin: vi.fn().mockResolvedValue(null) }))
vi.mock('@/api/imm14', () => ({ createDecommission: vi.fn(), approveDecommission: vi.fn() }))
vi.mock('qrcode', () => ({ default: { toDataURL: vi.fn().mockResolvedValue('data:image/png;base64,QR==') } }))

import AssetDetailView from '@/views/asset/AssetDetailView.vue'

const stubs = {
  PageHeader: { template: '<div><slot name="actions" /></div>' },
  teleport: true, SmartSelect: true,
  AssetDowntimeWidget: true, AssetDepreciationSchedule: true,
}

function transitionBtns(w: VueWrapper) {
  return w.findAll('button').filter((b) => b.text().startsWith('→'))
}

describe('AssetDetailView — lý do ngừng hoạt động (#30a)', () => {
  beforeEach(() => {
    canCaps.clear(); canCaps.add('asset.read'); canCaps.add('asset.write')
    currentAsset.lifecycle_status = 'Active'
    transitionMock.mockReset().mockResolvedValue({
      success: true, data: { name: currentAsset.name, lifecycle_status: 'Out of Service' },
    })
  })

  async function openOos() {
    const w = mount(AssetDetailView, { props: { id: currentAsset.name }, global: { stubs } })
    await flushPromises()
    await transitionBtns(w).find((b) => b.text().includes('Ngừng hoạt động'))!.trigger('click')
    await flushPromises()
    return w
  }

  it('tiêu đề hộp thoại dùng nhãn tiếng Việt, không lộ mã trạng thái', async () => {
    const w = await openOos()
    const s = w.find('[data-testid="transition-modal-summary"]').text()
    expect(s).toContain('Đang hoạt động')
    expect(s).toContain('Ngừng hoạt động')
    expect(s).not.toContain('Out of Service')
    expect(s).not.toContain('Active')
  })

  it('chưa chọn lý do ⇒ không xác nhận được; chọn ⇒ gửi reason_code', async () => {
    const w = await openOos()
    const sel = w.find('[data-testid="transition-reason-code"]')
    expect(sel.text()).toContain('Sự cố, hỏng hóc')
    expect(sel.text()).not.toContain('Breakdown')
    expect(w.find('[data-testid="transition-confirm"]').attributes('disabled')).toBeDefined()
    await sel.setValue('Breakdown')
    await w.find('textarea').setValue('Màn hình không lên')
    await w.find('[data-testid="transition-confirm"]').trigger('click')
    await flushPromises()
    expect(transitionMock).toHaveBeenCalledWith(currentAsset.name, 'Out of Service', 'Màn hình không lên', 'Breakdown')
  })

  it('trạng thái khác Ngừng hoạt động ⇒ không có ô lý do có cấu trúc', async () => {
    const w = mount(AssetDetailView, { props: { id: currentAsset.name }, global: { stubs } })
    await flushPromises()
    await transitionBtns(w).find((b) => b.text().includes('Đang bảo trì'))!.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="transition-reason-code"]').exists()).toBe(false)
    expect(w.find('[data-testid="transition-confirm"]').attributes('disabled')).toBeUndefined()
  })
})
