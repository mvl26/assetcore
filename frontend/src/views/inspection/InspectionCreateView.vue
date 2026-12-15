<script setup lang="ts">
// IMM-11 P1-E2 — Lập kế hoạch kiểm định (I-03). Trước khi lưu, đọc I-07 để báo ngay
// thiết bị không thuộc danh mục phải kiểm định (server vẫn là chốt chặn).
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { createInspection, getAssetInspectionStatus } from '@/api/imm11'
import type { AssetInspectionStatusInfo, InspectionType } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { useToast } from '@/composables/useToast'
import { formatDate } from '@/utils/formatters'
import { INSPECTION_TYPE_OPTIONS, assetInspectionStatusClass } from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const form = reactive({
  asset: (route.query.asset as string) || '',
  inspection_type: 'Định kỳ' as InspectionType,
  planned_date: '',
  inspection_org: '',
  linked_repair: '',
})
const status = ref<AssetInspectionStatusInfo | null>(null)
const busy = ref(false)
const error = ref('')
const fieldErrors = ref<Record<string, string>>({})

const needsRepair = computed(() => form.inspection_type === 'Sau sửa chữa')
const notApplicable = computed(() => !!status.value && !status.value.requires_inspection)

async function loadStatus(): Promise<void> {
  status.value = null
  if (!form.asset) return
  try {
    status.value = await getAssetInspectionStatus(form.asset)
  } catch (e) {
    error.value = toApiError(e).message
  }
}

watch(() => form.asset, () => { error.value = ''; loadStatus() })

async function submit(): Promise<void> {
  error.value = ''
  fieldErrors.value = {}
  if (!form.asset) {
    fieldErrors.value = { asset: 'Chọn thiết bị' }
    return
  }
  if (needsRepair.value && !form.linked_repair) {
    fieldErrors.value = { linked_repair: 'Chọn phiếu sửa chữa' }
    return
  }
  busy.value = true
  try {
    const res = await createInspection({
      asset: form.asset, inspection_type: form.inspection_type,
      planned_date: form.planned_date || undefined,
      inspection_org: form.inspection_org || undefined,
      linked_repair: needsRepair.value ? form.linked_repair : undefined,
    })
    toast.success(res.duplicated
      ? `Thiết bị đã có phiếu ${form.inspection_type} đang mở: ${res.name}`
      : `Đã lập phiếu kiểm định ${res.name}`)
    router.push(`/inspection/${res.name}`)
  } catch (e) {
    const err = toApiError(e)
    error.value = err.message
    fieldErrors.value = err.fields ?? {}
  } finally {
    busy.value = false
  }
}

onMounted(loadStatus)
</script>

<template>
  <div class="page-container" data-testid="inspection-create">
    <PageHeader title="Lập kế hoạch kiểm định" back-to="/inspection"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection' }, { label: 'Lập kế hoạch' }]" />

    <div class="card p-4 max-w-2xl">
      <div class="form-group">
        <label class="form-label" for="asset">Thiết bị *</label>
        <SmartSelect id="asset" v-model="form.asset" doctype="AC Asset" placeholder="Tìm thiết bị..."
          :has-error="!!fieldErrors.asset" />
        <p v-if="fieldErrors.asset" class="text-xs text-red-600">{{ fieldErrors.asset }}</p>
      </div>

      <div v-if="status" class="mb-4 text-sm" data-testid="asset-status">
        <template v-if="notApplicable">
          <p class="text-gray-500" data-testid="not-applicable">Thiết bị không thuộc danh mục phải kiểm định.</p>
        </template>
        <template v-else>
          <span class="badge" :class="assetInspectionStatusClass(status.inspection_status)">
            {{ status.inspection_status }}
          </span>
          <span class="ml-2">{{ status.device_type_name }}</span>
          <span v-if="status.inspection_legal_deadline" class="ml-2">
            · mốc {{ formatDate(status.inspection_legal_deadline) }} ({{ status.legal_reference }})
          </span>
          <p v-if="status.open_inspection" class="mt-1">
            Đang có phiếu mở:
            <a class="link" @click="router.push(`/inspection/${status.open_inspection}`)">{{ status.open_inspection }}</a>
          </p>
        </template>
      </div>

      <div class="form-group">
        <label class="form-label" for="type">Loại kiểm định *</label>
        <select id="type" v-model="form.inspection_type" class="form-select">
          <option v-for="t in INSPECTION_TYPE_OPTIONS" :key="t" :value="t">{{ t }}</option>
        </select>
      </div>
      <div v-if="needsRepair" class="form-group">
        <label class="form-label" for="repair">Phiếu sửa chữa *</label>
        <input id="repair" v-model="form.linked_repair" class="form-input" placeholder="Mã phiếu sửa chữa" />
        <p v-if="fieldErrors.linked_repair" class="text-xs text-red-600" data-testid="err-linked_repair">
          {{ fieldErrors.linked_repair }}
        </p>
      </div>
      <div class="form-group">
        <label class="form-label" for="planned">Ngày dự kiến</label>
        <input id="planned" v-model="form.planned_date" type="date" class="form-input" />
      </div>
      <div class="form-group">
        <label class="form-label" for="org">Tổ chức kiểm định</label>
        <SmartSelect id="org" v-model="form.inspection_org" doctype="AC Supplier" placeholder="Chọn tổ chức kiểm định..." />
      </div>

      <p v-if="error" class="text-red-700 text-sm mb-2" role="alert" data-testid="create-error">{{ error }}</p>
      <div class="flex gap-2">
        <button class="btn-primary" :disabled="busy || notApplicable" data-testid="btn-submit" @click="submit">
          Lập phiếu
        </button>
        <button class="btn-ghost" @click="router.push('/inspection')">Huỷ</button>
      </div>
    </div>
  </div>
</template>
