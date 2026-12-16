// Copyright (c) 2026, AssetCore Team
// C5 — clear() sau khi lưu phải huỷ lần ghi nháp đang chờ: rời trang ngay (unmount) không
// được ghi lại bản nháp vừa xoá (lỗi: mở «Thêm thiết bị» lần sau form còn dữ liệu cũ).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { defineComponent, h, ref, nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import { useFormDraft } from '@/composables/useFormDraft'

const KEY = 'assetcore.draft.t-draft.v1'

function host() {
  const form = ref({ name: '' })
  let api!: ReturnType<typeof useFormDraft>
  const C = defineComponent({
    setup() { api = useFormDraft('t-draft', form); return () => h('div') },
  })
  const w = mount(C)
  return { w, form, api: () => api }
}

describe('useFormDraft', () => {
  beforeEach(() => { localStorage.clear(); vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it('ghi nháp (debounce) và khôi phục khi mở lại', async () => {
    const a = host()
    a.form.value.name = 'Máy thở'
    await nextTick(); vi.advanceTimersByTime(500)
    expect(localStorage.getItem(KEY)).toContain('Máy thở')
    a.w.unmount()
    const b = host()
    expect(b.form.value.name).toBe('Máy thở')
  })

  it('clear() rồi unmount ngay ⇒ KHÔNG ghi lại nháp; mở lại form trống', async () => {
    const a = host()
    a.form.value.name = 'Máy thở'
    await nextTick() // còn lần ghi đang chờ (chưa qua debounce)
    a.api().clear()
    a.w.unmount()
    expect(localStorage.getItem(KEY)).toBeNull()
    const b = host()
    expect(b.form.value.name).toBe('')
  })
})
