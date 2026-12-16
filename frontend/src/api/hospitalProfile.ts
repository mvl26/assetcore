// Copyright (c) 2026, AssetCore Team
// API — «Hồ sơ bệnh viện» (BE `assetcore/api/imm00.py` HP-01/HP-02, docs/imm-00/05 §P1-HP).

import { frappeGet, frappePost } from './helpers'
import type { HospitalProfile, HospitalProfilePayload } from '@/types/hospitalProfile'

const BASE = '/api/method/assetcore.api.imm00'

/** HP-01 — hồ sơ + bảng con + lựa chọn Select + `can_edit`. */
export function getHospitalProfile(): Promise<HospitalProfile> {
  return frappeGet(`${BASE}.get_hospital_profile`)
}

/** HP-02 — lưu hồ sơ (`modified` lệch ⇒ BIZ-CONFLICT). */
export function updateHospitalProfile(payload: HospitalProfilePayload): Promise<HospitalProfile> {
  return frappePost(`${BASE}.update_hospital_profile`, { payload: JSON.stringify(payload) })
}
