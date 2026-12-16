<script setup lang="ts">
// IMM-11 P1-E2 — Báo cáo "Tiến độ lộ trình TT 24/2026" (I-11). Mốc đọc từ cấu hình
// danh mục (server), FE không hardcode ngày. Cột "Loại A–D" chờ E1 (không hiển thị).
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getRoadmapProgress } from '@/api/imm11'
import type { RoadmapProgress } from '@/api/imm11'
import { toApiError } from '@/api/errors'
import { formatDate } from '@/utils/formatters'
import PageHeader from '@/components/common/PageHeader.vue'

const router = useRouter()
const data = ref<RoadmapProgress | null>(null)
const loading = ref(false)
const error = ref('')

const ended = computed(() => !!data.value?.deadline && (data.value.days_left ?? 0) < 0)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    data.value = await getRoadmapProgress()
  } catch (e) {
    data.value = null
    error.value = toApiError(e).message
  } finally {
    loading.value = false
  }
}

function drill(department: string | null): void {
  router.push({ path: '/inspection', query: department ? { department } : {} })
}

onMounted(load)
</script>

<template>
  <div class="page-container" data-testid="inspection-roadmap-report">
    <PageHeader title="Tiến độ lộ trình kiểm định TT 24/2026"
      :breadcrumb="[{ label: 'IMM-11 · Kiểm định', to: '/inspection/dashboard' }, { label: 'Tiến độ lộ trình' }]" />

    <div v-if="loading" class="card p-6">Đang tải…</div>
    <div v-else-if="error" class="card p-6 text-red-700" role="alert">{{ error }}
      <button class="btn-ghost text-sm ml-2" @click="load">Thử lại</button>
    </div>
    <template v-else-if="data">
      <div class="card p-4 mb-4" data-testid="roadmap-summary">
        <p v-if="!data.deadline" class="text-gray-500">Chưa cấu hình mốc lộ trình trong danh mục phải kiểm định.</p>
        <p v-else-if="ended" data-testid="roadmap-ended">Lộ trình theo cấu hình đã kết thúc vào {{ formatDate(data.deadline) }}.</p>
        <template v-else>
          <p class="font-semibold">
            {{ data.total.completion_pct }}% hoàn thành so với mốc {{ formatDate(data.deadline) }}
            · còn {{ data.days_left }} ngày
          </p>
          <div class="w-full bg-gray-200 rounded h-3 mt-2" role="progressbar"
            :aria-valuenow="data.total.completion_pct" aria-valuemin="0" aria-valuemax="100"
            aria-label="Tỷ lệ hoàn thành lộ trình">
            <div class="bg-green-600 h-3 rounded" :style="{ width: `${data.total.completion_pct}%` }" />
          </div>
        </template>
      </div>

      <div v-if="!data.by_department.length" class="card p-6 text-gray-500" data-testid="roadmap-empty">
        Chưa có thiết bị thuộc danh mục phải kiểm định.
      </div>
      <div v-else class="card overflow-x-auto">
        <table class="table w-full text-sm">
          <thead>
            <tr><th>Khoa</th><th class="text-right">Tổng</th><th class="text-right">Đạt</th>
              <th class="text-right">Chưa kiểm định</th><th class="text-right">Không đạt</th>
              <th class="text-right">Quá hạn</th><th class="text-right">% hoàn thành</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in data.by_department" :key="r.department || '-'" class="cursor-pointer hover:bg-gray-50"
              data-testid="roadmap-row" @click="drill(r.department)">
              <td>{{ r.department_name || r.department || '—' }}</td>
              <td class="text-right">{{ r.total }}</td>
              <td class="text-right">{{ r.passed }}</td>
              <td class="text-right">{{ r.not_inspected }}</td>
              <td class="text-right">{{ r.failed }}</td>
              <td class="text-right">{{ r.overdue }}</td>
              <td class="text-right">{{ r.completion_pct }}%</td>
            </tr>
          </tbody>
          <tfoot>
            <tr class="font-semibold" data-testid="roadmap-total">
              <td>Toàn viện</td>
              <td class="text-right">{{ data.total.total }}</td>
              <td class="text-right">{{ data.total.passed }}</td>
              <td class="text-right">{{ data.total.not_inspected }}</td>
              <td class="text-right">{{ data.total.failed }}</td>
              <td class="text-right">{{ data.total.overdue }}</td>
              <td class="text-right">{{ data.total.completion_pct }}%</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </template>
  </div>
</template>
