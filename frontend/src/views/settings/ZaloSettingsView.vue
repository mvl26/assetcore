<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Gửi tin qua Zalo (IMM-00). Khóa và mã chỉ nhập vào, không bao giờ hiện lại.
import { computed, reactive, ref, watch } from 'vue'
import ApproverSelect from '@/components/commissioning/ApproverSelect.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import PageState from '@/components/common/PageState.vue'
import { getZaloSettings, saveZaloSettings, sendZaloTest, type ZaloSecret } from '@/api/notifications'
import { useApi } from '@/composables/useApi'
import { useLoad } from '@/composables/useLoad'

const SECRETS: { key: ZaloSecret; label: string }[] = [
  { key: 'secret_key', label: 'Khóa bí mật' }, { key: 'access_token', label: 'Mã truy cập' }, { key: 'refresh_token', label: 'Mã làm mới' },
]
const api = useApi()
const { data, loading, error, reload } = useLoad(getZaloSettings)
const form = reactive({ enabled: 0, app_id: '', template_id: '', events: [] as string[], recipients: [] as { user: string; phone: string }[] })
const secrets = reactive<Record<ZaloSecret, string>>({ secret_key: '', access_token: '', refresh_token: '' })
const saved = ref('')
const snapshot = computed(() => JSON.stringify([form, secrets]))
watch(data, (s) => {
  if (!s) return
  Object.assign(form, {
    enabled: s.enabled, app_id: s.app_id, template_id: s.template_id,
    events: s.events.filter((e) => e.on).map((e) => e.document_type),
    recipients: s.recipients.map((r) => ({ user: r.user, phone: r.phone })),
  })
  Object.assign(secrets, { secret_key: '', access_token: '', refresh_token: '' })
  saved.value = snapshot.value
})
async function save(): Promise<void> {
  const got = await api.run(() => saveZaloSettings({ ...form, ...secrets }), { successMessage: 'Đã lưu cấu hình Zalo' })
  if (got) data.value = got
}
async function test(): Promise<void> { await api.run(sendZaloTest, { successMessage: 'Đã gửi tin thử vào Zalo của bạn' }) }
</script>

<template>
  <PageState :loading="loading && !data" :error="error" @retry="reload">
    <template #header><PageHeader title="Gửi tin qua Zalo" subtitle="Ngoài chuông và email. Zalo tính phí từng tin theo mẫu đã duyệt." /></template>
    <form v-if="data" class="space-y-5" @submit.prevent="save">
      <p v-if="data.last_error" role="alert" class="rounded-card bg-danger-50 p-4 text-base text-danger-700"><b>Lần gửi gần nhất bị lỗi:</b> {{ data.last_error }}</p>
      <section class="card space-y-4">
        <label class="flex items-center gap-2 text-lg font-semibold"><input v-model="form.enabled" type="checkbox" :true-value="1" :false-value="0"> Bật gửi tin Zalo</label>
        <div class="grid gap-4 sm:grid-cols-2">
          <div><label for="z-app" class="form-label">Mã ứng dụng</label><input id="z-app" v-model="form.app_id" class="form-input" autocomplete="off"></div>
          <div><label for="z-tpl" class="form-label">Mã mẫu tin đã được duyệt</label><input id="z-tpl" v-model="form.template_id" class="form-input" autocomplete="off"></div>
          <div v-for="s in SECRETS" :key="s.key">
            <label :for="`z-${s.key}`" class="form-label">{{ s.label }}</label>
            <input :id="`z-${s.key}`" v-model="secrets[s.key]" type="password" class="form-input" autocomplete="new-password" :placeholder="data.has[s.key] ? 'Đã nhập, để trống nếu giữ nguyên' : 'Chưa nhập'">
          </div>
        </div>
        <p class="text-base text-slate-600">Mẫu tin phải có ba biến: noi_dung, ma_phieu, thoi_gian.</p>
      </section>
      <fieldset class="card">
        <legend class="float-left mb-2 w-full text-lg font-semibold">Gửi khi có thông báo về</legend>
        <label v-for="e in data.events" :key="e.document_type" class="flex min-h-[40px] items-center gap-2 text-base clear-both"><input v-model="form.events" type="checkbox" :value="e.document_type"> {{ e.label }}</label>
      </fieldset>
      <section class="card" aria-labelledby="z-people">
        <h2 id="z-people" class="text-lg font-semibold">Người nhận</h2>
        <p class="mb-3 text-base text-slate-600">Chỉ thêm người đã đồng ý nhận tin.</p>
        <div v-for="(r, n) in form.recipients" :key="n" class="mb-2 grid gap-2 sm:grid-cols-[1fr_14rem_auto]">
          <ApproverSelect v-model="r.user" context="user" :placeholder="'Chọn người nhận'" />
          <input v-model="r.phone" type="tel" class="form-input" :aria-label="`Số Zalo người nhận ${n + 1}`" placeholder="Số di động">
          <button type="button" class="btn-secondary" :aria-label="`Bỏ người nhận ${n + 1}`" @click="form.recipients.splice(n, 1)">Bỏ</button>
        </div>
        <button type="button" class="btn-secondary" @click="form.recipients.push({ user: '', phone: '' })">Thêm người nhận</button>
      </section>
      <div class="flex flex-wrap justify-end gap-2">
        <button type="button" class="btn-secondary" :disabled="snapshot !== saved || !data.has.access_token || api.loading.value" @click="test">Gửi thử cho tôi</button>
        <button type="submit" class="btn-primary" :disabled="snapshot === saved || api.loading.value">Lưu cấu hình</button>
      </div>
    </form>
  </PageState>
</template>
