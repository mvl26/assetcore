<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-14 §P1-E4 — Xem trước quy tắc khi lập hồ sơ xử lý tài sản (BR-14-12/13/15/17):
// thủ tục áp dụng, nguyên giá / giá trị còn lại, thời gian đã dùng so với thời gian sử dụng,
// cấp có thẩm quyền quyết định, thiết bị bức xạ. BE `preview_disposal_rules` tính, không ghi
// DB; FE chỉ hiển thị. Lỗi xem trước không chặn lập hồ sơ (BE kiểm lại khi chuyển bước).
import { ref, watch } from 'vue'
import { useApi } from '@/composables/useApi'
import { previewDisposalRules, type DisposalRulesPreview, type DisposalType } from '@/api/imm14'
import { formatCurrency } from '@/utils/formatters'

const props = defineProps<{
  asset: string
  disposalType: DisposalType | null
}>()

const api = useApi()
const preview = ref<DisposalRulesPreview | null>(null)
const loading = ref(false)
const errorMsg = ref('')

async function load(): Promise<void> {
  preview.value = null
  errorMsg.value = ''
  if (!props.asset || !props.disposalType) return
  loading.value = true
  const res = await api.run(
    () => previewDisposalRules({ asset: props.asset, disposal_type: props.disposalType as DisposalType }),
    { silentSuccess: true, silentError: true },
  )
  loading.value = false
  if (res) preview.value = res
  else errorMsg.value = api.lastError.value?.message || 'Không xem trước được quy tắc.'
}

watch(() => [props.asset, props.disposalType], load, { immediate: true })

function years(v: number): string {
  return v.toLocaleString('vi-VN', { maximumFractionDigits: 1 })
}
</script>

<template>
  <div v-if="disposalType" class="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs" data-testid="decom-rules-preview">
    <p class="mb-1 font-medium text-slate-700">Xem trước quy tắc xử lý</p>
    <p v-if="loading" class="text-slate-500" aria-busy="true" data-testid="decom-preview-loading">Đang tính…</p>
    <p v-else-if="errorMsg" class="text-amber-700" data-testid="decom-preview-error">{{ errorMsg }}</p>
    <dl v-else-if="preview" class="grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-slate-600">
      <dt>Thủ tục</dt><dd data-testid="decom-preview-procedure">{{ preview.procedure_type }}</dd>
      <dt>Nguyên giá</dt><dd>{{ formatCurrency(preview.original_cost) }}</dd>
      <dt>Giá trị còn lại</dt><dd>{{ formatCurrency(preview.net_book_value) }}</dd>
      <dt>Thời gian đã dùng</dt>
      <dd data-testid="decom-preview-life">
        {{ years(preview.years_in_use) }} năm
        <template v-if="preview.useful_life_years"> / {{ preview.useful_life_years }} năm theo chế độ</template>
        <span v-if="preview.useful_life_reached === false" class="ml-1 text-amber-700">
          — chưa hết thời gian sử dụng, hồ sơ phải giải trình căn cứ
        </span>
      </dd>
      <dt>Thẩm quyền quyết định</dt>
      <dd data-testid="decom-preview-authority">
        <span v-if="preview.authority_level">{{ preview.authority_level }}
          <span v-if="preview.legal_reference" class="text-slate-400">({{ preview.legal_reference }})</span>
        </span>
        <span v-else-if="preview.authority_missing" class="text-red-700">
          Chưa có dòng phân cấp thẩm quyền phù hợp trong hồ sơ bệnh viện
        </span>
        <span v-else>Duyệt nội bộ</span>
      </dd>
      <template v-if="preview.is_radiation_device">
        <dt>Bức xạ</dt>
        <dd class="text-red-700" data-testid="decom-preview-radiation">
          Thiết bị bức xạ — cần người phụ trách an toàn bức xạ xác nhận trước khi hoàn tất
        </dd>
      </template>
    </dl>
  </div>
</template>
