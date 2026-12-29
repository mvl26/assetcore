// Copyright (c) 2026, AssetCore Team
// Thanh điều hướng ngang: mọi chức năng được cấp quyền đều có lối vào, chức năng
// không có quyền thì không xuất hiện, Esc trả tiêu điểm về nút đã mở.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'

const push = vi.fn()
const route = { name: 'CMWorkOrderDetail', path: '/cm/work-orders/WO-1' }
vi.mock('vue-router', () => ({ useRouter: () => ({ push }), useRoute: () => route }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ hasAnyRole: () => false }) }))
let allowed: (c: string | string[]) => boolean = () => true
vi.mock('@/composables/useCapabilities', () => ({ useCapabilities: () => ({ can: (c: string | string[]) => allowed(c) }) }))
vi.mock('@/composables/usePersona', () => ({
  usePersona: () => ({
    personas: ref([{ id: 't', label: '', color: '', modules: ['imm09', 'imm12', 'system'] }]),
    primaryPersona: ref(null),
  }),
}))

import AppNavTabs from '@/components/common/AppNavTabs.vue'
import { MODULE_NAV } from '@/constants/sidebarNav'

const mountTabs = () => mount(AppNavTabs, { attachTo: document.body })

describe('AppNavTabs', () => {
  beforeEach(() => {
    push.mockClear()
    allowed = () => true
    document.body.innerHTML = ''
  })

  it('đánh dấu nhóm đang mở và liệt kê đủ mục của nhóm khi bấm', async () => {
    const w = mountTabs()
    const tab = w.findAll('.nav-tab').find((t) => t.text() === 'Sửa chữa')!
    expect(tab.attributes('aria-current')).toBe('true')
    await tab.trigger('click')
    const labels = w.find('[data-testid="nav-menu"]').findAll('.nav-link').map((l) => l.text())
    expect(labels).toEqual(MODULE_NAV.imm09.items.map((i) => i.label))
  })

  it('«Tất cả chức năng» chứa mọi mục của mọi nhóm', async () => {
    const w = mountTabs()
    await w.find('[data-testid="nav-all"]').trigger('click')
    const text = w.find('[data-testid="nav-menu-all"]').text()
    for (const id of ['imm09', 'imm12', 'system']) {
      for (const item of MODULE_NAV[id].items) expect(text).toContain(item.label)
    }
  })

  it('không có quyền ⇒ mục không xuất hiện', async () => {
    allowed = () => false
    const w = mountTabs()
    await w.find('[data-testid="nav-all"]').trigger('click')
    const labels = w.findAll('.nav-section .nav-link').map((l) => l.text())
    const gated = MODULE_NAV.system.items.filter((i) => i.cap !== undefined)
    expect(gated.length).toBeGreaterThan(0)
    for (const item of gated) expect(labels).not.toContain(item.label)
  })

  it('chọn mục ⇒ điều hướng và đóng bảng; Esc đóng bảng và trả tiêu điểm', async () => {
    const w = mountTabs()
    const all = w.find('[data-testid="nav-all"]')
    await all.trigger('click')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await w.vm.$nextTick()
    expect(w.find('[data-testid="nav-menu-all"]').exists()).toBe(false)
    expect(document.activeElement).toBe(all.element)

    await all.trigger('click')
    const target = MODULE_NAV.imm09.items[0]
    await w.findAll('.nav-section .nav-link').find((l) => l.text() === target.label)!.trigger('click')
    expect(push).toHaveBeenCalledWith(target.path)
    expect(w.find('[data-testid="nav-menu-all"]').exists()).toBe(false)
  })
})
