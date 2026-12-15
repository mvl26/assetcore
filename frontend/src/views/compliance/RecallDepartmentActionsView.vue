<script setup lang="ts">
// IMM-10 P1-E8 — Thiết bị bị thu hồi khoa tôi cần xử lý (06 §P1-E8.1, OQ-E8-03).
// Server lọc theo khoa (trưởng khoa) / thiết bị được giao (nhà cung cấp) — FE không tự lọc.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useRecallStore } from '@/stores/imm10'
import type { RecallActionFilters } from '@/api/imm10'
import { formatDate } from '@/utils/formatters'
import { RECALL_DEADLINE_STATUS_CLASS, recallActionStatusClass } from '@/constants/labels'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import RecallActionEditor from '@/components/compliance/RecallActionEditor.vue'

const router = useRouter()
const store = useRecallStore()

const openOnly = ref(true)
const editing = ref('')
const page = ref(1)
const PAGE_SIZE = 50
const totalPages = computed(() => Math.max(1, Math.ceil(store.actionsTotal / PAGE_SIZE)))

function filters(): RecallActionFilters {
  return openOnly.value ? { live_only: 1, open_only: 1 } : { live_only: 1 }
}

async function load(p = 1): Promise<void> {
  page.value = p
  editing.value = ''
  await store.fetchActions(filters(), p, PAGE_SIZE)
}

onMounted(() => load(1))
</script>

<template>
  <ListPageShell
    :loading="store.actionsLoading"
    :error-message="store.actionsError"
    :is-empty="!store.actions.length"
    :empty-title="openOnly ? 'Không có thiết bị nào cần xử lý' : 'Không có thiết bị thuộc thông báo đang hiệu lực'"
    empty-hint="Khi có thông báo thu hồi khớp thiết bị của khoa, danh sách sẽ hiện ở đây."
    @retry="load(page)">
    <template #header>
      <PageHeader title="Thiết bị bị thu hồi cần xử lý" :subtitle="`${store.actionsTotal} thiết bị`"
        :breadcrumb="[{ label: 'IMM-10 · Thu hồi', to: '/recalls' }, { label: 'Khoa của tôi' }]" />
    </template>

    <template #filters>
      <div class="card p-3 mb-4 flex gap-3 items-center">
        <label class="flex items-center gap-2 text-sm">
          <input v-model="openOnly" type="checkbox" data-testid="chk-open-only" @change="load(1)" />
          Chỉ thiết bị còn mở
        </label>
      </div>
    </template>

    <table class="table w-full text-sm" data-testid="dept-action-table">
      <thead>
        <tr>
          <th>Thiết bị</th><th>Khoa</th><th>Thông báo</th><th>Hành động yêu cầu</th>
          <th>Trạng thái</th><th>Hạn</th><th></th>
        </tr>
      </thead>
      <tbody>
        <template v-for="r in store.actions" :key="r.name">
          <tr data-testid="dept-action-row">
            <td>
              {{ r.asset_name || r.asset }} <span class="text-gray-400">({{ r.asset }})</span>
              <span v-if="r.is_blocked" class="badge bg-red-100 text-red-700 ml-1">Tạm ngừng sử dụng</span>
              <span v-if="r.needs_manual_check" class="badge bg-amber-100 text-amber-700 ml-1">Cần kiểm tra tay</span>
            </td>
            <td>{{ r.department_name || '—' }}</td>
            <td><a class="link" @click="router.push(`/recalls/${r.recall_notice}`)">{{ r.notice_title || r.recall_notice }}</a></td>
            <td>{{ r.required_action || '—' }}</td>
            <td><span class="badge" :class="recallActionStatusClass(r.action_status)">{{ r.action_status }}</span></td>
            <td>
              {{ formatDate(r.action_deadline) }}
              <span v-if="r.deadline_status" :class="RECALL_DEADLINE_STATUS_CLASS[r.deadline_status]">· {{ r.deadline_status }}</span>
            </td>
            <td>
              <button v-if="r.is_open" class="btn-ghost text-xs" data-testid="btn-update-row"
                @click="editing = editing === r.name ? '' : r.name">Cập nhật</button>
            </td>
          </tr>
          <tr v-if="editing === r.name">
            <td colspan="7" class="bg-gray-50">
              <RecallActionEditor :row="r" :required-action="r.required_action || ''"
                @saved="load(page)" @cancel="editing = ''" />
            </td>
          </tr>
        </template>
      </tbody>
    </table>

    <template #pagination>
      <div v-if="totalPages > 1" class="flex justify-end gap-2 p-3">
        <button class="btn-ghost text-sm" :disabled="page <= 1" @click="load(page - 1)">Trước</button>
        <span class="text-sm self-center">Trang {{ page }}/{{ totalPages }}</span>
        <button class="btn-ghost text-sm" :disabled="page >= totalPages" @click="load(page + 1)">Sau</button>
      </div>
    </template>
  </ListPageShell>
</template>
