<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-01 §P1-E5 (N-03) — Danh sách quyết định tiêu chuẩn định mức (TT 10/2026/TT-BYT).
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useImm01Store } from '@/stores/imm01'
import { useCapabilities } from '@/composables/useCapabilities'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import DateInput from '@/components/common/DateInput.vue'
import { NORM_STATE_LABEL, normStateClass, normStateLabel } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'
import type { NormState } from '@/types/imm01'

const store = useImm01Store()
const router = useRouter()
const { can } = useCapabilities()

const status = ref<NormState | ''>('')
const validOn = ref('')
const page = ref(1)
const PAGE_SIZE = 20
const STATES = Object.keys(NORM_STATE_LABEL) as NormState[]

// Cờ nạp do VIEW giữ (AC-UX-044) — ListPageShell vẽ 4 trạng thái loại trừ.
const listLoading = ref(false)
async function load(): Promise<void> {
  listLoading.value = true
  try {
    await store.fetchNorms(status.value, validOn.value, page.value, PAGE_SIZE)
  } finally {
    listLoading.value = false
  }
}

function applyFilter(): void {
  page.value = 1
  load()
}

function open(name: string): void {
  router.push({ name: 'EquipmentNormDetail', params: { id: name } })
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.normError"
    :is-empty="!store.norms.length"
    empty-title="Chưa có quyết định định mức nào"
    empty-hint="Nhập quyết định định mức đã ký, hoặc xoá bộ lọc để xem tất cả."
    @retry="load"
  >
    <template #header>
      <PageHeader title="Tiêu chuẩn định mức thiết bị"
        subtitle="Quyết định định mức máy móc, thiết bị chuyên dùng theo TT 10/2026/TT-BYT — định mức là số lượng tối đa.">
        <template #actions>
          <router-link v-if="can('norm.read')" :to="{ name: 'NormStatusReport' }" class="btn-ghost text-sm">Báo cáo hiện trạng</router-link>
          <router-link v-if="can('norm.create')" :to="{ name: 'EquipmentNormCreate' }" class="btn-primary text-sm">+ Nhập quyết định định mức</router-link>
        </template>
      </PageHeader>
    </template>

    <template #filters>
      <div class="mb-3 flex flex-wrap items-end gap-2">
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Trạng thái</span>
          <select v-model="status" class="form-input" aria-label="Lọc trạng thái" @change="applyFilter">
            <option value="">Tất cả</option>
            <option v-for="s in STATES" :key="s" :value="s">{{ NORM_STATE_LABEL[s] }}</option>
          </select>
        </label>
        <label class="text-sm">
          <span class="block text-xs text-slate-500">Còn hiệu lực vào ngày</span>
          <DateInput v-model="validOn" @change="applyFilter" />
        </label>
        <button v-if="status || validOn" class="btn-ghost text-sm" @click="status = ''; validOn = ''; applyFilter()">Xoá bộ lọc</button>
      </div>
    </template>

    <template #empty-action>
      <router-link v-if="can('norm.create')" :to="{ name: 'EquipmentNormCreate' }" class="btn-primary text-sm">
        + Nhập quyết định đầu tiên
      </router-link>
    </template>

    <table class="data-table">
      <thead>
        <tr>
          <th>Số quyết định</th><th>Ngày quyết định</th><th>Hiệu lực</th>
          <th class="num">Số dòng</th><th>Trạng thái</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="n in store.norms" :key="n.name" class="cursor-pointer hover:bg-slate-50" tabindex="0"
          @click="open(n.name)" @keydown.enter="open(n.name)">
          <td class="font-medium">{{ n.decision_no }}</td>
          <td>{{ formatDate(n.decision_date) }}</td>
          <td>{{ formatDate(n.valid_from) }} – {{ formatDate(n.valid_to) }}</td>
          <td class="num">{{ n.line_count }}</td>
          <td>
            <span class="rounded px-2 py-0.5 text-xs font-medium" :class="normStateClass(n.workflow_state)">
              {{ normStateLabel(n.workflow_state) }}
            </span>
          </td>
        </tr>
      </tbody>
    </table>

    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.normTotal }} quyết định</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.normTotal" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>
</template>
