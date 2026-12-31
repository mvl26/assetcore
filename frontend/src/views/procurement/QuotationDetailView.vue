<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Một phiếu hỏi giá: nhà cung cấp nhập đơn giá, bệnh viện xem và đóng phiếu.
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import '@/assets/styles/list-view.css'
import CurrencyInput from '@/components/common/CurrencyInput.vue'
import DetailPageShell from '@/components/common/DetailPageShell.vue'
import { closeQuotation, getQuotation, submitQuotation, type Quotation, type QuotationItem } from '@/api/supplierPortal'
import { useApi } from '@/composables/useApi'
import { useDetailAccess } from '@/composables/useDetailAccess'
import { formatCurrency, formatDate, formatDateTime } from '@/utils/formatters'

const props = defineProps<{ id: string }>()
const api = useApi()
const router = useRouter()
const failure = ref<unknown>(null)
const { kind: errorKind, message: errorMessage } = useDetailAccess(() => failure.value)
const doc = ref<Quotation | null>(null)
const loading = ref(true)
const items = ref<QuotationItem[]>([])
const note = ref('')
const total = computed(() => items.value.reduce((s, i) => s + i.qty * (i.unit_price || 0), 0))
const ready = computed(() => items.value.every((i) => i.unit_price > 0))

function show(q: Quotation): void {
  doc.value = q
  items.value = q.items.map((i) => ({ ...i }))
  note.value = q.supplier_note
}
async function load(): Promise<void> {
  loading.value = true
  failure.value = null
  try { show(await getQuotation(props.id)) } catch (e: unknown) { doc.value = null; failure.value = e } finally { loading.value = false }
}
onMounted(load)
watch(() => props.id, load)

async function send(): Promise<void> {
  const got = await api.run(() => submitQuotation(props.id, items.value, note.value), { successMessage: 'Đã gửi báo giá' })
  if (got) show(got)
}
async function close(): Promise<void> {
  const got = await api.run(() => closeQuotation(props.id), { successMessage: 'Đã đóng phiếu hỏi giá' })
  if (got) show(got)
}
</script>

<template>
  <DetailPageShell
    :loading="loading" :error-kind="errorKind" :error-message="errorMessage" :doc="doc"
    entity-label="phiếu hỏi giá" :record-id="id" back-label="Về danh sách hỏi giá" @retry="load" @back="router.push('/quotations')"
  >
    <template #title>
      <div>
        <button type="button" class="text-base text-brand-600 underline" @click="router.push('/quotations')">← Danh sách hỏi giá</button>
        <h1 class="text-3xl font-bold text-slate-900">{{ doc?.title || 'Phiếu hỏi giá' }}</h1>
        <p v-if="doc" class="mt-1 text-base text-slate-600">{{ doc.name }} · {{ doc.supplier_name }} · hạn trả lời {{ formatDate(doc.reply_by) }} · {{ doc.status }}</p>
      </div>
    </template>
    <form v-if="doc" class="card space-y-4" @submit.prevent="send">
      <div class="overflow-x-auto">
        <table class="data-table">
          <thead><tr><th>Hàng</th><th class="num">Số lượng</th><th class="num">Đơn giá</th><th class="num">Giao trong</th><th class="num">Thành tiền</th></tr></thead>
          <tbody>
            <tr v-for="i in items" :key="i.row">
              <td class="font-medium">{{ i.item_name }}</td>
              <td class="num">{{ i.qty }} {{ i.uom }}</td>
              <td class="num"><CurrencyInput v-if="doc.can_quote" class="form-input w-full min-w-[9rem] text-right" v-model="i.unit_price" :aria-label="`Đơn giá ${i.item_name}`" /><template v-else>{{ i.unit_price ? formatCurrency(i.unit_price) : 'Chưa có' }}</template></td>
              <td class="num"><input v-if="doc.can_quote" v-model.number="i.delivery_days" type="number" min="0" class="form-input inline-block w-24" :aria-label="`Số ngày giao ${i.item_name}`"><template v-if="doc.can_quote || i.delivery_days">{{ doc.can_quote ? '' : i.delivery_days }} ngày</template></td>
              <td class="num">{{ i.unit_price ? formatCurrency(i.qty * i.unit_price) : '' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="total" class="text-right text-lg font-semibold">Tổng {{ formatCurrency(total) }}</p>
      <div v-if="doc.can_quote"><label for="qd-note" class="form-label">Ghi chú: bảo hành, xuất xứ, điều kiện</label><textarea id="qd-note" v-model="note" rows="2" class="form-textarea" /></div>
      <p v-else-if="doc.supplier_note" class="whitespace-pre-wrap text-base"><b>Nhà cung cấp ghi:</b> {{ doc.supplier_note }}</p>
      <p v-if="doc.quoted_at" class="text-base text-slate-600">Báo giá lúc {{ formatDateTime(doc.quoted_at) }}</p>
      <div class="flex flex-wrap gap-2">
        <button v-if="doc.can_quote" type="submit" class="btn-primary" :disabled="!ready || api.loading.value">{{ doc.status === 'Đã báo giá' ? 'Gửi lại báo giá' : 'Gửi báo giá' }}</button>
        <button v-if="doc.can_close" type="button" class="btn-secondary" :disabled="api.loading.value" @click="close">Đóng phiếu, không nhận giá nữa</button>
      </div>
    </form>
  </DetailPageShell>
</template>
