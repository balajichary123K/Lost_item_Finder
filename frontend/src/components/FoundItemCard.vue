<template>
  <article
    class="group flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-sm hover:shadow-md transition"
  >
    <div class="relative aspect-[4/3] w-full overflow-hidden bg-slate-900">
      <img
        :src="item.redacted_image_url"
        :alt="item.title"
        class="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
      />
      <div class="absolute inset-x-0 top-0 flex items-center justify-between p-3">
        <span
          class="inline-flex items-center gap-1 rounded-full bg-slate-950/75 px-2.5 py-1 text-[11px] font-medium text-slate-100 backdrop-blur-sm"
        >
          <Lock class="h-3 w-3 text-amber-400" />
          Redacted Preview
        </span>
        <span :class="['rounded-full px-2.5 py-1 text-[11px] font-semibold', statusBadgeClass]">
          {{ statusLabel }}
        </span>
      </div>
    </div>

    <div class="flex flex-1 flex-col p-4">
      <div class="mb-2 flex items-start justify-between gap-2">
        <div>
          <span class="text-[11px] font-semibold uppercase tracking-wider text-indigo-600">
            {{ item.category }}
          </span>
          <h3 class="text-base font-bold text-slate-900 leading-snug">{{ item.title }}</h3>
        </div>
      </div>

      <p class="mb-3 text-xs leading-relaxed text-slate-600 line-clamp-2">
        {{ item.visible_details }}
      </p>

      <div class="mb-3 flex flex-wrap gap-1.5">
        <span
          v-if="item.brand && item.brand !== 'Unknown'"
          class="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700"
        >
          Brand: {{ item.brand }}
        </span>
        <span class="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
          Color: {{ item.primary_color }}
        </span>
        <span
          v-if="item.shelf_bin"
          class="rounded-md bg-indigo-50 border border-indigo-200/70 px-2 py-0.5 text-[11px] font-medium text-indigo-700"
        >
          {{ item.shelf_bin }}
        </span>
        <span
          v-if="item.masked_ocr_text"
          class="rounded-md bg-amber-50 border border-amber-200/70 px-2 py-0.5 text-[11px] font-mono text-amber-800"
          title="Sensitive digits masked for privacy"
        >
          OCR: {{ item.masked_ocr_text }}
        </span>
      </div>

      <div class="mt-auto pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
        <span class="inline-flex items-center gap-1 font-medium text-slate-700">
          <MapPin class="h-3.5 w-3.5 text-indigo-500" />
          {{ item.location_found }}
        </span>
        <span class="inline-flex items-center gap-1">
          <Clock class="h-3.5 w-3.5 text-slate-400" />
          {{ formattedTime }}
        </span>
      </div>

      <button
        v-if="showClaimButton && isClaimable"
        type="button"
        @click="$emit('verify', item)"
        class="mt-3 w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 transition"
      >
        <ShieldCheck class="h-3.5 w-3.5" />
        Verify Ownership to Claim
      </button>
    </div>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { Clock, Lock, MapPin, ShieldCheck } from 'lucide-vue-next'

const props = defineProps({
  item: { type: Object, required: true },
  showClaimButton: { type: Boolean, default: true },
})

defineEmits(['verify'])

const isClaimable = computed(() =>
  ['REPORTED_BY_FINDER', 'DEPOSITED_AT_RECEPTION', 'OPEN'].includes(props.item.status)
)

const statusLabel = computed(() => {
  const map = {
    REPORTED_BY_FINDER: 'Reported (Pending Desk)',
    DEPOSITED_AT_RECEPTION: 'At Reception',
    OPEN: 'Open',
    VERIFIED_FOR_PICKUP: 'Verified Pickup',
    HANDED_OVER: 'Returned',
    DISPUTED: 'Disputed',
  }
  return map[props.item.status] || props.item.status
})

const statusBadgeClass = computed(() => {
  const map = {
    REPORTED_BY_FINDER: 'bg-sky-500/90 text-white',
    DEPOSITED_AT_RECEPTION: 'bg-emerald-500/90 text-white',
    OPEN: 'bg-emerald-500/90 text-white',
    VERIFIED_FOR_PICKUP: 'bg-indigo-600/90 text-white',
    HANDED_OVER: 'bg-slate-700/90 text-slate-100',
    DISPUTED: 'bg-rose-600/90 text-white',
  }
  return map[props.item.status] || 'bg-slate-600 text-white'
})

const formattedTime = computed(() => {
  try {
    return new Date(props.item.found_timestamp).toLocaleString([], {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return props.item.found_timestamp
  }
})
</script>
