// Copyright (c) 2026, AssetCore Team
// Lưu một Blob thành tệp tải về (xuất Excel kiểm kê / BC-15 — P1-E3).

/** Tạo link tạm `download` rồi click; giải phóng object URL ngay sau đó. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
