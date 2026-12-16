// Copyright (c) 2026, AssetCore Team
// Kiểu — màn «Hồ sơ bệnh viện» (BE `assetcore/api/imm00.py` HP-01/HP-02, docs/imm-00/05 §P1-HP).

/** Một dòng bảng con — cột theo `EDITABLE_TABLES` của BE; `name` có ⇒ dòng cũ. */
export type ProfileTableRow = Record<string, string | number | null | undefined> & { name?: string }

export type ProfileTableKey =
  | 'holidays' | 'report_deadlines' | 'disposal_authority_rules' | 'donation_authority_rules'

export interface HospitalProfileValues {
  ownership_type?: string | null
  public_asset_rules_apply?: number
  governing_body?: string | null
  accounting_regime?: string | null
  company?: string | null
  norm_check_enabled?: number
  wear_posting_frequency?: string | null
  pause_wear_when_out_of_service?: number
  erpnext_posting_enabled?: number
  governing_level?: string | null
  autonomy_level?: string | null
  default_proceeds_handling?: string | null
}

/** HP-01 `get_hospital_profile`. */
export interface HospitalProfile {
  values: HospitalProfileValues
  tables: Partial<Record<ProfileTableKey, ProfileTableRow[]>>
  /** Select options đọc từ DocType (khoá `field` hoặc `table.column`). */
  options: Record<string, string[]>
  is_complete: boolean
  missing: string[]
  can_edit: boolean
  modified: string | null
}

/** HP-02 `update_hospital_profile` payload. */
export interface HospitalProfilePayload {
  values: HospitalProfileValues
  tables: Partial<Record<ProfileTableKey, ProfileTableRow[]>>
  modified: string | null
}
