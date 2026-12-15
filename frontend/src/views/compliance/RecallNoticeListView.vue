<script setup lang="ts">
// IMM-10 P1-E8 — Danh sách thông báo thu hồi (06 §P1-E8.1).
// Quyền đọc + lọc do server quyết định; FE chỉ gửi bộ lọc.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCapabilities } from '@/composables/useCapabilities'
import { useRecallStore } from '@/stores/imm10'
import type { RecallNoticeFilters } from '@/api/imm10'
import { formatDate } from '@/utils/formatters'
import {
  RECALL_NOTICE_TYPE_OPTIONS, RECALL_STATE_LABEL, recallSourceLabel, recallStateClass, recallStateLabel,
} from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'

const route = useRoute()
const router = useRouter()
const { can } = useCapabilities()
const store = useRecallStore()

const q = (k: string) => (route.query[k] as string) || ''
const fState = ref(q('workflow_state'))
const fType = ref(q('notice_type'))
const fSearch = ref(q('search'))
const page = ref(1)
const PAGE_SIZE = 20

const STATES = Object.entries(RECALL_STATE_LABEL).map(([value, label]) => ({ value, label }))
const totalPages = computed(() => Math.max(1, Math.ceil(store.total / PAGE_SIZE)))
const hasFilter = computed(() => !!(fState.value || fType.value || fSearch.value))
const emptyTitle = computed(() => hasFilter.value
  ? 'Không có thông báo thu hồi nào phù hợp'
  : 'Chưa có thông báo thu hồi')
const emptyHint = 'Nhập thông báo khi nhận văn bản thu hồi / cảnh báo an toàn từ nhà sản xuất hoặc Bộ Y tế.'

function filters(): RecallNoticeFilters {
  const f: RecallNoticeFilters = {}
  if (fState.value) f.workflow_state = fState.value
  if (fType.value) f.notice_type = fType.value
  if (fSearch.value.trim()) f.search = fSearch.value.trim()
  return f
}

async function load(p = 1): Promise<void> {
  page.value = p
  await store.fetchList(filters(), p, PAGE_SIZE)
}

function reset(): void {
  fState.value = ''; fType.value = ''; fSearch.value = ''
  load(1)
}

watch(() => route.query.workflow_state, () => {
  fState.value = q('workflow_state')
  load(1)
})

onMounted(() => load(1))
</script>

<template>
  <ListPageShell
    :loading="store.loading"
    :error-message="store.error"
    :is-empty="!store.items.length"
    :empty-title="emptyTitle"
    :empty-hint="emptyHint"
    @retry="load(page)">
    <template #header>
      <PageHeader
        title="Thu hồi thiết bị"
        :subtitle="`Tổng ${store.total} thông báo`"
        :breadcrumb="[{ label: 'IMM-10 · Thu hồi' }, { label: 'Danh sách' }]">
        <template #actions>
          <button class="btn-ghost text-sm" data-testid="btn-my-department"
            @click="router.push('/recalls/my-department')">
            Thiết bị khoa tôi cần xử lý
          </button>
          <button v-if="can('recall.create')" class="btn-primary" data-testid="btn-create"
            @click="router.push('/recalls/new')">
            Nhập thông báo thu hồi
          </button>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="card p-4 mb-4 flex flex-wrap gap-3 items-end" data-testid="recall-filters">
        <div class="form-group">
          <label class="form-label" for="f-search">Tìm</label>
          <input id="f-search" v-model="fSearch" class="form-input" placeholder="Mã, tiêu đề, số văn bản…"
            @keyup.enter="load(1)" />
        </div>
        <div class="form-group">
          <label class="form-label" for="f-state">Trạng thái</label>
          <select id="f-state" v-model="fState" class="form-select" @change="load(1)">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s.value" :value="s.value">{{ s.label }}</option>
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="f-type">Loại thông báo</label>
          <select id="f-type" v-model="fType" class="form-select" @change="load(1)">
            <option value="">Tất cả</option>
            <option v-for="t in RECALL_NOTICE_TYPE_OPTIONS" :key="t" :value="t">{{ t }}</option>
          </select>
        </div>
        <button class="btn-ghost text-sm" @click="load(1)">Lọc</button>
        <button v-if="hasFilter" class="btn-ghost text-sm" @click="reset">Xoá bộ lọc</button>
      </div>
    </template>

    <table class="table w-full text-sm" data-testid="recall-table">
      <thead>
        <tr>
          <th>Mã</th><th>Tiêu đề</th><th>Nguồn</th><th>Loại</th><th>Hành động yêu cầu</th>
          <th>Trạng thái</th><th>Ngày phát hành</th><th>Hạn xử lý</th><th>Khớp / còn mở</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in store.items" :key="r.name" class="cursor-pointer hover:bg-gray-50"
          data-testid="recall-row" @click="router.push(`/recalls/${r.name}`)">
          <td class="font-mono">{{ r.name }}</td>
          <td>{{ r.title }}</td>
          <td>{{ recallSourceLabel(r.source) }}</td>
          <td>{{ r.notice_type || '—' }}</td>
          <td>{{ r.required_action || '—' }}</td>
          <td>
            <span class="badge" :class="recallStateClass(r.workflow_state)">
              {{ recallStateLabel(r.workflow_state) }}
            </span>
          </td>
          <td>{{ formatDate(r.published_date) }}</td>
          <td>{{ formatDate(r.action_deadline) }}</td>
          <td>
            {{ r.matched_count || 0 }}
            <span v-if="r.open_count > 0" class="text-red-700"> / {{ r.open_count }} mở</span>
          </td>
        </tr>
      </tbody>
    </table>

    <template #pagination>
      <div v-if="totalPages > 1" class="flex justify-end gap-2 p-3" data-testid="pager">
        <button class="btn-ghost text-sm" :disabled="page <= 1" @click="load(page - 1)">Trước</button>
        <span class="text-sm self-center">Trang {{ page }}/{{ totalPages }}</span>
        <button class="btn-ghost text-sm" :disabled="page >= totalPages" @click="load(page + 1)">Sau</button>
      </div>
    </template>
  </ListPageShell>
</template>
