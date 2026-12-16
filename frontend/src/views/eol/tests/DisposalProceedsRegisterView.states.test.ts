// TDD (FE) — P1-E4 #20 RP-E4-01: sổ theo dõi tiền thu thanh lý.
//
// Khoá: gọi BE với khoảng ngày; 4 trạng thái loading / lỗi (thử lại) / rỗng / bảng + dòng tổng;
// số tổng lấy từ BE (FE không tự cộng); dòng drill về hồ sơ.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ref } from 'vue'

const lastError = ref<{ message: string } | null>(null)
vi.mock('@/composables/useApi', () => ({
  useApi: () => ({
    run: async (fn: () => Promise<unknown>) => {
      try { return await fn() } catch (e) { lastError.value = e as { message: string }; return null }
    },
    loading: ref(false),
    lastError,
  }),
}))

const getDisposalProceedsRegister = vi.fn()
vi.mock('@/api/imm14', () => ({
  getDisposalProceedsRegister: (...a: unknown[]) => getDisposalProceedsRegister(...a),
}))

import DisposalProceedsRegisterView from '@/views/eol/DisposalProceedsRegisterView.vue'

const YEAR = new Date().getFullYear()

function mountView() {
  return mount(DisposalProceedsRegisterView, {
    global: { stubs: { PageHeader: true, RouterLink: { template: '<a><slot /></a>' }, DateInput: true } },
  })
}

beforeEach(() => {
  lastError.value = null
  getDisposalProceedsRegister.mockReset()
})

describe('DisposalProceedsRegisterView', () => {
  it('a) đang tải ⇒ khung chờ', async () => {
    getDisposalProceedsRegister.mockReturnValue(new Promise(() => {}))
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="proceeds-loading"]').exists()).toBe(true)
    expect(getDisposalProceedsRegister).toHaveBeenCalledWith(`${YEAR}-01-01`, `${YEAR}-12-31`)
  })

  it('b) lỗi ⇒ thông báo + thử lại gọi lại BE', async () => {
    getDisposalProceedsRegister.mockRejectedValueOnce({ message: 'Bạn không có quyền xem sổ.' })
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="proceeds-error"]').text()).toContain('không có quyền')
    getDisposalProceedsRegister.mockResolvedValueOnce({ items: [], total_proceeds: 0, total_cost: 0, net: 0 })
    await w.find('[data-testid="proceeds-error"] button').trigger('click')
    await flushPromises()
    expect(getDisposalProceedsRegister).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="proceeds-empty"]').exists()).toBe(true)
  })

  it('c) rỗng ⇒ thông báo không có hồ sơ', async () => {
    getDisposalProceedsRegister.mockResolvedValue({ items: [], total_proceeds: 0, total_cost: 0, net: 0 })
    const w = mountView()
    await flushPromises()
    expect(w.find('[data-testid="proceeds-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="proceeds-table"]').exists()).toBe(false)
  })

  it('d) có dòng ⇒ bảng + tổng từ BE (FE không tự cộng)', async () => {
    getDisposalProceedsRegister.mockResolvedValue({
      items: [{
        name: 'DECOM-1', asset: 'AC-1', asset_name_snapshot: 'Máy X quang', disposal_type: 'Bán',
        execution_done_date: `${YEAR}-03-02`, proceeds_amount: 12_000_000, disposal_cost: 2_000_000,
        proceeds_handling: 'Nộp NSNN', buyer: 'Công ty A', workflow_state: 'Written Off',
      }],
      total_proceeds: 12_000_000, total_cost: 2_000_000, net: 9_999_999,
    })
    const w = mountView()
    await flushPromises()
    const table = w.find('[data-testid="proceeds-table"]')
    expect(table.text()).toContain('Máy X quang')
    expect(table.text()).toContain('Công ty A')
    expect(table.text()).toContain('Nộp NSNN')
    expect(w.find('[data-testid="proceeds-net"]').text()).toContain('9.999.999')
  })
})
