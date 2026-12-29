<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Khung cho màn có nhiều khối (không phải một bảng danh sách): đang tải, lỗi, hoặc nội
// dung — đúng một trạng thái. Danh sách một bảng thì dùng ui/ListPageShell.
import ErrorState from '@/components/ui/ErrorState.vue'
import Skeleton from '@/components/ui/Skeleton.vue'

defineProps<{ loading: boolean; error?: string }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="page-container">
    <slot name="header" />
    <ErrorState v-if="error" :message="error" @retry="$emit('retry')" />
    <div v-else-if="loading" class="card" aria-busy="true"><Skeleton :lines="6" /></div>
    <slot v-else />
  </div>
</template>
