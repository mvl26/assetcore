<script setup lang="ts">
// IMM-11 P1-E2 — Tổng quan kiểm định (I-12). Mỗi thẻ drill sang danh sách tương ứng.
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getInspectionKpis } from '@/api/imm11'
import type { InspectionKpis } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { formatDate } from '@/utils/formatters'
import PageHeader from '@/components/common/PageHeader.vue'

const router = useRouter()
const k = ref<InspectionKpis | null>(null)
const error = ref('')
const loading = ref(false)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    k.value = await getInspectionKpis()
  } catch (e) {
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="page-container" data-testid="inspection-dashboard">
    <PageHeader title="Tổng quan kiểm định"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định' }, { label: 'Tổng quan' }]" />
    <div v-if="loading" class="card p-6">Đang tải…</div>
    <div v-else-if="error" class="card p-6 text-red-700" role="alert">{{ error }}
      <button class="btn-ghost text-sm ml-2" @click="load">Thử lại</button>
    </div>
    <template v-else-if="k">
      <div class="grid grid-cols-2 md:grid-cols-6 gap-3 mb-4" data-testid="kpi-cards">
        <button class="card p-4 text-left" @click="router.push('/inspection/reports/roadmap')">
          <div class="text-xs text-gray-500">Đạt còn hạn</div><div class="text-2xl font-semibold">{{ k.passed }}</div>
        </button>
        <button class="card p-4 text-left" @click="router.push('/inspection/reports/plan')">
          <div class="text-xs text-gray-500">Sắp hết hạn (≤ 30 ngày)</div><div class="text-2xl font-semibold">{{ k.due_soon }}</div>
        </button>
        <button class="card p-4 text-left" @click="router.push({ path: '/inspection', query: { status: 'overdue' } })">
          <div class="text-xs text-gray-500">Quá hạn</div><div class="text-2xl font-semibold text-red-700">{{ k.overdue }}</div>
        </button>
        <button class="card p-4 text-left" @click="router.push({ path: '/inspection', query: { result: 'Không đạt' } })">
          <div class="text-xs text-gray-500">Không đạt</div><div class="text-2xl font-semibold text-red-700">{{ k.failed }}</div>
        </button>
        <button class="card p-4 text-left" @click="router.push('/inspection/reports/roadmap')">
          <div class="text-xs text-gray-500">Chưa kiểm định</div><div class="text-2xl font-semibold">{{ k.not_inspected }}</div>
        </button>
        <div class="card p-4">
          <div class="text-xs text-gray-500">INSP-001 (tỷ lệ còn hạn)</div>
          <div class="text-2xl font-semibold">{{ k.insp001_pct == null ? '—' : `${k.insp001_pct}%` }}</div>
        </div>
      </div>
      <div class="card p-4">
        <h3 class="font-semibold mb-2">Đến hạn 60 ngày tới</h3>
        <p v-if="!k.due_60_days.length" class="text-gray-500">Không có thiết bị đến hạn.</p>
        <table v-else class="table w-full text-sm">
          <thead><tr><th>Thiết bị</th><th>Khoa</th><th>Hạn</th></tr></thead>
          <tbody>
            <tr v-for="r in k.due_60_days" :key="r.asset">
              <td><a class="link" @click="router.push(`/assets/${r.asset}`)">{{ r.asset_name || r.asset }}</a></td>
              <td>{{ r.department || '—' }}</td>
              <td>{{ formatDate(r.due_date) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>
