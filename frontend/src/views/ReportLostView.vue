<template>
  <div class="mx-auto max-w-6xl space-y-6">
    <div>
      <h1 class="text-2xl font-extrabold text-slate-900">Report Lost Item &amp; Live Multimodal Matcher</h1>
      <p class="text-sm text-slate-500">
        Describe what you lost, upload a reference photo (or both). The Matcher Agent filters by campus location &amp; time and scores OpenCLIP similarity.
      </p>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- Left: Lost Item Form -->
      <form @submit.prevent="runSearch" class="lg:col-span-5 glass-card rounded-3xl p-6 space-y-4 h-fit">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Your Name *</label>
            <input
              v-model="claimantName"
              type="text"
              required
              placeholder="e.g., Aarav Sharma"
              class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Campus Email</label>
            <input
              v-model="claimantEmail"
              type="email"
              placeholder="aarav@campus.edu"
              class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">
            Item Description (color, brand, type)
          </label>
          <textarea
            v-model="description"
            rows="3"
            placeholder="e.g., Matte black Sony wireless earbuds case lost near Canteen..."
            class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Category (optional)</label>
            <select
              v-model="category"
              class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option value="">Auto-detect</option>
              <option v-for="cat in categories" :key="cat" :value="cat">{{ cat }}</option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Location Lost</label>
            <select
              v-model="locationLost"
              class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option v-for="loc in locations" :key="loc" :value="loc">{{ loc }}</option>
            </select>
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">Approximate Time Lost</label>
          <input
            v-model="lostTimestamp"
            type="datetime-local"
            class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <!-- Optional reference photo -->
        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">
            Optional Reference Photo (for image-to-image OpenCLIP search)
          </label>
          <div class="flex items-center gap-3">
            <input
              type="file"
              accept="image/*"
              @change="onRefFileChange"
              class="block w-full text-xs text-slate-600 file:mr-3 file:rounded-xl file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700 hover:file:bg-indigo-100"
            />
            <img
              v-if="refPreviewUrl"
              :src="refPreviewUrl"
              alt="Reference"
              class="h-12 w-12 rounded-lg object-cover border border-slate-200 shrink-0"
            />
          </div>
        </div>

        <!-- Quick Demo Prompts -->
        <div class="rounded-2xl bg-slate-50 border border-slate-200 p-3 space-y-1.5">
          <div class="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
            Quick Test Queries (Pre-Seeded Items)
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="sample in quickSamples"
              :key="sample.label"
              type="button"
              @click="applySample(sample)"
              class="rounded-lg bg-white border border-slate-200 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-indigo-400 hover:text-indigo-700"
            >
              {{ sample.label }}
            </button>
          </div>
        </div>

        <div v-if="errorMsg" class="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">
          {{ errorMsg }}
        </div>

        <button
          type="submit"
          :disabled="searching"
          class="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-indigo-600 py-3 text-sm font-bold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-50 transition"
        >
          <Loader2 v-if="searching" class="h-4 w-4 animate-spin" />
          <SearchCheck v-else class="h-4 w-4" />
          <span>{{ searching ? 'Running Matcher Agent...' : 'Search Campus Dataset & Log Report' }}</span>
        </button>
      </form>

      <!-- Right: Live Matcher Results -->
      <div class="lg:col-span-7 space-y-4">
        <div v-if="!matchResponse && !searching" class="glass-card rounded-3xl p-10 text-center space-y-2">
          <SearchCheck class="h-10 w-10 text-slate-300 mx-auto" />
          <p class="text-sm font-semibold text-slate-700">Ready to Search Campus Dataset</p>
          <p class="text-xs text-slate-500 max-w-md mx-auto">
            Submit your lost item details on the left. Matches scoring ≥ 0.72 trigger immediate verification; even if none match yet, your open report is saved for reverse-matching when new items arrive.
          </p>
        </div>

        <div v-if="matchResponse" class="space-y-4">
          <!-- Match Alert Banner -->
          <div
            :class="[
              'rounded-2xl border p-4 flex items-start gap-3',
              matchResponse.matches_found > 0
                ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                : 'border-amber-200 bg-amber-50 text-amber-900',
            ]"
          >
            <CheckCircle2 v-if="matchResponse.matches_found > 0" class="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
            <Clock v-else class="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
            <div class="text-xs space-y-1">
              <div class="font-bold text-sm">
                {{
                  matchResponse.matches_found > 0
                    ? `${matchResponse.matches_found} High-Confidence Match(es) Found (≥ ${Math.round(matchResponse.threshold * 100)}%)!`
                    : 'No High-Confidence Match Above Threshold Yet — Open Report Saved'
                }}
              </div>
              <p>
                Report ID: <span class="font-mono">{{ matchResponse.report_id }}</span>.
                {{
                  matchResponse.matches_found > 0
                    ? 'Select a candidate below to launch the AI Ownership Verification Quiz.'
                    : 'You will be notified automatically if a matching found item is uploaded later (Reverse-Matching active).'
                }}
              </p>
            </div>
          </div>

          <!-- Candidate Cards -->
          <div class="space-y-3">
            <div
              v-for="cand in matchResponse.candidates"
              :key="cand.item.id"
              :class="[
                'glass-card rounded-2xl p-4 flex flex-col sm:flex-row gap-4 transition',
                cand.meets_threshold ? 'ring-2 ring-emerald-500/70' : '',
              ]"
            >
              <img
                :src="cand.item.redacted_image_url"
                :alt="cand.item.title"
                class="h-32 w-full sm:w-40 rounded-xl object-cover bg-slate-900 shrink-0"
              />
              <div class="flex-1 flex flex-col justify-between space-y-2">
                <div>
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <div class="flex items-center gap-2">
                      <span class="text-sm font-bold text-slate-900">{{ cand.item.title }}</span>
                      <span
                        v-if="cand.meets_threshold"
                        class="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800"
                      >
                        Strong Match
                      </span>
                    </div>
                    <span class="rounded-lg bg-slate-900 px-2.5 py-1 font-mono text-xs font-bold text-white">
                      {{ Math.round(cand.similarity_score * 100) }}% Match
                    </span>
                  </div>

                  <p class="mt-1 text-xs text-slate-600">{{ cand.item.visible_details }}</p>

                  <!-- Score breakdown -->
                  <div class="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                    <span class="rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
                      OpenCLIP: {{ Math.round(cand.vector_score * 100) }}%
                    </span>
                    <span class="rounded bg-cyan-50 px-2 py-0.5 font-medium text-cyan-700">
                      Attributes: {{ Math.round(cand.attribute_score * 100) }}%
                    </span>
                    <span class="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                      Location ({{ cand.item.location_found }}): {{ Math.round(cand.location_score * 100) }}%
                    </span>
                  </div>

                  <div class="mt-1.5 flex flex-wrap gap-1 text-[11px] text-slate-500">
                    <span v-for="(r, idx) in cand.match_reasons" :key="idx" class="after:content-['•'] after:mx-1 last:after:content-none">
                      {{ r }}
                    </span>
                  </div>
                </div>

                <div class="flex justify-end pt-1">
                  <button
                    type="button"
                    @click="openVerification(cand.item)"
                    class="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 transition"
                  >
                    <ShieldCheck class="h-4 w-4" />
                    <span>Launch AI Ownership Verification</span>
                  </button>
                </div>
              </div>
            </div>
          </div>

          <!-- Trace -->
          <div v-if="matchResponse.agent_trace?.length" class="rounded-2xl bg-slate-900 p-3.5 text-[11px] font-mono text-slate-300 space-y-1">
            <div class="text-[10px] uppercase tracking-wider text-slate-400 font-semibold">
              LangGraph Matcher Trace
            </div>
            <div v-for="(t, i) in matchResponse.agent_trace" :key="i">{{ t }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { CheckCircle2, Clock, Loader2, SearchCheck, ShieldCheck } from 'lucide-vue-next'
import { api } from '../api/client'

defineProps({
  locations: { type: Array, default: () => ['Library', 'Main Block', 'Canteen', 'Hostel', 'Auditorium', 'Sports Complex', 'Science Lab', 'Parking Lot'] },
  categories: { type: Array, default: () => ['ID Card', 'Electronics', 'Wallet', 'Book', 'Accessories', 'Other'] },
})

const emit = defineEmits(['open-verify', 'searched'])

const claimantName = ref('')
const claimantEmail = ref('')
const description = ref('')
const category = ref('')
const locationLost = ref('Canteen')
const lostTimestamp = ref(
  new Date(Date.now() - 48 * 3600 * 1000 - new Date().getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16)
)
const refFile = ref(null)
const refPreviewUrl = ref('')

const searching = ref(false)
const matchResponse = ref(null)
const errorMsg = ref('')

const quickSamples = [
  {
    label: 'Sony Black Earbuds (Canteen)',
    name: 'Siddharth Mehta',
    email: 'siddharth@campus.edu',
    category: 'Electronics',
    location: 'Canteen',
    description: 'Matte black Sony wireless earbuds charging case lost near the Canteen tables',
  },
  {
    label: 'Brown Fossil Wallet (Hostel)',
    name: 'Kabir Joshi',
    email: 'kabir@campus.edu',
    category: 'Wallet',
    location: 'Hostel',
    description: 'Brown Fossil leather bi-fold wallet lost in the Hostel common room',
  },
  {
    label: 'Blue Student ID Card (Library)',
    name: 'Aarav Sharma',
    email: 'aarav.sharma@campus.edu',
    category: 'ID Card',
    location: 'Library',
    description: 'Blue campus student ID card lost in Library',
  },
]

function applySample(s) {
  claimantName.value = s.name
  claimantEmail.value = s.email
  category.value = s.category
  locationLost.value = s.location
  description.value = s.description
}

function onRefFileChange(e) {
  const f = e.target.files?.[0]
  if (f) {
    refFile.value = f
    refPreviewUrl.value = URL.createObjectURL(f)
  }
}

async function runSearch() {
  if (!description.value.trim() && !refFile.value) {
    errorMsg.value = 'Please enter a description or upload a reference photo.'
    return
  }
  searching.value = true
  errorMsg.value = ''
  try {
    const fd = new FormData()
    fd.append('claimant_name', claimantName.value.trim())
    fd.append('claimant_email', claimantEmail.value.trim())
    fd.append('description', description.value.trim())
    fd.append('category', category.value)
    fd.append('location_lost', locationLost.value)
    fd.append(
      'lost_timestamp',
      lostTimestamp.value ? new Date(lostTimestamp.value).toISOString() : new Date().toISOString()
    )
    if (refFile.value) {
      fd.append('reference_photo', refFile.value)
    }
    const res = await api.matchLostItem(fd)
    matchResponse.value = res
    emit('searched')
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    searching.value = false
  }
}

function openVerification(item) {
  emit('open-verify', {
    item,
    lostReportId: matchResponse.value?.report_id || null,
    claimantName: claimantName.value.trim() || 'Student Claimant',
    claimantEmail: claimantEmail.value.trim(),
    description: description.value.trim(),
  })
}
</script>
