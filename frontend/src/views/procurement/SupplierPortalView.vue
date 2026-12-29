<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Trang của nhà cung cấp (IMM-03): việc được giao, hỏi giá đang chờ, hợp đồng, điểm đánh
// giá. Máy chủ chỉ trả dữ liệu của đúng công ty người đăng nhập.
import PageHeader from '@/components/common/PageHeader.vue'
import PageState from '@/components/common/PageState.vue'
import { getSupplierPortal } from '@/api/supplierPortal'
import { useLoad } from '@/composables/useLoad'
import { cmStatusLabel, pmStatusLabel } from '@/constants/labels'
import { formatDate } from '@/utils/formatters'

const { data, loading, error, reload } = useLoad(getSupplierPortal)
</script>

<template>
  <PageState :loading="loading && !data" :error="error" @retry="reload">
    <template #header><PageHeader title="Việc của nhà cung cấp" :subtitle="data?.supplier_names.join(', ')" /></template>
    <template v-if="data">
      <p v-if="!data.linked" class="card text-base">Tài khoản này chưa gắn với nhà cung cấp nào. Nhờ bệnh viện thêm email của bạn vào danh sách kỹ thuật viên được ủy quyền.</p>
      <div v-else class="grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <div class="space-y-5">
          <section class="card" aria-labelledby="sp-jobs">
            <h2 id="sp-jobs" class="text-lg font-semibold">{{ data.jobs.length ? `${data.jobs.length} việc đang mở` : 'Không có việc nào đang mở' }}</h2>
            <ul class="mt-2 divide-y divide-slate-200">
              <li v-for="j in data.jobs" :key="j.name" class="py-3">
                <router-link :to="j.route" class="text-base font-semibold text-brand-600 underline">{{ j.asset_name }}</router-link>
                <span v-if="j.urgent" class="ml-2 rounded bg-danger-50 px-2 py-0.5 text-sm font-semibold text-danger-700">Gấp</span>
                <p class="text-base">{{ j.detail }}</p>
                <p :class="['text-base', j.late ? 'font-semibold text-danger-700' : 'text-slate-600']">{{ j.kind === 'repair' ? cmStatusLabel(j.status) : pmStatusLabel(j.status) }}{{ j.due ? `, hạn ${formatDate(j.due)}` : '' }}{{ j.late ? ', đã trễ' : '' }}</p>
              </li>
            </ul>
          </section>
          <section class="card" aria-labelledby="sp-q">
            <h2 id="sp-q" class="text-lg font-semibold">{{ data.quotations.length ? `${data.quotations.length} phiếu chờ báo giá` : 'Không có phiếu nào chờ báo giá' }}</h2>
            <ul class="mt-2 divide-y divide-slate-200">
              <li v-for="q in data.quotations" :key="q.name" class="flex flex-wrap items-center justify-between gap-3 py-3">
                <div><p class="text-base font-semibold">{{ q.title }}</p><p class="text-base text-slate-600">Hạn trả lời {{ formatDate(q.reply_by) }}</p></div>
                <router-link :to="`/quotations/${q.name}`" class="btn-primary">Báo giá</router-link>
              </li>
            </ul>
          </section>
        </div>
        <div class="space-y-5">
          <section v-if="data.scorecard" class="card" aria-labelledby="sp-score">
            <h2 id="sp-score" class="text-lg font-semibold">Điểm bệnh viện đánh giá</h2>
            <p class="text-2xl font-bold">{{ data.scorecard.overall_score }}</p>
            <p class="text-base text-slate-600">Quý {{ String(data.scorecard.period_quarter).replace('Q', '') }}/{{ data.scorecard.period_year }}</p>
          </section>
          <section class="card" aria-labelledby="sp-c">
            <h2 id="sp-c" class="text-lg font-semibold">Hợp đồng</h2>
            <p v-if="!data.contracts.length" class="mt-1 text-base text-slate-600">Chưa có hợp đồng dịch vụ.</p>
            <ul v-else class="mt-2 divide-y divide-slate-200 text-base">
              <li v-for="c in data.contracts" :key="c.name" class="py-2.5">
                <p class="font-medium">{{ c.contract_title || c.contract_code || c.name }}</p>
                <p :class="c.ended ? 'text-danger-700' : 'text-slate-600'">{{ formatDate(c.contract_start) }} đến {{ formatDate(c.contract_end) }}{{ c.ended ? ', đã hết hạn' : '' }}</p>
                <p v-if="c.sla_response_hours" class="text-slate-600">Phải có mặt trong {{ c.sla_response_hours }} giờ</p>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </template>
  </PageState>
</template>
