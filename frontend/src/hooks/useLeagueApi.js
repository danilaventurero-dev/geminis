import { useState, useEffect, useCallback, useRef } from 'react'
import { leagueApi } from '../services/api'

export function useApiCall(apiFn) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const execute = useCallback(async (...args) => {
    setLoading(true)
    setError(null)
    try {
      const result = await apiFn(...args)
      setData(result)
      return result
    } catch (err) {
      setError(err.message)
      throw err
    } finally {
      setLoading(false)
    }
  }, [apiFn])

  return { data, loading, error, execute }
}

export function useLeaguesByCountry() {
  const { data, loading, error, execute } = useApiCall(
    (country) => leagueApi.getLeaguesByCountry(country)
  )
  
  const fetchByCountry = useCallback((country) => execute(country), [execute])
  
  return { leagues: data || [], loading, error, fetchByCountry }
}

export function useSynchronizedLeagues() {
  const { data, loading, error, execute } = useApiCall(leagueApi.getSynchronizedLeagues)
  const mountedRef = useRef(true)
  
  useEffect(() => {
    mountedRef.current = true
    execute().catch(() => {
      if (mountedRef.current) {
        // Silently fail on initial load
      }
    })
    return () => { mountedRef.current = false }
  }, [])
  
  const refetch = useCallback(() => {
    if (!loading) {
      return execute()
    }
    return Promise.resolve()
  }, [execute, loading])
  
  return { leagues: data || [], loading, error, refetch }
}

export function useAvailableLeagues() {
  const { data, loading, error, execute } = useApiCall(leagueApi.getAvailableLeagues)
  
  useEffect(() => {
    execute()
  }, [])

  const refetch = useCallback(() => execute(), [execute])

  return { leagues: data || [], loading, error, refetch }
}

export function useLeagueAnalyze(leagueId, season = 2026) {
  const { data, loading, error, execute } = useApiCall(
    () => leagueApi.analyzeLeague(leagueId, season)
  )

  useEffect(() => {
    if (leagueId) {
      execute()
    }
  }, [leagueId, season])

  const refetch = useCallback(() => execute(), [execute])

  return { analysis: data, loading, error, refetch }
}

export function useLeagueStatus(leagueId) {
  const { data, loading, error, execute } = useApiCall(
    () => leagueApi.getLeagueStatus(leagueId)
  )

  const refetch = useCallback(() => execute(), [execute])

  return { status: data, loading, error, refetch }
}

export function useActivateLeague() {
  const { data, loading, error, execute } = useApiCall(
    ({ leagueId, season }) => leagueApi.activateLeague(leagueId, season)
  )

  const activate = useCallback((leagueId, season = null) => {
    return execute({ leagueId, season })
  }, [execute])

  return { result: data, loading, error, activate }
}

export function useActivationJob() {
  const [job, setJob] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const eventSourceRef = useRef(null)

  const connect = useCallback((jobId) => {
    setLoading(true)
    setError(null)
    setJob(null)
    
    const source = new EventSource(`/api/leagues/activation/jobs/${jobId}/stream`)
    
    source.addEventListener('snapshot', (event) => {
      const data = JSON.parse(event.data)
      setJob(data)
      setLoading(false)
      if (data.status === 'completed' || data.status === 'failed') {
        source.close()
      }
    })
    
    source.addEventListener('league-created', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { ...prev, ...data } : data)
    })
    
    source.addEventListener('fixtures-fetched', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { 
        ...prev, 
        fixtures_total: data.total || 0,
        finished_count: data.finished_count || 0,
        season: data.season
      } : {
        fixtures_total: data.total || 0,
        finished_count: data.finished_count || 0,
        season: data.season
      })
    })
    
    source.addEventListener('fixture-imported', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { 
        ...prev, 
        matches_imported: data.matches_imported || prev.matches_imported || 0,
        teams_created: data.teams_created || prev.teams_created || 0,
        xg_fetched: data.xg_fetched || prev.xg_fetched || 0
      } : {
        matches_imported: data.matches_imported || 0,
        teams_created: data.teams_created || 0,
        xg_fetched: data.xg_fetched || 0
      })
    })
    
    source.addEventListener('xg-fetched', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { ...prev, ...data } : data)
    })
    
    source.addEventListener('job-completed', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { ...prev, status: 'completed', ...data } : { status: 'completed', ...data })
      setLoading(false)
      source.close()
    })
    
    source.addEventListener('league-activated', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { ...prev, status: 'completed', ...data } : { status: 'completed', ...data })
      setLoading(false)
    })
    
    source.addEventListener('job-failed', (event) => {
      const data = JSON.parse(event.data)
      setJob(prev => prev ? { ...prev, status: 'failed', error: data.error } : { status: 'failed', error: data.error })
      setError(data.error)
      setLoading(false)
      source.close()
    })
    
    source.onerror = (err) => {
      console.error('SSE error:', err)
      setLoading(false)
    }
    
    eventSourceRef.current = source
  }, [])

  const disconnect = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }
  }, [])

  useEffect(() => {
    return () => disconnect()
  }, [disconnect])

  return { job, loading, error, connect, disconnect }
}

export function useHealthCheck() {
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)

  const check = useCallback(async () => {
    setLoading(true)
    try {
      const result = await leagueApi.checkHealth()
      setHealth(result)
    } catch {
      setHealth({ status: 'unhealthy' })
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    check()
  }, [check])

  return { health, loading, check }
}

export function useAllLeaguesStatus() {
  const { data, loading, error, execute } = useApiCall(leagueApi.getAllLeaguesStatus)
  
  useEffect(() => {
    execute()
  }, [])

  const refetch = useCallback(() => execute(), [execute])

  return { leagues: data || [], loading, error, refetch }
}

export function useLeagueCalendar(leagueId, season = 2026) {
  const { data, loading, error, execute } = useApiCall(
    () => leagueApi.getLeagueCalendar(leagueId, season)
  )

  useEffect(() => {
    if (leagueId) {
      execute()
    }
  }, [leagueId, season])

  const refetch = useCallback(() => execute(), [execute])

  return { calendar: data, loading, error, refetch }
}

export function useMatchDay(date = null) {
  const { data, loading, error, execute } = useApiCall(
    () => leagueApi.getMatchDay(date)
  )

  useEffect(() => {
    execute()
  }, [date])

  const refetch = useCallback(() => execute(), [execute])

  return { schedule: data, loading, error, refetch }
}

export function usePredictDay() {
  const { data, loading, error, execute } = useApiCall(
    ({ date }) => leagueApi.runPredictionsForDay(date)
  )

  const run = useCallback((date = null) => execute({ date }), [execute])

  return { result: data, loading, error, run }
}

export function usePredictMatch() {
  const { data, loading, error, execute } = useApiCall(
    ({ matchId }) => leagueApi.runPredictionsForMatch(matchId)
  )

  const run = useCallback((matchId) => execute({ matchId }), [execute])

  return { result: data, loading, error, run }
}
