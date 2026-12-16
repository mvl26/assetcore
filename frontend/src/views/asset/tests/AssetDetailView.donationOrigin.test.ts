// Copyright (c) 2026, AssetCore Team — AssetDetailView: nguồn gốc tài trợ (P1-E7, G2-10)
//
// Tài sản sinh từ hồ sơ tài trợ (`donation_offer`) ⇒ chuỗi «Nguồn gốc tài sản» hiện nhãn
// «Tài trợ» + link `/donations/<mã>` thay cho ô đơn mua; khối kê khai tài sản công cũng link về
// hồ sơ. Không có `donation.read` ⇒ chỉ hiện nhãn, không link.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))

// Mutable store fixture — mỗi test set lại currentAsset trước khi mount.
const store = {
  currentAsset: null as Record<string, unknown> | null,
  loading: false,
  error: null as string | null,
  fetchOne: vi.fn().mockResolvedValue(undefined),
  transition: vi.fn(),
}
vi.mock('@/stores/imm00', () => ({ useAssetStore: () => store }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ user: 'tester' }) }))

const canCaps = new Set<string>(['asset.read', 'asset.write'])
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
  // SSoT preset khổ tem (selector 3-preset Vòng 4) — view import ở module-level.
  LABEL_PDF_PRESETS: [
    { key: 'tem-60x100', label: 'Tem 60×100mm' },
    { key: 'tem-70x40', label: 'Tem 70×40mm' },
    { key: 'tem-50x30', label: 'Tem 50×30mm' },
  ],
  LABEL_PDF_PRESET: 'tem-60x100',
  labelPdfPresetLabel: (p: string) =>
    ({ 'tem-60x100': 'Tem 60×100mm', 'tem-70x40': 'Tem 70×40mm', 'tem-50x30': 'Tem 50×30mm' } as Record<string, string>)[p] ?? '',
}))
const getCommissioningOrigin = vi.fn()
vi.mock('@/api/imm04', () => ({ getCommissioningOrigin: (...a: unknown[]) => getCommissioningOrigin(...a) }))
vi.mock('@/api/imm14', () => ({ createDecommission: vi.fn(), approveDecommission: vi.fn() }))
vi.mock('@/api/errors', () => ({ toApiError: (e: unknown) => e }))
vi.mock('qrcode', () => ({ default: { toDataURL: vi.fn().mockResolvedValue('data:image/png;base64,QR==') } }))

import AssetDetailView from '@/views/asset/AssetDetailView.vue'

const stubs = {
  PageHeader: true,
  teleport: true,
  SmartSelect: true,
  AssetDowntimeWidget: true,
  AssetDepreciationSchedule: true,
  'router-link': { props: ['to'], template: '<a :href="to"><slot /></a>' },
}

const ASSET = {
  name: 'TS-2026-VENT-001', asset_name: 'Máy thở tài trợ', asset_code: 'TS-2026-VENT-001',
  lifecycle_status: 'Active', manufacturer_sn: 'SN-V-1',
}
const ORIGIN = { commissioning: { name: 'IMM04-26-12-00007', workflow_state: 'Clinical Release', po_reference: null } }

async function mountWith(asset: Record<string, unknown>) {
  store.currentAsset = asset
  const w = mount(AssetDetailView, { props: { id: String(asset.name) }, global: { stubs } })
  await flushPromises()
  return w
}

describe('AssetDetailView — nhãn + link nguồn tài trợ (P1-E7 BR-04-41/42)', () => {
  beforeEach(() => {
    canCaps.clear()
    ;['asset.read', 'asset.write', 'donation.read'].forEach(c => canCaps.add(c))
    getCommissioningOrigin.mockReset().mockResolvedValue(ORIGIN)
  })

  it('tài sản tài trợ ⇒ chuỗi nguồn gốc hiện nhãn «Tài trợ» + link tới hồ sơ, không có ô đơn mua', async () => {
    const w = await mountWith({ ...ASSET, donation_offer: 'DON-2026-0003',
      asset_origin: 'Tài trợ, viện trợ, tặng cho', funding_source: 'Tài trợ', is_public_asset: 1 })
    const link = w.find('[data-testid="origin-donation-link"]')
    expect(link.exists()).toBe(true)
    expect(link.text()).toContain('Tài trợ')
    expect(link.text()).toContain('DON-2026-0003')
    expect(link.attributes('href')).toBe('/donations/DON-2026-0003')
    expect(w.text()).not.toContain('Đơn mua:')
    const pub = w.find('[data-testid="public-donation-link"]')
    expect(pub.attributes('href')).toBe('/donations/DON-2026-0003')
    expect(w.find('[data-testid="public-asset-block"]').text()).toContain('Tài trợ, viện trợ, tặng cho')
  })

  it('không có donation.read ⇒ chỉ nhãn, không link', async () => {
    canCaps.delete('donation.read')
    const w = await mountWith({ ...ASSET, donation_offer: 'DON-2026-0003' })
    expect(w.find('[data-testid="origin-donation-link"]').exists()).toBe(false)
    expect(w.find('[data-testid="origin-donation-label"]').text()).toContain('DON-2026-0003')
    expect(w.find('[data-testid="public-donation-link"]').exists()).toBe(false)
  })

  it('tài sản mua sắm ⇒ không nhãn tài trợ, vẫn hiện đơn mua', async () => {
    getCommissioningOrigin.mockResolvedValue({ commissioning: { ...ORIGIN.commissioning, po_reference: 'PO-0001' } })
    const w = await mountWith({ ...ASSET })
    expect(w.find('[data-testid="origin-donation-link"]').exists()).toBe(false)
    expect(w.find('[data-testid="origin-donation-label"]').exists()).toBe(false)
    expect(w.text()).toContain('PO-0001')
  })
})
