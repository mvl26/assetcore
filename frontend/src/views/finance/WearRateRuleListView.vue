<script setup lang="ts">
// Copyright (c) 2026, AssetCore Team
// P1-E5 F-05 (BR-00-72, 86) — danh mục «Luật hao mòn TT 141/2025»: thời gian sử dụng, tỷ lệ
// hao mòn năm, căn cứ pháp lý, hiệu lực từ/đến. Nút thêm/sửa lái theo `can_configure` (server).
// P1 #11 — phiên bản theo «hiệu lực từ» (cùng loại tài sản), nhập Excel (F-05b, kiểm tra trước
// rồi mới ghi), cảnh báo nhóm tài sản chưa có tỷ lệ. KHÔNG có tỷ lệ mặc định nào trên màn này.
import { computed, onMounted, ref } from 'vue'
import { useFinanceStore } from '@/stores/finance'
import { useNotify } from '@/composables/useNotify'
import { MSG } from '@/locales/messages'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPageShell from '@/components/ui/ListPageShell.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DateInput from '@/components/common/DateInput.vue'
import { formatDate } from '@/utils/formatters'
import { WEAR_RATE_TEMPLATE_URL } from '@/api/finance'
import type { WearRateImportResult, WearRateRule, WearRateRulePayload } from '@/types/finance'

const TT24 = 'TT 24/2024/TT-BTC (hành chính, sự nghiệp)'

const store = useFinanceStore()
const notify = useNotify()
const includeExpired = ref(false)
const canConfigure = computed(() => !!store.rulesMeta?.can_configure)

function load(): Promise<void> {
  return store.fetchRules(includeExpired.value)
}

// ── Thêm / sửa luật ──────────────────────────────────────────────────────────
const dialog = ref(false)
const modalError = ref<string | null>(null)
const form = ref<WearRateRulePayload>(blank())
function blank(): WearRateRulePayload {
  // Không điền sẵn số năm / tỷ lệ: kế toán chép từ Phụ lục 1 (chờ kế toán xác nhận).
  return { rule_code: '', asset_class_name: '', applies_to_regime: TT24, useful_life_years: null,
    annual_wear_rate: null, legal_reference: 'TT 141/2025/TT-BTC, Phụ lục 1', effective_from: '', effective_to: null, description: '' }
}
/** Phiên bản mới của cùng loại tài sản: giữ loại + căn cứ, để trống số liệu và ngày hiệu lực. */
function openNewVersion(r: WearRateRule): void {
  form.value = { ...blank(), asset_class_name: r.asset_class_name, applies_to_regime: r.applies_to_regime || TT24,
    legal_reference: r.legal_reference, rule_code: `${r.rule_code}-V${(r.version_count ?? 1) + 1}` }
  dialog.value = true
}
function openNew(): void {
  form.value = blank()
  dialog.value = true
}
function openEdit(r: WearRateRule): void {
  form.value = { name: r.name, asset_class_name: r.asset_class_name, applies_to_regime: r.applies_to_regime || TT24,
    useful_life_years: r.useful_life_years, annual_wear_rate: r.annual_wear_rate, legal_reference: r.legal_reference,
    effective_from: r.effective_from, effective_to: r.effective_to ?? null, description: r.description ?? '' }
  dialog.value = true
}
/** Kiểm tra của app (form `novalidate`): thông báo tiếng Việt thay bong bóng trình duyệt
 *  "Please fill out this field." — liệt kê đủ ô còn thiếu một lần. */
function missingFields(): string[] {
  const f = form.value
  const out: string[] = []
  if (!f.name && !String(f.rule_code ?? '').trim()) out.push('Mã luật')
  if (!String(f.asset_class_name ?? '').trim()) out.push('Loại tài sản')
  if (!(Number(f.useful_life_years) >= 1)) out.push('Thời gian sử dụng (năm)')
  if (!String(f.legal_reference ?? '').trim()) out.push('Căn cứ pháp lý')
  if (!f.effective_from) out.push('Hiệu lực từ')
  return out
}
async function save(): Promise<void> {
  modalError.value = null
  const missing = missingFields()
  if (missing.length) {
    modalError.value = `Vui lòng nhập: ${missing.join(', ')}.`
    return
  }
  const res = await store.saveRule(form.value)
  if (!res) {
    modalError.value = store.lastApiError?.message || 'Không lưu được luật hao mòn.'
    notify.fromError(store.lastApiError)
    return
  }
  dialog.value = false
  notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `luật hao mòn ${res.rule_code}` } })
  await load()
}

// ── Nhập Excel (F-05b): kiểm tra ⇒ xem từng dòng ⇒ nhập (tất cả hoặc không) ──────
const importOpen = ref(false)
const importFile = ref<{ name: string; base64: string } | null>(null)
const importResult = ref<WearRateImportResult | null>(null)
const importError = ref<string | null>(null)

function openImport(): void {
  importFile.value = null
  importResult.value = null
  importError.value = null
  importOpen.value = true
}
function readBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '')
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}
async function pickFile(ev: Event): Promise<void> {
  const file = (ev.target as HTMLInputElement).files?.[0]
  importResult.value = null
  importError.value = null
  importFile.value = file ? { name: file.name, base64: await readBase64(file) } : null
}
async function runImport(dryRun: boolean): Promise<void> {
  if (!importFile.value) return
  importError.value = null
  const res = await store.importRules(importFile.value.name, importFile.value.base64, dryRun)
  if (!res) {
    importError.value = store.lastApiError?.message || 'Không đọc được file.'
    notify.fromError(store.lastApiError)
    return
  }
  importResult.value = res
  if (res.committed) {
    notify.show({ code: MSG.UI_SAVE_SUCCESS, ctx: { entity: `${res.total} dòng tỷ lệ hao mòn` } })
    importOpen.value = false
    await load()
  }
}
const canCommitImport = computed(() => !!importResult.value && importResult.value.dry_run
  && importResult.value.total > 0 && importResult.value.error_count === 0)
const IMPORT_ACTION: Record<string, string> = { created: 'Thêm mới', updated: 'Sửa' }

onMounted(load)
</script>

<template>
  <ListPageShell
    :loading="store.rulesLoading"
    :error-message="store.rulesError"
    :is-empty="!store.rules.length"
    empty-title="Chưa có luật hao mòn nào"
    empty-hint="Chưa cấu hình tỷ lệ — nhập thời gian sử dụng và tỷ lệ hao mòn theo Phụ lục 1 TT 141/2025 (tay hoặc từ Excel), rồi gán cho nhóm tài sản."
    @retry="load"
  >
    <template #header>
      <PageHeader
        title="Luật hao mòn TT 141/2025"
        subtitle="Áp dụng khi bệnh viện theo chế độ kế toán TT 24/2024 (hành chính, sự nghiệp). Thiếu luật thì không sinh lịch hao mòn.">
        <template #actions>
          <a v-if="canConfigure" class="btn-ghost text-sm" :href="WEAR_RATE_TEMPLATE_URL" data-testid="wear-template">Tải file mẫu</a>
          <button v-if="canConfigure" class="btn-ghost text-sm" data-testid="wear-import" @click="openImport">Nhập Excel</button>
          <button v-if="canConfigure" class="btn-primary text-sm" @click="openNew">+ Thêm luật hao mòn</button>
        </template>
      </PageHeader>
      <p v-if="store.rulesMeta?.applies && store.rulesMeta?.unconfigured_category_count"
         class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" data-testid="wear-unconfigured">
        {{ store.rulesMeta.unconfigured_category_count }} nhóm tài sản chưa cấu hình tỷ lệ hao mòn —
        thiết bị thuộc các nhóm này chưa sinh lịch hao mòn (hệ thống không áp tỷ lệ mặc định):
        {{ store.rulesMeta.unconfigured_categories?.join(', ') }}<template
          v-if="(store.rulesMeta.unconfigured_categories?.length ?? 0) < store.rulesMeta.unconfigured_category_count">, …</template>
      </p>
      <p v-if="store.rulesMeta && !store.rulesMeta.applies" class="mb-3 rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800" data-testid="wear-not-applies">
        Hồ sơ bệnh viện đang theo chế độ «{{ store.rulesMeta.regime || 'chưa khai báo' }}» — lịch khấu hao dùng cấu hình nhóm tài sản, không dùng luật này.
      </p>
    </template>

    <template #filters>
      <label class="mb-3 flex items-center gap-1 text-sm text-slate-600">
        <input v-model="includeExpired" type="checkbox" @change="load" /> Hiện cả luật đã hết hiệu lực
      </label>
    </template>

    <template #empty-action>
      <button v-if="canConfigure" class="btn-primary text-sm" @click="openNew">+ Thêm luật hao mòn đầu tiên</button>
    </template>

    <div class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr>
            <th>Loại tài sản</th><th class="num">Thời gian sử dụng</th><th class="num">Tỷ lệ hao mòn</th>
            <th>Căn cứ</th><th>Hiệu lực</th><th>Phiên bản</th><th class="num">Nhóm tài sản đang gán</th><th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in store.rules" :key="r.name" :class="r.is_effective === false ? 'text-slate-400' : ''">
            <td>
              <span class="font-medium">{{ r.asset_class_name }}</span>
              <span class="block text-xs text-slate-400">{{ r.rule_code }}</span>
            </td>
            <td class="num">{{ r.useful_life_years }} năm</td>
            <td class="num">{{ r.annual_wear_rate }}%/năm</td>
            <td>{{ r.legal_reference }}</td>
            <td>
              {{ formatDate(r.effective_from) }} – {{ r.effective_to ? formatDate(r.effective_to) : 'nay' }}
              <span v-if="r.is_effective === false" class="block text-xs">Hết hiệu lực</span>
            </td>
            <td data-testid="wear-version">{{ r.version_no ?? 1 }}/{{ r.version_count ?? 1 }}</td>
            <td class="num">{{ r.category_count ?? 0 }}</td>
            <td class="whitespace-nowrap">
              <button v-if="canConfigure" class="btn-ghost text-xs" :aria-label="`Sửa luật ${r.rule_code}`" @click="openEdit(r)">Sửa</button>
              <button v-if="canConfigure && !r.effective_to" class="btn-ghost text-xs" data-testid="wear-new-version"
                      :aria-label="`Phiên bản mới của ${r.asset_class_name}`" @click="openNewVersion(r)">Phiên bản mới</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </ListPageShell>

  <BaseModal v-if="dialog" :title="form.name ? 'Sửa luật hao mòn' : 'Thêm luật hao mòn'" :error="modalError" @close="dialog = false">
    <form id="wear-rule-form" class="grid gap-3 sm:grid-cols-2" novalidate @submit.prevent="save">
      <label v-if="!form.name" class="text-sm">
        <span class="block text-xs text-slate-500">Mã luật</span>
        <input v-model="form.rule_code" class="form-input w-full" required aria-label="Mã luật" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Loại tài sản (theo Phụ lục)</span>
        <input v-model="form.asset_class_name" class="form-input w-full" required aria-label="Loại tài sản" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Thời gian sử dụng (năm)</span>
        <input v-model.number="form.useful_life_years" type="number" min="1" class="form-input w-full" required aria-label="Thời gian sử dụng" placeholder="Theo Phụ lục 1" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Tỷ lệ hao mòn (%/năm) — trống = 100 / số năm</span>
        <input v-model.number="form.annual_wear_rate" type="number" min="0" max="100" step="0.01" class="form-input w-full" aria-label="Tỷ lệ hao mòn" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Căn cứ pháp lý</span>
        <input v-model="form.legal_reference" class="form-input w-full" required aria-label="Căn cứ pháp lý" />
      </label>
      <p v-if="!form.name" class="text-xs text-slate-500 sm:col-span-2">
        Cùng loại tài sản đã có phiên bản đang hiệu lực ⇒ phiên bản đó tự kết thúc vào ngày trước «Hiệu lực từ» của dòng mới.
      </p>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Hiệu lực từ</span>
        <DateInput v-model="form.effective_from" />
      </label>
      <label class="text-sm">
        <span class="block text-xs text-slate-500">Hiệu lực đến (tuỳ chọn)</span>
        <DateInput v-model="form.effective_to" />
      </label>
      <label class="text-sm sm:col-span-2">
        <span class="block text-xs text-slate-500">Ghi chú</span>
        <input v-model="form.description" class="form-input w-full" aria-label="Ghi chú" />
      </label>
    </form>
    <template #footer>
      <button class="btn-ghost text-sm" @click="dialog = false">Huỷ</button>
      <button class="btn-primary text-sm" type="submit" form="wear-rule-form" :disabled="store.saving">Lưu</button>
    </template>
  </BaseModal>

  <BaseModal v-if="importOpen" title="Nhập bảng tỷ lệ hao mòn từ Excel" :error="importError" @close="importOpen = false">
    <div class="space-y-3 text-sm" data-testid="wear-import-modal">
      <p class="text-slate-600">
        Dùng file mẫu, chép thời gian sử dụng và tỷ lệ từ Phụ lục 1 TT 141/2025. «Kiểm tra» không ghi gì;
        chỉ nhập khi mọi dòng hợp lệ. Mã luật đã có ⇒ sửa dòng đó; mã mới ⇒ thêm phiên bản.
      </p>
      <input type="file" accept=".xlsx,.csv" aria-label="Chọn file tỷ lệ hao mòn" @change="pickFile" />
      <table v-if="importResult" class="data-table" data-testid="wear-import-result">
        <thead><tr><th>Dòng</th><th>Mã luật</th><th>Loại tài sản</th><th>Kết quả</th></tr></thead>
        <tbody>
          <tr v-for="r in importResult.rows" :key="`${r.row}-${r.rule_code}`" :class="r.errors.length ? 'text-red-700' : ''">
            <td>{{ r.row }}</td><td>{{ r.rule_code }}</td><td>{{ r.asset_class_name }}</td>
            <td>
              <template v-if="r.errors.length">{{ r.errors.join('; ') }}</template>
              <template v-else>{{ IMPORT_ACTION[r.action ?? ''] ?? '' }}<span v-if="r.superseded"> — kết thúc phiên bản {{ r.superseded }}</span></template>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-if="importResult" data-testid="wear-import-summary">
        {{ importResult.total }} dòng, {{ importResult.error_count }} dòng lỗi.
        <template v-if="importResult.error_count">Sửa file rồi kiểm tra lại — chưa ghi gì.</template>
      </p>
    </div>
    <template #footer>
      <button class="btn-ghost text-sm" @click="importOpen = false">Đóng</button>
      <button class="btn-ghost text-sm" :disabled="!importFile || store.saving" data-testid="wear-import-check" @click="runImport(true)">Kiểm tra</button>
      <button class="btn-primary text-sm" :disabled="!canCommitImport || store.saving" data-testid="wear-import-commit" @click="runImport(false)">Nhập</button>
    </template>
  </BaseModal>
</template>
