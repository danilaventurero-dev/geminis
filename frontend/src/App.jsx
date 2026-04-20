import React, { useState, useCallback, useMemo, useEffect, useRef } from 'react'
import { 
  useSynchronizedLeagues,
  useAvailableLeagues, 
  useLeagueAnalyze, 
  useLeagueStatus, 
  useActivateLeague, 
  useHealthCheck,
  useAllLeaguesStatus,
  useLeagueCalendar,
  useMatchDay,
  usePredictDay,
  usePredictMatch,
  useLeaguesByCountry
} from './hooks/useLeagueApi'
import { LeagueList } from './components/LeagueList'
import { LeagueDetail } from './components/LeagueDetail'
import { LeagueStatus } from './components/LeagueStatus'
import { LeagueFilters } from './components/LeagueFilters'
import { Pagination } from './components/Pagination'
import { MatchCalendar } from './components/MatchCalendar'
import { MatchDayView, shiftDate } from './components/MatchDayView'
import { LoadingSpinner } from './components/LoadingSpinner'
import { DiscoveryPanel } from './components/DiscoveryPanel'
import './styles/App.css'

const ITEMS_PER_PAGE = 20
const CHILE_TIME_ZONE = 'America/Santiago'

function getChileTodayISO() {
  return new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone: CHILE_TIME_ZONE,
  }).format(new Date())
}

function App() {
  const [activeTab, setActiveTab] = useState('synchronized')
  const [selectedLeague, setSelectedLeague] = useState(null)
  const [selectedExternalId, setSelectedExternalId] = useState(null)
  const [selectedSeason, setSelectedSeason] = useState(2026)
  const [selectedMatchDayDate, setSelectedMatchDayDate] = useState(() => getChileTodayISO())
  const [predictingMatchId, setPredictingMatchId] = useState(null)
  const [predictionJob, setPredictionJob] = useState(null)
  const [predictionMatchesById, setPredictionMatchesById] = useState({})
  const [toasts, setToasts] = useState([])
  const [currentPage, setCurrentPage] = useState(1)
  const [showCalendar, setShowCalendar] = useState(false)
  const [showDiscovery, setShowDiscovery] = useState(false)
  const [filteredLeagues, setFilteredLeagues] = useState([])
  const eventSourceRef = useRef(null)

  // API hooks
  const { leagues: synchronizedLeagues, loading: loadingSinc, error: errorSinc, refetch: refetchSinc } = useSynchronizedLeagues()
  const { leagues, loading, error, refetch: refetchLeagues } = useAvailableLeagues()
  const { leagues: countryLeagues, loading: loadingCountry, error: errorCountry, fetchByCountry } = useLeaguesByCountry()
  const { leagues: allDbLeagues, loading: loadingDb, error: errorDb, refetch: refetchDbLeagues } = useAllLeaguesStatus()
  const { analysis, loading: loadingAnalysis, error: errorAnalysis, refetch: refetchAnalysis } = 
    useLeagueAnalyze(selectedLeague, selectedSeason)
  const statusLeagueId = selectedExternalId || selectedLeague
  const { status: dbStatus, loading: loadingStatus, error: errorStatus, refetch: refetchStatus } = 
    useLeagueStatus(statusLeagueId)
  const { result: activationResult, loading: activating, activate } = useActivateLeague()
  const { calendar, loading: loadingCalendar, error: errorCalendar, refetch: refetchCalendar } = 
    useLeagueCalendar(selectedLeague, selectedSeason)
  const { schedule: matchDaySchedule, loading: loadingMatchDay, error: errorMatchDay, refetch: refetchMatchDay } =
    useMatchDay(selectedMatchDayDate)
  const { run: runPredictDay, loading: predictingDay } = usePredictDay()
  const { run: runPredictMatch } = usePredictMatch()
  const { health, loading: healthLoading, check: checkHealth } = useHealthCheck()

  const addToast = useCallback((message, type) => {
    const id = Date.now()
    setToasts(prev => [...prev, { id, message, type }])
    setTimeout(() => {
      setToasts(prev => prev.filter(t => t.id !== id))
    }, 5000)
  }, [])

  const dismissToast = useCallback((id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  const predictionBusy = Boolean(predictionJob && ['queued', 'running'].includes(predictionJob.status))

  const clearPredictionStream = useCallback(() => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }
  }, [])

  const applyPredictionSnapshot = useCallback((snapshot) => {
    setPredictionJob(snapshot)
    const matches = {}
    ;(snapshot.matches || []).forEach((match) => {
      matches[match.match_id] = match
    })
    setPredictionMatchesById(matches)
    setPredictingMatchId(snapshot.match_id || null)
  }, [])

  const applyPredictionMatchUpdate = useCallback((matchUpdate) => {
    const matchId = matchUpdate.match?.match_id || matchUpdate.match_id
    if (matchId) {
      setPredictionMatchesById((current) => ({
        ...current,
        [matchId]: matchUpdate,
      }))
    }
  }, [])

  const applyPredictionProgress = useCallback((progress) => {
    setPredictionJob((current) => (current ? { ...current, ...progress } : current))
  }, [])

  const finalizePredictionJob = useCallback((status, payload = {}) => {
    setPredictionJob((current) => (current ? {
      ...current,
      status,
      matches_total: payload.total_matches ?? payload.matches_total ?? current.matches_total,
      matches_processed: payload.matches_processed ?? current.matches_processed,
      predictions_generated: payload.predictions_generated ?? current.predictions_generated,
      value_bets_identified: payload.value_bets_identified ?? current.value_bets_identified,
      warnings: payload.warnings ?? current.warnings,
      errors: payload.errors ?? current.errors,
      ...payload,
    } : current))
    setPredictingMatchId(null)
  }, [])

  const startPredictionStream = useCallback((jobId) => {
    clearPredictionStream()
    const source = new EventSource(`/api/predictions/jobs/${jobId}/stream`)

    source.addEventListener('snapshot', (event) => {
      const data = JSON.parse(event.data)
      applyPredictionSnapshot(data)
    })

    source.addEventListener('job-start', (event) => {
      applyPredictionProgress({ ...JSON.parse(event.data), status: 'running' })
    })

    source.addEventListener('match-started', (event) => {
      const payload = JSON.parse(event.data)
      const match = payload.match
      setPredictionMatchesById((current) => ({
        ...current,
        [match.match_id]: {
          ...(current[match.match_id] || match),
          ...match,
          status: 'running',
          lines: current[match.match_id]?.lines || [],
          warnings: current[match.match_id]?.warnings || [],
          errors: current[match.match_id]?.errors || [],
        },
      }))
    })

    source.addEventListener('match-updated', (event) => {
      applyPredictionMatchUpdate(JSON.parse(event.data))
    })

    source.addEventListener('progress', (event) => {
      applyPredictionProgress(JSON.parse(event.data))
    })

    source.addEventListener('job-completed', (event) => {
      const payload = JSON.parse(event.data)
      finalizePredictionJob('completed', payload.summary || {})
      source.close()
      eventSourceRef.current = null
      addToast('Proceso de picks completado', 'success')
    })

    source.addEventListener('job-failed', (event) => {
      const payload = JSON.parse(event.data)
      finalizePredictionJob('failed', { errors: payload.error ? [payload.error] : [] })
      source.close()
      eventSourceRef.current = null
      addToast(`Error en job de predicción: ${payload.error || 'desconocido'}`, 'error')
    })

    source.onerror = (err) => {
      if (source.readyState === EventSource.CLOSED) {
        console.log('[SSE] Connection closed')
      }
    }
    
    source.onopen = () => {
      console.log('[SSE] Connection opened')
    }

    eventSourceRef.current = source
  }, [clearPredictionStream, applyPredictionSnapshot, applyPredictionMatchUpdate, applyPredictionProgress, finalizePredictionJob, addToast])

  useEffect(() => {
    return () => clearPredictionStream()
  }, [clearPredictionStream])

  const leaguesToDisplay = filteredLeagues.length > 0 ? filteredLeagues : synchronizedLeagues
  const paginatedLeagues = useMemo(() => {
    const start = (currentPage - 1) * ITEMS_PER_PAGE
    return leaguesToDisplay.slice(start, start + ITEMS_PER_PAGE)
  }, [leaguesToDisplay, currentPage])

  const handleFilterChange = useCallback((filtered) => {
    setFilteredLeagues(filtered)
    setCurrentPage(1)
  }, [])

  const handleCountryFilter = useCallback(async (country) => {
    if (!country) {
      await refetchSinc()
      setFilteredLeagues([])
      return
    }
    
    try {
      const results = await fetchByCountry(country)
      setFilteredLeagues(results)
      setCurrentPage(1)
    } catch (err) {
      console.error('Error fetching leagues by country:', err)
    }
  }, [fetchByCountry, refetchSinc])

  const handleSelectLeague = useCallback((league) => {
    setSelectedExternalId(null)
    setSelectedLeague(league.external_id)
    setSelectedSeason(league.season || 2026)
    setActiveTab('analysis')
  }, [])

  const handleSelectDbLeague = useCallback((league) => {
    const id = typeof league === 'object' ? league.league_id || league.external_id : league
    const extId = typeof league === 'object' ? league.external_id : null
    const season = typeof league === 'object' ? league.season : selectedSeason
    setSelectedLeague(id)
    setSelectedExternalId(extId)
    setSelectedSeason(season)
    setActiveTab('analysis')
  }, [selectedSeason])

  const handleActivate = useCallback(async (leagueId, season) => {
    try {
      const idToUse = selectedExternalId || leagueId
      const result = await activate(idToUse, season)
      addToast('Liga sincronizada correctamente', 'success')
      if (result?.league_id && result.league_id !== selectedLeague) {
        setSelectedLeague(result.league_id)
      } else {
        await refetchAnalysis()
        await refetchCalendar()
      }
      await refetchSinc()
      await refetchDbLeagues()
      setShowCalendar(true)
    } catch (err) {
      addToast(`Error al sincronizar: ${err.message}`, 'error')
    }
  }, [activate, selectedExternalId, selectedLeague, refetchSinc, refetchAnalysis, refetchDbLeagues, refetchCalendar, addToast])

  const handleRefreshAll = useCallback(() => {
    checkHealth()
    refetchSinc()
    refetchDbLeagues()
    if (selectedLeague) {
      refetchAnalysis()
    }
  }, [checkHealth, refetchSinc, refetchDbLeagues, selectedLeague, refetchAnalysis])

  const handleViewCalendar = useCallback(() => {
    setShowCalendar(true)
    refetchCalendar()
  }, [refetchCalendar])

  const handleGenerateDayPredictions = useCallback(async (date) => {
    try {
      const result = await runPredictDay(date)
      setPredictionJob({
        job_id: result.job_id,
        job_type: 'day',
        status: result.status,
        target_date: result.target_date,
        match_id: null,
        matches_total: 0,
        matches_processed: 0,
        predictions_generated: 0,
        value_bets_identified: 0,
        warnings: [],
        errors: [],
        matches: [],
      })
      setPredictionMatchesById({})
      startPredictionStream(result.job_id)
      addToast('Job de picks del día en curso', 'success')
    } catch (err) {
      addToast(`Error al generar picks del día: ${err.message}`, 'error')
    }
  }, [runPredictDay, startPredictionStream, addToast])

  const handleGenerateMatchPrediction = useCallback(async (matchId) => {
    setPredictingMatchId(matchId)
    try {
      const result = await runPredictMatch(matchId)
      setPredictionJob({
        job_id: result.job_id,
        job_type: 'match',
        status: result.status,
        target_date: result.target_date,
        match_id: matchId,
        matches_total: 1,
        matches_processed: 0,
        predictions_generated: 0,
        value_bets_identified: 0,
        warnings: [],
        errors: [],
        matches: [],
      })
      setPredictionMatchesById({})
      startPredictionStream(result.job_id)
      addToast('Job de pick individual en curso', 'success')
    } catch (err) {
      addToast(`Error al generar pick: ${err.message}`, 'error')
    } finally {
      setPredictingMatchId(null)
    }
  }, [runPredictMatch, startPredictionStream, addToast])

  const handleMatchDayDateChange = useCallback((date) => {
    setSelectedMatchDayDate(date)
  }, [])

  const handleMatchDayToday = useCallback(() => {
    setSelectedMatchDayDate(getChileTodayISO())
  }, [])

  const handleMatchDayPrev = useCallback(() => {
    setSelectedMatchDayDate((current) => shiftDate(current, -1))
  }, [])

  const handleMatchDayNext = useCallback(() => {
    setSelectedMatchDayDate((current) => shiftDate(current, 1))
  }, [])

  const renderTabContent = () => {
    switch (activeTab) {
      case 'available':
        if (synchronizedLeagues.length === 0 && !loadingSinc) {
          return (
            <div className="empty-state-container" style={{ textAlign: 'center', padding: '40px', marginTop: '20px' }}>
              <div className="empty-state-card" style={{ background: 'var(--card-bg)', padding: '30px', borderRadius: '12px', boxShadow: '0 4px 6px rgba(0,0,0,0.1)' }}>
                <h2 style={{ fontSize: '24px', marginBottom: '10px' }}>No hay ligas sincronizadas</h2>
                <p style={{ marginBottom: '20px', color: 'var(--text-secondary)' }}>Tu base de datos está vacía. Comienza descubriendo ligas por país para activarlas.</p>
                <button 
                  className="btn btn-primary btn-lg" 
                  onClick={() => setShowDiscovery(true)}
                  style={{ padding: '12px 24px', fontSize: '16px' }}
                >
                  🚀 Descubrir Nuevas Ligas
                </button>
              </div>
            </div>
          )
        }

        return (
          <>
            <LeagueFilters 
              leagues={synchronizedLeagues}
              onFilterChange={handleFilterChange}
              onCountryChange={handleCountryFilter}
              totalCount={synchronizedLeagues.length}
            />

            <button 
              className="btn-fab"
              onClick={() => setShowDiscovery(true)}
              aria-label="Agregar nueva liga"
              title="Agregar nueva liga"
            >
              +
            </button>

            <LeagueList
              leagues={paginatedLeagues}
              loading={loadingSinc}
              error={errorSinc}
              onSelectLeague={handleSelectLeague}
              selectedLeagueId={selectedLeague}
              onRetry={refetchSinc}
            />
            {synchronizedLeagues.length > ITEMS_PER_PAGE && (
              <Pagination
                currentPage={currentPage}
                totalItems={synchronizedLeagues.length}
                itemsPerPage={ITEMS_PER_PAGE}
                onPageChange={setCurrentPage}
              />
            )}
          </>
        )
      case 'db':
        return (
          <LeagueStatus
            leagues={allDbLeagues}
            loading={loadingDb}
            error={errorDb}
            onSelectLeague={handleSelectDbLeague}
            onRetry={refetchDbLeagues}
          />
        )
      case 'analysis':
        return (
          <>
            <LeagueDetail
              analysis={analysis}
              loading={loadingAnalysis}
              error={errorAnalysis}
              onActivate={handleActivate}
              onRefresh={() => refetchAnalysis()}
              isActivating={activating}
              onViewCalendar={handleViewCalendar}
              showCalendarButton={true}
            />
          </>
        )
      case 'day':
        return (
          <MatchDayView
            schedule={matchDaySchedule}
            loading={loadingMatchDay}
            error={errorMatchDay}
            selectedDate={selectedMatchDayDate}
            onDateChange={handleMatchDayDateChange}
            onToday={handleMatchDayToday}
            onPrev={handleMatchDayPrev}
            onNext={handleMatchDayNext}
            onRetry={refetchMatchDay}
            onGenerateDay={handleGenerateDayPredictions}
            onGenerateMatch={handleGenerateMatchPrediction}
            predictingDay={predictingDay || predictionBusy}
            predictingMatchId={predictionBusy && predictionJob?.job_type === 'match' ? predictionJob.match_id : predictingMatchId}
            predictionBusy={predictionBusy}
            predictionJob={predictionJob}
            predictionMatchesById={predictionMatchesById}
          />
        )
      default:
        return null
    }
  }

  return (
    <div className="app">
      <header className="app-header">
        <h1>League Sync Tester</h1>
        <div className="health-status">
          {healthLoading ? (
            <LoadingSpinner size="small" />
          ) : health?.status === 'healthy' ? (
            <span className="health-ok">✅ API Conectada</span>
          ) : (
            <span className="health-error">❌ API Desconectada</span>
          )}
        </div>
      </header>

      <div className="tab-bar">
        <button 
          className={`tab ${activeTab === 'available' ? 'active' : ''}`}
          onClick={() => setActiveTab('available')}
        >
          📡 Sincronizadas ({synchronizedLeagues.length})
        </button>
        <button 
          className={`tab ${activeTab === 'db' ? 'active' : ''}`}
          onClick={() => setActiveTab('db')}
        >
          💾 En DB ({allDbLeagues?.length || 0})
        </button>
        <button 
          className={`tab ${activeTab === 'day' ? 'active' : ''}`}
          onClick={() => setActiveTab('day')}
        >
          📅 Partidos
        </button>
        <button 
          className={`tab ${activeTab === 'analysis' ? 'active' : ''}`}
          onClick={() => setActiveTab('analysis')}
          disabled={!selectedLeague}
        >
          📊 Análisis
        </button>
      </div>

      <div className="toolbar">
        <button className="btn btn-refresh" onClick={handleRefreshAll}>
          🔄 Actualizar Todo
        </button>
        {selectedLeague && activeTab !== 'analysis' && (
          <span className="selected-info">
            Liga seleccionada: {selectedLeague}
          </span>
        )}
      </div>

      <main className="app-content">
        {renderTabContent()}
      </main>
      
      <DiscoveryPanel 
        isOpen={showDiscovery} 
        onClose={() => setShowDiscovery(false)} 
        onSyncComplete={refetchSinc}
      />

      {showCalendar && (
        <MatchCalendar
          calendar={calendar}
          loading={loadingCalendar}
          error={errorCalendar}
          onClose={() => setShowCalendar(false)}
        />
      )}

      <div className="toast-container">
        {toasts.map(toast => (
          <div key={toast.id} className={`toast toast-${toast.type}`}>
            <span>{toast.message}</span>
            <button onClick={() => dismissToast(toast.id)}>×</button>
          </div>
        ))}
      </div>
    </div>
  )
}

export default App
