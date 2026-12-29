<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import SmartSelect from '@/components/common/SmartSelect.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import {
  getUserInfo, updateUserInfo, createSystemUser, approveRegistration,
  getAvailableImmRoles, resetUserPassword,
  listRoleProfiles, assignRoleProfile,
} from '@/api/user'
import type {
  IMMUser, CreateUserPayload, ImmRoleOption, RoleProfileOption,
} from '@/api/user'
import { ROLE_GROUP_LABEL, BASE_ROLE, type RoleGroup } from '@/constants/roles'
import { personaForRoleProfile } from '@/constants/personas'
import { useFormDraft } from '@/composables/useFormDraft'
import { useToast } from '@/composables/useToast'
import { toApiError } from '@/api/errors'

const props = defineProps<{ user?: string }>()
const router = useRouter()
const auth = useAuthStore()
const toast = useToast()
const isEdit = computed(() => !!props.user)

const saving = ref(false)
const loading = ref(false)
const error = ref('')
const success = ref('')

// ── Reset password (admin only) ────────────────────────────────────────────
const resetPwd = ref('')
const resettingPwd = ref(false)
const resetError = ref('')
const resetSuccess = ref('')

async function doResetPassword() {
  if (!props.user) return
  if (resetPwd.value.length < 10) {
    resetError.value = 'Mật khẩu phải tối thiểu 10 ký tự'
    return
  }
  resettingPwd.value = true; resetError.value = ''; resetSuccess.value = ''
  try {
    await resetUserPassword(props.user, resetPwd.value)
    resetSuccess.value = 'Đặt lại mật khẩu thành công.'
    resetPwd.value = ''
  } catch (e: unknown) {
    resetError.value = e instanceof Error ? e.message : 'Lỗi đặt lại mật khẩu'
  } finally { resettingPwd.value = false }
}
const detail = ref<IMMUser | null>(null)
const availableRoles = ref<ImmRoleOption[]>([])
const roleProfiles = ref<RoleProfileOption[]>([])
const selectedRoleProfile = ref<string>('')
const applyingProfile = ref(false)

const currentRoleProfile = computed<RoleProfileOption | null>(
  () => roleProfiles.value.find(p => p.name === selectedRoleProfile.value) ?? null,
)

// Core Doc §7.quinquies: BE = Role Profile + Role Permission; "persona" là khái
// niệm FE-only (mapping ở constants/personas.ts). Khi user ĐÃ gắn Role Profile,
// role bị KHOÁ — Frappe core clear+replace roles theo profile mỗi lần save → sửa
// thủ công vô nghĩa. Block "Phân quyền (chi tiết)" read-only; bỏ profile mới sửa.
const roleProfileLocked = computed<boolean>(
  () => !!(detail.value?.role_profile_name),
)
const lockedProfileLabel = computed<string>(
  () => currentRoleProfile.value?.label || detail.value?.role_profile_name || '',
)
// Nhãn persona (FE-only) suy từ tên Role Profile — để gắn badge persona lên UI.
const selectedPersona = computed(() => personaForRoleProfile(selectedRoleProfile.value))

async function applyRoleProfile() {
  if (!props.user) return
  applyingProfile.value = true
  error.value = ''
  try {
    await assignRoleProfile(props.user, selectedRoleProfile.value)
    // Reload user để lấy roles đã sync từ profile
    await reloadUser()
    success.value = selectedRoleProfile.value
      ? `Đã áp dụng Role Profile "${selectedRoleProfile.value}"`
      : 'Đã bỏ Role Profile'
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Lỗi áp dụng Role Profile'
  } finally {
    applyingProfile.value = false
  }
}

async function reloadUser() {
  if (!props.user) return
  const d = await getUserInfo(props.user)
  if (d) {
    detail.value = d
    selectedRoleProfile.value = d.role_profile_name ?? ''
    editRoles.value = (d.imm_roles ?? []).map((r: unknown) =>
      ({ role: typeof r === 'object' ? (r as { role: string }).role : (r as string) }))
  }
}

// Role nhóm theo group để render UI rõ ràng
const groupedRoles = computed<Array<{ group: RoleGroup; label: string; items: ImmRoleOption[] }>>(() => {
  const buckets = new Map<string, ImmRoleOption[]>()
  for (const r of availableRoles.value) {
    const g = r.group || 'Other'
    if (!buckets.has(g)) buckets.set(g, [])
    buckets.get(g)!.push(r)
  }
  const order: RoleGroup[] = ['Governance', 'Department', 'Engineering', 'Support']
  const result: Array<{ group: RoleGroup; label: string; items: ImmRoleOption[] }> = []
  for (const g of order) {
    const items = buckets.get(g)
    if (items?.length) result.push({ group: g, label: ROLE_GROUP_LABEL[g], items })
  }
  // Gom nhóm còn sót (nếu BE trả group mới chưa biết)
  for (const [g, items] of buckets) {
    if (!order.includes(g as RoleGroup)) {
      result.push({ group: g as RoleGroup, label: g, items })
    }
  }
  return result
})

// ── New user form ──────────────────────────────────────────────────────────
const newUser = ref<CreateUserPayload>({
  email: '',
  first_name: '',
  last_name: '',
  password: '',
  phone: '',
  send_welcome_email: false,
  ac_department: '',
  imm_roles: [],
})

// Form draft tắt hoàn toàn cho create-user form — email là trường unique,
// việc restore email cũ từ localStorage gây nhầm lẫn (user nghĩ đã nhập mới
// nhưng thực tế submit email cũ → 409 "đã tồn tại"). Trade-off: mất tính năng
// khôi phục khi tab crash, nhưng UX rõ ràng hơn nhiều.
const { clear: clearNewUserDraft } = useFormDraft('user-profile-create', newUser, {
  enabled: false,
  exclude: ['password'],
})

// Defensive: xóa draft cũ trong localStorage (nếu có từ phiên trước có draft enabled).
if (typeof localStorage !== 'undefined') {
  try { localStorage.removeItem('assetcore.draft.user-profile-create.v1') } catch { /* ignore */ }
}

// ── Pick/Edit shared state ─────────────────────────────────────────────────
const isSelf = computed(() => props.user === auth.user?.name)
const canEdit = computed(() => isSelf.value || auth.isSystemAdmin)

const editRoles = ref<Array<{ role: string }>>([])
const editFields = ref({ full_name: '', phone: '', ac_department: '' })

// ── Role helpers ───────────────────────────────────────────────────────────
/** Base role bắt buộc — luôn checked + KHÔNG gỡ được trên UI (BE re-inject). */
function isBaseRole(roleName: string): boolean {
  return roleName === BASE_ROLE
}

function hasRole(roleName: string): boolean {
  return isBaseRole(roleName) || editRoles.value.some(r => r.role === roleName)
}

function hasNewRole(roleName: string): boolean {
  return isBaseRole(roleName) || (newUser.value.imm_roles ?? []).some(r => r.role === roleName)
}

function toggleRole(roleName: string) {
  if (isBaseRole(roleName)) return  // base role bắt buộc — không gỡ
  const idx = editRoles.value.findIndex(r => r.role === roleName)
  if (idx >= 0) editRoles.value.splice(idx, 1)
  else editRoles.value.push({ role: roleName })
}

function toggleNewRole(roleName: string) {
  if (isBaseRole(roleName)) return  // base role bắt buộc — không gỡ
  const roles = newUser.value.imm_roles ?? []
  const idx = roles.findIndex(r => r.role === roleName)
  if (idx >= 0) roles.splice(idx, 1)
  else roles.push({ role: roleName })
}

// ── Approve / reject ───────────────────────────────────────────────────────
async function doApprove() {
  if (!props.user) return
  saving.value = true; error.value = ''
  try {
    await approveRegistration(props.user, 'approve', editRoles.value)
    success.value = 'Đã duyệt tài khoản.'
    await load()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Lỗi khi duyệt'
  } finally { saving.value = false }
}

// ── Reject modal (G6 — thay window.prompt bằng BaseModal, LL-FE-14) ──────────
const showRejectModal = ref(false)
const rejectReason = ref('')
const rejectReasonError = ref('')
// AC-UX-062: lỗi CHẶN của hộp thoại phải ở TRONG hộp thoại. Trước đây ghi vào
// `error.value` — banner của TRANG, nằm DƯỚI lớp phủ ⇒ người dùng không bao giờ thấy.
const rejectModalError = ref<string | null>(null)

function openRejectModal() {
  rejectReason.value = ''
  rejectReasonError.value = ''
  rejectModalError.value = null
  showRejectModal.value = true
}

function closeRejectModal() {
  rejectModalError.value = null
  showRejectModal.value = false
}

async function confirmReject() {
  if (!props.user) return
  const reason = rejectReason.value.trim()
  if (!reason) {
    rejectReasonError.value = 'Vui lòng nhập lý do từ chối.'
    return
  }
  saving.value = true; error.value = ''; rejectModalError.value = null
  try {
    await approveRegistration(props.user, 'reject', [], reason)
    success.value = 'Đã từ chối tài khoản.'
    showRejectModal.value = false
    await load()
  } catch (e: unknown) {
    // Hộp thoại KHÔNG đóng; lý do hiện inline ngay trong hộp thoại (không phải
    // banner trang bị lớp phủ che). Chuỗi đã qua sanitizer của `axios` (AC-UX-063).
    rejectModalError.value = toApiError(e).message
      || 'Không từ chối được tài khoản. Vui lòng kiểm tra lại và thử lại.'
  } finally { saving.value = false }
}

// ── Save handlers ──────────────────────────────────────────────────────────
async function saveEdit() {
  saving.value = true; error.value = ''; success.value = ''
  try {
    // Khi user có Role Profile → KHÔNG gửi imm_roles (role do persona quản lý,
    // BE sẽ từ chối sửa thủ công). Chỉ gửi role khi gán thủ công.
    const payload: Partial<IMMUser> = {
      full_name: editFields.value.full_name,
      phone: editFields.value.phone,
      ac_department: editFields.value.ac_department,
    }
    if (!roleProfileLocked.value) {
      payload.imm_roles = editRoles.value
    }
    await updateUserInfo(props.user!, payload)
    success.value = 'Lưu thành công!'
    await load()
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Lỗi khi lưu'
  } finally { saving.value = false }
}

async function saveNew() {
  // Chuẩn hóa email: trim + lowercase trước khi gửi để khớp BE normalization.
  // Cũng giúp tránh trường hợp user paste email có khoảng trắng hoặc CAPS LOCK.
  const normalizedEmail = (newUser.value.email || '').trim().toLowerCase()
  if (!normalizedEmail) { error.value = 'Vui lòng nhập email'; return }
  if (!newUser.value.first_name?.trim()) { error.value = 'Vui lòng nhập họ tên'; return }
  newUser.value.email = normalizedEmail

  saving.value = true; error.value = ''; success.value = ''
  try {
    const res = await createSystemUser(newUser.value)
    if (res) {
      clearNewUserDraft()
      // ISS-002: phản hồi trạng thái email chào mừng cho admin (truy vết).
      if (newUser.value.send_welcome_email) {
        if (res.welcome_email_sent === false) {
          toast.warning(
            res.welcome_email_error ||
              'Tài khoản đã tạo nhưng KHÔNG gửi được email chào mừng — kiểm tra cấu hình email.',
          )
        } else if (res.welcome_email_sent === true) {
          toast.success('Đã gửi email chào mừng đến người dùng mới.')
        }
      }
      router.push(`/user-profiles/${encodeURIComponent(res.user)}`)
    }
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally { saving.value = false }
}

function handleSubmit() {
  if (isEdit.value) return saveEdit()
  return saveNew()
}

// ── Load ───────────────────────────────────────────────────────────────────
async function load() {
  if (!isEdit.value || !props.user) return
  loading.value = true
  try {
    detail.value = await getUserInfo(props.user)
    const d = detail.value
    editFields.value = {
      full_name: d.full_name || '',
      phone: d.phone || '',
      ac_department: d.ac_department || '',
    }
    editRoles.value = (d.imm_roles ?? []).map((r: unknown) =>
      ({ role: typeof r === 'object' && r !== null ? (r as { role: string }).role : (r as string) }))
    selectedRoleProfile.value = d.role_profile_name ?? ''
  } catch (e: unknown) {
    error.value = e instanceof Error ? e.message : 'Không tải được hồ sơ'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  const [roles, profiles] = await Promise.all([
    getAvailableImmRoles(),
    listRoleProfiles(),
  ])
  availableRoles.value = roles ?? []
  roleProfiles.value = profiles ?? []
  await load()
})
</script>

<template>
  <div class="page-container animate-fade-in space-y-6">
    <!-- Header -->
    <div class="flex items-center gap-3">
      <button class="text-gray-500 hover:text-gray-700" @click="router.push('/user-profiles')">
        <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M15 19l-7-7 7-7" />
        </svg>
      </button>
      <h1 class="text-xl font-semibold text-gray-800">
        {{ isEdit ? 'Hồ sơ người dùng' : 'Thêm người dùng mới' }}
      </h1>
    </div>

    <div v-if="loading" class="text-center text-gray-400 py-12">Đang tải...</div>

    <div v-if="!canEdit && isEdit && !loading" class="bg-slate-50 border border-slate-200 text-slate-700 text-sm p-3 rounded-lg">
      Bạn đang xem hồ sơ của người khác — chỉ <b>IMM System Admin</b> được phép sửa.
    </div>

    <div v-if="error" class="bg-red-50 text-red-700 text-sm p-3 rounded-lg border border-red-200">
      {{ error }}
    </div>
    <div v-if="success" class="bg-green-50 text-green-700 text-sm p-3 rounded-lg border border-green-200">{{ success }}</div>

    <!-- ─── FORM: TẠO USER MỚI ─────────────────────────────────────────── -->
    <form v-if="!isEdit" class="space-y-6" @submit.prevent="handleSubmit">
      <div class="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">Tài khoản người dùng</h2>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="sm:col-span-2">
            <label for="new-email" class="block text-xs font-medium text-gray-600 mb-1">Email <span class="text-red-500">*</span></label>
            <input
id="new-email" v-model="newUser.email" type="email" placeholder="ktv@hospital.vn"
              class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
          </div>
          <div>
            <label for="new-first-name" class="block text-xs font-medium text-gray-600 mb-1">Họ và tên đệm <span class="text-red-500">*</span></label>
            <input
id="new-first-name" v-model="newUser.first_name" type="text" placeholder="Nguyễn Văn"
              class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
          </div>
          <div>
            <label for="new-last-name" class="block text-xs font-medium text-gray-600 mb-1">Tên</label>
            <input
id="new-last-name" v-model="newUser.last_name" type="text" placeholder="A"
              class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
          </div>
          <div>
            <label for="new-password" class="block text-xs font-medium text-gray-600 mb-1">Mật khẩu ban đầu</label>
            <input
id="new-password" v-model="newUser.password" type="password" placeholder="Tối thiểu 10 ký tự (để trống = tự sinh)"
              minlength="10" autocomplete="new-password"
              class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
            <div class="mt-1.5 text-[11px] text-gray-500 leading-snug space-y-0.5">
              <p class="font-medium text-gray-600">Hướng dẫn tạo mật khẩu an toàn:</p>
              <ul class="list-disc list-inside space-y-0.5 pl-1">
                <li>Tối thiểu <b>10 ký tự</b> (khuyến nghị ≥ 12)</li>
                <li>Kết hợp <b>chữ hoa, chữ thường, số</b> và <b>ký tự đặc biệt</b> (@, #, !, %, …)</li>
                <li>Không dùng email, họ tên, ngày sinh hoặc mật khẩu phổ biến (<i>123456</i>, <i>password</i>…)</li>
                <li>Người dùng sẽ được yêu cầu đổi lại trong lần đăng nhập đầu tiên</li>
              </ul>
              <p class="text-gray-400 italic">Để trống → hệ thống tự sinh và gửi qua email chào mừng.</p>
            </div>
          </div>
          <div>
            <label for="new-phone" class="block text-xs font-medium text-gray-600 mb-1">Điện thoại</label>
            <input
id="new-phone" v-model="newUser.phone" type="text" placeholder="0901234567"
              class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
          </div>
          <div>
            <label for="new-dept" class="block text-xs font-medium text-gray-600 mb-1">Khoa / Phòng</label>
            <SmartSelect id="new-dept" v-model="newUser.ac_department" doctype="AC Department" placeholder="Chọn khoa/phòng..." />
          </div>
          <div class="col-span-2 flex items-center gap-2">
            <input id="send-welcome" v-model="newUser.send_welcome_email" type="checkbox" class="rounded" />
            <label for="send-welcome" class="text-sm text-gray-700">Gửi email chào mừng</label>
          </div>
        </div>
      </div>

      <div class="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
        <div class="flex items-baseline justify-between">
          <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">Phân quyền</h2>
          <p class="text-xs text-gray-400">Tick vào vai trò để gán quyền truy cập</p>
        </div>
        <div v-for="bucket in groupedRoles" :key="bucket.group" class="space-y-2">
          <h3 class="text-[11px] font-bold text-gray-400 uppercase tracking-widest">{{ bucket.label }}</h3>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
            <label
              v-for="role in bucket.items" :key="role.name"
              class="flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-sm transition-colors"
              :class="[
                hasNewRole(role.name) ? 'border-blue-400 bg-blue-50' : 'border-gray-200 hover:bg-gray-50',
                isBaseRole(role.name) ? 'cursor-not-allowed opacity-90' : 'cursor-pointer',
              ]"
            >
              <input type="checkbox" :checked="hasNewRole(role.name)" :disabled="isBaseRole(role.name)" class="rounded mt-0.5 shrink-0" @change="toggleNewRole(role.name)" />
              <div class="min-w-0 flex-1">
                <div class="font-medium" :class="hasNewRole(role.name) ? 'text-blue-700' : 'text-gray-800'">
                  {{ role.label }}
                  <span v-if="isBaseRole(role.name)" class="ml-1 text-[10px] font-semibold text-blue-600 uppercase">(bắt buộc)</span>
                </div>
                <p class="text-[11px] text-gray-500 mt-0.5 leading-tight">{{ role.description }}</p>
              </div>
            </label>
          </div>
        </div>
      </div>

      <div class="flex gap-3">
        <button
type="submit" :disabled="saving"
          class="btn-primary">
          {{ saving ? 'Đang tạo...' : 'Tạo tài khoản' }}
        </button>
        <button type="button" class="btn-secondary" @click="router.push('/user-profiles')">Hủy</button>
      </div>
    </form>

    <!-- ─── EDIT HỒ SƠ ────────────────────────────────────────────────── -->
    <template v-else-if="isEdit && !loading && detail">
      <!-- Thông tin đọc-only từ Employee -->
      <div class="bg-white rounded-xl border border-gray-200 p-5 space-y-3">
        <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">Thông tin tài khoản</h2>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div><span class="text-gray-500">Email:</span> <b>{{ detail.email }}</b></div>
          <div>
            <span class="text-gray-500">Trạng thái:</span>
            <span
class="ml-1 inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium"
              :class="{
                'bg-green-100 text-green-700': detail.imm_approval_status === 'Approved',
                'bg-amber-100 text-amber-700': detail.imm_approval_status === 'Pending',
                'bg-red-100 text-red-700': detail.imm_approval_status === 'Rejected',
              }">
              {{ detail.imm_approval_status === 'Approved' ? 'Đã duyệt' : detail.imm_approval_status === 'Pending' ? 'Chờ duyệt' : 'Từ chối' }}
            </span>
          </div>
          <div v-if="detail.designation"><span class="text-gray-500">Chức danh:</span> <b>{{ detail.designation }}</b></div>
          <div v-if="detail.hr_docname"><span class="text-gray-500">Mã NV:</span> <b>{{ detail.hr_docname }}</b></div>
        </div>
        <!-- Approval actions -->
        <div v-if="auth.isSystemAdmin && detail.imm_approval_status === 'Pending'" class="flex gap-2 pt-2">
          <button :disabled="saving" class="btn-primary btn-sm" @click="doApprove">Duyệt tài khoản</button>
          <button :disabled="saving" class="btn-danger btn-sm" @click="openRejectModal">Từ chối</button>
        </div>
        <div v-if="detail.imm_rejection_reason" class="text-xs text-red-600 bg-red-50 px-3 py-2 rounded">
          Lý do từ chối: {{ detail.imm_rejection_reason }}
        </div>
      </div>

      <form v-if="canEdit" class="space-y-6" @submit.prevent="handleSubmit">
        <div class="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
          <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">Thông tin cơ bản</h2>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div class="sm:col-span-2">
              <label for="edit-fullname" class="block text-xs font-medium text-gray-600 mb-1">Họ và tên</label>
              <input
id="edit-fullname" v-model="editFields.full_name" type="text"
                class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
            </div>
            <div>
              <label for="edit-phone" class="block text-xs font-medium text-gray-600 mb-1">Điện thoại</label>
              <input
id="edit-phone" v-model="editFields.phone" type="text" placeholder="0901234567"
                class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
            </div>
            <div>
              <label for="edit-dept" class="block text-xs font-medium text-gray-600 mb-1">Khoa / Phòng</label>
              <SmartSelect id="edit-dept" v-model="editFields.ac_department" doctype="AC Department" placeholder="Chọn khoa/phòng..." />
            </div>
          </div>
        </div>

        <!-- Role Profile (Frappe core) — pick 1 profile, auto-sync roles -->
        <div v-if="auth.isSystemAdmin" class="bg-white rounded-xl border border-blue-200 p-5 space-y-3">
          <div class="flex items-baseline justify-between">
            <h2 class="text-sm font-semibold text-blue-900 uppercase tracking-wide">Role Profile</h2>
            <p class="text-xs text-gray-400">Hệ thống tự động gán nhóm quyền tương ứng</p>
          </div>
          <div v-if="selectedPersona" class="flex items-center gap-2">
            <span
              class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium text-white"
              :style="{ backgroundColor: selectedPersona.color }"
            >
              <span class="w-1.5 h-1.5 rounded-full bg-white/80"></span>
              Persona: {{ selectedPersona.label }}
            </span>
          </div>
          <div class="flex items-stretch gap-2">
            <select
              v-model="selectedRoleProfile"
              :disabled="applyingProfile"
              class="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm bg-white disabled:bg-gray-50"
            >
              <option value="">— Không áp dụng persona — quản lý role thủ công</option>
              <option v-for="p in roleProfiles" :key="p.name" :value="p.name">
                {{ p.label }}
              </option>
            </select>
            <button
              type="button"
              :disabled="applyingProfile || selectedRoleProfile === (detail?.role_profile_name ?? '')"
              class="btn-primary"
              @click="applyRoleProfile"
            >
              {{ applyingProfile ? 'Đang áp dụng...' : 'Áp dụng' }}
            </button>
          </div>
          <div v-if="currentRoleProfile" class="flex flex-wrap gap-1.5 pt-1">
            <span class="text-[11px] text-gray-500">Profile này gán các role:</span>
            <span
              v-for="r in currentRoleProfile.roles" :key="r.name"
              class="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium bg-blue-100 text-blue-700"
            >
              {{ r.label }}
            </span>
          </div>
        </div>

        <!-- IMM Roles (admin only) — fallback thủ công. KHOÁ khi có Role Profile. -->
        <div v-if="auth.isSystemAdmin" class="bg-white rounded-xl border border-gray-200 p-5 space-y-4">
          <div class="flex items-baseline justify-between">
            <h2 class="text-sm font-semibold text-gray-700 uppercase tracking-wide">Phân quyền (chi tiết)</h2>
            <p class="text-xs text-gray-400">Chỉnh thủ công nếu không dùng Role Profile</p>
          </div>
          <!-- Ghi chú khoá: role do persona quản lý, không sửa thủ công được -->
          <div
            v-if="roleProfileLocked"
            class="flex items-start gap-2 bg-amber-50 border border-amber-200 text-amber-800 text-xs p-3 rounded-lg"
          >
            <svg class="w-4 h-4 shrink-0 mt-0.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
            </svg>
            <span>
              Role đang được quản lý bởi persona <b>"{{ lockedProfileLabel }}"</b> — không thể sửa thủ công.
              Bỏ persona (chọn "— Không áp dụng persona —" ở trên rồi Áp dụng) để chỉnh role tự do.
            </span>
          </div>
          <div v-for="bucket in groupedRoles" :key="bucket.group" class="space-y-2" :class="{ 'opacity-60': roleProfileLocked }">
            <h3 class="text-[11px] font-bold text-gray-400 uppercase tracking-widest">{{ bucket.label }}</h3>
            <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
              <label
                v-for="role in bucket.items" :key="role.name"
                class="flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-sm transition-colors"
                :class="[
                  hasRole(role.name) ? 'border-blue-400 bg-blue-50' : 'border-gray-200 hover:bg-gray-50',
                  (roleProfileLocked || isBaseRole(role.name)) ? 'cursor-not-allowed' : 'cursor-pointer',
                ]"
              >
                <input
                  type="checkbox" :checked="hasRole(role.name)" :disabled="roleProfileLocked || isBaseRole(role.name)"
                  class="rounded mt-0.5 shrink-0 disabled:cursor-not-allowed"
                  @change="toggleRole(role.name)"
                />
                <div class="min-w-0 flex-1">
                  <div class="font-medium" :class="hasRole(role.name) ? 'text-blue-700' : 'text-gray-800'">
                    {{ role.label }}
                    <span v-if="isBaseRole(role.name)" class="ml-1 text-[10px] font-semibold text-blue-600 uppercase">(bắt buộc)</span>
                  </div>
                  <p class="text-[11px] text-gray-500 mt-0.5 leading-tight">{{ role.description }}</p>
                </div>
              </label>
            </div>
          </div>
        </div>

        <!-- Đặt lại mật khẩu — admin only, không áp dụng cho chính mình -->
        <div v-if="auth.isSystemAdmin && !isSelf" class="bg-white rounded-xl border border-orange-200 p-5 space-y-3">
          <h2 class="text-sm font-semibold text-orange-800 uppercase tracking-wide">Đặt lại mật khẩu</h2>
          <div class="flex items-stretch gap-2">
            <input
              v-model="resetPwd"
              type="password"
              placeholder="Mật khẩu mới (tối thiểu 10 ký tự)"
              minlength="10"
              autocomplete="new-password"
              class="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-orange-400"
            />
            <button
              type="button"
              :disabled="resettingPwd || resetPwd.length < 10"
              class="btn-secondary whitespace-nowrap"
              @click="doResetPassword"
            >
              {{ resettingPwd ? 'Đang lưu...' : 'Đặt lại' }}
            </button>
          </div>
          <p v-if="resetError" class="text-xs text-red-600">{{ resetError }}</p>
          <p v-if="resetSuccess" class="text-xs text-green-600">{{ resetSuccess }}</p>
        </div>

        <div class="flex gap-3">
          <button
type="submit" :disabled="saving"
            class="btn-primary">
            {{ saving ? 'Đang lưu...' : 'Lưu hồ sơ' }}
          </button>
          <button type="button" class="btn-secondary" @click="router.push('/user-profiles')">Hủy</button>
        </div>
      </form>
    </template>

    <!-- ─── MODAL: TỪ CHỐI TÀI KHOẢN (G6) ───────────────────────────────── -->
    <BaseModal
      v-if="showRejectModal"
      title="Từ chối tài khoản"
      size="md"
      danger
      :error="rejectModalError"
      @close="closeRejectModal"
    >
      <div class="space-y-3">
        <p class="text-sm text-gray-600">
          Nhập lý do từ chối tài khoản <b>{{ detail?.email }}</b>. Lý do sẽ được lưu lại
          và hiển thị cho người dùng.
        </p>
        <div>
          <label for="reject-reason" class="block text-xs font-medium text-gray-600 mb-1">
            Lý do từ chối <span class="text-red-500">*</span>
          </label>
          <textarea
            id="reject-reason"
            v-model="rejectReason"
            rows="3"
            placeholder="VD: Thiếu giấy tờ xác minh, email không thuộc tổ chức…"
            class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-400"
            @input="rejectReasonError = ''"
          ></textarea>
          <p v-if="rejectReasonError" class="text-xs text-red-600 mt-1">{{ rejectReasonError }}</p>
        </div>
      </div>
      <template #footer>
        <button
          type="button"
          class="btn-secondary"
          @click="closeRejectModal"
        >
          Hủy
        </button>
        <button
          type="button"
          :disabled="saving"
          class="btn-danger"
          @click="confirmReject"
        >
          {{ saving ? 'Đang xử lý...' : 'Xác nhận từ chối' }}
        </button>
      </template>
    </BaseModal>
  </div>
</template>
