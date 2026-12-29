// Copyright (c) 2026, AssetCore Team
//
// Sidebar navigation catalog + group builder.
// Single Source of Truth: docs/architecture/FE_Persona_Navigation.md §2.1 + §6.
//
// Mental model:
//   persona.modules (ordered) ──tra──> MODULE_NAV ──render──> grouped sidebar nav
//   Mỗi NavItem lọc bằng CAPABILITY (item.cap → useCapabilities().can(...)).
//   KHÔNG dùng role-name / ROLES_* empty-stub (LL-FE-12/22). Group rỗng → ẩn.
//
// Capability strings khớp EXACT services/shared/rbac.py::CAPABILITY_MAP:
//   <domain>.<ptype> với ptype ∈ {read,write,create,delete,submit,cancel}
//   domain ∈ {data,needs,spec,procurement,commissioning,document,training,
//             pm,repair,calibration,corrective,inventory,compliance}
//   special: pm.reschedule, incident.acknowledge, incident.close, cal.send_lab,
//            doc.approve, capa.close, data.admin, audit.read

import type { Persona } from './personas'

/** Capability predicate — `useCapabilities().can`. */
export type CanFn = (cap: string | readonly string[]) => boolean

// §7.septies.3 — OR-cap "finance" cho mục Khấu hao (Asset Finance Hub).
// PHẢI khớp `FINANCE_READ_CAPS` trong router/index.ts (sidebar-ẩn = route-chặn).
// `data.read` lộ cho mọi user (AssetCore System User read IMM Device Model) → doc/
// training thấy khấu hao. Gate bằng OR-cap chỉ chủ sở hữu tài sản/tài chính có.
export const FINANCE_READ_CAPS = [
  'data.write', 'needs.read', 'procurement.read', 'pm.read', 'calibration.read',
] as const

export interface NavItem {
  label: string
  path: string
  icon: string
  /**
   * Capability cần để thấy item. Bỏ trống = mở cho mọi user đã xác thực
   * (dashboard, QR-scan, list read-level mặc định mở). String[] = OR.
   */
  cap?: string | readonly string[]
}

export interface ModuleNav {
  code: string
  title: string
  /** Nhãn ngắn trên thanh ngang; tên đầy đủ vẫn hiện trong bảng chọn. */
  tab?: string
  icon: string
  items: NavItem[]
}

/** Một nhóm sidebar đã render (sau filter) — module-scoped. */
export interface SidebarGroup {
  code: string
  title: string
  tab?: string
  icon: string
  items: NavItem[]
}

// ─── Module catalog ─────────────────────────────────────────────────────────
// Mỗi entry = một group sidebar (module hoặc cross-cutting master/system).
export const MODULE_NAV: Record<string, ModuleNav> = {
  imm01: {
    code: 'IMM-01', title: 'Nhu cầu & Dự toán', tab: 'Nhu cầu', icon: 'inbox',
    items: [
      { label: 'Đề xuất nhu cầu',  path: '/needs-requests',    icon: 'inbox', cap: 'needs.read' },
      { label: 'Kế hoạch mua sắm', path: '/procurement-plans', icon: 'list',  cap: 'needs.read' },
      { label: 'Ngân sách thiết bị', path: '/annual-budget',    icon: 'chart', cap: 'budget.read' },
      { label: 'Kế hoạch thay máy', path: '/replacement-plan',  icon: 'trending', cap: 'needs.read' },
      // P1-E5 — tiêu chuẩn định mức TT 10/2026/TT-BYT
      { label: 'Định mức thiết bị', path: '/equipment-norms',   icon: 'list',  cap: 'norm.read' },
      { label: 'Chủng loại định mức', path: '/equipment-types', icon: 'list',  cap: 'norm.read' },
    ],
  },
  imm02: {
    code: 'IMM-02', title: 'Thông số kỹ thuật', icon: 'template',
    items: [
      { label: 'Hồ sơ kỹ thuật', path: '/tech-specs', icon: 'template', cap: 'spec.read' },
    ],
  },
  imm03: {
    code: 'IMM-03', title: 'Đánh giá NCC & Mua sắm', tab: 'Mua sắm', icon: 'chart',
    items: [
      { label: 'Hồ sơ Nhà cung cấp',      path: '/vendor-profiles',       icon: 'building', cap: 'procurement.read' },
      { label: 'Đánh giá Nhà cung cấp',   path: '/vendor-evaluations',    icon: 'chart',    cap: 'procurement.read' },
      { label: 'Danh mục NCC được duyệt', path: '/approved-vendors',      icon: 'shield',   cap: 'procurement.read' },
      { label: 'Quyết định mua sắm',      path: '/procurement-decisions', icon: 'contract', cap: 'procurement.read' },
      { label: 'Hỏi giá nhà cung cấp',    path: '/quotations',            icon: 'inbox',    cap: 'quotation.read' },
      { label: 'Đơn hàng mua',            path: '/purchases',             icon: 'cart',     cap: 'procurement.read' },
      // P1-E6b — thiết bị đặt, mượn, thuê của bên thứ ba
      { label: 'Hợp đồng đặt, mượn thiết bị', path: '/procurement/placed-agreements', icon: 'contract', cap: 'procurement.read' },
      { label: 'Thiết bị đặt, mượn đang dùng', path: '/procurement/placed-equipment-report', icon: 'list', cap: 'procurement.read' },
      { label: 'Phân nhóm TT 57 theo gói thầu', path: '/procurement/tt57-grouping-report', icon: 'chart', cap: 'procurement.read' },
    ],
  },
  imm04: {
    code: 'IMM-04', title: 'Lắp đặt & Nghiệm thu', tab: 'Lắp đặt', icon: 'clipboard',
    items: [
      { label: 'Tiếp nhận thiết bị', path: '/commissioning', icon: 'clipboard', cap: 'commissioning.read' },
      // P1-E7 — đề nghị tài trợ, viện trợ, tặng cho (docs/imm-04/06 §P1-E7.1)
      { label: 'Tài trợ, viện trợ', path: '/donations', icon: 'inbox', cap: 'donation.read' },
    ],
  },
  imm05: {
    code: 'IMM-05', title: 'Đăng ký & Hồ sơ', tab: 'Hồ sơ', icon: 'folder',
    items: [
      { label: 'Kho tài liệu',  path: '/documents',          icon: 'folder', cap: 'document.read' },
      { label: 'Yêu cầu hồ sơ', path: '/documents/requests', icon: 'inbox',  cap: 'doc.approve' },
      // P1-E3 — Kiểm kê thiết bị + hồ sơ tài sản bị mất + BC-15 (docs/imm-05/06 §P1-E3.1)
      { label: 'Phiên kiểm kê',          path: '/stocktakes',            icon: 'clipboard',   cap: 'stocktake.read' },
      { label: 'Hồ sơ tài sản bị mất',   path: '/asset-loss-cases',      icon: 'alert',  cap: 'stocktake.read' },
      { label: 'Kê khai tài sản công',   path: '/reports/public-assets', icon: 'chart',  cap: 'stocktake.read' },
      // P1-E1 #22 — báo cáo phân loại A–D (NĐ98, BR-05-34)
      { label: 'Danh mục theo loại A–D', path: '/reports/device-class',  icon: 'chart',  cap: 'asset.read' },
      { label: 'Công khai tài sản công', path: '/reports/public-asset-disclosure', icon: 'chart', cap: 'stocktake.read' },
    ],
  },
  imm06: {
    code: 'IMM-06', title: 'Đào tạo người dùng', tab: 'Đào tạo', icon: 'users',
    items: [
      { label: 'Tổng quan đào tạo',    path: '/imm06/dashboard',    icon: 'chart',    cap: 'training.read' },
      { label: 'Chương trình đào tạo', path: '/imm06/programs',     icon: 'list',     cap: 'training.read' },
      { label: 'Buổi đào tạo',         path: '/imm06/sessions',     icon: 'calendar', cap: 'training.read' },
      { label: 'Năng lực',             path: '/imm06/competencies', icon: 'shield',   cap: 'training.read' },
    ],
  },
  imm08: {
    code: 'IMM-08', title: 'Bảo trì định kỳ', tab: 'Bảo trì', icon: 'wrench',
    items: [
      { label: 'Tổng quan bảo trì', path: '/pm/dashboard',   icon: 'chart',    cap: 'pm.read' },
      { label: 'Lệnh bảo trì',      path: '/pm/work-orders', icon: 'wrench',   cap: 'pm.read' },
      { label: 'Lịch bảo trì',      path: '/pm/calendar',    icon: 'calendar', cap: 'pm.read' },
      { label: 'Kế hoạch bảo trì',  path: '/pm/schedules',   icon: 'list',     cap: 'pm.write' },
      { label: 'Mẫu bảng kiểm',     path: '/pm/templates',   icon: 'template', cap: 'pm.write' },
      { label: 'Chấm điểm EM',      path: '/pm/em-scorings', icon: 'chart',    cap: 'pm.read' },
      { label: 'Chương trình IPM',  path: '/pm/ipm-program', icon: 'list',     cap: 'pm.read' },
    ],
  },
  imm09: {
    code: 'IMM-09', title: 'Sửa chữa', icon: 'tool',
    items: [
      { label: 'Tổng quan sửa chữa',            path: '/cm/dashboard',   icon: 'chart',    cap: 'repair.read' },
      { label: 'Lệnh sửa chữa',                 path: '/cm/work-orders', icon: 'tool',     cap: 'repair.read' },
      { label: 'Yêu cầu cập nhật firmware',     path: '/cm/firmware',    icon: 'code',     cap: 'repair.write' },
      { label: 'Thời gian sửa chữa trung bình', path: '/cm/mttr',        icon: 'trending', cap: 'repair.read' },
    ],
  },
  // P1-E8 (#23) — IMM-10 Thu hồi thiết bị: nhóm riêng (trước đây gắn nhờ vào imm16
  // "Tuân thủ" ⇒ persona Trưởng phòng VT-TTBYT không có imm16 nên không thấy menu).
  imm10: {
    code: 'IMM-10', title: 'Thu hồi thiết bị', tab: 'Thu hồi', icon: 'alert',
    items: [
      { label: 'Thông báo thu hồi',          path: '/recalls',               icon: 'alert', cap: 'recall.read' },
      { label: 'Thiết bị thu hồi cần xử lý', path: '/recalls/my-department', icon: 'inbox', cap: 'recall.read' },
    ],
  },
  imm11: {
    code: 'IMM-11', title: 'Hiệu năng & Hiệu chuẩn', tab: 'Hiệu chuẩn', icon: 'gauge',
    items: [
      { label: 'Tổng quan hiệu chuẩn', path: '/calibration/dashboard', icon: 'chart',    cap: 'calibration.read' },
      { label: 'Phiếu hiệu chuẩn',     path: '/calibration',           icon: 'gauge',    cap: 'calibration.read' },
      { label: 'Lịch hiệu chuẩn',      path: '/calibration/schedules', icon: 'calendar', cap: 'calibration.write' },
      // P1-E2 — Kiểm định (pháp lý)
      { label: 'Tổng quan kiểm định',      path: '/inspection/dashboard',       icon: 'chart',    cap: 'inspection.read' },
      { label: 'Phiếu kiểm định',          path: '/inspection',                 icon: 'shield',   cap: 'inspection.read' },
      { label: 'Danh mục phải kiểm định',  path: '/inspection/regulations',     icon: 'list',     cap: 'inspection.read' },
      { label: 'Kế hoạch kiểm định năm',   path: '/inspection/reports/plan',    icon: 'calendar', cap: 'inspection.read' },
      { label: 'Tiến độ lộ trình',         path: '/inspection/reports/roadmap', icon: 'trending', cap: 'inspection.read' },
      { label: 'Nhân viên bức xạ, liều kế', path: '/radiation-safety',          icon: 'users',    cap: 'radiation.read' },
    ],
  },
  imm12: {
    code: 'IMM-12', title: 'Sự cố & Phân tích nguyên nhân gốc', tab: 'Sự cố', icon: 'alert',
    items: [
      { label: 'Tổng quan sự cố', path: '/incidents/dashboard', icon: 'chart', cap: 'corrective.read' },
      { label: 'Danh sách sự cố', path: '/incidents/list',      icon: 'alert', cap: 'corrective.read' },
    ],
  },
  imm13: {
    code: 'IMM-13', title: 'Điều chuyển thiết bị', tab: 'Điều chuyển', icon: 'transfer',
    items: [
      // CR-TRF-AUTHZ (2026-07-15): điều chuyển = Commissioning domain (BE DocPerm
      // Asset Transfer + service commissioning.*). Gate cap 'commissioning.read'
      // → chỉ persona commissioning thấy link (chống leak Thủ kho/Trưởng xưởng → 403).
      { label: 'Phiếu điều chuyển', path: '/asset-transfers', icon: 'transfer', cap: 'commissioning.read' },
    ],
  },
  imm14: {
    code: 'IMM-14', title: 'Giải nhiệm thiết bị', tab: 'Giải nhiệm', icon: 'trending',
    items: [
      { label: 'Biên bản giải nhiệm', path: '/decommissions', icon: 'trending', cap: 'decommission.read' },
    ],
  },
  imm15: {
    code: 'IMM-15', title: 'Tồn kho phụ tùng', tab: 'Kho phụ tùng', icon: 'box',
    items: [
      { label: 'Tổng quan kho',        path: '/inventory',           icon: 'chart',     cap: 'inventory.read' },
      { label: 'Tồn kho',              path: '/stock',               icon: 'box',       cap: 'inventory.read' },
      { label: 'Phụ tùng',             path: '/spare-parts',         icon: 'cog',       cap: 'inventory.read' },
      { label: 'Phiếu kho',            path: '/stock-movements',     icon: 'arrows',    cap: 'inventory.read' },
      { label: 'Kiểm kê tồn kho',      path: '/inventory/cycle-counts', icon: 'clipboard', cap: 'inventory.read' },
      { label: 'Kho hàng',             path: '/warehouses',          icon: 'warehouse', cap: 'inventory.read' },
      { label: 'Đơn vị tính',          path: '/inventory/uom',       icon: 'uom',       cap: 'inventory.write' },
      { label: 'Dự báo phụ tùng',      path: '/inventory/forecasts', icon: 'chart',     cap: 'inventory.write' },
      { label: 'Watchlist',            path: '/inventory/watchlist', icon: 'shield',    cap: 'inventory.write' },
      // CR-TRF-AUTHZ (2026-07-15): GỠ link điều chuyển khỏi group Tồn kho — điều
      // chuyển thuộc Commissioning (BE 403 cho inventory), đã chuyển sang imm13.
    ],
  },
  imm16: {
    code: 'IMM-16', title: 'Theo dõi tuân thủ', tab: 'Tuân thủ', icon: 'log',
    items: [
      { label: 'Quy tắc tuân thủ',  path: '/compliance/rules',     icon: 'shield',   cap: 'compliance.write' },
      { label: 'Phát hiện',         path: '/compliance/findings',  icon: 'alert',    cap: 'compliance.read' },
      { label: 'Kiểm toán nội bộ',  path: '/compliance/audits',    icon: 'clipboard', cap: 'compliance.read' },
      { label: 'Bảng điểm',         path: '/compliance/scorecard', icon: 'chart',    cap: 'compliance.read' },
      { label: 'Soát xét quản lý',  path: '/compliance/mr',        icon: 'log',      cap: 'compliance.write' },
      { label: 'Bản đồ nhiệt',      path: '/compliance/heatmap',   icon: 'grid',     cap: 'compliance.read' },
      // CR-RBAC-PARITY (2026-07-15): hiện link CAPA theo compliance.read (khớp
      // route list /capas + xem chi tiết). TRƯỚC gate 'capa.close' (submit) → cán
      // bộ tuân thủ chỉ-đọc KHÔNG thấy link dù list cho vào (dead-gate/UI lệch).
      // Đóng CAPA vẫn gate server-driven trong CAPADetailView (allowed_transitions).
      { label: 'Hành động khắc phục/phòng ngừa', path: '/capas',   icon: 'shield',   cap: 'compliance.read' },
      { label: 'Nhật ký kiểm toán', path: '/audit-trail',          icon: 'database', cap: 'audit.read' },
    ],
  },
  master: {
    code: '', title: 'Tài sản & Đối tác', tab: 'Tài sản', icon: 'device',
    items: [
      { label: 'Danh sách thiết bị', path: '/assets',            icon: 'device'   },
      { label: 'Kiểm tra đầu ca',    path: '/daily-checks',      icon: 'clipboard', cap: 'daily_check.read' },
      { label: 'Duyệt chi sửa chữa', path: '/repair-cost-approvals', icon: 'contract', cap: 'repair_cost.read' },
      { label: 'Khấu hao tài sản',   path: '/depreciation',      icon: 'trending', cap: FINANCE_READ_CAPS },
      // P1-E5 — tài chính tài sản (docs/imm-00/06 §P1-E5). Cap khớp route meta (sidebar-ẩn = route-chặn).
      { label: 'Chi phí vòng đời thiết bị', path: '/finance/lifecycle-cost', icon: 'trending', cap: 'cost.read' },
      { label: 'Luật hao mòn TT 141/2025', path: '/finance/wear-rate-rules', icon: 'list', cap: 'cost.read' },
      { label: 'Kê khai tài sản công', path: '/reports/public-assets', icon: 'list', cap: 'cost.read' },
      { label: 'Công khai tài sản công', path: '/reports/public-asset-disclosure', icon: 'list', cap: 'cost.read' },
      { label: 'Kế toán ERPNext', path: '/finance/accounting', icon: 'database', cap: 'accounting.read' },
      { label: 'Quét mã QR',         path: '/qr-scan',           icon: 'qr'       },
      { label: 'Model thiết bị',     path: '/device-models',     icon: 'template', cap: 'data.read' },
      { label: 'Nhà cung cấp',       path: '/suppliers',         icon: 'building', cap: 'data.read' },
      { label: 'Hợp đồng dịch vụ',   path: '/service-contracts', icon: 'contract', cap: 'data.read' },
      { label: 'Chính sách cam kết mức dịch vụ', path: '/sla-policies', icon: 'clock', cap: 'data.admin' },
    ],
  },
  // Trang của nhà cung cấp: chỉ vai trò Vendor Engineer có nhóm này.
  vendor: {
    code: '', title: 'Việc của tôi', icon: 'inbox',
    items: [
      { label: 'Việc được giao', path: '/supplier-portal', icon: 'inbox', cap: 'quotation.read' },
      { label: 'Hỏi giá',        path: '/quotations',      icon: 'contract', cap: 'quotation.read' },
    ],
  },
  system: {
    code: '', title: 'Hệ thống', icon: 'cog',
    items: [
      { label: 'Dashboard tổng quan', path: '/dashboard',         icon: 'chart'    },
      { label: 'Người dùng',          path: '/user-profiles',     icon: 'users',    cap: 'data.admin' },
      { label: 'Dữ liệu tham chiếu',  path: '/reference-data',    icon: 'database', cap: 'data.admin' },
      { label: 'Hồ sơ bệnh viện',     path: '/settings/hospital-profile', icon: 'building', cap: 'hospital_profile.read' },
      { label: 'Gửi tin qua Zalo',    path: '/settings/zalo',     icon: 'inbox',    cap: 'zalo.configure' },
      { label: 'Phê duyệt chờ',       path: '/approvals/pending', icon: 'inbox'    },
    ],
  },
}

/**
 * itemVisible — chốt anti-leak.
 * - superuser → luôn thấy.
 * - item không có cap → mở cho mọi user đã xác thực.
 * - còn lại → cần `can(cap)` đúng.
 */
export function itemVisible(item: NavItem, can: CanFn, isSuperuser: boolean): boolean {
  if (isSuperuser) return true
  if (item.cap === undefined) return true
  return can(item.cap)
}

/**
 * buildSidebarGroups — Core Doc §2.1.
 * Lấy module theo thứ tự persona.modules → lọc item theo capability → dedupe
 * theo path (toàn cục) → bỏ group rỗng. Group rỗng KHÔNG render (sidebar gọn).
 */
export function buildSidebarGroups(
  persona: Persona,
  can: CanFn,
  isSuperuser: boolean,
): SidebarGroup[] {
  const seen = new Set<string>()
  const out: SidebarGroup[] = []

  for (const moduleId of persona.modules) {
    const mod = MODULE_NAV[moduleId]
    if (!mod) continue
    const items: NavItem[] = []
    for (const item of mod.items) {
      if (seen.has(item.path)) continue
      if (!itemVisible(item, can, isSuperuser)) continue
      seen.add(item.path)
      items.push(item)
    }
    if (items.length === 0) continue // ẩn group rỗng
    out.push({ code: mod.code, title: mod.title, tab: mod.tab, icon: mod.icon, items })
  }
  return out
}

/**
 * buildSidebarGroupsForRoles — Core Doc §7.ter (Phase 1.2).
 * Nav derive từ ROLE THẬT: UNION module của MỌI persona role mở khoá.
 *
 * - `personas` = derivePersonas(roles) (đã sort rank desc). Duyệt theo thứ tự đó
 *   → persona quyền cao xuất hiện trước, module/group sắp theo rank.
 * - Dedupe path TOÀN CỤC: một path chỉ render 1 lần dù nhiều persona/module chứa.
 *   Group cũng dedupe theo code/title — module xuất hiện ở nhiều persona gộp làm 1.
 * - Lọc capability qua itemVisible (anti-leak giữ nguyên). Group rỗng → ẩn.
 * - personas rỗng → [] (không nav). KHÔNG còn khái niệm "persona đang chọn".
 */
export function buildSidebarGroupsForRoles(
  personas: readonly Persona[],
  can: CanFn,
  isSuperuser: boolean,
): SidebarGroup[] {
  const seenPath = new Set<string>()
  const seenGroup = new Set<string>()
  const out: SidebarGroup[] = []

  for (const persona of personas) {
    for (const moduleId of persona.modules) {
      const groupKey = `${moduleId}::${MODULE_NAV[moduleId]?.title ?? ''}`
      if (seenGroup.has(groupKey)) continue
      const mod = MODULE_NAV[moduleId]
      if (!mod) continue
      const items: NavItem[] = []
      for (const item of mod.items) {
        if (seenPath.has(item.path)) continue
        if (!itemVisible(item, can, isSuperuser)) continue
        seenPath.add(item.path)
        items.push(item)
      }
      if (items.length === 0) continue // ẩn group rỗng
      seenGroup.add(groupKey)
      out.push({ code: mod.code, title: mod.title, tab: mod.tab, icon: mod.icon, items })
    }
  }
  return out
}

