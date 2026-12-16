// Copyright (c) 2026, AssetCore Team
// Tín hiệu "danh mục dùng chung vừa đổi" — API ghi danh mục (tạo/sửa/xoá) phát, store
// `masterData` (cache 5 phút cho SmartSelect) nghe và bỏ cache của DocType đó ⇒ ô chọn
// thấy bản ghi mới ngay, không cần tải lại trang (lỗi C5). Dùng sự kiện window để tầng
// API không phụ thuộc Pinia.

export const MASTER_DATA_CHANGED = 'assetcore:master-data-changed'

export function notifyMasterDataChanged(doctype: string): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent(MASTER_DATA_CHANGED, { detail: { doctype } }))
}

/** Đăng ký nghe; trả hàm huỷ đăng ký. */
export function onMasterDataChanged(cb: (doctype: string) => void): () => void {
  if (typeof window === 'undefined') return () => {}
  const h = (e: Event) => cb((e as CustomEvent<{ doctype: string }>).detail?.doctype)
  window.addEventListener(MASTER_DATA_CHANGED, h)
  return () => window.removeEventListener(MASTER_DATA_CHANGED, h)
}

/** Chờ lệnh ghi thành công rồi phát tín hiệu cho DocType; lỗi thì không phát. */
export async function afterMasterWrite<T>(doctype: string, write: Promise<T>): Promise<T> {
  const res = await write
  notifyMasterDataChanged(doctype)
  return res
}
