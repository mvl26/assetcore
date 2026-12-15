<script setup lang="ts">
import DateInput from '@/components/common/DateInput.vue'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getAsset, updateAsset } from '@/api/imm00'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import type { AcAsset } from '@/types/imm00'
import { bytDeviceClassLabel } from '@/constants/labels'

const props = defineProps<{ id: string }>()
const router = useRouter()

const saving = ref(false)
const loading = ref(false)
const error = ref<string | null>(null)
const form = ref<Partial<AcAsset>>({})

async function load() {
  loading.value = true
  try {
    const res = await getAsset(props.id) as unknown as AcAsset
    if (res) form.value = { ...res }
  } finally { loading.value = false }
}

async function submit() {
  if (!form.value.asset_name?.trim()) { error.value = 'Tên thiết bị là bắt buộc'; return }
  saving.value = true; error.value = null
  try {
    await updateAsset(props.id, form.value)
    router.push(`/assets/${props.id}`)
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally { saving.value = false }
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in">
    <PageHeader
      :back-to="`/assets/${id}`"
      back-label="← Chi tiết"
      :title="form.asset_name ? `Chỉnh sửa: ${form.asset_name}` : 'Chỉnh sửa thiết bị'"
      :breadcrumb="[
        { label: 'Thiết bị', to: '/assets' },
        { label: form.asset_name || id, to: `/assets/${id}` },
        { label: 'Sửa' },
      ]"
    />

    <div v-if="loading" class="card p-8 text-center text-slate-400">Đang tải...</div>
    <div v-else-if="error" class="alert-error mb-4">{{ error }}</div>

    <form v-if="!loading" class="space-y-5" @submit.prevent="submit">
      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Thông tin cơ bản</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="md:col-span-2">
            <label class="form-label">Tên thiết bị <span class="text-red-500">*</span></label>
            <input v-model="form.asset_name" type="text" class="form-input w-full" required />
          </div>
          <!-- D3/D4 (ADR-IMM00-ASSETCODE): Mã tài sản IMMUTABLE sau khi tạo → read-only -->
          <div class="md:col-span-2">
            <label for="asset_code" class="form-label">Mã tài sản</label>
            <input
              id="asset_code"
              :value="form.asset_code"
              type="text"
              class="form-input w-full font-mono bg-slate-50 text-slate-500 cursor-not-allowed"
              readonly
              aria-readonly="true"
              aria-describedby="asset_code_help"
              title="Mã định danh, không sửa được sau khi tạo"
            />
            <p id="asset_code_help" class="mt-1 text-xs text-slate-500">
              Mã định danh, không sửa được sau khi tạo.
            </p>
          </div>
          <div>
            <label class="form-label">Danh mục</label>
            <SmartSelect v-model="form.asset_category" doctype="AC Asset Category" placeholder="Tìm danh mục..." />
          </div>
          <div>
            <label class="form-label">Model thiết bị</label>
            <SmartSelect v-model="form.device_model" doctype="IMM Device Model" placeholder="Tìm model..." />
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
            <label class="form-label">Kỹ thuật viên phụ trách</label>
            <ApproverSelect v-model="form.responsible_technician" context="user" placeholder="Chọn kỹ thuật viên..." />
          </div>
        </div>
      </div>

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

      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Nhận dạng và Pháp lý Thiết bị Y tế</h2>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <!-- D1/D4: Số serial NSX = field nghiệp vụ riêng, KHÔNG phải mã định danh tài sản -->
          <div>
            <label for="manufacturer_sn" class="form-label">Số serial NSX</label>
            <input id="manufacturer_sn" v-model="form.manufacturer_sn" type="text" class="form-input w-full font-mono" aria-describedby="manufacturer_sn_help" />
            <p id="manufacturer_sn_help" class="mt-1 text-xs text-slate-500">
              Số serial của nhà sản xuất (NSX). Field nghiệp vụ — KHÔNG phải mã định danh tài sản.
            </p>
          </div>
          <div>
            <label class="form-label">Mã định danh thiết bị (UDI)</label>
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
            <label class="form-label">Mã QR nội bộ <span class="ml-1 text-[10px] font-normal text-blue-500">(hệ thống cấp — chỉ đọc)</span></label>
            <div class="form-input w-full bg-gray-50 text-gray-700 font-mono">{{ form.internal_tag_qr || '—' }}</div>
          </div>
          <div>
            <label class="form-label">Mã danh mục thiết bị y tế (GMDN)</label>
            <input v-model="form.gmdn_code" type="text" class="form-input w-full" />
          </div>
          <div>
            <label class="form-label">
              Loại TTBYT (NĐ98)
              <span class="ml-1 text-[10px] font-normal text-blue-500">(theo model — chỉ đọc)</span>
            </label>
            <div class="form-input w-full bg-gray-50 text-gray-700" data-testid="asset-byt-class">
              {{ bytDeviceClassLabel(form.byt_device_class) }}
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

      <div class="card p-5">
        <h2 class="text-sm font-semibold text-slate-700 mb-4 pb-2 border-b border-slate-100">Lịch bảo trì & Hiệu chuẩn</h2>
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

      <div class="flex gap-3 justify-end">
        <button type="button" class="btn-ghost" @click="router.push(`/assets/${id}`)">Huỷ</button>
        <button type="submit" class="btn-primary" :disabled="saving">
          {{ saving ? 'Đang lưu...' : 'Cập nhật' }}
        </button>
      </div>
    </form>
  </div>
</template>
