import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'

const route = reactive({ path: '/assets' })
const push = vi.fn()
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push }) }))

import { MAIN_ID, homeRefresh, useGoHome } from '@/composables/useGoHome'

describe('useGoHome', () => {
  let main: HTMLElement
  beforeEach(() => {
    push.mockClear()
    main = document.createElement('main')
    main.id = MAIN_ID
    document.body.appendChild(main)
    main.scrollTop = 500
  })
  afterEach(() => main.remove())

  it('ở trang khác thì chuyển về trang chủ', () => {
    route.path = '/assets'
    useGoHome().goHome()
    expect(push).toHaveBeenCalledWith('/dashboard')
  })

  it('đang ở trang chủ và đã cuộn xuống thì về đầu trang và tải lại', () => {
    route.path = '/dashboard'
    const before = homeRefresh.value
    useGoHome().goHome()
    expect(homeRefresh.value).toBe(before + 1)
    expect(main.scrollTop).toBe(0)
  })
})
