<template>
  <header class="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
    <div class="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
      <!-- Brand -->
      <button type="button" @click="$emit('navigate', 'dashboard')" class="flex items-center gap-3 text-left group">
        <div
          class="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-cyan-500 text-white shadow-sm group-hover:scale-105 transition">
          <ShieldCheck class="h-5 w-5" />
        </div>
        <div>
          <div class="flex items-center gap-2">
            <span class="text-base font-bold tracking-tight text-slate-900">CampusFind AI</span>
            <!-- <span
              class="hidden sm:inline-flex items-center rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 border border-indigo-200/60"
            >
            </span> -->
          </div>
          <p class="text-xs text-slate-500 hidden sm:block">
            Zero-leakage multimodal campus recovery
          </p>
        </div>
      </button>

      <!-- Primary Nav -->
      <nav class="hidden md:flex items-center gap-1 rounded-xl bg-slate-100/80 p-1">
        <button v-for="tab in tabs" :key="tab.id" type="button" @click="$emit('navigate', tab.id)" :class="[
          'flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition',
          activeTab === tab.id
            ? 'bg-white text-indigo-700 shadow-sm'
            : 'text-slate-600 hover:text-slate-900 hover:bg-white/60',
        ]">
          <component :is="tab.icon" class="h-4 w-4" />
          <span>{{ tab.label }}</span>
        </button>
      </nav>

      <!-- Notifications Bell -->
      <div class="relative flex items-center gap-2">
        <button type="button" @click="showNotifs = !showNotifs"
          class="relative flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900 transition"
          title="Notifications">
          <Bell class="h-4 w-4" />
          <span v-if="unreadCount > 0"
            class="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
            {{ unreadCount }}
          </span>
        </button>

        <!-- Notification Dropdown -->
        <div v-if="showNotifs"
          class="absolute right-0 top-12 w-80 sm:w-96 rounded-2xl border border-slate-200 bg-white shadow-xl p-3 z-50">
          <div class="flex items-center justify-between pb-2 mb-2 border-b border-slate-100">
            <span class="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Live Agent Alerts
            </span>
            <button type="button" @click="showNotifs = false" class="text-xs text-slate-400 hover:text-slate-700">
              Close
            </button>
          </div>
          <div v-if="notifications.length === 0" class="py-6 text-center text-sm text-slate-400">
            No alerts yet.
          </div>
          <div v-else class="max-h-72 overflow-y-auto space-y-2">
            <div v-for="n in notifications" :key="n.id" @click="$emit('read-notif', n)" :class="[
              'rounded-xl p-2.5 text-xs cursor-pointer transition border',
              n.is_read
                ? 'bg-slate-50 border-slate-100 text-slate-600'
                : 'bg-indigo-50/70 border-indigo-200 text-slate-800',
            ]">
              <div class="flex items-center justify-between gap-2 mb-0.5">
                <span class="font-semibold">{{ n.title }}</span>
                <span
                  class="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-500 border border-slate-200">
                  {{ n.target_role }}
                </span>
              </div>
              <p class="leading-relaxed text-slate-600">{{ n.message }}</p>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Mobile Nav -->
    <div class="flex md:hidden overflow-x-auto gap-1 px-4 pb-2.5">
      <button v-for="tab in tabs" :key="tab.id" type="button" @click="$emit('navigate', tab.id)" :class="[
        'flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition',
        activeTab === tab.id
          ? 'bg-indigo-600 text-white shadow-sm'
          : 'bg-slate-100 text-slate-600',
      ]">
        <component :is="tab.icon" class="h-3.5 w-3.5" />
        <span>{{ tab.label }}</span>
      </button>
    </div>
  </header>
</template>

<script setup>
import { computed, ref } from 'vue'
import {
  Bell,
  Building2,
  Camera,
  LayoutDashboard,
  SearchCheck,
  ShieldCheck,
  Ticket,
} from 'lucide-vue-next'

const props = defineProps({
  activeTab: { type: String, required: true },
  notifications: { type: Array, default: () => [] },
})

defineEmits(['navigate', 'read-notif'])

const showNotifs = ref(false)
const unreadCount = computed(() => props.notifications.filter((n) => !n.is_read).length)

const tabs = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'found', label: 'Report Found', icon: Camera },
  { id: 'lost', label: 'Lost & Matcher', icon: SearchCheck },
  { id: 'claims', label: 'My Claims Pass', icon: Ticket },
  { id: 'reception', label: 'Reception Desk', icon: Building2 },
]
</script>
