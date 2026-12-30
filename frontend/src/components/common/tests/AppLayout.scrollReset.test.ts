// Vùng cuộn <main> dùng chung giữa các trang: đổi trang phải bắt đầu từ đầu trang.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, reactive } from 'vue'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const route = reactive({ meta: {}, path: '/assets', params: {}, query: {} })
vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({ push: vi.fn(), getRoutes: () => [] }),
}))
vi.mock('@/composables/useCommandRegistry', async () => {
  const { ref } = await import('vue')
  return { useCommandRegistry: () => ({ registry: ref([]) }) }
})

import AppLayout from '@/components/common/AppLayout.vue'

describe('AppLayout: vị trí cuộn', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('đổi trang thì vùng nội dung về đầu', async () => {
    const stub = { template: '<div />' }
    const wrapper = mount(AppLayout, {
      attachTo: document.body,
      global: { stubs: { AppSidebar: stub, AppTopBar: stub, CommandPalette: stub, OfflineReportsBar: stub, WorkQueue: stub } },
    })
    const main = wrapper.get('main').element
    main.scrollTop = 500
    route.path = '/dashboard'
    await nextTick()
    expect(main.scrollTop).toBe(0)
    wrapper.unmount()
  })
})
