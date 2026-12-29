/**
 * Lấy mã thiết bị từ nội dung quét được: liên kết ".../a/<mã>" hoặc chính mã đó.
 * Cùng quy tắc với màn «Quét QR». Trả '' khi là một địa chỉ khác, không phải tem máy.
 */
export function extractAssetToken(raw: string): string {
  const code = raw.trim()
  const m = /\/a\/([^/?#]+)/.exec(code)
  if (m) {
    try {
      return decodeURIComponent(m[1])
    } catch {
      return m[1] // phần trăm hỏng ⇒ giữ nguyên, máy chủ trả lời không tìm thấy
    }
  }
  return /^https?:\/\//i.test(code) ? '' : code
}
