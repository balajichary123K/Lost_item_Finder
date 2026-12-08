<template>
  <div class="space-y-8">
    <section
      class="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 px-6 py-8 sm:px-10 sm:py-10 text-white shadow-lg"
    >
      <div class="relative z-10 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
        <div class="max-w-2xl space-y-3">
          <div class="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-cyan-200 backdrop-blur-sm">
            <Sparkles class="h-3.5 w-3.5" />
            <span>Hardened 4-Agent LangGraph • Private Vault • 48h Pass Expiry</span>
          </div>
          <h1 class="text-2xl sm:text-4xl font-extrabold tracking-tight">
            AI-Powered Campus Lost &amp; Found
          </h1>
          <p class="text-sm sm:text-base text-slate-300 leading-relaxed">
            Original photos stay locked in a private Reception vault. Claimants prove ownership
            via zero-hint AI security questions and collect verified items with their Student Roll Number
            and cryptographic Collection Code.
          </p>
        </div>

        <div class="flex flex-wrap sm:flex-nowrap gap-3 shrink-0">
          <button
            type="button"
            @click="$emit('navigate', 'lost')"
            class="inline-flex items-center justify-center gap-2 rounded-2xl bg-indigo-500 px-5 py-3.5 text-sm font-bold text-white shadow-md hover:bg-indigo-400 transition"
          >
            <SearchCheck class="h-5 w-5" />
            <span>I Lost Something</span>
          </button>
          <button
            type="button"
            @click="$emit('navigate', 'found')"
            class="inline-flex items-center justify-center gap-2 rounded-2xl bg-white px-5 py-3.5 text-sm font-bold text-slate-900 shadow-md hover:bg-slate-100 transition"
          >
            <Camera class="h-5 w-5 text-indigo-600" />
            <span>I Found Something</span>
          </button>
        </div>
      </div>

      <div v-if="stats" class="relative z-10 mt-6 flex flex-wrap gap-2 text-[11px] text-slate-300">
        <span class="rounded-lg bg-white/10 px-2.5 py-1">Vision: {{ stats.vision_mode }}</span>
        <span class="rounded-lg bg-white/10 px-2.5 py-1">Embeddings: {{ stats.embedding_mode }}</span>
        <span class="rounded-lg bg-white/10 px-2.5 py-1">Vector Store: {{ stats.vector_backend }}</span>
      </div>
    </section>

    <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-slate-500 text-xs font-semibold uppercase tracking-wider">
          <span>Total Found Items</span>
          <Package class="h-4 w-4 text-indigo-600" />
        </div>
        <div class="mt-2 text-3xl font-extrabold text-slate-900">{{ stats?.total_found ?? '—' }}</div>
        <div class="mt-1 text-xs text-slate-500">{{ stats?.deposited_at_reception ?? 0 }} physically at Reception</div>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-slate-500 text-xs font-semibold uppercase tracking-wider">
          <span>Verified for Pickup</span>
          <ShieldCheck class="h-4 w-4 text-amber-500" />
        </div>
        <div class="mt-2 text-3xl font-extrabold text-slate-900">{{ stats?.matched_or_verified ?? '—' }}</div>
        <div class="mt-1 text-xs text-slate-500">48h active Reception passes</div>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-slate-500 text-xs font-semibold uppercase tracking-wider">
          <span>Returned at Reception</span>
          <CheckCircle2 class="h-4 w-4 text-emerald-600" />
        </div>
        <div class="mt-2 text-3xl font-extrabold text-slate-900">{{ stats?.returned_at_reception ?? '—' }}</div>
        <div class="mt-1 text-xs text-slate-500">ID-verified &amp; audited</div>
      </div>

      <div class="glass-card rounded-2xl p-5">
        <div class="flex items-center justify-between text-slate-500 text-xs font-semibold uppercase tracking-wider">
          <span>Open Lost Reports</span>
          <Radar class="h-4 w-4 text-cyan-600" />
        </div>
        <div class="mt-2 text-3xl font-extrabold text-slate-900">{{ stats?.open_lost_reports ?? '—' }}</div>
        <div class="mt-1 text-xs text-slate-500">
          {{ stats?.disputed_count ?? 0 }} disputed case(s)
        </div>
      </div>
    </section>

    <section class="space-y-4">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 class="text-lg font-bold text-slate-900">Recent Redacted Found Items</h2>
          <p class="text-xs text-slate-500">
            Photos are blurred and serial digits masked. Unredacted originals are never served publicly.
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <input
            v-model="searchQuery"
            type="text"
            placeholder="Search brand, item, location..."
            class="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
          />
          <select
            v-model="selectedCategory"
            class="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-sm focus:border-indigo-500 focus:outline-none"
          >
            <option value="ALL">All Categories</option>
            <option v-for="cat in categories" :key="cat" :value="cat">{{ cat }}</option>
          </select>
        </div>
      </div>

      <div v-if="filteredItems.length === 0" class="glass-card rounded-2xl p-10 text-center text-sm text-slate-500">
        No found items match your filter.
      </div>

      <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
        <FoundItemCard
          v-for="item in filteredItems"
          :key="item.id"
          :item="item"
          @verify="$emit('start-verify', item)"
        />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import {
  Camera,
  CheckCircle2,
  Package,
  Radar,
  SearchCheck,
  ShieldCheck,
  Sparkles,
} from 'lucide-vue-next'
import FoundItemCard from '../components/FoundItemCard.vue'

const props = defineProps({
  stats: { type: Object, default: null },
  items: { type: Array, default: () => [] },
  categories: { type: Array, default: () => ['ID Card', 'Electronics', 'Wallet', 'Book', 'Accessories', 'Other'] },
})

defineEmits(['navigate', 'start-verify'])

const searchQuery = ref('')
const selectedCategory = ref('ALL')

const filteredItems = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return props.items.filter((it) => {
    if (selectedCategory.value !== 'ALL' && it.category !== selectedCategory.value) {
      return false
    }
    if (!q) return true
    return (
      it.title.toLowerCase().includes(q) ||
      it.visible_details.toLowerCase().includes(q) ||
      it.brand.toLowerCase().includes(q) ||
      it.location_found.toLowerCase().includes(q) ||
      it.primary_color.toLowerCase().includes(q)
    )
  })
})
</script>
