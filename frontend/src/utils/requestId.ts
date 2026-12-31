/**
 * Khoá chống gửi trùng do trình duyệt sinh. `crypto.randomUUID` chỉ có trên HTTPS và
 * localhost; điện thoại mở qua địa chỉ nội bộ HTTP vẫn phải gửi được.
 */
export function newRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}${Math.random().toString(36).slice(2)}`
}
