<script setup lang="ts">
import DateInput from '@/components/common/DateInput.vue'
import FormError from '@/components/common/FormError.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
// Copyright (c) 2026, AssetCore Team
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createAsset, getDeviceModel, getAssetCategory, createAssetCategory } from '@/api/imm00'
import SmartSelect from '@/components/common/SmartSelect.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { useFormDraft } from '@/composables/useFormDraft'
import { notFutureError, dateOrderError, nonNegativeError, firstError } from '@/utils/formValidation'
import type { AcAsset } from '@/types/imm00'
import { bytDeviceClassLabel } from '@/constants/labels'

const router = useRouter()

const saving = ref(false)
const error = ref<string | null>(null)
// Lỗi inline cạnh ô Danh mục (parity BE reqd=1 — chặn payload rỗng âm thầm).
const categoryError = ref('')

const form = ref<Partial<AcAsset>>({
  asset_name: '',
  asset_category: '',
  device_model: '',
  department: '',
  location: '',
  supplier: '',
  lifecycle_status: 'Commissioned',
  is_pm_required: 0,
  is_calibration_required: 0,
  gross_purchase_amount: 0,
})

const { clear: clearDraft } = useFormDraft('asset-create', form)
/** Loại TTBYT của model đã chọn — chỉ hiển thị (P1-E1). */
const modelBytClass = ref('')

// BR-00-FE-02: khi chọn model → auto-fill PM/Cal + gmdn_code; loại TTBYT (A–D) chỉ HIỂN THỊ
// theo model (P1-E1 BR-05-28: tài sản không tự khai loại, BE fetch từ model).
watch(() => form.value.device_model, async (modelName) => {
  if (!modelName) return
  try {
    const model = await getDeviceModel(modelName)
    if (!model) return
    form.value.is_pm_required = model.is_pm_required ?? 0
    form.value.pm_interval_days = model.pm_interval_days
    form.value.is_calibration_required = model.is_calibration_required ?? 0
    form.value.calibration_interval_days = model.calibration_interval_days
    modelBytClass.value = model.byt_device_class || ''
    if (!form.value.gmdn_code && model.gmdn_code) form.value.gmdn_code = model.gmdn_code
  } catch {
    // silent — user có thể điền tay
  }
})

// BR-00-FE-01: đổi danh mục → reset model + PM/Cal
async function onCategoryChange() {
  // Chọn/đổi danh mục → xoá lỗi inline reqd (nếu trước đó submit thiếu).
  if (form.value.asset_category) categoryError.value = ''
  form.value.device_model = ''
  form.value.is_pm_required = 0
  form.value.pm_interval_days = undefined
  form.value.is_calibration_required = 0
  form.value.calibration_interval_days = undefined
  modelBytClass.value = ''
  form.value.gmdn_code = ''
  // L-08: kế thừa default PM/Hiệu chuẩn từ Danh mục làm baseline (default_*).
  // Chọn Device Model sau đó sẽ GHI ĐÈ (model cụ thể hơn — watch ở trên).
  if (!form.value.asset_category) return
  try {
    const cat = await getAssetCategory(form.value.asset_category)
    if (!cat || form.value.asset_category !== cat.name) return
    form.value.is_pm_required = cat.default_pm_required ?? 0
    form.value.pm_interval_days = cat.default_pm_interval_days ?? undefined
    form.value.is_calibration_required = cat.default_calibration_required ?? 0
    form.value.calibration_interval_days = cat.default_calibration_interval_days ?? undefined
  } catch {
    // silent — user có thể tự tick
  }
}

// L-18a: tạo nhanh danh mục ngay trên form (SmartSelect allow-create) qua endpoint
// create_asset_category sẵn có. Tạo xong → tự chọn danh mục mới + onCategoryChange
// (kế thừa default PM/Hiệu chuẩn). Lỗi (vd thiếu quyền create) → banner FormError.
async function onCreateCategory(name: string) {
  const clean = name?.trim()
  if (!clean) return
  try {
    const res = await createAssetCategory({ category_name: clean })
    if (res?.name) {
      form.value.asset_category = res.name
      await onCategoryChange()
    }
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Không tạo được danh mục mới'
  }
}

// D4 (ADR-IMM00-ASSETCODE): pattern parity với BE _ASSET_CODE_PATTERN ở ac_asset.py.
// Mã tài sản chỉ chứa chữ/số + . _ - / (không khoảng trắng, không unicode dấu).
const ASSET_CODE_PATTERN = /^[A-Za-z0-9._\-/]+$/

const assetCodeError = computed(() => {
  const raw = form.value.asset_code?.trim()
  if (!raw) return '' // trống = hợp lệ (BE tự sinh)
  return ASSET_CODE_PATTERN.test(raw)
    ? ''
    : 'Mã tài sản chỉ được chứa chữ, số và các ký tự . _ - / (không khoảng trắng, không dấu).'
})

async function submit() {
  categoryError.value = ''
  if (!form.value.asset_name?.trim()) {
    error.value = 'Tên thiết bị là bắt buộc'
    return
  }
  // B2 parity BE reqd=1: chặn gửi payload thiếu Danh mục — KHÔNG để BE trả 422 sau.
  if (!form.value.asset_category?.trim()) {
    categoryError.value = 'Vui lòng chọn Danh mục thiết bị'
    error.value = categoryError.value
    return
  }
  // D4: chặn sớm sai pattern asset_code (FE-parity với BE) trước khi gửi.
  if (assetCodeError.value) {
    error.value = assetCodeError.value
    return
  }
  // L-02: guard ngày/giá phía client (VI) — parity BE _validate_dates +
  // _validate_purchase_amount (VR-00-04/05/06). BE vẫn là guard quyền lực.
  const ve = firstError(
    notFutureError(form.value.purchase_date, 'Ngày mua không được ở tương lai (VR-00-04).'),
    dateOrderError(
      form.value.purchase_date, form.value.warranty_expiry_date,
      'Ngày hết hạn bảo hành phải >= ngày mua (VR-00-05).',
    ),
    nonNegativeError(form.value.gross_purchase_amount, 'Giá mua không được âm (VR-00-06).'),
  )
  if (ve) { error.value = ve; return }
  // Trim asset_code: '  TS-001  ' → 'TS-001' (parity test_asset_code_whitespace_trimmed).
  const trimmedCode = form.value.asset_code?.trim()
  if (trimmedCode) form.value.asset_code = trimmedCode
  saving.value = true
  error.value = null
  try {
    const res = await createAsset(form.value)
    if (res?.name) {
      clearDraft()
      router.push(`/assets/${res.name}`)
    }
    else error.value = 'Không thể lưu thiết bị. Vui lòng kiểm tra lại thông tin.'
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : String(e)
    // L-12: lần lưu thất bại KHÔNG giữ lại draft (tránh tái-áp dữ liệu lỗi ở
    // lần mở /new sau). Form trong RAM vẫn giữ để user sửa & thử lại.
    clearDraft()
  } finally {
    saving.value = false
  }
}

</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      back-to="/assets"
      title="Thêm thiết bị mới"
      :breadcrumb="[
        { label: 'Thiết bị', to: '/assets' },
        { label: 'Tạo mới' },
      ]"
    />

    <FormError :message="error" class="mb-4" />

    <form class="space-y-5" @submit.prevent="submit">
      <!-- Section: Thông tin cơ bản -->
      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Thông tin cơ bản</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="md:col-span-2">
            <label class="form-label">Tên thiết bị <span class="text-red-500">*</span></label>
            <input v-model="form.asset_name" type="text" class="form-input w-full" placeholder="VD: Máy X-quang Philips DR-X" required />
          </div>
          <!-- D1/D4 (ADR-IMM00-ASSETCODE): Mã tài sản = định danh nội bộ (PK), KHÁC Số serial NSX -->
          <div class="md:col-span-2">
            <label for="asset_code" class="form-label">Mã tài sản</label>
            <input
              id="asset_code"
              v-model="form.asset_code"
              type="text"
              class="form-input w-full font-mono"
              :class="{ 'border-red-400': assetCodeError }"
              placeholder="VD: TS-LAB-001 (để trống = hệ thống tự sinh)"
              autocomplete="off"
              :aria-invalid="!!assetCodeError"
              aria-describedby="asset_code_help"
            />
            <p id="asset_code_help" class="mt-1 text-xs text-slate-500">
              Để trống = hệ thống tự sinh; nhập = dùng làm mã định danh, không sửa được sau khi tạo.
            </p>
            <p v-if="assetCodeError" class="mt-1 text-xs text-red-600">{{ assetCodeError }}</p>
          </div>
          <div>
            <label class="form-label">Danh mục <span class="text-red-500">*</span></label>
            <SmartSelect
              v-model="form.asset_category"
              doctype="AC Asset Category"
              placeholder="Tìm danh mục..."
              :allow-create="true"
              @select="onCategoryChange"
              @clear="onCategoryChange"
              @create="onCreateCategory"
            />
            <p v-if="categoryError" class="mt-1 text-xs text-red-600" role="alert">{{ categoryError }}</p>
          </div>
          <div>
            <label class="form-label">
              Model thiết bị
              <span v-if="form.asset_category" class="text-[10px] font-normal text-blue-500 ml-1">(đã lọc theo danh mục)</span>
            </label>
            <SmartSelect
              v-model="form.device_model"
              doctype="IMM Device Model"
              :filters="form.asset_category ? { asset_category: form.asset_category } : undefined"
              placeholder="Tìm model..."
            />
          </div>
          <div>
            <label class="form-label">Khoa/Phòng</label>
            <SmartSelect v-model="form.department" doctype="AC Department" placeholder="Tìm khoa/phòng..." />
          </div>
          <div>
            <label class="form-label">Vị trí lắp đặt</label>
            <SmartSelect v-model="form.location" doctype="AC Location" placeholder="Tìm vị trí..." />
          </div>
          <div>
            <label class="form-label">Nhà cung cấp</label>
            <SmartSelect v-model="form.supplier" doctype="AC Supplier" placeholder="Tìm nhà cung cấp..." />
          </div>
          <div>
            <label class="form-label">Trạng thái ban đầu</label>
            <select v-model="form.lifecycle_status" class="form-select w-full">
              <option value="Commissioned">Đã tiếp nhận</option>
              <option value="Active">Đang hoạt động</option>
            </select>
          </div>
        </div>
      </div>

      <!-- Section: Mua sắm -->
      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Thông tin mua sắm</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label class="form-label">Ngày mua</label>
            <DateInput v-model="form.purchase_date" class="form-input w-full" />
          </div>
          <div>
            <label class="form-label">Giá mua (VND)</label>
            <CurrencyInput v-model="form.gross_purchase_amount" aria-label="Giá mua (VND)" class="form-input w-full" />
          </div>
          <div>
            <label class="form-label">Ngày bảo hành hết hạn</label>
            <DateInput v-model="form.warranty_expiry_date" class="form-input w-full" />
          </div>
          <div>
            <label class="form-label">Ngày nghiệm thu</label>
            <DateInput v-model="form.commissioning_date" class="form-input w-full" />
          </div>
        </div>
      </div>

      <!-- Section: Nhận dạng HTM -->
      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Nhận dạng thiết bị y tế / Pháp lý</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <!-- D1/D4: Số serial NSX = field nghiệp vụ riêng, KHÔNG phải mã định danh tài sản -->
          <div>
            <label for="manufacturer_sn" class="form-label">Số serial NSX</label>
            <input id="manufacturer_sn" v-model="form.manufacturer_sn" type="text" class="form-input w-full font-mono" placeholder="SN-XXXX-0001" aria-describedby="manufacturer_sn_help" />
            <p id="manufacturer_sn_help" class="mt-1 text-xs text-slate-500">
              Số serial của nhà sản xuất (NSX). Field nghiệp vụ — KHÔNG phải mã định danh tài sản.
            </p>
          </div>
          <div>
            <label class="form-label">Mã UDI</label>
            <input v-model="form.udi_code" type="text" class="form-input w-full font-mono" />
          </div>
          <!-- P1-E8 (IMM-10, BR-10-17/27): định danh sản xuất dùng đối chiếu thu hồi. -->
          <div>
            <label for="udi_di" class="form-label">UDI-DI (mã thiết bị)</label>
            <input id="udi_di" v-model="form.udi_di" type="text" class="form-input w-full font-mono" data-testid="inp-udi-di" />
          </div>
          <div>
            <label for="udi_pi" class="form-label">UDI-PI (mã sản xuất)</label>
            <input id="udi_pi" v-model="form.udi_pi" type="text" class="form-input w-full font-mono" />
          </div>
          <div>
            <label for="lot_no" class="form-label">Số lô</label>
            <input id="lot_no" v-model="form.lot_no" type="text" class="form-input w-full font-mono" data-testid="inp-lot-no" />
          </div>
          <div>
            <label for="manufacturing_date" class="form-label">Ngày sản xuất</label>
            <input id="manufacturing_date" v-model="form.manufacturing_date" type="date" class="form-input w-full" />
          </div>
          <div>
            <label for="software_version" class="form-label">Phiên bản phần mềm</label>
            <input id="software_version" v-model="form.software_version" type="text" class="form-input w-full font-mono" />
          </div>
          <div>
            <label class="form-label">
              Mã GMDN
              <span v-if="form.device_model" class="ml-1 text-[10px] font-normal text-blue-500">(tự điền từ model)</span>
            </label>
            <input v-model="form.gmdn_code" type="text" class="form-input w-full" placeholder="Kế thừa từ Model thiết bị" />
          </div>
          <div>
            <label class="form-label">
              Loại TTBYT (NĐ98)
              <span class="ml-1 text-[10px] font-normal text-blue-500">(theo model — chỉ đọc)</span>
            </label>
            <div class="form-input w-full bg-gray-50 text-gray-700" data-testid="asset-byt-class">
              {{ bytDeviceClassLabel(modelBytClass) }}
            </div>
          </div>
          <div>
            <label class="form-label">Số đăng ký Bộ Y tế</label>
            <input v-model="form.byt_reg_no" type="text" class="form-input w-full" />
          </div>
          <div>
            <label class="form-label">Hạn đăng ký Bộ Y tế</label>
            <DateInput v-model="form.byt_reg_expiry" class="form-input w-full" />
          </div>
        </div>
      </div>

      <!-- Section: Bảo trì / Hiệu chuẩn -->
      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">
          Lịch bảo trì & Hiệu chuẩn
          <span v-if="form.device_model" class="text-[10px] font-normal text-blue-500 ml-2">(tự điền từ model — có thể chỉnh)</span>
        </h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="flex items-center gap-3">
            <input id="pm_check" v-model="form.is_pm_required" type="checkbox" :true-value="1" :false-value="0" class="h-4 w-4 text-blue-600 rounded" />
            <label for="pm_check" class="text-sm text-slate-700">Yêu cầu bảo trì định kỳ</label>
          </div>
          <div v-if="form.is_pm_required">
            <label class="form-label">Chu kỳ bảo trì (ngày)</label>
            <input v-model.number="form.pm_interval_days" type="number" min="1" class="form-input w-full" />
          </div>
          <div class="flex items-center gap-3">
            <input id="cal_check" v-model="form.is_calibration_required" type="checkbox" :true-value="1" :false-value="0" class="h-4 w-4 text-blue-600 rounded" />
            <label for="cal_check" class="text-sm text-slate-700">Yêu cầu hiệu chuẩn</label>
          </div>
          <div v-if="form.is_calibration_required">
            <label class="form-label">Chu kỳ hiệu chuẩn (ngày)</label>
            <input v-model.number="form.calibration_interval_days" type="number" min="1" class="form-input w-full" />
          </div>
        </div>
      </div>

      <!-- Actions -->
      <div class="flex gap-3 justify-end">
        <button type="button" class="btn-ghost" @click="router.push('/assets')">Huỷ</button>
        <button type="submit" class="btn-primary" :disabled="saving">
          {{ saving ? 'Đang lưu...' : 'Lưu thiết bị' }}
        </button>
      </div>
    </form>
  </div>
</template>
