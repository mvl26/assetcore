// Copyright (c) 2026, AssetCore Team
// Ô CSV an toàn khi mở bằng Excel: chuỗi do người dùng nhập (tên thiết bị, ghi chú…) bắt đầu
// bằng = + - @ TAB CR sẽ bị Excel hiểu là CÔNG THỨC (CSV/formula injection) ⇒ thêm dấu nháy
// đơn phía trước. Số giữ nguyên (số âm vẫn là số).

const FORMULA_START = /^[=+\-@\t\r]/

/** Một ô CSV đã trích dẫn và vô hiệu hoá công thức. */
export function csvCell(v: unknown): string {
  let s = String(v ?? '')
  if (typeof v === 'string' && FORMULA_START.test(s)) s = `'${s}`
  return `"${s.replace(/"/g, '""')}"`
}

/** Nối các dòng thành nội dung CSV UTF-8 có BOM (Excel đọc đúng tiếng Việt). */
export function toCsv(rows: unknown[][]): string {
  return '﻿' + rows.map(r => r.map(csvCell).join(',')).join('\r\n')
}
