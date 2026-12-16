<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-04 §P1-E7.3 — Chấm bộ tiêu chí đánh giá thiết bị tài trợ (UC-04-E7-02, BR-04-32/33/34).
// 8 nhóm dạng accordion (<details> — bàn phím mở/đóng được). Câu bắt buộc có ★ và KHÔNG có
// lựa chọn «Không áp dụng». Câu pháp lý lưu hành bị khoá (`locked`) chỉ đọc.
// Nút chấm chỉ khi `canAnswer` (cờ BE `can_answer`) — không rộng hơn BE.
import { computed, reactive, watch } from 'vue'
import FileUploadField from '@/components/common/FileUploadField.vue'
import {
  DONATION_ANSWER_FAIL, DONATION_ANSWER_NA, DONATION_ANSWERS, DONATION_CRITERION_GROUPS,
} from '@/constants/labels'
import type { DonationAnswer, DonationCriterion } from '@/types/donation'

const props = withDefaults(defineProps<{
  rows: DonationCriterion[]
  docname: string
  canAnswer?: boolean
  busy?: boolean
  score?: number | null
  criticalFail?: boolean
}>(), { canAnswer: false, busy: false, score: null, criticalFail: false })

const emit = defineEmits<{ save: [answers: DonationAnswer[]] }>()

interface Draft { answer: string; note: string; evidence: string }
const drafts = reactive<Record<string, Draft>>({})

function resetDrafts(): void {
  for (const k of Object.keys(drafts)) delete drafts[k]
  for (const r of props.rows) {
    drafts[r.name] = { answer: r.answer || '', note: r.note || '', evidence: r.evidence || '' }
  }
}
watch(() => props.rows, resetDrafts, { immediate: true, deep: true })

const groups = computed(() => {
  const known = DONATION_CRITERION_GROUPS as readonly string[]
  const extra = [...new Set(props.rows.map(r => r.criterion_group))].filter(g => !known.includes(g))
  return [...known, ...extra]
    .map(g => ({ name: g, rows: props.rows.filter(r => r.criterion_group === g) }))
    .filter(g => g.rows.length)
})

function options(r: DonationCriterion): readonly string[] {
  return r.is_critical ? DONATION_ANSWERS.filter(a => a !== DONATION_ANSWER_NA) : DONATION_ANSWERS
}

function groupStats(rows: DonationCriterion[]): { answered: number; failed: number } {
  let answered = 0
  let failed = 0
  for (const r of rows) {
    const a = drafts[r.name]?.answer || r.answer
    if (a) answered++
    if (a === DONATION_ANSWER_FAIL) failed++
  }
  return { answered, failed }
}

const changed = computed<DonationAnswer[]>(() => props.rows
  .filter(r => !r.locked && drafts[r.name])
  .filter(r => {
    const d = drafts[r.name]
    return d.answer !== (r.answer || '') || d.note !== (r.note || '') || d.evidence !== (r.evidence || '')
  })
  .map(r => ({ row: r.name, answer: drafts[r.name].answer, note: drafts[r.name].note,
    evidence: drafts[r.name].evidence })))

const failWithoutNote = computed(() => props.rows
  .filter(r => drafts[r.name]?.answer === DONATION_ANSWER_FAIL && !drafts[r.name].note.trim()).length)

function save(): void {
  if (changed.value.length) emit('save', changed.value)
}
</script>

<template>
  <section class="space-y-3" data-testid="donation-assessment">
    <div class="flex flex-wrap items-center gap-3 text-sm">
      <span class="font-semibold text-slate-800">
        Điểm đánh giá: {{ props.score === null || props.score === undefined ? '—' : `${Math.round(props.score)}%` }}
      </span>
      <span
v-if="props.criticalFail" class="rounded bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700"
        data-testid="donation-critical-fail">
        Có tiêu chí bắt buộc không đạt
      </span>
      <span class="text-xs text-slate-500">★ = tiêu chí bắt buộc · Điểm = Đạt / (Đạt + Không đạt)</span>
    </div>

    <p v-if="!props.rows.length" class="text-sm text-slate-500">Chưa có bộ tiêu chí — hệ thống chụp từ mẫu mặc định khi ghi nhận đề nghị.</p>

    <details
v-for="g in groups" :key="g.name" class="card p-0" open
      :data-testid="`donation-group-${g.name}`">
      <summary class="flex cursor-pointer items-center justify-between px-4 py-2 text-sm font-medium focus-visible:ring-2 focus-visible:ring-emerald-500">
        <span>{{ g.name }}</span>
        <span class="text-xs text-slate-500">
          {{ groupStats(g.rows).answered }}/{{ g.rows.length }} đã chấm
          <span v-if="groupStats(g.rows).failed" class="ml-1 text-danger-700">· {{ groupStats(g.rows).failed }} không đạt</span>
        </span>
      </summary>
      <ul class="divide-y divide-slate-100 border-t border-slate-100">
        <li v-for="r in g.rows" :key="r.name" class="space-y-2 px-4 py-3" :data-testid="`donation-criterion-${r.idx}`">
          <p class="text-sm">
            <span class="text-slate-400">{{ r.idx }}.</span> {{ r.question }}
            <span v-if="r.is_critical" class="font-semibold text-amber-600" title="Tiêu chí bắt buộc" aria-label="Tiêu chí bắt buộc">★</span>
          </p>
          <p
v-if="r.locked" class="rounded bg-red-50 px-2 py-1 text-sm text-red-700"
            data-testid="donation-criterion-locked">
            Không đạt — tự động khoá vì có dòng thiết bị thiếu cả số lưu hành lẫn giấy phép nhập khẩu.
          </p>
          <template v-else-if="props.canAnswer && drafts[r.name]">
            <div class="flex flex-wrap gap-3" role="radiogroup" :aria-label="`Kết quả câu ${r.idx}`">
              <label v-for="o in options(r)" :key="o" class="flex items-center gap-1 text-sm">
                <input v-model="drafts[r.name].answer" type="radio" :name="`don-ans-${r.name}`" :value="o" :disabled="props.busy" />
                {{ o }}
              </label>
            </div>
            <label class="block text-sm">
              Ghi chú<span v-if="drafts[r.name].answer === DONATION_ANSWER_FAIL"> * (bắt buộc khi Không đạt)</span>
              <textarea
v-model="drafts[r.name].note" rows="1" :aria-label="`Ghi chú câu ${r.idx}`" class="form-input w-full"
                :disabled="props.busy" />
            </label>
            <FileUploadField
              v-model="drafts[r.name].evidence" doctype="IMM Donation Criterion" fieldname="evidence"
              parent-doctype="IMM Donation Offer" :docname="props.docname" label="Bằng chứng" :disabled="props.busy" />
          </template>
          <template v-else>
            <p class="text-sm">
              Kết quả: <span :class="r.answer === DONATION_ANSWER_FAIL ? 'font-medium text-danger-700' : ''">{{ r.answer || 'Chưa chấm' }}</span>
              <span v-if="r.note" class="text-slate-500"> — {{ r.note }}</span>
            </p>
          </template>
        </li>
      </ul>
    </details>

    <div v-if="props.canAnswer && props.rows.length" class="flex flex-wrap items-center justify-end gap-2">
      <span v-if="failWithoutNote" class="text-xs text-amber-700" role="status">
        {{ failWithoutNote }} câu Không đạt chưa có ghi chú — cần bổ sung trước khi trình hội đồng.
      </span>
      <button class="btn-primary text-sm" :disabled="props.busy || !changed.length" @click="save">
        {{ props.busy ? 'Đang lưu…' : `Lưu kết quả chấm${changed.length ? ` (${changed.length})` : ''}` }}
      </button>
    </div>
  </section>
</template>
