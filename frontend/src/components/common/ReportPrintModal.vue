<script setup lang="ts">
// #19 — hộp thoại in dùng chung cho mọi bản in qua IMM Report Template.
// Phòng thủ nhiều lớp (bài học commit 2b8d637): BE đã autoescape; FE KHÔNG `document.write`
// vào cửa sổ cùng origin — HTML hiện trong `<iframe sandbox>` KHÔNG `allow-scripts`, nút «In»
// gọi `print()` từ cửa sổ cha. «Xuất tệp» = CSV từ cột/dòng của mẫu (chống công thức Excel).
import { onMounted, ref } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import type { ReportPrint } from '@/types/reportPrint'
import { toCsv } from '@/utils/csv'
import { saveBlob } from '@/utils/saveBlob'

const props = defineProps<{
  title: string
  /** Gọi endpoint in (vd `() => getRecallPrint(name, 'RECALL_RESULT')`). */
  loader: () => Promise<ReportPrint>
}>()
const emit = defineEmits<{ close: [] }>()

const PRINT_STYLE = '<style>body{font-family:system-ui,sans-serif;padding:24px;color:#111}'
  + 'table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top}'
  + 'th{background:#f3f4f6}@media print{body{padding:0}}</style>'

const data = ref<ReportPrint | null>(null)
const srcdoc = ref('')
const error = ref<string | null>(null)
const loading = ref(false)
const frame = ref<HTMLIFrameElement | null>(null)

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const res = await props.loader()
    data.value = res
    srcdoc.value = '<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">'
      + `${PRINT_STYLE}</head><body>${res.html}</body></html>`
  } catch (e) {
    error.value = e instanceof Error && e.message ? e.message : 'Không tải được bản in.'
  } finally {
    loading.value = false
  }
}

function runPrint(): void {
  frame.value?.contentWindow?.print()
}

function exportCsv(): void {
  const d = data.value
  if (!d) return
  const head = d.columns.map((c) => c.label)
  const body = d.rows.map((r) => d.columns.map((c) => r[c.key] ?? ''))
  const csv = toCsv([head, ...body])
  saveBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), `${d.filename || 'ban-in'}.csv`)
}

onMounted(() => { void load() })
</script>

<template>
  <BaseModal :title="title" size="xl" :error="error" @close="emit('close')">
    <p v-if="loading" class="text-sm text-slate-500">Đang dựng bản in…</p>
    <template v-else-if="data">
      <p class="mb-2 text-xs text-slate-500" data-testid="report-print-meta">
        {{ data.template.report_name }} — phiên bản {{ data.template.version }}
        <template v-if="data.template.form_no"> · mẫu số {{ data.template.form_no }}</template>
      </p>
      <iframe
        ref="frame" :title="title" sandbox="allow-same-origin allow-modals" :srcdoc="srcdoc"
        class="h-[60vh] w-full rounded border border-slate-200 bg-white"
        data-testid="report-print-frame"
      />
    </template>
    <button v-if="error" type="button" class="btn-ghost mt-2 text-sm" @click="load">Thử lại</button>
    <template #footer>
      <button type="button" class="btn-ghost text-sm" @click="emit('close')">Đóng</button>
      <button type="button" class="btn-ghost text-sm" :disabled="!data" data-testid="report-print-export" @click="exportCsv">
        Xuất tệp (CSV)
      </button>
      <button type="button" class="btn-primary text-sm" :disabled="!srcdoc" data-testid="report-print-print" @click="runPrint">
        In
      </button>
    </template>
  </BaseModal>
</template>
