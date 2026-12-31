import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import RepairStepper from '../RepairStepper.vue'

const states = (props: { status: string; partsHoldHours?: number }) =>
  mount(RepairStepper, { props }).findAll('li').map((li) => li.attributes('data-state'))

describe('RepairStepper', () => {
  it('bước đã qua, bước đang đứng, bước chưa tới', () => {
    expect(states({ status: 'In Repair', partsHoldHours: 5 })).toEqual(['done', 'done', 'done', 'done', 'current', 'todo', 'todo'])
  })
  it('không từng chờ vật tư ⇒ nói rõ, không đánh dấu đã qua', () => {
    const w = mount(RepairStepper, { props: { status: 'In Repair' } })
    expect(w.findAll('li')[3].text()).toContain('Không phải chờ')
    expect(w.find('[aria-current="step"]').text()).toContain('Đang sửa chữa')
  })
  it('phiếu dừng ⇒ một bước duy nhất, không vẽ tiếp đường đi', () => {
    expect(states({ status: 'Cancelled' })).toEqual(['stopped'])
  })
  it('hoàn thành ⇒ không còn bước đang chờ', () => {
    expect(states({ status: 'Completed', partsHoldHours: 1 })).toEqual(Array(7).fill('done'))
  })
})
