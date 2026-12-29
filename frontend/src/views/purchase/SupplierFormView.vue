<script setup lang="ts">
import DateInput from '@/components/common/DateInput.vue'
import FormError from '@/components/common/FormError.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCapabilities } from '@/composables/useCapabilities'
import { getSupplier, createSupplier, updateSupplier, deleteSupplier } from '@/api/imm00'
import type { AcSupplier } from '@/types/imm00'
import { listPurchases } from '@/api/purchase'
import type { Purchase } from '@/api/purchase'
import { useFormDraft } from '@/composables/useFormDraft'
import { emailError, dateOrderError, firstError } from '@/utils/formValidation'

const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const isEdit = computed(() => !!route.params.id)
const name = computed(() => route.params.id as string | undefined)

const form = ref<Partial<AcSupplier> & Record<string, string | number | null | undefined>>({
  supplier_name: '',
  vendor_type: 'Distributor',
  country: 'Vietnam',
  email_id: '',
  phone: '',
  mobile_no: '',
  address: '',
  tax_id: '',
  website: '',
  contract_start: '',
  contract_end: '',
  iso_13485_cert: '',
  iso_13485_expiry: '',
  iso_17025_cert: '',
  iso_17025_expiry: '',
  is_active: 1,
})
const { clear: clearDraft } = useFormDraft('supplier-create', form, { enabled: !isEdit.value })
const loading = ref(false)
const saving = ref(false)
const err = ref('')
const purchases = ref<Purchase[]>([])
const purchasesTotal = ref(0)

async function load() {
  if (!isEdit.value || !name.value) return
  loading.value = true
  try {
    const [res, pur] = await Promise.all([
      getSupplier(name.value),
      listPurchases({ supplier: name.value, page_size: 10 }),
    ])
    if (res) form.value = { ...(res as unknown as AcSupplier) }
    purchases.value = pur.data
    purchasesTotal.value = pur.total
  } finally { loading.value = false }
}

function vnd(v?: number) {
  if (!v) return '—'
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND', maximumFractionDigits: 0 }).format(v)
}
function formatDate(d?: string) { return d ? new Date(d).toLocaleDateString('vi-VN') : '—' }
const STATUS_LABELS: Record<string, string> = {
  Draft: 'Nháp', Submitted: 'Đã duyệt', Received: 'Đã nhận', Cancelled: 'Đã huỷ',
}
const STATUS_CLASS: Record<string, string> = {
  Draft: 'bg-slate-100 text-slate-600',
  Submitted: 'bg-blue-50 text-blue-700',
  Received: 'bg-emerald-50 text-emerald-700',
  Cancelled: 'bg-red-50 text-red-700',
}

async function save() {
  // L-01/L-09: chặn sớm phía client (VI) thay vì để BE trả lỗi sau round-trip.
  // BE controller vẫn là guard quyền lực (defense in depth) — đây chỉ là UX.
  const ve = firstError(
    emailError(form.value.email_id, 'Email liên hệ'),
    dateOrderError(
      form.value.contract_start, form.value.contract_end,
      'Ngày kết thúc hợp đồng phải >= ngày bắt đầu',
    ),
  )
  if (ve) { err.value = ve; return }

  saving.value = true; err.value = ''
  try {
    if (isEdit.value && name.value) {
      await updateSupplier(name.value, form.value)
      clearDraft()
      router.push(`/suppliers/${name.value}`)
    } else {
      await createSupplier(form.value)
      clearDraft()
      router.push('/suppliers')
    }
  } catch (e: unknown) {
    err.value = (e as Error).message || 'Lỗi lưu'
    // L-12: lần lưu thất bại KHÔNG giữ lại draft (tránh tái-áp dữ liệu lỗi /
    // nối chuỗi ở lần mở /new sau). Form trong RAM vẫn giữ để user sửa & thử lại.
    clearDraft()
  }
  finally { saving.value = false }
}

async function remove() {
  if (!name.value || !confirm(`Xóa nhà cung cấp "${name.value}"?`)) return
  try {
    await deleteSupplier(name.value)
    router.push('/suppliers')
  } catch (e: unknown) { err.value = (e as Error).message || 'Không thể xóa' }
}

onMounted(load)
</script>

<template>
  <div class="page-container animate-fade-in space-y-5">
    <PageHeader
      :back-to="isEdit && name ? `/suppliers/${name}` : '/suppliers'"
      :back-label="isEdit ? '← Chi tiết' : '← Danh sách'"
      :title="isEdit ? `Sửa nhà cung cấp — ${name}` : 'Thêm nhà cung cấp'"
      :breadcrumb="[
        { label: 'Nhà cung cấp', to: '/suppliers' },
        ...(isEdit && name ? [{ label: name, to: `/suppliers/${name}` }] : []),
        { label: isEdit ? 'Sửa' : 'Thêm mới' },
      ]"
    >
      <template #actions>
        <button v-if="isEdit" class="text-red-600 hover:text-red-800 text-sm font-medium" @click="remove">Xóa</button>
      </template>
    </PageHeader>

    <FormError :message="err" />

    <div v-if="loading" class="text-center text-gray-400 py-12">Đang tải...</div>
    <template v-else>
    <div class="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="col-span-2">
          <label class="block text-sm font-medium text-gray-700 mb-1">Tên nhà cung cấp *</label>
          <input v-model="form.supplier_name" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Loại nhà cung cấp</label>
          <select v-model="form.vendor_type" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm">
            <option value="Manufacturer">Nhà sản xuất</option>
            <option value="Distributor">Nhà phân phối</option>
            <option value="Service Provider">Dịch vụ</option>
            <option value="Calibration Lab">Phòng hiệu chuẩn</option>
          </select>
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Quốc gia</label>
          <input v-model="form.country" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Email liên hệ</label>
          <input v-model="form.email_id" type="email" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Điện thoại bàn</label>
          <input v-model="form.phone" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Di động</label>
          <input v-model="form.mobile_no" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Trang web</label>
          <input v-model="form.website" type="url" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div class="col-span-2">
          <label class="block text-sm font-medium text-gray-700 mb-1">Địa chỉ</label>
          <textarea v-model="form.address" rows="2" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"></textarea>
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Mã số thuế</label>
          <input v-model="form.tax_id" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Hợp đồng từ</label>
          <DateInput v-model="form.contract_start" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Hợp đồng đến</label>
          <DateInput v-model="form.contract_end" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Chứng chỉ ISO 13485</label>
          <input v-model="form.iso_13485_cert" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">ISO 13485 hết hạn</label>
          <DateInput v-model="form.iso_13485_expiry" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">Chứng chỉ ISO 17025</label>
          <input v-model="form.iso_17025_cert" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-1">ISO 17025 hết hạn</label>
          <DateInput v-model="form.iso_17025_expiry" class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm" />
        </div>
      </div>
      <label class="flex items-center gap-2 text-sm">
        <input v-model="form.is_active" type="checkbox" :true-value="1" :false-value="0" /> Đang hoạt động
      </label>

      <div class="flex justify-end gap-2 pt-4 border-t border-gray-100">
        <button class="btn-secondary" @click="router.push('/suppliers')">Hủy</button>
        <button :disabled="saving" class="btn-primary" @click="save">
          {{ saving ? 'Đang lưu...' : (isEdit ? 'Cập nhật' : 'Tạo mới') }}
        </button>
      </div>
    </div>

    <!-- Purchase history (edit mode only) -->
    <div v-if="isEdit" class="card p-5">
      <div class="flex items-center justify-between mb-4 pb-2 border-b border-slate-100">
        <h2 class="text-sm font-semibold text-slate-700">Lịch sử đơn hàng mua</h2>
        <div class="flex items-center gap-3">
          <span class="text-xs text-slate-400">{{ purchasesTotal }} đơn</span>
          <button
class="text-xs text-blue-600 hover:underline"
                  v-if="can('purchase.create')"
                  @click="router.push('/purchases/new')">
+ Tạo đơn hàng
</button>
        </div>
      </div>
      <div v-if="!purchases.length" class="py-8 text-center text-slate-400 text-sm">
        Nhà cung cấp này chưa có đơn hàng nào
      </div>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="text-xs text-slate-400 border-b border-slate-100">
              <th class="py-2 text-left font-medium">Mã đơn</th>
              <th class="py-2 text-left font-medium">Ngày đặt</th>
              <th class="py-2 text-left font-medium">Số hóa đơn</th>
              <th class="py-2 text-right font-medium">Tổng giá trị</th>
              <th class="py-2 text-center font-medium">Trạng thái</th>
            </tr>
          </thead>
          <tbody>
            <tr
v-for="p in purchases" :key="p.name"
                class="border-b border-slate-50 hover:bg-slate-50 cursor-pointer transition-colors"
                @click="router.push(`/purchases/${p.name}`)">
              <td class="py-2.5 font-mono text-xs text-blue-600 hover:underline">{{ p.name }}</td>
              <td class="py-2.5 text-slate-600 text-xs">{{ formatDate(p.purchase_date) }}</td>
              <td class="py-2.5 font-mono text-xs text-slate-500">{{ p.invoice_no || '—' }}</td>
              <td class="py-2.5 text-right font-semibold text-slate-800">{{ vnd(p.total_value) }}</td>
              <td class="py-2.5 text-center">
                <span
class="text-xs px-2 py-0.5 rounded-full font-medium"
                      :class="STATUS_CLASS[p.status] || 'bg-slate-100 text-slate-600'">
                  {{ STATUS_LABELS[p.status] || p.status }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="purchasesTotal > 10" class="pt-3 text-center">
          <button
class="text-xs text-blue-600 hover:underline"
                  @click="router.push(`/purchases?supplier=${name}`)">
            Xem tất cả {{ purchasesTotal }} đơn hàng →
          </button>
        </div>
      </div>
    </div>
    </template>
  </div>
</template>
