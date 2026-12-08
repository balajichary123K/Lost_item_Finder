<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm"
  >
    <div class="relative w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-3xl bg-white shadow-2xl border border-slate-200">
      <div class="flex items-center justify-between border-b border-slate-100 px-6 py-4">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-100 text-indigo-700">
            <ShieldAlert class="h-5 w-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-slate-900">AI Ownership Verification Quiz</h2>
            <p class="text-xs text-slate-500">
              {{ item?.title }} • Found at {{ item?.location_found }}
            </p>
          </div>
        </div>
        <button
          type="button"
          @click="$emit('close')"
          class="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
        >
          <X class="h-5 w-5" />
        </button>
      </div>

      <div class="p-6 space-y-5">
        <div class="flex items-center justify-between gap-4 rounded-2xl bg-slate-50 border border-slate-200 p-3.5">
          <div class="flex items-center gap-3">
            <img
              :src="item?.redacted_image_url"
              alt="Redacted preview"
              class="h-14 w-18 rounded-xl object-cover border border-slate-200"
            />
            <div class="text-xs text-slate-600 leading-relaxed">
              <span class="font-semibold text-slate-800 block mb-0.5">
                Zero-Leakage &amp; Anti-Brute-Force Active
              </span>
              Max 2 attempts per item. Confidence ≥ 80% required to unlock a 48-hour Collection Pass.
            </div>
          </div>
          <span
            v-if="session"
            class="shrink-0 rounded-full bg-indigo-50 border border-indigo-200 px-2.5 py-1 text-[11px] font-bold text-indigo-700"
          >
            {{ session.attempts_remaining }} attempt(s) left
          </span>
        </div>

        <!-- Step 1: Claimant identity -->
        <div v-if="!session && !loadingStart" class="space-y-4">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label class="block text-xs font-semibold text-slate-700 mb-1">Your Full Name *</label>
              <input
                v-model="claimantName"
                type="text"
                placeholder="e.g., Aarav Sharma"
                class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-700 mb-1">Campus Email</label>
              <input
                v-model="claimantEmail"
                type="email"
                placeholder="e.g., aarav@campus.edu"
                class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>
          <div v-if="errorMsg" class="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">
            {{ errorMsg }}
          </div>
          <button
            type="button"
            @click="beginQuiz"
            class="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 transition"
          >
            Start Security Verification
          </button>
        </div>

        <div v-if="loadingStart" class="py-10 text-center space-y-2">
          <Loader2 class="h-8 w-8 animate-spin text-indigo-600 mx-auto" />
          <p class="text-sm font-medium text-slate-700">
            Verification Agent is generating zero-hint security questions...
          </p>
        </div>

        <!-- Step 2: Quiz Questions -->
        <form v-if="session && !result?.passed" @submit.prevent="submitQuiz" class="space-y-4">
          <div
            v-for="(q, idx) in session.questions"
            :key="q.id"
            class="rounded-2xl border border-slate-200 bg-slate-50/60 p-4 space-y-2"
          >
            <label class="block text-sm font-semibold text-slate-800">
              Q{{ idx + 1 }}. {{ q.question }}
            </label>
            <input
              v-model="answers[q.id]"
              type="text"
              required
              :disabled="Boolean(result?.locked)"
              placeholder="Enter your specific answer..."
              class="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none disabled:bg-slate-100"
            />
          </div>

          <!-- Failed / Locked attempt feedback -->
          <div
            v-if="result && !result.passed"
            class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 space-y-1.5"
          >
            <div class="font-semibold">
              Verification Not Confirmed (Score: {{ Math.round(result.score * 100) }}% • Required: 80%)
            </div>
            <p class="text-xs leading-relaxed">{{ result.feedback }}</p>
            <p class="text-xs font-semibold">
              {{
                result.attempts_remaining > 0
                  ? `This session is locked. Remaining attempts for this item: ${result.attempts_remaining}.`
                  : 'All verification attempts for this item are now exhausted.'
              }}
            </p>
          </div>

          <div v-if="errorMsg" class="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">
            {{ errorMsg }}
          </div>

          <div class="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              @click="$emit('close')"
              class="rounded-xl border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Close
            </button>
            <button
              v-if="result?.locked && result?.attempts_remaining > 0"
              type="button"
              @click="beginQuiz"
              class="rounded-xl bg-amber-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-amber-700"
            >
              Start Final Attempt ({{ result.attempts_remaining }} left)
            </button>
            <button
              v-else-if="!result?.locked"
              type="submit"
              :disabled="submitting"
              class="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
              <span>{{ submitting ? 'Grading Answers...' : 'Submit Verification Answers' }}</span>
            </button>
          </div>
        </form>

        <!-- Step 3: Passed -->
        <div v-if="result?.passed && result?.claim" class="space-y-5">
          <div class="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 flex items-start gap-3">
            <CheckCircle2 class="h-6 w-6 text-emerald-600 shrink-0 mt-0.5" />
            <div>
              <h3 class="text-sm font-bold text-emerald-900">Ownership Verified!</h3>
              <p class="text-xs text-emerald-800 mt-0.5">{{ result.feedback }}</p>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
            <QrBadge
              :collection-code="result.claim.collection_code"
              :qr-data-uri="result.claim.qr_data_uri"
            />
            <div class="space-y-3 text-xs text-slate-600">
              <div class="rounded-xl bg-slate-50 border border-slate-200 p-3">
                <div class="font-semibold text-slate-800 mb-1">Next Step: College Reception</div>
                <p class="leading-relaxed">{{ result.claim.pickup_instructions }}</p>
              </div>
              <div class="text-[11px] text-slate-500">
                Expires: <span class="font-semibold text-amber-700">{{ formatDate(result.claim.expires_at) }}</span>
              </div>
            </div>
          </div>

          <div class="flex justify-end gap-3">
            <button
              type="button"
              @click="$emit('view-claims')"
              class="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
            >
              Open My Claims &amp; Pass
            </button>
          </div>
        </div>

        <div v-if="trace.length" class="rounded-xl bg-slate-900 p-3 text-[11px] font-mono text-slate-300 space-y-1">
          <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">
            LangGraph Agent Execution Trace
          </div>
          <div v-for="(line, i) in trace" :key="i">{{ line }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { CheckCircle2, Loader2, ShieldAlert, X } from 'lucide-vue-next'
import { api } from '../api/client'
import QrBadge from './QrBadge.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  item: { type: Object, default: null },
  lostReportId: { type: String, default: null },
  initialClaimantName: { type: String, default: '' },
  initialClaimantEmail: { type: String, default: '' },
  initialDescription: { type: String, default: '' },
})

const emit = defineEmits(['close', 'verified', 'view-claims'])

const claimantName = ref('')
const claimantEmail = ref('')
const loadingStart = ref(false)
const submitting = ref(false)
const session = ref(null)
const answers = reactive({})
const result = ref(null)
const errorMsg = ref('')
const trace = ref([])

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      session.value = null
      result.value = null
      errorMsg.value = ''
      trace.value = []
      claimantName.value = props.initialClaimantName || ''
      claimantEmail.value = props.initialClaimantEmail || ''
      Object.keys(answers).forEach((k) => delete answers[k])
      if (props.initialClaimantName && props.item) {
        beginQuiz()
      }
    }
  }
)

async function beginQuiz() {
  if (!props.item) return
  if (!claimantName.value.trim()) {
    errorMsg.value = 'Please enter your name before starting verification.'
    return
  }
  loadingStart.value = true
  errorMsg.value = ''
  result.value = null
  try {
    const res = await api.startVerification({
      found_item_id: props.item.id,
      lost_report_id: props.lostReportId,
      claimant_name: claimantName.value.trim(),
      claimant_email: claimantEmail.value.trim(),
      claimant_description: props.initialDescription || '',
    })
    session.value = res
    trace.value = res.agent_trace || []
    Object.keys(answers).forEach((k) => delete answers[k])
    for (const q of res.questions) {
      answers[q.id] = ''
    }
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    loadingStart.value = false
  }
}

async function submitQuiz() {
  if (!session.value) return
  submitting.value = true
  errorMsg.value = ''
  try {
    const payload = {
      session_id: session.value.session_id,
      answers: session.value.questions.map((q) => ({
        question_id: q.id,
        answer: answers[q.id] || '',
      })),
    }
    const res = await api.submitVerification(payload)
    result.value = res
    trace.value = [...trace.value, ...(res.agent_trace || [])]
    if (res.passed) {
      emit('verified', res.claim)
    }
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    submitting.value = false
  }
}

function formatDate(ts) {
  if (!ts) return '48 hours from approval'
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}
</script>
