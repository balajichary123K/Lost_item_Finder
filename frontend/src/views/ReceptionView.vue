<template>
  <div class="mx-auto max-w-6xl space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <div class="inline-flex items-center gap-1.5 rounded-full bg-slate-900 px-3 py-1 text-[11px] font-semibold text-amber-300 mb-1.5">
          <Building2 class="h-3.5 w-3.5" />
          <span>Authenticated Staff Portal</span>
        </div>
        <h1 class="text-2xl font-extrabold text-slate-900">College Reception Verification &amp; Custody Desk</h1>
        <p class="text-sm text-slate-500">
          Log physical shelf/bin intake, inspect private unblurred photos, verify Student Roll Numbers, and maintain an immutable audit trail.
        </p>
      </div>

      <div v-if="staffToken" class="flex items-center gap-3">
        <span class="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-1.5 text-xs font-semibold text-emerald-800">
          Signed in: {{ currentStaffId }}
        </span>
        <button
          type="button"
          @click="logoutStaff"
          class="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          Lock Desk
        </button>
      </div>
    </div>

    <!-- Staff PIN Gate -->
    <section v-if="!staffToken" class="mx-auto max-w-md glass-card rounded-3xl p-6 space-y-4">
      <div class="flex items-center gap-3">
        <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-amber-300">
          <Lock class="h-5 w-5" />
        </div>
        <div>
          <h2 class="text-base font-bold text-slate-900">Reception Staff Sign-In</h2>
          <p class="text-xs text-slate-500">PIN required to view private unblurred item photos.</p>
        </div>
      </div>

      <form @submit.prevent="loginStaff" class="space-y-3">
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">Reception Staff ID *</label>
          <input
            v-model="staffIdInput"
            type="text"
            required
            placeholder="e.g., Desk-Staff-01"
            class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">Reception PIN *</label>
          <input
            v-model="pinInput"
            type="password"
            required
            placeholder="Enter 4+ digit Reception PIN"
            class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <p class="mt-1 text-[11px] text-slate-400">Default local dev PIN in .env.example: <span class="font-mono">2468</span></p>
        </div>
        <div v-if="authError" class="rounded-xl bg-rose-50 border border-rose-200 p-2.5 text-xs text-rose-700">
          {{ authError }}
        </div>
        <button
          type="submit"
          :disabled="loggingIn"
          class="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
        >
          {{ loggingIn ? 'Authenticating...' : 'Unlock Reception Portal' }}
        </button>
      </form>
    </section>

    <!-- Authenticated Portal Content -->
    <template v-else>
      <!-- Step 1: Pending Physical Intake (REPORTED_BY_FINDER -> DEPOSITED_AT_RECEPTION) -->
      <section v-if="pendingIntake.length" class="glass-card rounded-3xl p-6 space-y-4 border-sky-200">
        <div class="flex items-center justify-between">
          <div>
            <h2 class="text-base font-bold text-slate-900">Pending Physical Drop-Off (Step 1 Custody)</h2>
            <p class="text-xs text-slate-500">
              Items reported online by finders awaiting physical logging and shelf/bin assignment at Reception.
            </p>
          </div>
          <span class="rounded-full bg-sky-100 px-2.5 py-1 text-xs font-bold text-sky-800">
            {{ pendingIntake.length }} pending
          </span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div
            v-for="p in pendingIntake"
            :key="p.id"
            class="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between"
          >
            <div class="flex items-center gap-3">
              <img :src="p.redacted_image_path" :alt="p.title" class="h-14 w-16 rounded-xl object-cover" />
              <div class="text-xs">
                <div class="font-bold text-slate-900">{{ p.title }}</div>
                <div class="text-slate-500">{{ p.category }} • Found at {{ p.location_found }}</div>
                <div class="text-slate-500">Finder: {{ p.finder_name }}</div>
              </div>
            </div>
            <div class="flex items-center gap-2 w-full sm:w-auto">
              <input
                v-model="shelfInputs[p.id]"
                type="text"
                placeholder="Shelf A-06"
                class="w-28 rounded-xl border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono"
              />
              <button
                type="button"
                @click="logDeposit(p.id)"
                class="rounded-xl bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-700 whitespace-nowrap"
              >
                Log Receipt
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Step 2: Collection Code Lookup -->
      <section class="glass-card rounded-3xl p-6 space-y-4">
        <form @submit.prevent="lookupCode()" class="flex flex-col sm:flex-row gap-3">
          <div class="relative flex-1">
            <QrCode class="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              v-model="codeInput"
              type="text"
              placeholder="Enter Collection Code (e.g., REC-74A9-2F1C)..."
              class="w-full rounded-2xl border border-slate-300 bg-white pl-10 pr-4 py-3 font-mono text-sm uppercase tracking-wider focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            :disabled="lookingUp"
            class="inline-flex items-center justify-center gap-2 rounded-2xl bg-slate-900 px-6 py-3 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            <Loader2 v-if="lookingUp" class="h-4 w-4 animate-spin" />
            <span>Inspect Unblurred Record</span>
          </button>
        </form>

        <div v-if="pendingQueue.length" class="flex flex-wrap items-center gap-2 text-xs">
          <span class="font-semibold text-slate-500">Pending Pickup Queue:</span>
          <button
            v-for="q in pendingQueue"
            :key="q.id"
            type="button"
            @click="selectQuickCode(q.collection_code)"
            class="inline-flex items-center gap-1.5 rounded-lg bg-indigo-50 border border-indigo-200 px-2.5 py-1 font-mono font-semibold text-indigo-700 hover:bg-indigo-100"
          >
            <span>{{ q.collection_code }}</span>
            <span class="font-sans font-normal text-indigo-600">({{ q.claimant_name }} • {{ q.shelf_bin || 'No Bin' }})</span>
          </button>
        </div>

        <div v-if="errorMsg" class="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">
          {{ errorMsg }}
        </div>
        <div v-if="redeemBanner" class="rounded-xl bg-emerald-50 border border-emerald-200 p-3.5 text-sm font-semibold text-emerald-800 flex items-center gap-2">
          <CheckCircle2 class="h-5 w-5 text-emerald-600 shrink-0" />
          <span>{{ redeemBanner }}</span>
        </div>
      </section>

      <!-- Inspected Item Panel -->
      <section v-if="lookupResult" class="glass-card rounded-3xl p-6 space-y-6">
        <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <div class="flex items-center gap-2">
              <span class="font-mono text-xs font-bold text-indigo-600">{{ lookupResult.collection_code }}</span>
              <span class="rounded-md bg-indigo-100 px-2 py-0.5 text-[11px] font-bold text-indigo-800">
                {{ lookupResult.shelf_bin }}
              </span>
            </div>
            <h2 class="text-xl font-extrabold text-slate-900">{{ lookupResult.item_title }}</h2>
            <p class="text-xs text-slate-500">
              Claimant: <strong class="text-slate-800">{{ lookupResult.claimant_name }}</strong>
              <span v-if="lookupResult.claimant_email"> • {{ lookupResult.claimant_email }}</span>
              • Found: <strong>{{ lookupResult.location_found }}</strong>
              <span v-if="lookupResult.expires_at"> • Pass Expires: {{ formatDate(lookupResult.expires_at) }}</span>
            </p>
          </div>
          <span
            :class="[
              'rounded-full px-3.5 py-1.5 text-xs font-bold',
              lookupResult.status === 'HANDED_OVER'
                ? 'bg-emerald-100 text-emerald-800'
                : lookupResult.status === 'DISPUTED' || lookupResult.status === 'EXPIRED'
                  ? 'bg-rose-100 text-rose-800'
                  : 'bg-amber-100 text-amber-800',
            ]"
          >
            {{ lookupResult.status }}
          </span>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <!-- Side-by-Side Unblurred Original Photo vs Redacted -->
          <div class="lg:col-span-6 space-y-3">
            <div class="rounded-2xl overflow-hidden border-2 border-emerald-500 bg-slate-900">
              <div class="bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white flex items-center justify-between">
                <span class="inline-flex items-center gap-1.5">
                  <Eye class="h-3.5 w-3.5" />
                  PRIVATE UNBLURRED ORIGINAL (STAFF TOKEN AUTH)
                </span>
                <span>{{ lookupResult.category }}</span>
              </div>
              <img
                v-if="privatePhotoUrl"
                :src="privatePhotoUrl"
                :alt="lookupResult.item_title"
                class="w-full max-h-72 object-contain bg-slate-950"
              />
              <div v-else class="py-16 text-center text-xs text-slate-400">
                Loading authenticated original photo...
              </div>
            </div>

            <div class="flex items-center gap-3 rounded-xl bg-slate-50 border border-slate-200 p-2.5 text-xs text-slate-600">
              <img :src="lookupResult.redacted_image_url" alt="Public redacted" class="h-12 w-16 rounded-lg object-cover" />
              <span>Side-by-side reference: blurred preview shown publicly prior to verification.</span>
            </div>

            <!-- Student Verification Q&A Transcript -->
            <div v-if="lookupResult.qa_transcript?.length" class="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-2">
              <div class="text-xs font-bold uppercase tracking-wider text-slate-600">
                Student Verification Q&amp;A Transcript
              </div>
              <div
                v-for="(qa, i) in lookupResult.qa_transcript"
                :key="i"
                class="rounded-xl bg-white border border-slate-200 p-2.5 text-xs space-y-1"
              >
                <div class="font-semibold text-slate-800">Q{{ i + 1 }}: {{ qa.question }}</div>
                <div class="text-indigo-700 font-medium">Answer: {{ qa.answer }}</div>
              </div>
            </div>
          </div>

          <!-- Private Ground Truth + Mandatory ID Handover + Dispute Flag -->
          <div class="lg:col-span-6 space-y-4">
            <div class="rounded-2xl bg-slate-900 text-slate-100 p-4 space-y-2.5">
              <div class="text-xs font-bold uppercase tracking-wider text-amber-300">
                Private Ground-Truth Verification Facts
              </div>
              <ul class="list-disc pl-4 space-y-1 text-xs text-slate-200">
                <li v-for="(fact, i) in lookupResult.hidden_verification_facts" :key="i">
                  {{ fact }}
                </li>
              </ul>
              <div v-if="lookupResult.ocr_text" class="pt-2 border-t border-slate-800 text-xs">
                <span class="text-slate-400">Full Unmasked OCR: </span>
                <span class="font-mono text-emerald-300 font-semibold">{{ lookupResult.ocr_text }}</span>
              </div>
            </div>

            <!-- Confirm Handover Form -->
            <div
              v-if="lookupResult.status === 'VERIFIED_FOR_PICKUP'"
              class="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-4 space-y-3"
            >
              <h3 class="text-sm font-bold text-slate-900">Confirm Physical Handover</h3>
              <div>
                <label class="block text-xs font-semibold text-slate-700 mb-1">
                  Claimant College Roll Number / Student ID *
                </label>
                <input
                  v-model="studentRollNo"
                  type="text"
                  placeholder="e.g., 2024CS108"
                  class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label class="block text-xs font-semibold text-slate-700 mb-1">Handover Notes</label>
                <input
                  v-model="handoverNotes"
                  type="text"
                  placeholder="e.g., Physical item matches photo and student ID confirmed"
                  class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <label class="flex items-center gap-2 rounded-xl bg-white border border-indigo-200 p-2.5 text-xs font-semibold text-slate-800 cursor-pointer">
                <input v-model="idVerifiedCheck" type="checkbox" class="h-4 w-4 rounded text-indigo-600" />
                <span>Mandatory: Student ID &amp; Roll Number physically verified at Reception Desk</span>
              </label>

              <button
                type="button"
                :disabled="redeeming || !idVerifiedCheck || !studentRollNo.trim()"
                @click="confirmHandover"
                class="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 py-2.5 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                <Loader2 v-if="redeeming" class="h-4 w-4 animate-spin" />
                <CheckCircle2 v-else class="h-4 w-4" />
                <span>{{ redeeming ? 'Closing Case...' : 'Confirm Physical Handover (HANDED_OVER)' }}</span>
              </button>
            </div>

            <div
              v-else-if="lookupResult.status === 'HANDED_OVER'"
              class="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900 space-y-1"
            >
              <div class="font-bold text-sm">Case Closed — Handed Over</div>
              <p>
                Released by <strong>{{ lookupResult.handed_over_by }}</strong> to Roll No
                <strong class="font-mono">{{ lookupResult.student_roll_no }}</strong> on
                {{ formatDate(lookupResult.handed_over_at) }}.
              </p>
              <p v-if="lookupResult.reception_notes">Notes: {{ lookupResult.reception_notes }}</p>
            </div>

            <div
              v-else
              class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900 space-y-1"
            >
              <div class="font-bold text-sm">Status: {{ lookupResult.status }}</div>
              <p v-if="lookupResult.dispute_reason">Dispute Reason: {{ lookupResult.dispute_reason }}</p>
            </div>

            <!-- Dispute / Escalate Flag -->
            <div
              v-if="lookupResult.status !== 'HANDED_OVER' && lookupResult.status !== 'DISPUTED'"
              class="rounded-2xl border border-rose-200 bg-rose-50/40 p-4 space-y-2.5"
            >
              <div class="flex items-center gap-1.5 text-xs font-bold text-rose-800">
                <AlertTriangle class="h-4 w-4" />
                <span>Flag Dispute / Physical Mismatch</span>
              </div>
              <div class="flex gap-2">
                <input
                  v-model="disputeReason"
                  type="text"
                  placeholder="Describe mismatch or competing claimant..."
                  class="flex-1 rounded-xl border border-rose-200 bg-white px-3 py-1.5 text-xs"
                />
                <button
                  type="button"
                  :disabled="disputing || disputeReason.trim().length < 5"
                  @click="flagDispute"
                  class="rounded-xl bg-rose-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  Dispute / Escalate
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Claims Log -->
      <section class="glass-card rounded-3xl p-6 space-y-4">
        <h2 class="text-base font-bold text-slate-900">Reception Claims &amp; Handover Queue</h2>
        <div class="overflow-x-auto">
          <table class="min-w-full text-left text-xs">
            <thead class="border-b border-slate-200 text-slate-500 uppercase">
              <tr>
                <th class="py-2.5 pr-4">Code</th>
                <th class="py-2.5 pr-4">Item</th>
                <th class="py-2.5 pr-4">Shelf/Bin</th>
                <th class="py-2.5 pr-4">Claimant</th>
                <th class="py-2.5 pr-4">Status</th>
                <th class="py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              <tr v-for="row in allClaims" :key="row.id" class="hover:bg-slate-50/70">
                <td class="py-3 pr-4 font-mono font-bold text-indigo-700">{{ row.collection_code }}</td>
                <td class="py-3 pr-4 font-semibold text-slate-800">{{ row.item_title }}</td>
                <td class="py-3 pr-4 font-mono text-slate-600">{{ row.shelf_bin || '—' }}</td>
                <td class="py-3 pr-4 text-slate-600">{{ row.claimant_name }}</td>
                <td class="py-3 pr-4">
                  <span
                    :class="[
                      'rounded-full px-2.5 py-0.5 text-[11px] font-bold',
                      row.status === 'HANDED_OVER'
                        ? 'bg-emerald-100 text-emerald-800'
                        : row.status === 'DISPUTED' || row.status === 'EXPIRED'
                          ? 'bg-rose-100 text-rose-800'
                          : 'bg-amber-100 text-amber-800',
                    ]"
                  >
                    {{ row.status }}
                  </span>
                </td>
                <td class="py-3 text-right">
                  <button
                    type="button"
                    @click="selectQuickCode(row.collection_code)"
                    class="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    Inspect
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <!-- Immutable Audit Logs -->
      <section class="glass-card rounded-3xl p-6 space-y-3">
        <h2 class="text-base font-bold text-slate-900">Immutable Custody &amp; Handover Audit Log</h2>
        <div class="overflow-x-auto max-h-64 overflow-y-auto">
          <table class="min-w-full text-left text-[11px]">
            <thead class="border-b border-slate-200 text-slate-500 uppercase">
              <tr>
                <th class="py-2 pr-3">Event</th>
                <th class="py-2 pr-3">Item / Code</th>
                <th class="py-2 pr-3">Staff / Roll No</th>
                <th class="py-2 pr-3">Shelf</th>
                <th class="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 font-mono">
              <tr v-for="log in auditLogs" :key="log.id">
                <td class="py-2 pr-3 font-semibold text-slate-800">{{ log.event_type }}</td>
                <td class="py-2 pr-3 text-indigo-700">{{ log.collection_code || log.item_id || '—' }}</td>
                <td class="py-2 pr-3 text-slate-600">
                  {{ log.reception_staff_id || 'System' }}
                  <span v-if="log.student_roll_no"> / {{ log.student_roll_no }}</span>
                </td>
                <td class="py-2 pr-3 text-slate-600">{{ log.shelf_bin || '—' }}</td>
                <td class="py-2 text-slate-500">{{ formatDate(log.created_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { AlertTriangle, Building2, CheckCircle2, Eye, Loader2, Lock, QrCode } from 'lucide-vue-next'
import { api } from '../api/client'

const emit = defineEmits(['redeemed'])

const TOKEN_KEY = 'campusfind_reception_token'
const STAFF_KEY = 'campusfind_reception_staff'

const staffToken = ref(sessionStorage.getItem(TOKEN_KEY) || '')
const currentStaffId = ref(sessionStorage.getItem(STAFF_KEY) || '')
const staffIdInput = ref('Desk-Staff-01')
const pinInput = ref('')
const loggingIn = ref(false)
const authError = ref('')

const codeInput = ref('')
const lookingUp = ref(false)
const lookupResult = ref(null)
const privatePhotoUrl = ref('')

const pendingIntake = ref([])
const shelfInputs = reactive({})
const allClaims = ref([])
const auditLogs = ref([])

const studentRollNo = ref('')
const handoverNotes = ref('')
const idVerifiedCheck = ref(false)
const redeeming = ref(false)

const disputeReason = ref('')
const disputing = ref(false)

const errorMsg = ref('')
const redeemBanner = ref('')

const pendingQueue = computed(() =>
  allClaims.value.filter((c) => c.status === 'VERIFIED_FOR_PICKUP')
)

function revokePrivatePhoto() {
  if (privatePhotoUrl.value) {
    URL.revokeObjectURL(privatePhotoUrl.value)
    privatePhotoUrl.value = ''
  }
}

async function loginStaff() {
  loggingIn.value = true
  authError.value = ''
  try {
    const res = await api.loginReception({
      staff_id: staffIdInput.value.trim(),
      pin: pinInput.value.trim(),
    })
    staffToken.value = res.token
    currentStaffId.value = res.staff_id
    sessionStorage.setItem(TOKEN_KEY, res.token)
    sessionStorage.setItem(STAFF_KEY, res.staff_id)
    pinInput.value = ''
    await loadQueue()
  } catch (err) {
    authError.value = err.message
  } finally {
    loggingIn.value = false
  }
}

function logoutStaff() {
  staffToken.value = ''
  currentStaffId.value = ''
  lookupResult.value = null
  revokePrivatePhoto()
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(STAFF_KEY)
}

async function loadQueue() {
  if (!staffToken.value) return
  try {
    const [pending, claims, logs] = await Promise.all([
      api.getPendingIntake(staffToken.value),
      api.getReceptionClaims(staffToken.value),
      api.getAuditLogs(staffToken.value),
    ])
    pendingIntake.value = pending
    for (const p of pending) {
      if (!shelfInputs[p.id]) shelfInputs[p.id] = 'Shelf A-06'
    }
    allClaims.value = claims
    auditLogs.value = logs
  } catch (err) {
    if (String(err.message).includes('401') || String(err.message).toLowerCase().includes('token')) {
      logoutStaff()
    } else {
      errorMsg.value = err.message
    }
  }
}

async function logDeposit(itemId) {
  const shelf = (shelfInputs[itemId] || '').trim()
  if (!shelf) return
  errorMsg.value = ''
  try {
    await api.depositItem(staffToken.value, { item_id: itemId, shelf_bin: shelf, notes: 'Logged at desk' })
    await loadQueue()
    emit('redeemed')
  } catch (err) {
    errorMsg.value = err.message
  }
}

function selectQuickCode(code) {
  codeInput.value = code
  lookupCode(code)
}

async function lookupCode(explicitCode = null) {
  const target = (explicitCode || codeInput.value).trim().toUpperCase()
  if (!target || !staffToken.value) return
  lookingUp.value = true
  errorMsg.value = ''
  redeemBanner.value = ''
  idVerifiedCheck.value = false
  studentRollNo.value = ''
  revokePrivatePhoto()
  try {
    const res = await api.lookupCollectionCode(staffToken.value, target)
    lookupResult.value = res
    privatePhotoUrl.value = await api.fetchPrivateImageUrl(staffToken.value, res.item_id)
  } catch (err) {
    lookupResult.value = null
    errorMsg.value = err.message
  } finally {
    lookingUp.value = false
  }
}

async function confirmHandover() {
  if (!lookupResult.value || !idVerifiedCheck.value) return
  redeeming.value = true
  errorMsg.value = ''
  try {
    const res = await api.redeemCollectionCode(staffToken.value, {
      collection_code: lookupResult.value.collection_code,
      student_roll_no: studentRollNo.value.trim(),
      id_verified: idVerifiedCheck.value,
      notes: handoverNotes.value.trim(),
    })
    redeemBanner.value = res.message
    await lookupCode(lookupResult.value.collection_code)
    await loadQueue()
    emit('redeemed')
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    redeeming.value = false
  }
}

async function flagDispute() {
  if (!lookupResult.value || disputeReason.value.trim().length < 5) return
  disputing.value = true
  errorMsg.value = ''
  try {
    await api.disputeItem(staffToken.value, {
      item_id: lookupResult.value.item_id,
      collection_code: lookupResult.value.collection_code,
      reason: disputeReason.value.trim(),
    })
    disputeReason.value = ''
    await lookupCode(lookupResult.value.collection_code)
    await loadQueue()
    emit('redeemed')
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    disputing.value = false
  }
}

function formatDate(ts) {
  if (!ts) return ''
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}

onMounted(loadQueue)
onUnmounted(revokePrivatePhoto)
defineExpose({ loadQueue })
</script>
