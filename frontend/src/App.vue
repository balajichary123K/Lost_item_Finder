<template>
  <div class="min-h-screen flex flex-col bg-slate-50">
    <Navbar
      :active-tab="activeTab"
      :notifications="notifications"
      @navigate="navigate"
      @read-notif="handleReadNotif"
    />

    <main class="flex-1 mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <DashboardView
        v-if="activeTab === 'dashboard'"
        :stats="stats"
        :items="foundItems"
        :categories="categories"
        @navigate="navigate"
        @start-verify="openVerifyFromCard"
      />

      <ReportFoundView
        v-else-if="activeTab === 'found'"
        :locations="locations"
        :categories="categories"
        @submitted="refreshAll"
      />

      <ReportLostView
        v-else-if="activeTab === 'lost'"
        :locations="locations"
        :categories="categories"
        @open-verify="openVerifyFromMatcher"
        @searched="refreshAll"
      />

      <MyClaimsView
        v-else-if="activeTab === 'claims'"
        ref="claimsViewRef"
      />

      <ReceptionView
        v-else-if="activeTab === 'reception'"
        ref="receptionViewRef"
        @redeemed="refreshAll"
      />
    </main>

    <VerificationModal
      :open="verifyModal.open"
      :item="verifyModal.item"
      :lost-report-id="verifyModal.lostReportId"
      :initial-claimant-name="verifyModal.claimantName"
      :initial-claimant-email="verifyModal.claimantEmail"
      :initial-description="verifyModal.description"
      @close="verifyModal.open = false"
      @verified="onClaimVerified"
      @view-claims="goToClaimsAfterVerify"
    />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from './api/client'
import Navbar from './components/Navbar.vue'
import VerificationModal from './components/VerificationModal.vue'
import DashboardView from './views/DashboardView.vue'
import MyClaimsView from './views/MyClaimsView.vue'
import ReceptionView from './views/ReceptionView.vue'
import ReportFoundView from './views/ReportFoundView.vue'
import ReportLostView from './views/ReportLostView.vue'

const activeTab = ref('dashboard')
const stats = ref(null)
const foundItems = ref([])
const notifications = ref([])
const categories = ref(['ID Card', 'Electronics', 'Wallet', 'Book', 'Accessories', 'Other'])
const locations = ref([
  'Library',
  'Main Block',
  'Canteen',
  'Hostel',
  'Auditorium',
  'Sports Complex',
  'Science Lab',
  'Parking Lot',
])

const claimsViewRef = ref(null)
const receptionViewRef = ref(null)

const verifyModal = reactive({
  open: false,
  item: null,
  lostReportId: null,
  claimantName: '',
  claimantEmail: '',
  description: '',
})

async function refreshAll() {
  try {
    const [s, items, notifs] = await Promise.all([
      api.getStats(),
      api.getFoundItems(),
      api.getNotifications('ALL'),
    ])
    stats.value = s
    foundItems.value = items
    notifications.value = notifs
  } catch (err) {
    console.error('Failed to refresh data:', err)
  }
}

function navigate(tab) {
  activeTab.value = tab
  refreshAll()
}

function openVerifyFromCard(item) {
  verifyModal.item = item
  verifyModal.lostReportId = null
  verifyModal.claimantName = ''
  verifyModal.claimantEmail = ''
  verifyModal.description = ''
  verifyModal.open = true
}

function openVerifyFromMatcher(payload) {
  verifyModal.item = payload.item
  verifyModal.lostReportId = payload.lostReportId
  verifyModal.claimantName = payload.claimantName
  verifyModal.claimantEmail = payload.claimantEmail
  verifyModal.description = payload.description
  verifyModal.open = true
}

function onClaimVerified() {
  refreshAll()
}

function goToClaimsAfterVerify() {
  verifyModal.open = false
  activeTab.value = 'claims'
  refreshAll()
}

async function handleReadNotif(notif) {
  if (!notif.is_read) {
    await api.markNotificationRead(notif.id)
    notif.is_read = 1
  }
  if (notif.collection_code) {
    activeTab.value = notif.target_role === 'RECEPTION' ? 'reception' : 'claims'
  }
}

onMounted(async () => {
  try {
    const health = await api.getHealth()
    if (health.categories?.length) categories.value = health.categories
    if (health.locations?.length) locations.value = health.locations
  } catch {
    // Keep defaults if backend is starting
  }
  await refreshAll()
})
</script>
