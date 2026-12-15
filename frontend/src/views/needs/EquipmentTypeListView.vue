<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// IMM-01 §P1-E5 (N-01/N-02) — Danh mục chủng loại định mức (TT 10/2026/TT-BYT).
import { onMounted, reactive, ref } from 'vue'
import { useImm01Store } from '@/stores/imm01'
import { useCapabilities } from '@/composables/useCapabilities'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import type { EquipmentType } from '@/types/imm01'

const store = useImm01Store()
const { can } = useCapabilities()
const notify = useNotify()

const q = ref('')
const isActive = ref<'' | '0' | '1'>('1')
const page = ref(1)
const PAGE_SIZE = 20

const showModal = ref(false)
const editing = ref(false)
const saving = ref(false)
const modalError = ref<string | null>(null)
const form = reactive({ type_code: '', type_name: '', parent_type: '', description: '', is_active: 1 })

// Cờ nạp do VIEW giữ (AC-UX-044) — ListPageShell vẽ 4 trạng thái loại trừ.
const listLoading = ref(false)
async function load(): Promise<void> {
  listLoading.value = true
  try {
    await store.fetchEquipmentTypes(q.value.trim(), isActive.value, page.value, PAGE_SIZE)
  } finally {
    listLoading.value = false
  }
}

function openCreate(): void {
  Object.assign(form, { type_code: '', type_name: '', parent_type: '', description: '', is_active: 1 })
  editing.value = false
  modalError.value = null
  showModal.value = true
}

function openEdit(t: EquipmentType): void {
  Object.assign(form, {
    type_code: t.type_code, type_name: t.type_name, parent_type: t.parent_type || '',
    description: t.description || '', is_active: t.is_active,
  })
  editing.value = true
  modalError.value = null
  showModal.value = true
}

async function save(): Promise<void> {
  if (!form.type_code.trim() || !form.type_name.trim()) {
    modalError.value = 'Cần nhập mã và tên chủng loại.'
    return
  }
  saving.value = true
  const res = await store.saveType({
    ...form, is_active: form.is_active ? 1 : 0, parent_type: form.parent_type || null,
  })
  saving.value = false
  if (!res) {
    modalError.value = store.lastApiError?.message || 'Không lưu được chủng loại.'
    return
  }
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: 'chủng loại' } })
  showModal.value = false
  await load()
}

function search(): void {
  page.value = 1
  load()
}

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="listLoading"
    :error-message="store.normError"
    :is-empty="!store.equipmentTypes.length"
    empty-title="Chưa có chủng loại nào"
    empty-hint="Thêm chủng loại để gán cho danh mục tài sản và nhập định mức, hoặc xoá bộ lọc."
    @retry="load"
  >
    <template #header>
    <PageHeader title="Chủng loại định mức"
      subtitle="Danh mục chủng loại máy móc, thiết bị chuyên dùng dùng để đối chiếu tiêu chuẩn định mức (TT 10/2026/TT-BYT).">
      <template #actions>
        <button v-if="can('norm.create')" class="btn-primary text-sm" @click="openCreate">+ Thêm chủng loại</button>
      </template>
    </PageHeader>
    </template>

    <template #filters>
    <div v-if="!store.modelLinkAvailable"
      class="mb-3 rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800" role="status">
      Model thiết bị chưa có trường chủng loại — hệ thống đang xác định chủng loại theo
      danh mục tài sản (trường «Chủng loại định mức mặc định»).
    </div>

    <form class="mb-3 flex flex-wrap items-end gap-2" @submit.prevent="search">
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tìm theo mã hoặc tên</span>
        <input v-model="q" class="form-input" type="search" aria-label="Tìm chủng loại" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tình trạng</span>
        <select v-model="isActive" class="form-input" aria-label="Lọc tình trạng" @change="search">
          <option value="">Tất cả</option>
          <option value="1">Đang dùng</option>
          <option value="0">Ngừng dùng</option>
        </select>
      </label>
      <button class="btn-secondary text-sm" type="submit">Tìm</button>
    </form>
    </template>

    <template #empty-action>
      <button v-if="can('norm.create')" class="btn-primary text-sm" @click="openCreate">+ Thêm chủng loại đầu tiên</button>
    </template>

      <table class="data-table">
        <thead>
          <tr>
            <th>Mã</th><th>Tên chủng loại</th><th>Nhóm cha</th>
            <th class="num">Số model</th><th class="num">Số tài sản</th><th>Tình trạng</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in store.equipmentTypes" :key="t.name">
            <td class="font-mono text-xs">{{ t.type_code }}</td>
            <td>{{ t.type_name }}</td>
            <td>{{ t.parent_type_name || '—' }}</td>
            <td class="num">{{ t.model_count ?? 0 }}</td>
            <td class="num">{{ t.asset_count ?? 0 }}</td>
            <td>{{ t.is_active ? 'Đang dùng' : 'Ngừng dùng' }}</td>
            <td>
              <button v-if="can('norm.write')" class="text-sm text-emerald-700 hover:underline focus-visible:ring-2 focus-visible:ring-emerald-500 rounded"
                :aria-label="`Sửa chủng loại ${t.type_name}`" @click="openEdit(t)">Sửa</button>
            </td>
          </tr>
        </tbody>
      </table>
    <template #pagination>
      <div class="flex items-center justify-between px-4 py-2 text-sm text-slate-500">
        <span>Tổng {{ store.equipmentTypeTotal }} chủng loại</span>
        <span class="flex gap-2">
          <button class="btn-ghost text-sm" :disabled="page <= 1" @click="page--; load()">← Trước</button>
          <button class="btn-ghost text-sm" :disabled="page * PAGE_SIZE >= store.equipmentTypeTotal" @click="page++; load()">Sau →</button>
        </span>
      </div>
    </template>
  </ListPageShell>

    <BaseModal v-if="showModal" :title="editing ? 'Sửa chủng loại' : 'Thêm chủng loại'" :error="modalError" @close="showModal = false">
      <div class="space-y-3">
        <label class="block text-sm">Mã chủng loại *
          <input v-model="form.type_code" class="form-input w-full" :disabled="editing" maxlength="140" />
        </label>
        <label class="block text-sm">Tên chủng loại *
          <input v-model="form.type_name" class="form-input w-full" />
        </label>
        <label class="block text-sm">Nhóm cha
          <select v-model="form.parent_type" class="form-input w-full">
            <option value="">— Không có —</option>
            <option v-for="t in store.equipmentTypes.filter(x => x.type_code !== form.type_code)" :key="t.name" :value="t.name">
              {{ t.type_name }}
            </option>
          </select>
        </label>
        <label class="block text-sm">Mô tả
          <textarea v-model="form.description" class="form-input w-full" rows="2" />
        </label>
        <label class="flex items-center gap-2 text-sm">
          <input v-model="form.is_active" type="checkbox" :true-value="1" :false-value="0" /> Đang dùng
        </label>
      </div>
      <template #footer>
        <button class="btn-ghost text-sm" @click="showModal = false">Huỷ</button>
        <button class="btn-primary text-sm" :disabled="saving" @click="save">{{ saving ? 'Đang lưu…' : 'Lưu' }}</button>
      </template>
    </BaseModal>
</template>
