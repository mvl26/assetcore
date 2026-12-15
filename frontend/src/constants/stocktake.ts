// Copyright (c) 2026, AssetCore Team
// IMM-05 §P1-E3.2 — khoá localStorage của màn quét kiểm kê.

/**
 * Phiên kiểm kê đang quét trên máy này. `StocktakeScanView` ghi khi vào màn và xoá khi bấm
 * «Kết thúc quét trên máy này»; `QrResolveView` (/a/:token) đọc để chuyển nhãn QR vừa quét
 * sang màn quét của phiên (nếu phiên còn mở quét).
 */
export const ACTIVE_STOCKTAKE_KEY = 'ac_active_stocktake'

/** Ngữ cảnh quét (khoa thực tế, vị trí, tình trạng) giữ giữa các lần quét. */
export const STOCKTAKE_SCAN_CTX_KEY = 'ac_stocktake_scan_ctx'
