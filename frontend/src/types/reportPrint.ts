// #19 — cơ chế mẫu in chung (BE services/shared/report_print.py, IMM Report Template).

/** Định dạng cột theo `IMM Report Template Column.fmt`. */
export type ReportColumnFmt = 'Text' | 'Số' | 'Tiền' | 'Ngày'

export interface ReportPrintColumn {
  key: string
  label: string
  source: string
  fmt: ReportColumnFmt
}

/** Kết quả mọi endpoint in dùng mẫu chung: HTML để in + cột/dòng để xuất tệp. */
export interface ReportPrint {
  html: string
  template: {
    name: string
    report_code: string
    report_name: string
    form_no: string
    version: string
    legal_reference: string
  }
  columns: ReportPrintColumn[]
  /** Dòng đã khoá theo `columns[].key`. */
  rows: Record<string, unknown>[]
  /** Tên tệp gợi ý (không đuôi). */
  filename: string
}
