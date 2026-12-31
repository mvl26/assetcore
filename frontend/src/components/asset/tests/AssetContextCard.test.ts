import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const getAsset = vi.fn()
vi.mock('@/api/imm00', () => ({ getAsset: (n: string) => getAsset(n) }))

import AssetContextCard from '../AssetContextCard.vue'

const render = (asset?: string | null) =>
  mount(AssetContextCard, { props: { asset }, global: { stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } } })

describe('AssetContextCard', () => {
  beforeEach(() => { getAsset.mockReset() })

  it('hiện thông tin máy, bỏ dòng trống, báo quá hạn bằng chữ', async () => {
    getAsset.mockResolvedValue({ name: 'A-1', asset_name: 'Máy thở', department_name: 'Hồi sức', next_pm_date: '2026-01-02', pm_overdue: true })
    const w = render('A-1')
    await flushPromises()
    expect(w.get('h2').text()).toBe('Máy thở')
    expect(w.text()).toContain('Hồi sức')
    expect(w.text()).toContain('đã quá hạn')
    expect(w.text()).not.toContain('Số máy')
    expect(w.get('a').attributes('href')).toBe('/assets/A-1')
  })
  it('chưa có máy hoặc không xem được máy → ẩn, không lỗi', async () => {
    expect(render(null).find('section').exists()).toBe(false)
    expect(getAsset).not.toHaveBeenCalled()
    getAsset.mockRejectedValue(new Error('403'))
    const w = render('A-2')
    await flushPromises()
    expect(w.find('section').exists()).toBe(false)
  })
})
