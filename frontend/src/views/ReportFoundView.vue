<template>
  <div class="mx-auto max-w-5xl space-y-6">
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
      <div>
        <h1 class="text-2xl font-extrabold text-slate-900">Report Found Item (Intake Agent)</h1>
        <p class="text-sm text-slate-500">
          Upload a photo and our Vision-Language Agent extracts structured tags, hides private traits, and runs OpenCLIP indexing.
        </p>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- Left: Upload + Form -->
      <div class="lg:col-span-6 glass-card rounded-3xl p-6 space-y-5">
        <!-- Drag and drop zone -->
        <div
          @dragover.prevent="dragging = true"
          @dragleave.prevent="dragging = false"
          @drop.prevent="onDrop"
          @click="$refs.fileInput.click()"
          :class="[
            'relative flex flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center cursor-pointer transition',
            dragging
              ? 'border-indigo-500 bg-indigo-50/70'
              : 'border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30',
          ]"
        >
          <input
            ref="fileInput"
            type="file"
            accept="image/*"
            class="hidden"
            @change="onFileSelect"
          />
          <img
            v-if="localPreviewUrl"
            :src="localPreviewUrl"
            alt="Selected item"
            class="mb-3 max-h-48 rounded-xl object-contain shadow-sm"
          />
          <div v-else class="mb-2 flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-600">
            <UploadCloud class="h-6 w-6" />
          </div>
          <p class="text-sm font-semibold text-slate-800">
            {{ selectedFile ? selectedFile.name : 'Drag & drop found item photo or click to browse' }}
          </p>
          <p class="mt-1 text-xs text-slate-500">
            AI extraction runs immediately upon selection
          </p>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Location Found *</label>
            <select
              v-model="locationFound"
              @change="runPreviewIfReady"
              class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option v-for="loc in locations" :key="loc" :value="loc">{{ loc }}</option>
            </select>
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Time Found</label>
            <input
              v-model="foundTimestamp"
              type="datetime-local"
              class="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Finder Name</label>
            <input
              v-model="finderName"
              type="text"
              placeholder="e.g., Campus Volunteer"
              class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700 mb-1">Finder Contact</label>
            <input
              v-model="finderContact"
              type="text"
              placeholder="email or extension"
              class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-700 mb-1">
            Private Finder Notes (optional — kept hidden for verification)
          </label>
          <textarea
            v-model="finderNotes"
            rows="2"
            placeholder="e.g., Has a tiny panda sticker on the back, or 200 rupees inside front pocket..."
            class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <button
            v-if="selectedFile"
            type="button"
            @click="runPreviewIfReady"
            class="mt-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-800"
          >
            Re-run AI Extraction with Notes
          </button>
        </div>

        <div v-if="errorMsg" class="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          {{ errorMsg }}
        </div>

        <button
          type="button"
          :disabled="!selectedFile || submitting"
          @click="publishFoundItem"
          class="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-indigo-600 py-3 text-sm font-bold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-50 transition"
        >
          <Loader2 v-if="submitting" class="h-4 w-4 animate-spin" />
          <Sparkles v-else class="h-4 w-4" />
          <span>{{ submitting ? 'Indexing with OpenCLIP & Saving...' : 'Save to Campus Dataset (Redacted Public Feed)' }}</span>
        </button>
      </div>

      <!-- Right: Real-Time AI Extraction Preview -->
      <div class="lg:col-span-6 space-y-5">
        <div class="glass-card rounded-3xl p-6 space-y-4">
          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2">
              <Sparkles class="h-5 w-5 text-indigo-600" />
              <h2 class="text-base font-bold text-slate-900">Real-Time AI Extraction Tags</h2>
            </div>
            <span
              v-if="previewData"
              class="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 border border-indigo-200"
            >
              {{ previewData.extraction_source }}
            </span>
          </div>

          <div v-if="previewLoading" class="py-12 text-center space-y-2">
            <Loader2 class="h-7 w-7 animate-spin text-indigo-600 mx-auto" />
            <p class="text-xs font-medium text-slate-500">
              Vision-Language Model inspecting photo for brand, color, OCR &amp; hidden traits...
            </p>
          </div>

          <div v-else-if="!previewData" class="py-12 text-center text-sm text-slate-400">
            Drop or select an image on the left to inspect extracted tags before saving.
          </div>

          <div v-else class="space-y-4">
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Title
                </label>
                <input
                  v-model="editable.title"
                  type="text"
                  class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm font-semibold text-slate-900"
                />
              </div>
              <div>
                <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Category
                </label>
                <select
                  v-model="editable.category"
                  class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm font-semibold text-slate-900"
                >
                  <option v-for="cat in categories" :key="cat" :value="cat">{{ cat }}</option>
                </select>
              </div>
              <div>
                <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Brand
                </label>
                <input
                  v-model="editable.brand"
                  type="text"
                  class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Primary Color
                </label>
                <input
                  v-model="editable.primary_color"
                  type="text"
                  class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm"
                />
              </div>
            </div>

            <div>
              <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
                Public Visible Details
              </label>
              <textarea
                v-model="editable.visible_details"
                rows="2"
                class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700"
              />
            </div>

            <div class="rounded-2xl bg-amber-50/80 border border-amber-200 p-3.5 space-y-2">
              <div class="flex items-center justify-between">
                <span class="text-xs font-bold text-amber-900">OCR Text (Masked Publicly)</span>
                <span class="font-mono text-[11px] text-amber-800">
                  Public: {{ previewData.masked_ocr_text || 'None' }}
                </span>
              </div>
              <input
                v-model="editable.ocr_text"
                type="text"
                placeholder="No OCR text detected"
                class="w-full rounded-lg border border-amber-200 bg-white px-2.5 py-1 text-xs font-mono"
              />
            </div>

            <div class="rounded-2xl bg-slate-900 text-slate-100 p-4 space-y-2">
              <div class="flex items-center gap-1.5 text-xs font-bold text-amber-300">
                <Lock class="h-3.5 w-3.5" />
                <span>Hidden Verification Traits (Private Ground Truth)</span>
              </div>
              <p class="text-[11px] text-slate-400">
                Stored securely for the Verification Agent; never shown in public listings.
              </p>
              <div class="space-y-1.5">
                <div
                  v-for="(fact, idx) in editable.hidden_verification_facts"
                  :key="idx"
                  class="flex items-center gap-2"
                >
                  <input
                    v-model="editable.hidden_verification_facts[idx]"
                    type="text"
                    class="flex-1 rounded-lg bg-slate-800 border border-slate-700 px-2.5 py-1 text-xs text-white"
                  />
                  <button
                    type="button"
                    @click="editable.hidden_verification_facts.splice(idx, 1)"
                    class="text-xs text-rose-400 hover:text-rose-300"
                  >
                    Remove
                  </button>
                </div>
                <button
                  type="button"
                  @click="editable.hidden_verification_facts.push('')"
                  class="text-xs font-semibold text-cyan-300 hover:text-cyan-200"
                >
                  + Add Hidden Trait
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Submission Result + Reverse Match Alert -->
        <div v-if="submitResult" class="glass-card rounded-3xl p-6 border-emerald-300 bg-emerald-50/40 space-y-3">
          <div class="flex items-center gap-2 text-emerald-800 font-bold text-sm">
            <CheckCircle2 class="h-5 w-5 text-emerald-600" />
            <span>Item Indexed &amp; Redacted Preview Published!</span>
          </div>
          <div class="flex items-center gap-3">
            <img
              :src="submitResult.item.redacted_image_url"
              alt="Redacted card"
              class="h-16 w-20 rounded-xl object-cover border border-slate-200"
            />
            <div class="text-xs text-slate-700">
              <div class="font-bold">{{ submitResult.item.title }}</div>
              <div>ID: <span class="font-mono">{{ submitResult.item.id }}</span></div>
            </div>
          </div>
          <div
            v-if="submitResult.reverse_matches?.length"
            class="rounded-xl bg-indigo-600 text-white p-3 text-xs space-y-1"
          >
            <div class="font-bold">Reverse-Match Alert Triggered!</div>
            <div v-for="rm in submitResult.reverse_matches" :key="rm.lost_report_id">
              Matched open lost report by <strong>{{ rm.claimant_name }}</strong>
              ({{ Math.round(rm.similarity_score * 100) }}% confidence). Notification sent!
            </div>
          </div>
          <div class="rounded-xl bg-slate-900 p-3 text-[11px] font-mono text-slate-300 space-y-1">
            <div v-for="(line, i) in submitResult.agent_trace" :key="i">{{ line }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { CheckCircle2, Loader2, Lock, Sparkles, UploadCloud } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  locations: { type: Array, default: () => ['Library', 'Main Block', 'Canteen', 'Hostel', 'Auditorium', 'Sports Complex', 'Science Lab', 'Parking Lot'] },
  categories: { type: Array, default: () => ['ID Card', 'Electronics', 'Wallet', 'Book', 'Accessories', 'Other'] },
})

const emit = defineEmits(['submitted'])

const dragging = ref(false)
const selectedFile = ref(null)
const localPreviewUrl = ref('')
const locationFound = ref('Library')
const foundTimestamp = ref(new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16))
const finderName = ref('')
const finderContact = ref('')
const finderNotes = ref('')

const previewLoading = ref(false)
const previewData = ref(null)
const editable = reactive({
  title: '',
  category: 'Other',
  brand: '',
  primary_color: '',
  visible_details: '',
  ocr_text: '',
  hidden_verification_facts: [],
})

const submitting = ref(false)
const submitResult = ref(null)
const errorMsg = ref('')

function handleFile(file) {
  if (!file || !file.type.startsWith('image/')) {
    errorMsg.value = 'Please choose an image file (JPG, PNG, WEBP).'
    return
  }
  errorMsg.value = ''
  submitResult.value = null
  selectedFile.value = file
  localPreviewUrl.value = URL.createObjectURL(file)
  runPreviewIfReady()
}

function onFileSelect(e) {
  const file = e.target.files?.[0]
  if (file) handleFile(file)
}

function onDrop(e) {
  dragging.value = false
  const file = e.dataTransfer?.files?.[0]
  if (file) handleFile(file)
}

async function runPreviewIfReady() {
  if (!selectedFile.value) return
  previewLoading.value = true
  errorMsg.value = ''
  try {
    const fd = new FormData()
    fd.append('photo', selectedFile.value)
    fd.append('location_found', locationFound.value)
    fd.append('finder_notes', finderNotes.value)
    const res = await api.previewFoundExtraction(fd)
    previewData.value = res
    editable.title = res.title
    editable.category = res.category
    editable.brand = res.brand
    editable.primary_color = res.primary_color
    editable.visible_details = res.visible_details
    editable.ocr_text = res.ocr_text
    editable.hidden_verification_facts = [...(res.hidden_verification_facts || [])]
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    previewLoading.value = false
  }
}

async function publishFoundItem() {
  if (!selectedFile.value) return
  submitting.value = true
  errorMsg.value = ''
  try {
    const fd = new FormData()
    fd.append('photo', selectedFile.value)
    fd.append('location_found', locationFound.value)
    fd.append(
      'found_timestamp',
      foundTimestamp.value ? new Date(foundTimestamp.value).toISOString() : new Date().toISOString()
    )
    fd.append('finder_name', finderName.value || 'Campus Finder')
    fd.append('finder_contact', finderContact.value)
    fd.append('finder_notes', finderNotes.value)

    if (previewData.value) {
      fd.append('override_title', editable.title)
      fd.append('override_category', editable.category)
      fd.append('override_brand', editable.brand)
      fd.append('override_primary_color', editable.primary_color)
      fd.append('override_visible_details', editable.visible_details)
      fd.append('override_ocr_text', editable.ocr_text)
      fd.append(
        'override_hidden_facts_json',
        JSON.stringify(editable.hidden_verification_facts.filter((x) => x.trim()))
      )
    }

    const res = await api.submitFoundItem(fd)
    submitResult.value = res
    emit('submitted', res)
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    submitting.value = false
  }
}
</script>
