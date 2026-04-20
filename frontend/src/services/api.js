const API_BASE = '/api'

class ApiError extends Error {
  constructor(message, status, data) {
    super(message)
    this.status = status
    this.data = data
  }
}

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`
  
  const config = {
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  }

  try {
    const response = await fetch(url, config)
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new ApiError(
        errorData.detail || `HTTP error ${response.status}`,
        response.status,
        errorData
      )
    }
    
    return await response.json()
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    throw new ApiError(error.message, 0, null)
  }
}

export const leagueApi = {
  async getAvailableLeagues(date = null) {
    const params = date ? `?date=${date}` : ''
    return request(`/leagues/available${params}`)
  },

  async getLeaguesByCountry(country) {
    return request(`/leagues/by-country?country=${encodeURIComponent(country)}`)
  },

  async analyzeLeague(leagueId, season = 2026) {
    return request(`/leagues/${leagueId}/analyze?season=${season}`)
  },

  async activateLeague(leagueId, season = null) {
    const payload = season ? { season } : {}
    return request(`/leagues/${leagueId}/activate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  async getActivationJob(jobId) {
    return request(`/leagues/activation/jobs/${jobId}`)
  },

  async getLeagueStatus(leagueId) {
    return request(`/leagues/${leagueId}/status`)
  },

  async getSynchronizedLeagues() {
    return request('/leagues/synchronized')
  },

  async getLeagueCalendar(leagueId, season = 2026) {
    return request(`/leagues/${leagueId}/calendar?season=${season}`)
  },

  async getMatchDay(date = null) {
    const params = date ? `?date=${encodeURIComponent(date)}` : ''
    return request(`/matches/day${params}`)
  },

  async runPredictionsForDay(date = null) {
    const params = date ? `?date=${encodeURIComponent(date)}` : ''
    return request(`/predictions/day${params}`, {
      method: 'POST',
    })
  },

  async runPredictionsForMatch(matchId) {
    return request(`/predictions/match/${matchId}`, {
      method: 'POST',
    })
  },

  async checkHealth() {
    try {
      return await fetch('/health').then(r => r.json()).catch(() => ({ status: 'unhealthy' }))
    } catch {
      return { status: 'unhealthy' }
    }
  },
}

export default leagueApi
