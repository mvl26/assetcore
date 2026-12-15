<script setup lang="ts">
// P1-E1 / NT-12 — Danh sách bản chấm điểm EM (docs/imm-08 06 §P1-E1.1).
// Lọc + phân trang SERVER-SIDE (`list_em_scorings`); nhãn qua constants/labels.
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { listEmScorings, type EmScoringListItem } from '@/api/imm08'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import { useAuthStore } from '@/stores/auth'
import {
  BYT_DEVICE_CLASS_LABEL, BYT_DEVICE_CLASS_OPTIONS, EM_STATE_CLASS, EM_STATE_LABEL, emStateLabel,
} from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const router = useRouter()
const auth = useAuthStore()
const canCreate = computed(() => auth.can('pm.write'))

const items = ref<EmScoringListItem[]>([])
const total = ref(0)
const page = ref(1)
const PAGE_SIZE = 20
const loading = ref(false)
const loadError = ref('')
const filters = ref({ search: '', workflow_state: '', byt_device_class: '', in_ipm_program: '' })
const STATES = Object.keys(EM_STATE_LABEL)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const f: Record<string, unknown> = {}
    if (filters.value.workflow_state) f.workflow_state = filters.value.workflow_state
    if (filters.value.byt_device_class) f.byt_device_class = filters.value.byt_device_class
    if (filters.value.in_ipm_program !== '') f.in_ipm_program = Number(filters.value.in_ipm_program)
    const res = await listEmScorings({
      filters: f, search: filters.value.search.trim(), page: page.value, page_size: PAGE_SIZE,
    })
    items.value = res.items || []
    total.value = res.pagination?.total ?? items.value.length
  } catch (e) {
    loadError.value = (e as Error).message || 'Không tải được danh sách chấm điểm EM'
    items.value = []
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.value = { search: '', workflow_state: '', byt_device_class: '', in_ipm_program: '' }
}

watch(() => [filters.value.workflow_state, filters.value.byt_device_class, filters.value.in_ipm_program],
  () => { page.value = 1; load() })
watch(page, load)
onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="loading"
    :error-message="loadError"
    :is-empty="!items.length"
    empty-title="Chưa có bản chấm điểm EM"
    empty-hint="Không có bản chấm điểm nào khớp bộ lọc."
    @retry="load">
    <template #header>
    <PageHeader
      title="Chấm điểm EM"
      :subtitle="`Tổng ${total} bản chấm điểm`"
      :breadcrumb="[{ label: 'IMM-08 · Bảo trì', to: '/pm/dashboard' }, { label: 'Chấm điểm EM' }]"
    >
      <template #actions>
        <router-link to="/pm/ipm-program" class="btn-secondary">Chương trình IPM</router-link>
        <button
          class="btn-primary"
          :disabled="!canCreate"
          :title="canCreate ? 'Chấm điểm EM cho một model' : 'Bạn không có quyền chấm điểm EM'"
          data-testid="em-create"
          @click="router.push('/pm/em-scorings/new')"
        >
          Chấm điểm mới
        </button>
      </template>
    </PageHeader>
    </template>
    <template #filters>
    <div class="card p-4 mb-4 grid grid-cols-1 md:grid-cols-4 gap-3">
      <input
        v-model="filters.search"
        class="form-input"
        placeholder="Tìm theo mã, model..."
        @keyup.enter="page = 1; load()"
      />
      <select v-model="filters.workflow_state" class="form-select">
        <option value="">Tất cả trạng thái</option>
        <option v-for="s in STATES" :key="s" :value="s">{{ EM_STATE_LABEL[s] }}</option>
      </select>
      <select v-model="filters.byt_device_class" class="form-select">
        <option value="">Tất cả loại TTBYT</option>
        <option v-for="c in BYT_DEVICE_CLASS_OPTIONS" :key="c" :value="c">{{ BYT_DEVICE_CLASS_LABEL[c] }}</option>
      </select>
      <div class="flex gap-2">
        <select v-model="filters.in_ipm_program" class="form-select flex-1">
          <option value="">Mọi chương trình</option>
          <option value="1">Thuộc chương trình IPM</option>
          <option value="0">Chỉ sửa khi hỏng</option>
        </select>
        <button class="btn-secondary" @click="resetFilters">Xoá lọc</button>
      </div>
    </div>

    </template>
      <table class="w-full text-sm">
        <thead class="bg-slate-50 text-slate-500 text-xs">
          <tr>
            <th class="px-4 py-3 text-left">Mã</th>
            <th class="px-4 py-3 text-left">Model</th>
            <th class="px-4 py-3 text-left">Loại TTBYT</th>
            <th class="px-4 py-3 text-right">Điểm EM</th>
            <th class="px-4 py-3 text-left">Chương trình</th>
            <th class="px-4 py-3 text-right">Chu kỳ (tháng)</th>
            <th class="px-4 py-3 text-left">Trạng thái</th>
            <th class="px-4 py-3 text-left">Hiệu lực đến</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="r in items"
            :key="r.name"
            class="border-t hover:bg-slate-50 cursor-pointer"
            data-testid="em-row"
            @click="router.push(`/pm/em-scorings/${r.name}`)"
          >
            <td class="px-4 py-3 font-mono text-xs text-brand-700">{{ r.name }}</td>
            <td class="px-4 py-3">{{ r.model_name || r.device_model }}</td>
            <td class="px-4 py-3">{{ BYT_DEVICE_CLASS_LABEL[r.byt_device_class] || '—' }}</td>
            <td class="px-4 py-3 text-right font-semibold">{{ r.em_number }}</td>
            <td class="px-4 py-3">{{ r.in_ipm_program ? 'IPM' : 'Chỉ sửa khi hỏng' }}</td>
            <td class="px-4 py-3 text-right">{{ r.approved_ipm_months || '—' }}</td>
            <td class="px-4 py-3">
              <span :class="['text-xs px-2 py-0.5 rounded-full', EM_STATE_CLASS[r.workflow_state] || 'bg-gray-100']">
                {{ emStateLabel(r.workflow_state) }}
              </span>
            </td>
            <td class="px-4 py-3">{{ r.valid_until ? formatDate(r.valid_until) : '—' }}</td>
          </tr>
        </tbody>
      </table>
    <template #pagination>
      <div v-if="totalPages > 1" class="flex items-center justify-end gap-2 p-3 border-t text-sm">
        <button class="btn-secondary" :disabled="page <= 1" @click="page--">Trước</button>
        <span>Trang {{ page }} / {{ totalPages }}</span>
        <button class="btn-secondary" :disabled="page >= totalPages" @click="page++">Sau</button>
      </div>
    </template>
  </ListPageShell>
</template>
