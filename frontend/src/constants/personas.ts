// Copyright (c) 2026, AssetCore Team
//
// Persona catalog + RBAC inference — Single Source of Truth:
//   docs/architecture/FE_Persona_Navigation.md
//
// QUAN TRỌNG (production-safe): persona KHÔNG phải security boundary. Nó chỉ
// LỌC nav hiển thị ở sidebar. Mọi action vẫn gate bằng DocPerm (BE) +
// useCapabilities (FE). Đổi persona là client preference, không sinh audit.
//
// RANH GIỚI (Phase 1.4 — §7.quinquies): "persona" là khái niệm FE-ONLY. BE chỉ
// biết Role Profile + Role Permission (chuẩn Frappe). Mapping persona → tên Role
// Profile sống Ở ĐÂY (trường `roleProfile`); khi admin gán "theo persona", FE
// dịch persona → roleProfile rồi gọi API thuần `assign_role_profile(user, roleProfile)`.
// BE KHÔNG trả "persona" — `list_role_profiles` chỉ trả Role Profile thuần.
//
// Nguồn inference là `roles` (frappe.get_roles) — danh sách role THẬT đầy đủ
// trả bởi api/layout.get_user_context. `imm_roles` (prefix "IMM ") hiện rỗng
// với role hiện tại nên chỉ gộp thêm cho khớp chữ ký, không phải nguồn chính.

import { FRAPPE_ADMIN_ROLES } from './roles'

/** moduleId hợp lệ — phải khớp key trong MODULE_NAV (AppSidebar.vue). */
export type ModuleId =
  | 'master' | 'system' | 'vendor'
  | 'imm01' | 'imm02' | 'imm03' | 'imm04' | 'imm05' | 'imm06'
  | 'imm08' | 'imm09' | 'imm10' | 'imm11' | 'imm12' | 'imm13' | 'imm14'
  | 'imm15' | 'imm16'

export type PersonaCode =
  | 'admin' | 'opsmgr' | 'workshop' | 'tech'
  | 'clinical' | 'doc' | 'store' | 'qa'
  | 'inspector' | 'accountant' | 'stocktaker' | 'disposal' | 'radiation' | 'vendor'

export interface Persona {
  /** Mã persona — khớp prototype docs/fe/index.html + localStorage 'ac_persona'. */
  code: PersonaCode
  /** Nhãn tiếng Việt hiển thị cho user (không leak mã hệ thống). */
  label: string
  /** Màu avatar (hex) — khớp prototype. */
  color: string
  /** User có ≥1 role trong set này → persona khả dụng. Tên role THẬT (fixtures/role.json). */
  inferenceRoles: readonly string[]
  /** moduleId sidebar hiển thị cho persona này (tra MODULE_NAV để build nav). */
  modules: readonly ModuleId[]
  /** Thứ hạng — chọn default + fallback (rank cao nhất hợp lệ). */
  rank: number
  /**
   * Tên Role Profile (Frappe core) tương ứng persona này — khớp CHÍNH XÁC tên BE
   * seed (assetcore/setup/role_profile_catalog.py ROLE_PROFILE_CATALOG). FE map
   * persona → roleProfile rồi gọi `assign_role_profile`. §7.quinquies.3.
   */
  roleProfile: string
  /**
   * Vai trò chuyên trách: role được gán thẳng cho từng người, KHÔNG có Role Profile
   * (quyết định D3, assetcore/setup/role_profile_catalog.py) nên roleProfile = ''.
   * - 'extra': cộng thêm vào vai trò chính (kế toán tài sản, an toàn bức xạ).
   * - 'alone': role này đã nằm sẵn trong Role Profile khác ⇒ chỉ thành vai trò riêng
   *   khi người dùng không có vai trò chính nào (vd người của tổ kiểm kê).
   */
  specialist?: 'extra' | 'alone'
}

/**
 * Role bypass — thấy mọi persona. Frappe-native + AssetCore super admin.
 * Re-export SSoT FRAPPE_ADMIN_ROLES (constants/roles.ts) — CÙNG nguồn với
 * route-guard (router/index.ts) + button-gate (auth.can) → nav/route/affordance
 * admin-bypass nhất quán, không drift literal mảng role ở nhiều nơi.
 */
export const SUPERUSER_ROLES: readonly string[] = FRAPPE_ADMIN_ROLES

// ─── 8 vai trò chính + 6 vai trò chuyên trách (Core Doc §2) ────────────────────────────────────────────────
export const PERSONAS: readonly Persona[] = [
  {
    code: 'admin',
    label: 'Quản trị viên IT',
    color: '#0F172A',
    inferenceRoles: ['AssetCore Super Admin', 'System Manager', 'Administrator'],
    modules: [
      'system', 'master',
      'imm01', 'imm02', 'imm03', 'imm04', 'imm05', 'imm06',
      'imm08', 'imm09', 'imm10', 'imm11', 'imm12', 'imm13', 'imm14', 'imm15', 'imm16',
    ],
    rank: 100,
    roleProfile: 'Quản trị viên IT',
  },
  {
    code: 'opsmgr',
    label: 'Trưởng phòng VT-TTBYT',
    color: '#0E6FFF',
    inferenceRoles: [
      'Commissioning Manager', 'Needs Manager', 'Procurement Manager', 'Spec Manager',
    ],
    // CR-TRF-AUTHZ (2026-07-15): +imm13 (Điều chuyển) — BE gate transfer theo
    // Commissioning (DocPerm + commissioning.submit/write), persona này là owner.
    // P1-E8 (#23): +imm10 (Thu hồi) — chủ trì đối chiếu/đóng thông báo thu hồi.
    modules: ['master', 'imm01', 'imm02', 'imm03', 'imm04', 'imm10', 'imm13', 'imm14', 'system'],
    rank: 70,
    roleProfile: 'Trưởng phòng VT-TTBYT',
  },
  {
    code: 'workshop',
    label: 'Trưởng xưởng kỹ thuật',
    color: '#0891B2',
    inferenceRoles: [
      'PM Manager', 'Repair Manager', 'Calibration Manager', 'Corrective Manager',
    ],
    modules: ['imm08', 'imm09', 'imm10', 'imm11', 'imm12', 'master', 'imm15'],
    rank: 60,
    roleProfile: 'Trưởng xưởng kỹ thuật',
  },
  {
    code: 'qa',
    label: 'Cán bộ đảm bảo chất lượng / Kiểm toán',
    color: '#DC2626',
    inferenceRoles: ['Compliance Manager', 'Compliance User', 'AssetCore Auditor'],
    modules: ['imm10', 'imm14', 'imm16', 'system'],
    rank: 50,
    roleProfile: 'Cán bộ QA / Kiểm toán',
  },
  {
    code: 'tech',
    label: 'Kỹ thuật viên',
    color: '#16A34A',
    inferenceRoles: [
      'PM User', 'Repair User', 'Calibration User', 'Corrective User',
    ],
    modules: ['imm08', 'imm09', 'imm11', 'master'],
    rank: 40,
    roleProfile: 'Kỹ thuật viên',
  },
  {
    code: 'doc',
    label: 'Cán bộ hồ sơ',
    color: '#475569',
    inferenceRoles: ['Document Manager', 'Document User', 'Training Manager'],
    modules: ['imm05', 'imm06', 'master'],
    rank: 35,
    roleProfile: 'Cán bộ hồ sơ',
  },
  {
    code: 'store',
    label: 'Thủ kho phụ tùng',
    color: '#B45309',
    inferenceRoles: ['Inventory Manager', 'Inventory User'],
    // CR-TRF-AUTHZ (2026-07-15): GỠ imm13 (Điều chuyển) — Thủ kho (inventory)
    // KHÔNG có DocPerm Asset Transfer ⇒ BE 403; điều chuyển = Commissioning owner.
    modules: ['imm15'],
    rank: 35,
    roleProfile: 'Thủ kho phụ tùng',
  },
  {
    code: 'clinical',
    label: 'Trưởng khoa lâm sàng',
    color: '#7C3AED',
    inferenceRoles: ['Corrective User', 'Corrective Manager'],
    modules: ['imm12', 'imm10', 'master'],
    rank: 30,
    roleProfile: 'Trưởng khoa lâm sàng',
  },
  {
    code: 'inspector', label: 'Cán bộ kiểm định, hiệu chuẩn', color: '#0F766E',
    inferenceRoles: ['Inspection Manager', 'Inspection User'],
    modules: ['imm11', 'master'], rank: 28, roleProfile: '', specialist: 'alone',
  },
  {
    code: 'radiation', label: 'Phụ trách an toàn bức xạ', color: '#A16207',
    inferenceRoles: ['Radiation Safety Officer'],
    modules: ['imm11', 'imm14', 'master'], rank: 26, roleProfile: '', specialist: 'extra',
  },
  {
    code: 'accountant', label: 'Kế toán tài sản', color: '#1D4ED8',
    inferenceRoles: ['Asset Accountant'],
    modules: ['master', 'imm01', 'imm05', 'imm14'], rank: 24, roleProfile: '', specialist: 'extra',
  },
  {
    code: 'disposal', label: 'Hội đồng kiểm kê, thanh lý', color: '#6D28D9',
    inferenceRoles: ['Disposal Manager', 'Disposal User'],
    modules: ['imm14', 'imm05', 'master'], rank: 22, roleProfile: '', specialist: 'alone',
  },
  {
    code: 'stocktaker', label: 'Tổ kiểm kê', color: '#4D7C0F',
    inferenceRoles: ['Stocktake Manager', 'Stocktake User'],
    modules: ['imm05', 'master'], rank: 20, roleProfile: '', specialist: 'alone',
  },
  {
    code: 'vendor', label: 'Nhà cung cấp', color: '#9A3412',
    inferenceRoles: ['Vendor Engineer'],
    modules: ['vendor'], rank: 10, roleProfile: '', specialist: 'alone',
  },
] as const

const PERSONA_BY_CODE: Record<string, Persona> = Object.fromEntries(
  PERSONAS.map((p) => [p.code, p]),
)

export function getPersona(code: string | null | undefined): Persona | null {
  if (!code) return null
  return PERSONA_BY_CODE[code] ?? null
}

const PERSONA_BY_ROLE_PROFILE: Record<string, Persona> = Object.fromEntries(
  PERSONAS.filter((p) => p.roleProfile).map((p) => [p.roleProfile, p]),
)

/**
 * roleProfileForPersona — §7.quinquies.3.
 * Tên Role Profile (Frappe) tương ứng persona. Code lạ → null.
 * Dùng khi admin gán "theo persona": FE dịch persona → roleProfile rồi gọi
 * `assign_role_profile(user, roleProfile)`.
 */
export function roleProfileForPersona(code: string | null | undefined): string | null {
  const persona = getPersona(code)
  return persona?.roleProfile || null
}

/**
 * personaForRoleProfile — chiều ngược: từ tên Role Profile BE trả về →
 * persona (để FE gắn nhãn persona lên option/badge). Tên lạ → null.
 */
export function personaForRoleProfile(profileName: string | null | undefined): Persona | null {
  if (!profileName) return null
  return PERSONA_BY_ROLE_PROFILE[profileName] ?? null
}

/**
 * derivePersonas — Core Doc §3.
 * Trả danh sách persona user đủ quyền, sort theo rank giảm dần.
 * - Superuser (Administrator/System Manager/AssetCore Super Admin) → cả 8.
 * - Vai trò chuyên trách: xem `specialist` trong Persona.
 * - Còn lại: persona khả dụng nếu (roles ∪ imm_roles) ∩ inferenceRoles ≠ ∅.
 * - Không role khớp → [].
 */
export function derivePersonas(
  roles: readonly string[] = [],
  immRoles: readonly string[] = [],
): Persona[] {
  const all = new Set<string>([...roles, ...immRoles])

  const isSuperuser = SUPERUSER_ROLES.some((r) => all.has(r))
  const sorted = [...PERSONAS].sort((a, b) => b.rank - a.rank)

  if (isSuperuser) return sorted.filter((p) => !p.specialist)

  const matched = sorted.filter((p) => p.inferenceRoles.some((r) => all.has(r)))
  const hasMain = matched.some((p) => !p.specialist)
  return matched.filter((p) => p.specialist !== 'alone' || !hasMain)
}

/**
 * derivePrimaryPersona — Core Doc §7.ter.
 * Persona dùng cho header sidebar (label/color) + default dashboard. KHÔNG cho
 * user đổi. available rỗng → null (shell tối thiểu).
 *
 * Thứ tự ưu tiên chọn primary:
 *   1. Role Profile khớp CHÍNH XÁC — nếu user có `role_profile_name` (Frappe core)
 *      và nó map sang 1 persona đang nằm trong `available`, dùng persona đó.
 *      Lý do: nhiều persona có thể share cùng inferenceRole (vd Corrective Manager
 *      thuộc cả `workshop` rank 60 lẫn `clinical` rank 30) → rank thuần sẽ gắn nhãn
 *      SAI persona. Role Profile là nguồn định danh chính xác của user.
 *   2. Fallback rank cao nhất — khi không có role profile / không khớp.
 */
export function derivePrimaryPersona(
  available: readonly Persona[],
  roleProfileName?: string | null,
): Persona | null {
  if (available.length === 0) return null
  if (roleProfileName) {
    const byProfile = PERSONA_BY_ROLE_PROFILE[roleProfileName]
    if (byProfile && available.some((p) => p.code === byProfile.code)) {
      return byProfile
    }
  }
  return [...available].sort((a, b) => b.rank - a.rank)[0] ?? null
}

/**
 * @deprecated Phase 1.2 — gỡ persona switcher. Không còn "persona đang chọn".
 * Giữ tạm cho test legacy; consumer dùng derivePrimaryPersona.
 * Chọn persona hiện tại hợp lệ từ giá trị persisted.
 * - persisted hợp lệ (nằm trong available) → giữ.
 * - không hợp lệ / null → fallback persona rank cao nhất; null nếu available rỗng.
 */
export function resolveCurrentPersona(
  persisted: string | null | undefined,
  available: readonly Persona[],
): Persona | null {
  if (available.length === 0) return null
  const match = available.find((p) => p.code === persisted)
  if (match) return match
  // available đã sort rank desc trong derivePersonas → phần tử đầu là cao nhất.
  return [...available].sort((a, b) => b.rank - a.rank)[0] ?? null
}
