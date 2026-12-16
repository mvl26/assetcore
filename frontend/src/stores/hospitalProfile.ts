// Copyright (c) 2026, AssetCore Team
// Store — «Hồ sơ bệnh viện» (docs/imm-00/06 §P1-HP). Giữ `lastApiError` cho useNotify.

import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as api from '@/api/hospitalProfile'
import { ApiError, toApiError } from '@/api/errors'
import type { HospitalProfile, HospitalProfilePayload } from '@/types/hospitalProfile'

export const useHospitalProfileStore = defineStore('hospitalProfile', () => {
  const profile = ref<HospitalProfile | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const lastApiError = ref<ApiError | null>(null)

  async function fetch(): Promise<void> {
    loading.value = true; error.value = null
    try { profile.value = await api.getHospitalProfile() }
    catch (e: unknown) { error.value = e instanceof Error ? e.message : String(e) }
    finally { loading.value = false }
  }

  async function save(payload: HospitalProfilePayload): Promise<HospitalProfile | null> {
    saving.value = true; lastApiError.value = null
    try {
      profile.value = await api.updateHospitalProfile(payload)
      return profile.value
    } catch (e: unknown) {
      lastApiError.value = toApiError(e)
      return null
    } finally { saving.value = false }
  }

  return { profile, loading, saving, error, lastApiError, fetch, save }
})
