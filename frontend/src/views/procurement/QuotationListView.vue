<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Hỏi giá (IMM-03): bệnh viện gửi yêu cầu cho nhà cung cấp; nhà cung cấp mở cùng danh
// sách này nhưng máy chủ chỉ trả phiếu của công ty họ.
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import '@/assets/styles/list-view.css'
import BaseModal from '@/components/common/BaseModal.vue'
import BasePagination from '@/components/common/BasePagination.vue'
import DateInput from '@/components/common/DateInput.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { createQuotation, listQuotations } from '@/api/supplierPortal'
import { useApi } from '@/composables/useApi'
import { useCapabilities } from '@/composables/useCapabilities'
import { useLoad } from '@/composables/useLoad'
import { formatCurrency, formatDate } from '@/utils/formatters'

const api = useApi()
const router = useRouter()
const { can } = useCapabilities()
const canCreate = computed(() => can('quotation.create'))
const status = ref('')
const page = ref(1)
const { data, loading, error, reload } = useLoad(() => listQuotations(status.value, page.value))
function filter(): void { page.value = 1; void reload() }
function go(p: number): void { page.value = p; void reload() }

const creating = ref(false)
const form = reactive({ supplier: '', title: '', reply_by: '', items: [{ item_name: '', qty: 1, uom: '' }] })
const ready = computed(() => form.supplier && form.title.trim() && form.reply_by && form.items.every((i) => i.item_name.trim() && i.qty > 0))
async function send(): Promise<void> {
  const got = await api.run(() => createQuotation({ ...form }), { successMessage: 'Đã gửi hỏi giá' })
  if (got) void router.push(`/quotations/${got.name}`)
}
</script>

<template>
  <ListPageShell
    :loading="loading" :error-message="error" :is-empty="!data?.items.length"
    empty-title="Chưa có phiếu hỏi giá nào" empty-hint="Phiếu hỏi giá gửi thẳng cho nhà cung cấp, họ trả lời ngay trên phần mềm." @retry="reload"
  >
    <template #header>
      <PageHeader title="Hỏi giá nhà cung cấp">
        <template #actions><button v-if="canCreate" type="button" class="btn-primary" @click="creating = true">Hỏi giá mới</button></template>
      </PageHeader>
    </template>
    <template #filters>
      <div class="mb-3 flex items-center gap-2">
        <label for="q-status" class="text-base">Trạng thái</label>
        <select id="q-status" v-model="status" class="form-select w-auto" @change="filter">
          <option value="">Tất cả</option><option value="Chờ báo giá">Chờ báo giá</option><option value="Đã báo giá">Đã báo giá</option><option value="Đã đóng">Đã đóng</option>
        </select>
      </div>
    </template>
    <template #empty-action><button v-if="canCreate" type="button" class="btn-primary" @click="creating = true">Hỏi giá mới</button></template>

    <table class="data-table">
      <thead><tr><th>Nội dung</th><th>Nhà cung cấp</th><th>Hạn trả lời</th><th>Trạng thái</th><th class="num">Tổng báo giá</th></tr></thead>
      <tbody>
        <tr v-for="q in data?.items" :key="q.name">
          <td><router-link :to="`/quotations/${q.name}`" class="font-medium text-brand-600 underline">{{ q.title }}</router-link><span class="block text-sm text-slate-600">{{ q.name }}</span></td>
          <td>{{ q.supplier_name }}</td>
          <td :class="{ 'font-semibold text-danger-700': q.late }">{{ formatDate(q.reply_by) }}{{ q.late ? ', đã quá hạn' : '' }}</td>
          <td>{{ q.status }}</td>
          <td class="num">{{ q.total_amount ? formatCurrency(q.total_amount) : '' }}</td>
        </tr>
      </tbody>
    </table>
    <template #pagination><BasePagination v-if="(data?.pagination.total_pages ?? 0) > 1" :pagination="data!.pagination" @page-change="go" /></template>
  </ListPageShell>

  <BaseModal v-if="creating" title="Hỏi giá mới" size="lg" :error="api.lastError.value?.message" @close="creating = false">
    <form id="q-form" class="space-y-4" @submit.prevent="send">
      <div class="grid gap-4 sm:grid-cols-2">
        <div><label for="q-sup" class="form-label">Nhà cung cấp</label><SmartSelect id="q-sup" v-model="form.supplier" doctype="AC Supplier" placeholder="Chọn nhà cung cấp" /></div>
        <div><label for="q-by" class="form-label">Hạn trả lời</label><DateInput class="form-input w-full" id="q-by" v-model="form.reply_by" /></div>
      </div>
      <div><label for="q-title" class="form-label">Hỏi giá để làm gì</label><input id="q-title" v-model="form.title" class="form-input" placeholder="Ví dụ: thay bo nguồn máy thở"></div>
      <fieldset>
        <legend class="form-label">Hàng cần mua</legend>
        <div v-for="(i, n) in form.items" :key="n" class="mb-2 grid grid-cols-[1fr_5.5rem_6rem_auto] gap-2">
          <input v-model="i.item_name" class="form-input" :aria-label="`Tên hàng ${n + 1}`" placeholder="Tên hàng, mã, quy cách">
          <input v-model.number="i.qty" type="number" min="0.01" step="any" class="form-input" :aria-label="`Số lượng ${n + 1}`">
          <input v-model="i.uom" class="form-input" :aria-label="`Đơn vị ${n + 1}`" placeholder="Đơn vị">
          <button type="button" class="btn-secondary" :disabled="form.items.length === 1" :aria-label="`Bỏ dòng ${n + 1}`" @click="form.items.splice(n, 1)">Bỏ</button>
        </div>
        <button type="button" class="btn-secondary" @click="form.items.push({ item_name: '', qty: 1, uom: '' })">Thêm hàng</button>
      </fieldset>
    </form>
    <template #footer>
      <button type="button" class="btn-secondary" @click="creating = false">Bỏ</button>
      <button type="submit" form="q-form" class="btn-primary" :disabled="!ready || api.loading.value">Gửi hỏi giá</button>
    </template>
  </BaseModal>
</template>
