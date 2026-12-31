<script setup lang="ts">
// Dashboard shell-router. Phase 1.2: render dashboard theo VAI TRÒ CHÍNH
// (primaryPersona = rank cao nhất từ role THẬT) — KHÔNG còn persona đang chọn.
// User nhiều role thấy dashboard của vai trò rank cao nhất. Một route /dashboard.
// Spec: docs/architecture/FE_Persona_Dashboards.md §2 + Navigation §7.ter.
import { computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { usePersona } from '@/composables/usePersona'
import type { PersonaCode } from '@/constants/personas'
import TodayBoard from '@/components/dashboard/TodayBoard.vue'

import AdminDashboardView from './personas/AdminDashboardView.vue'
import OpsmgrDashboardView from './personas/OpsmgrDashboardView.vue'
import WorkshopDashboardView from './personas/WorkshopDashboardView.vue'
import TechDashboardView from './personas/TechDashboardView.vue'
import ClinicalDashboardView from './personas/ClinicalDashboardView.vue'
import DocDashboardView from './personas/DocDashboardView.vue'
import StoreDashboardView from './personas/StoreDashboardView.vue'
import QaDashboardView from './personas/QaDashboardView.vue'

const { primaryPersona } = usePersona()
const router = useRouter()
// Nhà cung cấp có trang riêng: việc được giao, hỏi giá, hợp đồng của công ty họ.
const isVendor = computed(() => primaryPersona.value?.code === 'vendor')
watch(isVendor, (yes) => { if (yes) void router.replace('/supplier-portal') }, { immediate: true })

const PERSONA_VIEW: Partial<Record<PersonaCode, unknown>> = {
  admin: AdminDashboardView,
  opsmgr: OpsmgrDashboardView,
  workshop: WorkshopDashboardView,
  tech: TechDashboardView,
  clinical: ClinicalDashboardView,
  doc: DocDashboardView,
  store: StoreDashboardView,
  qa: QaDashboardView,
}

// Vai trò chuyên trách (kiểm định, kế toán, kiểm kê, thanh lý, bức xạ) và tài khoản
// chưa có vai trò chỉ có phần «Hôm nay»: không mượn số liệu của Trưởng phòng.
const activeView = computed(() => {
  const code = primaryPersona.value?.code as PersonaCode | undefined
  return code ? PERSONA_VIEW[code] : undefined
})
</script>

<template>
  <div v-if="!isVendor" class="page-container">
    <TodayBoard />
    <component :is="activeView" v-if="activeView" />
  </div>
</template>
