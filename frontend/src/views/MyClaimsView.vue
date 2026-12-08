<template>
  <div class="mx-auto max-w-5xl space-y-6">
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 class="text-2xl font-extrabold text-slate-900">My Claims &amp; Collection Pass</h1>
        <p class="text-sm text-slate-500">
          Present your high-entropy Collection Code (<span class="font-mono">REC-XXXX-XXXX</span>) and your College Roll Number at Reception within 48 hours.
        </p>
      </div>
      <div class="flex items-center gap-2">
        <input
          v-model="filterText"
          @input="loadClaims"
          type="text"
          placeholder="Filter by name, email, or REC-..."
          class="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
        />
      </div>
    </div>

    <div v-if="loading" class="glass-card rounded-3xl p-10 text-center text-sm text-slate-500">
      Loading verified claims...
    </div>

    <div v-else-if="claims.length === 0" class="glass-card rounded-3xl p-10 text-center space-y-2">
      <Ticket class="h-10 w-10 text-slate-300 mx-auto" />
      <p class="text-sm font-semibold text-slate-700">No Approved Claims Found</p>
      <p class="text-xs text-slate-500">
        Once you pass the AI Ownership Verification Quiz on a matched item, your 48-hour Collection Pass appears here.
      </p>
    </div>

    <div v-else class="space-y-5">
      <article
        v-for="claim in claims"
        :key="claim.id"
        class="glass-card rounded-3xl p-6 grid grid-cols-1 md:grid-cols-12 gap-6 items-center"
      >
        <div class="md:col-span-4">
          <QrBadge :collection-code="claim.collection_code" :qr-data-uri="claim.qr_data_uri" />
        </div>

        <div class="md:col-span-8 space-y-4">
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div>
              <span class="text-xs font-semibold uppercase tracking-wider text-indigo-600">
                {{ claim.item_category }} • Found at {{ claim.location_found }}
                <span v-if="claim.shelf_bin"> • {{ claim.shelf_bin }}</span>
              </span>
              <h2 class="text-xl font-bold text-slate-900">{{ claim.item_title }}</h2>
              <p class="text-xs text-slate-500">
                Claimant: <strong class="text-slate-800">{{ claim.claimant_name }}</strong>
                <span v-if="claim.claimant_email"> ({{ claim.claimant_email }})</span>
              </p>
            </div>
            <span :class="['rounded-full px-3 py-1 text-xs font-bold', statusClass(claim.status)]">
              {{ claim.status }}
            </span>
          </div>

          <div class="grid grid-cols-3 gap-2 text-center text-[11px]">
            <div class="rounded-xl bg-emerald-50 border border-emerald-200 p-2 font-semibold text-emerald-800">
              1. Ownership Verified
            </div>
            <div
              :class="[
                'rounded-xl border p-2 font-semibold',
                claim.status === 'VERIFIED_FOR_PICKUP' || claim.status === 'HANDED_OVER'
                  ? 'bg-indigo-50 border-indigo-200 text-indigo-800'
                  : 'bg-slate-50 border-slate-200 text-slate-400',
              ]"
            >
              2. Ready at Reception
            </div>
            <div
              :class="[
                'rounded-xl border p-2 font-semibold',
                claim.status === 'HANDED_OVER'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                  : 'bg-slate-50 border-slate-200 text-slate-400',
              ]"
            >
              3. ID Verified &amp; Returned
            </div>
          </div>

          <div class="rounded-2xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-700 leading-relaxed space-y-1">
            <div><span class="font-bold text-slate-900">Pickup Instructions:</span> {{ claim.pickup_instructions }}</div>
            <div v-if="claim.expires_at && claim.status === 'VERIFIED_FOR_PICKUP'" class="text-amber-700 font-semibold">
              48h Window Expires: {{ formatDate(claim.expires_at) }}
            </div>
          </div>

          <div v-if="claim.handed_over_at" class="text-xs text-emerald-700 font-medium">
            Handed over on {{ formatDate(claim.handed_over_at) }} by {{ claim.handed_over_by || 'Reception Staff' }}
            <span v-if="claim.student_roll_no"> • Roll No: <span class="font-mono">{{ claim.student_roll_no }}</span></span>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { Ticket } from 'lucide-vue-next'
import { api } from '../api/client'
import QrBadge from '../components/QrBadge.vue'

const claims = ref([])
const loading = ref(false)
const filterText = ref('')

async function loadClaims() {
  loading.value = true
  try {
    claims.value = await api.getClaims(filterText.value)
  } finally {
    loading.value = false
  }
}

function statusClass(status) {
  if (status === 'HANDED_OVER') return 'bg-emerald-100 text-emerald-800'
  if (status === 'EXPIRED' || status === 'DISPUTED') return 'bg-rose-100 text-rose-800'
  return 'bg-indigo-100 text-indigo-800'
}

function formatDate(ts) {
  try {
    return new Date(ts).toLocaleString()
  } catch {
    return ts
  }
}

onMounted(loadClaims)
defineExpose({ loadClaims })
</script>
