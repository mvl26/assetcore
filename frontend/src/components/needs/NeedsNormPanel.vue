<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-01 §P1-E5 — Kết quả đối chiếu định mức TT 10/2026/TT-BYT trên đề xuất nhu cầu.
// Hai chế độ: (a) `needsRequest` — phiếu đã lưu (cho nhập lý do + quyết định điều chỉnh
// khi vượt); (b) `params` — xem trước khi đang soạn phiếu mới.
import { computed, reactive, ref, watch } from 'vue'
import { useImm01Store } from '@/stores/imm01'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import { toApiError } from '@/api/errors'
import type { NormEvaluateParams } from '@/api/imm01'
import FileUploadField from '@/components/common/FileUploadField.vue'
import { normScopeLabel } from '@/constants/labels'
import type { NormEvaluation } from '@/types/imm01'

const props = withDefaults(defineProps<{
  needsRequest?: string
  params?: NormEvaluateParams | null
  /** Phiếu còn sửa được (docstatus 0) ⇒ cho nhập ngoại lệ. */
  editable?: boolean
  exceptionReason?: string | null
  adjustmentFile?: string | null
}>(), { needsRequest: '', params: null, editable: false, exceptionReason: '', adjustmentFile: '' })

const emit = defineEmits<{ saved: []; evaluated: [result: NormEvaluation | null] }>()
const store = useImm01Store()
const notify = useNotify()

const result = ref<NormEvaluation | null>(null)
const loading = ref(false)
const failed = ref(false)
const saving = ref(false)
const exc = reactive({ reason: props.exceptionReason || '', file: props.adjustmentFile || '' })

const tone = computed(() => {
  const r = result.value
  if (!r || !r.equipment_type) return 'neutral'
  if (!r.has_norm || r.exceeds_norm) return r.check_enabled ? 'block' : 'warn'
  return 'ok'
})
const toneClass = computed(() => ({
  ok: 'border-emerald-200 bg-emerald-50',
  warn: 'border-amber-200 bg-amber-50',
  block: 'border-red-200 bg-red-50',
  neutral: 'border-slate-200 bg-slate-50',
}[tone.value]))

async function evaluate(): Promise<void> {
  const p: NormEvaluateParams | null = props.needsRequest
    ? { needs_request: props.needsRequest }
    : props.params
  if (!p || (!props.needsRequest && !(p.device_category || p.device_model || p.equipment_type))) {
    result.value = null
    emit('evaluated', null)
    return
  }
  loading.value = true
  failed.value = false
  result.value = await store.evaluateNorm(p)
  failed.value = result.value === null
  loading.value = false
  emit('evaluated', result.value)
}

async function saveException(): Promise<void> {
  if (!props.needsRequest) return
  saving.value = true
  try {
    await store.update(props.needsRequest, {
      norm_exception_reason: exc.reason || null, norm_adjustment_file: exc.file || null,
    })
    notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'lý do vượt định mức' } })
    emit('saved')
    await evaluate()
  } catch (e: unknown) {
    notify.fromError(toApiError(e))
  } finally {
    saving.value = false
  }
}

watch(() => [props.needsRequest, JSON.stringify(props.params)], evaluate, { immediate: true })
watch(() => [props.exceptionReason, props.adjustmentFile], () => {
  exc.reason = props.exceptionReason || ''
  exc.file = props.adjustmentFile || ''
})
</script>

<template>
  <section class="rounded border p-3 text-sm" :class="toneClass" aria-live="polite" data-testid="needs-norm-panel">
    <h3 class="mb-1 font-semibold">Đối chiếu tiêu chuẩn định mức (TT 10/2026/TT-BYT)</h3>
    <p v-if="loading" class="text-slate-500">Đang đối chiếu…</p>
    <p v-else-if="failed" class="text-red-700">
      Không đối chiếu được định mức.
      <button class="underline" @click="evaluate">Thử lại</button>
    </p>
    <p v-else-if="!result" class="text-slate-500">Chọn danh mục thiết bị để xem định mức áp dụng.</p>
    <p v-else-if="!result.equipment_type" class="text-slate-600">
      Danh mục thiết bị này chưa được gán chủng loại định mức.
      <span v-if="result.check_enabled" class="font-medium text-red-700">
        {{ needsRequest ? 'Cần gán chủng loại trước khi lập đề xuất.' : 'Chọn «Chủng loại định mức» trên phiếu trước khi lưu.' }}
      </span>
    </p>
    <template v-else>
      <p v-if="result.message" :class="tone === 'block' ? 'font-medium text-red-700' : 'text-amber-800'">{{ result.message }}</p>
      <dl v-if="result.has_norm" class="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-5">
        <div><dt class="text-xs text-slate-500">Định mức tối đa</dt><dd class="font-semibold">{{ result.norm_max_qty }}</dd></div>
        <div><dt class="text-xs text-slate-500">Hiện có</dt><dd>{{ result.current_qty }}</dd></div>
        <div><dt class="text-xs text-slate-500">Đang mua sắm</dt><dd>{{ result.in_procurement_qty }}</dd></div>
        <div><dt class="text-xs text-slate-500">Còn lại</dt><dd :class="(result.remaining_norm ?? 0) < 0 ? 'text-red-700 font-semibold' : ''">{{ result.remaining_norm }}</dd></div>
        <div><dt class="text-xs text-slate-500">Phạm vi áp dụng</dt><dd>{{ normScopeLabel(result.scope) }}</dd></div>
      </dl>
      <p v-if="result.has_norm && !result.exceeds_norm" class="mt-1 text-emerald-800">Trong định mức.</p>
      <p v-if="!result.check_enabled" class="mt-1 text-xs text-slate-500">
        Bệnh viện không áp dụng chế độ tài sản công — định mức chỉ cảnh báo, không chặn.
      </p>

      <div v-if="needsRequest && result.exceeds_norm" class="mt-3 space-y-2 border-t pt-2">
        <p class="text-xs text-slate-600">
          Vượt định mức chỉ được duyệt khi có lý do và quyết định điều chỉnh định mức.
        </p>
        <label class="block">Lý do vượt định mức
          <textarea v-model="exc.reason" class="form-input w-full" rows="2" :disabled="!editable" />
        </label>
        <FileUploadField v-model="exc.file" doctype="IMM Needs Request" fieldname="norm_adjustment_file"
          :docname="needsRequest" label="Quyết định điều chỉnh định mức" :disabled="!editable" />
        <button v-if="editable" class="btn-secondary text-sm" :disabled="saving" @click="saveException">
          {{ saving ? 'Đang lưu…' : 'Lưu lý do và quyết định' }}
        </button>
      </div>
    </template>
  </section>
</template>
