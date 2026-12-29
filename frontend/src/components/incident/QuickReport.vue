<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// Báo hỏng trên điện thoại: chọn máy → nói máy bị sao → gửi. Dành cho điều dưỡng, bác
// sĩ đang đứng cạnh máy; biểu mẫu đầy đủ vẫn mở được từ cuối màn.
import { nextTick, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ActionBar from '@/components/common/ActionBar.vue'
import SmartSelect from '@/components/common/SmartSelect.vue'
import AssetScanner from '@/components/incident/AssetScanner.vue'
import { MAX_PHOTOS, SYMPTOMS, URGENCIES, useQuickReport, type Affected } from '@/composables/useQuickReport'
import { lifecycleStatusLabel } from '@/constants/labels'

const emit = defineEmits<{ full: [] }>()
const route = useRoute()
const router = useRouter()

const {
  form, step, asset, assetLabel, loadingAsset, assetError, photos, sending, error, created, recents,
  missing, someoneAffected, chooseAsset, chooseByToken, toggleSymptom, addPhotos,
  removePhoto, sendPhotos, submit, restart,
} = useQuickReport({
  asset: (route.query.asset as string) || '',
  source: route.query.source === 'qr-scan' ? 'qr-scan' : 'manual',
  dailyCheck: (route.query.daily_check as string) || undefined,
})

const AFFECTED: { value: Affected; label: string }[] = [
  { value: 'none', label: 'Không ai' },
  { value: 'patient', label: 'Người bệnh' },
  { value: 'staff', label: 'Nhân viên' },
]
// Đến từ quét tem ⇒ máy đã xác định, không cho đổi (BR-12-16), như biểu mẫu đầy đủ.
const locked = route.query.source === 'qr-scan' && !!route.query.asset
const root = ref<HTMLElement | null>(null)

function onFiles(e: Event): void {
  const input = e.target as HTMLInputElement
  addPhotos([...(input.files ?? [])])
  input.value = ''
}

async function send(): Promise<void> {
  if (missing.value.length) {
    const el = document.getElementById(missing.value[0].target)
    el?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
    el?.focus({ preventScroll: true })
    return
  }
  await submit()
  await nextTick()
  // Báo cho trình đọc màn hình và kéo lên đầu trang xác nhận.
  if (step.value !== 'problem') root.value?.querySelector<HTMLElement>('h1')?.focus()
}
</script>

<template>
  <div ref="root" class="page-container quick" data-testid="quick-report">
    <div v-if="step === 'device'" class="space-y-6">
      <h1 class="title">Máy nào bị hỏng?</h1>
      <AssetScanner :busy="loadingAsset" @token="chooseByToken" />
      <p v-if="assetError" role="alert" class="rounded-card bg-danger-50 p-3 text-base text-danger-700">{{ assetError }}</p>
      <div>
        <label for="qr-asset" class="question">Hoặc tìm theo tên, mã máy</label>
        <SmartSelect id="qr-asset" :model-value="form.asset" doctype="AC Asset" placeholder="Ví dụ: máy thở" @update:model-value="chooseAsset($event)" />
      </div>
      <section v-if="recents.length" aria-labelledby="qr-recent">
        <h2 id="qr-recent" class="question">Máy đã báo gần đây</h2>
        <ul class="space-y-2">
          <li v-for="r in recents" :key="r.name">
            <button type="button" class="row" :disabled="loadingAsset" @click="chooseAsset(r.name)">
              <span class="block text-lg font-semibold text-slate-900">{{ r.label }}</span>
              <span v-if="r.location" class="block text-base text-slate-600">{{ r.location }}</span>
            </button>
          </li>
        </ul>
      </section>
      <button type="button" class="link" @click="emit('full')">Mở biểu mẫu đầy đủ</button>
    </div>

    <template v-else-if="step === 'problem'">
      <div class="space-y-7">
        <div class="flex items-start justify-between gap-3 rounded-card border border-slate-200 bg-white p-4">
          <div class="min-w-0">
            <p class="text-lg font-semibold text-slate-900">{{ assetLabel }}</p>
            <p v-if="asset?.location_name" class="text-base text-slate-600">{{ asset.location_name }}</p>
            <p v-if="asset?.lifecycle_status" class="text-base text-slate-600">Hiện tại: {{ lifecycleStatusLabel(asset.lifecycle_status) }}</p>
          </div>
          <button v-if="!locked" type="button" class="link shrink-0" @click="step = 'device'">Đổi máy</button>
        </div>

        <fieldset id="qr-symptoms" tabindex="-1">
          <legend><h1 class="title">Máy bị sao?</h1></legend>
          <div class="mt-3 grid grid-cols-2 gap-2">
            <button
              v-for="s in SYMPTOMS"
              :key="s"
              type="button"
              class="choice"
              :aria-pressed="form.symptoms.includes(s)"
              @click="toggleSymptom(s)"
            >
              {{ s }}
            </button>
          </div>
          <label for="qr-note" class="mt-4 block text-base text-slate-700">Nói thêm nếu cần</label>
          <textarea id="qr-note" v-model="form.note" rows="3" class="form-textarea mt-1" placeholder="Mã lỗi trên màn hình, lúc nào thì hỏng" />
          <div class="mt-3 flex flex-wrap items-center gap-2">
            <div v-for="(p, i) in photos" :key="p.key" class="relative">
              <img :src="p.url" :alt="`Ảnh máy hỏng ${i + 1}`" class="h-20 w-20 rounded-card object-cover">
              <button type="button" class="remove" :aria-label="`Bỏ ảnh ${i + 1}`" @click="removePhoto(i)">×</button>
            </div>
            <label v-if="photos.length < MAX_PHOTOS" class="add-photo">
              {{ photos.length ? 'Thêm ảnh' : 'Chụp ảnh máy' }}
              <input type="file" accept="image/*" multiple class="sr-only" data-testid="quick-photo" @change="onFiles">
            </label>
          </div>
        </fieldset>

        <fieldset id="qr-affected" tabindex="-1">
          <legend class="question">Có ai bị ảnh hưởng không?</legend>
          <div class="grid grid-cols-3 gap-2">
            <button v-for="a in AFFECTED" :key="a.value" type="button" class="choice" :aria-pressed="form.affected === a.value" @click="form.affected = a.value">
              {{ a.label }}
            </button>
          </div>
          <div v-if="someoneAffected" class="mt-3 rounded-card bg-danger-50 p-4">
            <p class="text-base font-semibold text-danger-700">Ngừng dùng máy và để riêng, giữ nguyên hiện trạng tới khi kỹ thuật viên đến.</p>
            <label for="qr-affected-note" class="mt-3 block text-base text-slate-800">Ảnh hưởng thế nào?</label>
            <textarea id="qr-affected-note" v-model="form.affectedNote" rows="2" class="form-textarea mt-1" />
          </div>
        </fieldset>

        <fieldset id="qr-urgency" tabindex="-1">
          <legend class="question">Máy này cần gấp không?</legend>
          <div class="space-y-2">
            <button v-for="u in URGENCIES" :key="u.value" type="button" class="choice choice-wide" :aria-pressed="form.urgency === u.value" @click="form.urgency = u.value">
              <span class="block font-semibold">{{ u.label }}</span>
              <span class="block text-base font-normal text-slate-600">{{ u.hint }}</span>
            </button>
          </div>
          <div v-if="form.urgency === 'Critical'" class="mt-3">
            <label for="qr-urgency-note" class="block text-base text-slate-800">Vì sao khẩn cấp?</label>
            <textarea id="qr-urgency-note" v-model="form.urgencyNote" rows="2" class="form-textarea mt-1" placeholder="Ví dụ: đang có người bệnh thở máy" />
          </div>
        </fieldset>

      </div>

      <ActionBar label="Gửi báo hỏng">
        <template #message>
          <span v-if="error" role="alert"><b>Chưa gửi được.</b> {{ error }}</span>
          <template v-else-if="missing.length"><b>Còn thiếu:</b> {{ missing.map((m) => m.label).join(', ') }}</template>
          <template v-else>Đã đủ thông tin.</template>
        </template>
        <div class="bar-buttons">
          <button type="button" class="bar-main" :disabled="sending" @click="send">{{ sending ? 'Đang gửi…' : 'Gửi báo hỏng' }}</button>
        </div>
      </ActionBar>
    </template>

    <div v-else-if="step === 'queued'" class="space-y-5" data-testid="quick-report-queued">
      <h1 class="title" tabindex="-1">Chưa gửi được, đã lưu trong máy này</h1>
      <p class="text-lg">Báo hỏng {{ assetLabel }} sẽ tự gửi khi có mạng, miễn là phần mềm còn mở hoặc được mở lại trên máy này.</p>
      <p class="rounded-card bg-warning-50 p-4 text-base font-semibold text-warning-700">Phòng kỹ thuật chưa nhận được. Nếu cần gấp, hãy gọi điện.</p>
      <button type="button" class="btn-secondary w-full text-lg" @click="restart">Báo máy khác</button>
    </div>

    <div v-else class="space-y-5" data-testid="quick-report-done">
      <h1 class="title" tabindex="-1">Đã gửi báo hỏng</h1>
      <div class="rounded-card border border-slate-200 bg-white p-4 text-base">
        <p class="text-lg font-semibold text-slate-900">{{ assetLabel }}</p>
        <p class="text-slate-600">Số báo cáo: {{ created?.name }}</p>
      </div>
      <p v-if="form.urgency === 'Critical'" class="rounded-card bg-danger-50 p-4 text-base font-semibold text-danger-700">Máy đã chuyển sang ngừng sử dụng. Đừng dùng lại tới khi có thông báo.</p>
      <div v-if="photos.some((p) => p.error)" role="alert" class="rounded-card bg-warning-50 p-4 text-base text-warning-700">
        <p class="font-semibold">Báo cáo đã gửi nhưng còn {{ photos.filter((p) => !p.sent).length }} ảnh chưa lên.</p>
        <p>{{ photos.find((p) => p.error)?.error }}</p>
        <button type="button" class="btn-secondary mt-3" :disabled="sending" @click="sendPhotos">{{ sending ? 'Đang gửi…' : 'Gửi lại ảnh' }}</button>
      </div>
      <button type="button" class="btn-primary w-full text-lg" @click="router.push(`/incidents/${created?.name}`)">Xem báo cáo</button>
      <button type="button" class="btn-secondary w-full text-lg" @click="restart">Báo máy khác</button>
    </div>
  </div>
</template>

<style scoped>
.quick { max-width: 560px; margin-inline: auto; }
.title { font-size: 1.625rem; font-weight: 700; line-height: 1.25; color: var(--color-text-primary); }
.title:focus, fieldset:focus { outline: none; }
fieldset:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 8px; border-radius: 2px; }
.question { display: block; margin-bottom: 0.6rem; font-size: 1.1875rem; font-weight: 600; color: var(--color-text-primary); }
.link { min-height: 44px; font-size: 1rem; color: var(--color-primary); text-decoration: underline; }
.row { width: 100%; min-height: 64px; padding: 0.75rem 1rem; text-align: left; background: var(--color-surface); border: 1px solid var(--color-border); border-radius: var(--radius-card); }
.choice {
  min-height: 56px; padding: 0.5rem 0.75rem; font-size: 1.0625rem; line-height: 1.3; color: var(--color-text-primary);
  background: var(--color-surface); border: 1px solid var(--color-text-muted); border-radius: var(--radius-btn);
}
.choice-wide { width: 100%; padding: 0.75rem 1rem; text-align: left; }
.choice[aria-pressed='true'] { font-weight: 600; background: var(--ac-color-info-50); border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.add-photo {
  position: relative; display: inline-flex; align-items: center; min-height: 48px; padding: 0 1rem; cursor: pointer;
  font-size: 1.0625rem; font-weight: 500; color: var(--color-primary); background: var(--color-surface);
  border: 1px solid var(--color-primary); border-radius: var(--radius-btn);
}
.remove {
  position: absolute; top: -10px; right: -10px; width: 32px; height: 32px; font-size: 1.25rem; line-height: 1;
  color: #ffffff; background: var(--shell-bg); border-radius: 99px;
}
.row:focus-visible, .choice:focus-visible, .remove:focus-visible, .link:focus-visible, .add-photo:focus-within {
  outline: 2px solid var(--color-primary); outline-offset: 2px;
}
</style>
