// Copyright (c) 2026, AssetCore Team — IMM-10 Thu hồi thiết bị store (P1-E8)
import { ref } from 'vue'
import { defineStore } from 'pinia'
import {
  listRecallNotices,
  getRecallNotice,
  createRecallNotice,
  updateRecallNotice,
  runRecallMatch,
  transitionRecallNotice,
  listRecallActions,
  addRecallAction,
  updateRecallAction,
  blockRecallAction,
  importRecallSerials,
} from '@/api/imm10'
import type {
  RecallAction,
  RecallActionFilters,
  RecallActionPatch,
  RecallMatchResult,
  RecallNoticeDetail,
  RecallNoticeFilters,
  RecallNoticeInput,
  RecallNoticeListItem,
  RecallTransitionKey,
} from '@/api/imm10'
import { ApiError, toApiError } from '@/api/errors'

export const useRecallStore = defineStore('imm10-recall', () => {
  const items = ref<RecallNoticeListItem[]>([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  const current = ref<RecallNoticeDetail | null>(null)
  const detailLoading = ref(false)
  const detailError = ref<string | null>(null)
  /** Lỗi nạp chi tiết GỐC (không bị lỗi thao tác sau ghi đè) — nguồn cho `useDetailAccess`. */
  const detailApiError = ref<ApiError | null>(null)

  const actions = ref<RecallAction[]>([])
  const actionsTotal = ref(0)
  const actionsLoading = ref(false)
  const actionsError = ref<string | null>(null)

  function _capture(e: unknown, target: typeof error): ApiError {
    const err = toApiError(e)
    lastApiError.value = err
    target.value = err.message
    return err
  }

  async function fetchList(filters: RecallNoticeFilters = {}, p = 1, size = 20): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const res = await listRecallNotices(filters, p, size)
      items.value = res.items ?? []
      total.value = res.pagination?.total ?? 0
    } catch (e: unknown) {
      items.value = []
      total.value = 0
      _capture(e, error)
    } finally {
      loading.value = false
    }
  }

  async function fetchDetail(name: string): Promise<void> {
    detailLoading.value = true
    detailError.value = null
    detailApiError.value = null
    try {
      current.value = await getRecallNotice(name)
    } catch (e: unknown) {
      current.value = null
      detailApiError.value = _capture(e, detailError)
    } finally {
      detailLoading.value = false
    }
  }

  /** Tạo/sửa ném lỗi lại cho view (hiển thị cạnh form). */
  async function create(data: RecallNoticeInput): Promise<RecallNoticeDetail> {
    const res = await createRecallNotice(data)
    current.value = res
    return res
  }

  async function save(name: string, data: RecallNoticeInput): Promise<RecallNoticeDetail> {
    const res = await updateRecallNotice(name, data)
    current.value = res
    return res
  }

  async function match(name: string): Promise<RecallMatchResult> {
    const res = await runRecallMatch(name)
    await fetchDetail(name)
    return res
  }

  async function importSerials(name: string, fileUrl: string) {
    const res = await importRecallSerials(name, fileUrl)
    await fetchDetail(name)
    return res
  }

  async function transition(name: string, action: RecallTransitionKey,
    data: RecallNoticeInput = {}): Promise<RecallNoticeDetail> {
    const res = await transitionRecallNotice(name, action, data)
    current.value = res
    return res
  }

  async function fetchActions(filters: RecallActionFilters = {}, p = 1, size = 50): Promise<void> {
    actionsLoading.value = true
    actionsError.value = null
    try {
      const res = await listRecallActions(filters, p, size)
      actions.value = res.items ?? []
      actionsTotal.value = res.pagination?.total ?? 0
    } catch (e: unknown) {
      actions.value = []
      actionsTotal.value = 0
      _capture(e, actionsError)
    } finally {
      actionsLoading.value = false
    }
  }

  function _replaceRow(row: RecallAction): void {
    actions.value = actions.value.map(r => (r.name === row.name ? { ...r, ...row } : r))
    if (current.value) {
      current.value.actions = current.value.actions.map(r => (r.name === row.name ? { ...r, ...row } : r))
    }
  }

  async function addAction(notice: string, asset: string): Promise<RecallAction> {
    const row = await addRecallAction(notice, asset)
    await fetchDetail(notice)
    return row
  }

  async function updateAction(name: string, patch: RecallActionPatch): Promise<RecallAction> {
    const row = await updateRecallAction(name, patch)
    _replaceRow(row)
    return row
  }

  async function blockAction(name: string, reason: string): Promise<RecallAction> {
    const row = await blockRecallAction(name, reason)
    _replaceRow(row)
    return row
  }

  return {
    items, total, loading, error, lastApiError,
    current, detailLoading, detailError, detailApiError,
    actions, actionsTotal, actionsLoading, actionsError,
    fetchList, fetchDetail, create, save, match, importSerials, transition,
    fetchActions, addAction, updateAction, blockAction,
  }
})
