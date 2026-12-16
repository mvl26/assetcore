// P1-E5 — ô «Chủng loại định mức» trên form đề xuất nhu cầu.
// Luật BE (resolve_equipment_type): model → danh mục; cả hai chưa gán ⇒ người lập phải chọn
// (IMM01-EQUIPMENT-TYPE-REQUIRED). Ô chỉ hiện khi đối chiếu trả equipment_type rỗng; giá trị
// chọn đi vào tham số đối chiếu và payload tạo phiếu.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { reactive, defineComponent, h } from 'vue'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'

enableAutoUnmount(afterEach)

const store = reactive({
  error: null as string | null,
  typeOptions: [{ name: 'ET-1', type_code: 'MAY-THO', type_name: 'Máy thở', is_active: 1 }],
  ensureTypeOptions: vi.fn(),
  create: vi.fn(),
  clearError: vi.fn(),
})
vi.mock('@/stores/imm01', () => ({ useImm01Store: () => store }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('@/api/helpers', () => ({ frappeGet: vi.fn() }))
vi.mock('@/api/user', () => ({ getAcUserBrief: vi.fn() }))

const panelProps: Array<Record<string, unknown>> = []
let panelResult: Record<string, unknown> | null = { equipment_type: null }
const PanelStub = defineComponent({
  name: 'NeedsNormPanel',
  props: { params: { type: Object, default: null } },
  emits: ['evaluated'],
  watch: {
    params: {
      immediate: true,
      handler(this: { $emit: (e: string, v: unknown) => void }, p: Record<string, unknown>) {
        panelProps.push(p)
        this.$emit('evaluated', panelResult)
      },
    },
  },
  render: () => h('div'),
})

import NeedsRequestCreateView from '@/views/needs/NeedsRequestCreateView.vue'

function mountView() {
  return mount(NeedsRequestCreateView, {
    global: { stubs: { NeedsNormPanel: PanelStub, SmartSelect: true, PageHeader: true } },
  })
}

async function pickCategory(w: ReturnType<typeof mountView>) {
  const cat = w.findAllComponents({ name: 'SmartSelect' })
    .find(c => c.props('doctype') === 'AC Asset Category')!
  cat.vm.$emit('update:modelValue', 'CAT-1')
  await flushPromises()
}

describe('NeedsRequestCreateView — chủng loại định mức', () => {
  beforeEach(() => {
    panelProps.length = 0
    panelResult = { equipment_type: null }
    store.ensureTypeOptions.mockReset()
  })

  it('danh mục chưa gán chủng loại ⇒ hiện ô chọn; chọn ⇒ đi vào tham số đối chiếu', async () => {
    const w = mountView()
    expect(w.find('[data-testid="nr-equipment-type"]').exists()).toBe(false)
    await pickCategory(w)
    const sel = w.find('[data-testid="nr-equipment-type"]')
    expect(sel.exists()).toBe(true)
    expect(store.ensureTypeOptions).toHaveBeenCalled()
    expect(sel.text()).toContain('MAY-THO — Máy thở')
    await sel.setValue('ET-1')
    await flushPromises()
    expect(panelProps.at(-1)).toMatchObject({ device_category: 'CAT-1', equipment_type: 'ET-1' })
    expect(w.find('[data-testid="nr-equipment-type"]').exists()).toBe(true)
  })

  it('danh mục đã có chủng loại ⇒ không hiện ô chọn', async () => {
    panelResult = { equipment_type: 'ET-9' }
    const w = mountView()
    await pickCategory(w)
    expect(w.find('[data-testid="nr-equipment-type"]').exists()).toBe(false)
  })
})
