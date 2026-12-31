import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import type { DayTask, MyDay } from '@/api/dashboard'

const day = ref<MyDay | null>(null)
const error = ref<Error | null>(null)
const refetch = vi.fn()
const isFetching = ref(false)
const dataUpdatedAt = ref(0)
vi.mock('@/composables/useDashboard', () => ({
  useMyDay: () => ({ data: day, isLoading: ref(false), isFetching, dataUpdatedAt, error, refetch }),
}))

import TodayBoard from '../TodayBoard.vue'

const task = (o: Partial<DayTask>): DayTask => ({
  doctype: 'PM Work Order', name: 'PM-1', group: 'pm', action: 'Bảo trì theo lịch', title: '', asset: 'A-1',
  asset_name: 'Máy thở', department: 'D', department_name: 'Hồi sức', due: '2026-12-29', late_days: 0, urgent: 0,
  assigned_to_me: 0, since: '', route: '/pm/work-orders/PM-1', ...o,
})
const make = (items: DayTask[], o: Partial<MyDay> = {}): MyDay => ({
  date: '2026-12-29', items, total: items.length, late: items.filter((i) => i.late_days).length, urgent: 0,
  truncated: 0, needs_department: 0,
  groups: [...new Set(items.map((i) => i.group))].map((key) => ({ key, label: key === 'pm' ? 'Bảo trì' : 'Sự cố', count: items.filter((i) => i.group === key).length })), ...o,
})
const render = () => mount(TodayBoard, { global: { stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } } })

describe('TodayBoard', () => {
  beforeEach(() => { day.value = null; error.value = null; refetch.mockClear() })

  it('tiêu đề nói số việc và số việc trễ, bấm vào mở đúng phiếu', () => {
    day.value = make([task({ late_days: 3 }), task({ name: 'PM-2' })])
    const w = render()
    expect(w.get('h1').text()).toBe('2 việc đang chờ, 1 việc đã trễ hạn')
    expect(w.text()).toContain('Trễ 3 ngày')
    expect(w.text()).toContain('Hạn hôm nay')
    expect(w.get('li a').attributes('href')).toBe('/pm/work-orders/PM-1')
  })
  it('tải lại thì báo đang cập nhật, xong thì ghi giờ cập nhật', async () => {
    day.value = make([task({})])
    isFetching.value = true
    const w = render()
    expect(w.get('[role=status]').text()).toContain('Đang cập nhật')
    isFetching.value = false
    dataUpdatedAt.value = new Date(2026, 11, 30, 15, 4, 5).getTime()
    await w.vm.$nextTick()
    expect(w.get('[role=status]').text()).toContain('Cập nhật lúc 15:04:05')
  })
  it('lọc theo loại việc, bấm lần nữa để bỏ lọc', async () => {
    day.value = make([task({}), task({ doctype: 'Incident Report', name: 'IR-1', group: 'incident', action: 'Tiếp nhận báo hỏng' })])
    const w = render()
    const chip = w.findAll('button').find((b) => b.text().startsWith('Sự cố'))!
    await chip.trigger('click')
    expect(w.findAll('li')).toHaveLength(1)
    expect(w.get('li').text()).toContain('Tiếp nhận báo hỏng')
    await chip.trigger('click')
    expect(w.findAll('li')).toHaveLength(2)
  })
  it('hết việc, chưa gắn khoa và lỗi tải là ba tình trạng khác nhau', async () => {
    day.value = make([])
    expect(render().get('h1').text()).toBe('Không còn việc nào đang chờ')
    day.value = make([], { needs_department: 1 })
    expect(render().text()).toContain('gắn khoa cho tài khoản này')
    day.value = null
    error.value = new Error('x')
    const w = render()
    await w.get('[role=alert] button').trigger('click')
    expect(refetch).toHaveBeenCalledOnce()
  })
})
