<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-01 §P1-E5 (N-08) — «Tiêu chuẩn định mức và hiện trạng» (COO §6.7):
// theo chủng loại × khoa: tối đa, hiện có, đang mua, còn lại.
import { computed, onMounted, ref } from 'vue'
import { useImm01Store } from '@/stores/imm01'
import PageHeader from '@/components/common/PageHeader.vue'
import SkeletonLoader from '@/components/common/SkeletonLoader.vue'
import DateInput from '@/components/common/DateInput.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import { formatCurrency } from '@/utils/formatters'
import type { NormStatusReport } from '@/types/imm01'

const store = useImm01Store()
const equipmentType = ref('')
const department = ref('')
const onDate = ref('')
const report = ref<NormStatusReport | null>(null)

const rows = computed(() => report.value?.rows || [])
const overCount = computed(() => rows.value.filter(r => (r.remaining ?? 0) < 0).length)

async function load(): Promise<void> {
  await store.ensureTypeOptions()
  report.value = await store.fetchNormStatusReport({
    equipment_type: equipmentType.value || undefined,
    department: department.value || undefined,
    on_date: onDate.value || undefined,
  })
}

onMounted(load)
</script>

<template>
  <div class="page-container">
    <PageHeader :back-to="{ name: 'EquipmentNormList' }" back-label="← Danh sách định mức"
      title="Tiêu chuẩn định mức và hiện trạng"
      subtitle="Đối chiếu số lượng tối đa với thiết bị hiện có và đang mua sắm, theo chủng loại và khoa." />

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="load">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Chủng loại</span>
        <select v-model="equipmentType" class="form-input" aria-label="Lọc chủng loại">
          <option value="">Tất cả</option>
          <option v-for="t in store.typeOptions" :key="t.name" :value="t.name">{{ t.type_name }}</option>
        </select>
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Khoa</span>
        <SmartSelect v-model="department" doctype="AC Department" placeholder="Tất cả" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tại ngày</span>
        <DateInput v-model="onDate" />
      </label>
      <button class="btn-secondary text-sm" type="submit">Xem báo cáo</button>
    </form>

    <SkeletonLoader v-if="store.normLoading" variant="table" :rows="6" />
    <div v-else-if="store.normError" class="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
      {{ store.normError }}
      <button class="ml-2 underline" @click="load">Thử lại</button>
    </div>
    <div v-else-if="rows.length === 0" class="rounded border border-dashed p-6 text-center text-sm text-slate-500">
      Không có dòng định mức còn hiệu lực theo bộ lọc.
      <router-link :to="{ name: 'EquipmentNormList' }" class="ml-1 text-emerald-700 underline">Xem quyết định định mức</router-link>
    </div>
    <template v-else>
      <p v-if="overCount" class="mb-2 text-sm text-red-700" role="status">
        {{ overCount }} dòng đang vượt định mức (còn lại âm).
      </p>
      <div class="overflow-x-auto">
        <table class="data-table">
          <thead>
            <tr>
              <th>Chủng loại</th><th>Khoa</th><th>Quyết định</th>
              <th class="num">Tối đa</th><th class="num">Hiện có</th><th class="num">Đang mua</th>
              <th class="num">Còn lại</th><th class="num">Đơn giá tối đa</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="`${r.norm_ref}-${r.equipment_type}-${r.department}`">
              <td>{{ r.equipment_type_name }}</td>
              <td>{{ r.department ? (r.department_name || r.department) : 'Toàn viện' }}</td>
              <td>
                <router-link :to="{ name: 'EquipmentNormDetail', params: { id: r.norm_ref } }" class="text-emerald-700 hover:underline">
                  {{ r.decision_no }}
                </router-link>
              </td>
              <td class="num">{{ r.max_quantity }}</td>
              <td class="num">{{ r.current_qty ?? '—' }}</td>
              <td class="num">{{ r.in_procurement_qty ?? '—' }}</td>
              <td class="num" :class="(r.remaining ?? 0) < 0 ? 'font-semibold text-red-700' : ''">{{ r.remaining ?? '—' }}</td>
              <td class="num">{{ r.max_unit_price ? formatCurrency(r.max_unit_price) : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
