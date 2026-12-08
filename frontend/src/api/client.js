const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

async function handleResponse(res) {
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`)
  }
  return data
}

function receptionHeaders(token, extra = {}) {
  return {
    'X-Reception-Token': token || '',
    ...extra,
  }
}

export const api = {
  async getHealth() {
    const res = await fetch(`${API_BASE}/api/health`)
    return handleResponse(res)
  },
  async getStats() {
    const res = await fetch(`${API_BASE}/api/stats`)
    return handleResponse(res)
  },
  async getFoundItems(params = {}) {
    const qs = new URLSearchParams()
    if (params.status) qs.set('status', params.status)
    if (params.category) qs.set('category', params.category)
    if (params.search) qs.set('search', params.search)
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    const res = await fetch(`${API_BASE}/api/found${suffix}`)
    return handleResponse(res)
  },
  async previewFoundExtraction(formData) {
    const res = await fetch(`${API_BASE}/api/found/preview`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse(res)
  },
  async submitFoundItem(formData) {
    const res = await fetch(`${API_BASE}/api/found`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse(res)
  },
  async matchLostItem(formData) {
    const res = await fetch(`${API_BASE}/api/lost/match`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse(res)
  },
  async getLostReports() {
    const res = await fetch(`${API_BASE}/api/lost/reports`)
    return handleResponse(res)
  },
  async startVerification(payload) {
    const res = await fetch(`${API_BASE}/api/verify/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async submitVerification(payload) {
    const res = await fetch(`${API_BASE}/api/verify/submit`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async getClaims(claimant = '') {
    const qs = claimant ? `?claimant=${encodeURIComponent(claimant)}` : ''
    const res = await fetch(`${API_BASE}/api/claims${qs}`)
    return handleResponse(res)
  },
  async loginReception(payload) {
    const res = await fetch(`${API_BASE}/api/reception/auth`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async getPendingIntake(token) {
    const res = await fetch(`${API_BASE}/api/reception/pending-intake`, {
      headers: receptionHeaders(token),
    })
    return handleResponse(res)
  },
  async depositItem(token, payload) {
    const res = await fetch(`${API_BASE}/api/reception/deposit`, {
      method: 'POST',
      headers: receptionHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async getReceptionClaims(token) {
    const res = await fetch(`${API_BASE}/api/reception/claims`, {
      headers: receptionHeaders(token),
    })
    return handleResponse(res)
  },
  async lookupCollectionCode(token, code) {
    const res = await fetch(`${API_BASE}/api/reception/lookup/${encodeURIComponent(code)}`, {
      headers: receptionHeaders(token),
    })
    return handleResponse(res)
  },
  async fetchPrivateImageUrl(token, itemId) {
    const res = await fetch(`${API_BASE}/api/reception/image/${encodeURIComponent(itemId)}`, {
      headers: receptionHeaders(token),
    })
    if (!res.ok) {
      throw new Error(`Failed to fetch private original photo (${res.status})`)
    }
    const blob = await res.blob()
    return URL.createObjectURL(blob)
  },
  async redeemCollectionCode(token, payload) {
    const res = await fetch(`${API_BASE}/api/reception/redeem`, {
      method: 'POST',
      headers: receptionHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async disputeItem(token, payload) {
    const res = await fetch(`${API_BASE}/api/reception/dispute`, {
      method: 'POST',
      headers: receptionHeaders(token, { 'Content-Type': 'application/json' }),
      body: JSON.stringify(payload),
    })
    return handleResponse(res)
  },
  async getAuditLogs(token) {
    const res = await fetch(`${API_BASE}/api/reception/audit-logs`, {
      headers: receptionHeaders(token),
    })
    return handleResponse(res)
  },
  async getNotifications(role = 'ALL') {
    const res = await fetch(`${API_BASE}/api/notifications?role=${encodeURIComponent(role)}`)
    return handleResponse(res)
  },
  async markNotificationRead(id) {
    const res = await fetch(`${API_BASE}/api/notifications/${encodeURIComponent(id)}/read`, {
      method: 'POST',
    })
    return handleResponse(res)
  },
}
