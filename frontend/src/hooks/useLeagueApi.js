import { useState, useEffect, useCallback } from 'react'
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
  
  useEffect(() => {
    execute()
  }, [])
  
  const refetch = useCallback(() => execute(), [execute])
  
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

  const activate = useCallback((leagueId, season = 2026) => {
    return execute({ leagueId, season })
  }, [execute])

  return { result: data, loading, error, activate }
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
