<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-05 P1-E1 #22 (BR-05-34, NĐ98 Đ4–Đ7) — "Danh mục thiết bị theo loại A/B/C/D".
// Một dòng / (loại × khoa × model): số lượng, số lưu hành, hạn số lưu hành. Lọc khoa, nhóm,
// loại, trạng thái; đếm theo loại (đủ A–D, kể cả 0). Xuất CSV đúng bảng đang xem.
// Không chọn trạng thái ⇒ server bỏ tài sản đã thanh lý.
import { computed, onMounted, reactive, ref } from 'vue'
import { getDeviceClassRegister } from '@/api/imm05'
import { toApiError } from '@/api/errors'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import {
  BYT_DEVICE_CLASS_COLOR, BYT_DEVICE_CLASS_OPTIONS, LIFECYCLE_STATUS_LABEL, bytDeviceClassLabel,
} from '@/constants/labels'
import { formatDate } from '@/utils/formatters'
import { toCsv } from '@/utils/csv'
import { saveBlob } from '@/utils/saveBlob'
import type { DeviceClassRegister, DeviceClassRegisterRow } from '@/types/imm05'

const filters = reactive({ byt_device_class: '', department: '', asset_category: '', lifecycle_status: '' })
const data = ref<DeviceClassRegister | null>(null)
const loading = ref(false)
const error = ref('')

const statusOptions = Object.entries(LIFECYCLE_STATUS_LABEL)
const SOURCE_LABEL: Record<string, string> = {
  'Asset Document': 'Hồ sơ lưu hành',
  'Device Model': 'Model thiết bị',
}

const rows = computed<DeviceClassRegisterRow[]>(() => data.value?.rows ?? [])

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    data.value = await getDeviceClassRegister({ ...filters })
  } catch (e) {
    data.value = null
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

function resetFilters(): void {
  Object.assign(filters, { byt_device_class: '', department: '', asset_category: '', lifecycle_status: '' })
  void load()
}

function sourceLabel(src: string): string {
  return SOURCE_LABEL[src] ?? 'Chưa có'
}

/** Xuất CSV (mở bằng Excel) — đúng các dòng đang xem, kèm dòng tổng theo loại. */
function exportCsv(): void {
  if (!data.value) return
  const head = ['Loại', 'Khoa', 'Model', 'Hãng sản xuất', 'Số lượng', 'Số lưu hành',
    'Hạn số lưu hành', 'Nguồn số lưu hành']
  const body = rows.value.map(r => [
    r.byt_device_class || 'Chưa phân loại', r.department_name || '', r.model_name,
    r.manufacturer, r.asset_count, r.registration_no,
    r.registration_expiry ? formatDate(r.registration_expiry) : '', sourceLabel(r.registration_source),
  ])
  const summary = data.value.by_class.map(c => [
    `Tổng loại ${c.byt_device_class || 'chưa phân loại'}`, `${c.department_count} khoa`,
    `${c.model_count} model`, '', c.asset_count, '', '', '',
  ])
  const csv = toCsv([head, ...body, [], ...summary, ['Tổng cộng', '', '', '', data.value.total_assets, '', '', '']])
  saveBlob(new Blob([csv], { type: 'text/csv;charset=utf-8' }), 'danh-muc-thiet-bi-theo-loai.csv')
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in" data-testid="device-class-register">
    <PageHeader
      title="Danh mục thiết bị theo loại A/B/C/D"
      subtitle="Phân loại trang thiết bị y tế theo NĐ 98/2021/NĐ-CP Đ4–Đ7: số lượng, số lưu hành và hạn theo khoa.">
      <template #actions>
        <button class="btn-primary text-sm" :disabled="loading || !rows.length" data-testid="dcr-export"
          @click="exportCsv">Xuất Excel</button>
      </template>
    </PageHeader>

    <form class="card mb-3 flex flex-wrap items-end gap-2 p-3" @submit.prevent="load">
      <label for="dcr-class" class="text-sm">Loại
        <select id="dcr-class" v-model="filters.byt_device_class" class="form-input" data-testid="dcr-class">
          <option value="">Mọi loại</option>
          <option v-for="c in BYT_DEVICE_CLASS_OPTIONS" :key="c" :value="c">{{ bytDeviceClassLabel(c) }}</option>
        </select>
      </label>
      <div class="min-w-48 text-sm">Khoa
        <SmartSelect id="dcr-dept" v-model="filters.department" doctype="AC Department" placeholder="Toàn viện" />
      </div>
      <div class="min-w-48 text-sm">Nhóm thiết bị
        <SmartSelect id="dcr-cat" v-model="filters.asset_category" doctype="AC Asset Category" placeholder="Mọi nhóm" />
      </div>
      <label for="dcr-status" class="text-sm">Trạng thái
        <select id="dcr-status" v-model="filters.lifecycle_status" class="form-input" data-testid="dcr-status">
          <option value="">Đang quản lý (trừ đã thanh lý)</option>
          <option v-for="[code, label] in statusOptions" :key="code" :value="code">{{ label }}</option>
        </select>
      </label>
      <button type="submit" class="btn-secondary text-sm" :disabled="loading">Xem báo cáo</button>
    </form>

    <div v-if="loading" class="card space-y-2 p-4" aria-busy="true" data-testid="dcr-loading">
      <div class="h-4 w-1/2 animate-pulse rounded bg-slate-200" />
      <div class="h-24 w-full animate-pulse rounded bg-slate-200" />
      <span class="sr-only">Đang lập báo cáo…</span>
    </div>

    <div v-else-if="error" class="card p-4 text-sm text-red-700" role="alert" data-testid="dcr-error">
      {{ error }}
      <button class="btn-ghost ml-2 text-sm" @click="load">Thử lại</button>
    </div>

    <template v-else-if="data">
      <div class="mb-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4" data-testid="dcr-summary">
        <div v-for="c in data.by_class" :key="c.byt_device_class || '-'" class="card p-3"
          data-testid="dcr-summary-card">
          <span class="rounded px-2 py-0.5 text-xs font-medium"
            :class="BYT_DEVICE_CLASS_COLOR[c.byt_device_class] || 'bg-slate-100 text-slate-700'">
            {{ bytDeviceClassLabel(c.byt_device_class) }}
          </span>
          <p class="mt-2 text-2xl font-semibold">{{ c.asset_count }}</p>
          <p class="text-xs text-slate-500">{{ c.model_count }} model · {{ c.department_count }} khoa</p>
        </div>
      </div>

      <p v-if="!rows.length" class="card p-6 text-center text-sm text-slate-500" data-testid="dcr-empty">
        Không có thiết bị nào khớp bộ lọc. Đổi bộ lọc hoặc
        <button type="button" class="btn-ghost text-sm" @click="resetFilters">xoá bộ lọc</button>.
      </p>
      <div v-else class="card overflow-x-auto">
        <table class="data-table" data-testid="dcr-table">
          <thead>
            <tr><th>Loại</th><th>Khoa</th><th>Model</th><th>Hãng sản xuất</th><th class="num">Số lượng</th>
              <th>Số lưu hành</th><th>Hạn số lưu hành</th><th>Nguồn</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="`${r.byt_device_class}|${r.department}|${r.device_model}`" data-testid="dcr-row">
              <td>{{ r.byt_device_class || 'Chưa phân loại' }}</td>
              <td>{{ r.department_name || '—' }}</td>
              <td>
                <RouterLink :to="`/device-models/${encodeURIComponent(r.device_model)}`" class="text-blue-700 hover:underline">
                  {{ r.model_name }}
                </RouterLink>
              </td>
              <td>{{ r.manufacturer || '—' }}</td>
              <td class="num">{{ r.asset_count }}</td>
              <td>{{ r.registration_no || '—' }}</td>
              <td>{{ r.registration_expiry ? formatDate(r.registration_expiry) : '—' }}</td>
              <td>{{ sourceLabel(r.registration_source) }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="font-semibold" data-testid="dcr-total">
              <td colspan="4">Tổng cộng</td>
              <td class="num">{{ data.total_assets }}</td>
              <td colspan="3" />
            </tr>
          </tfoot>
        </table>
      </div>
    </template>
  </div>
</template>
