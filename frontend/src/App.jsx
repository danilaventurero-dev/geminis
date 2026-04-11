import React, { useState, useCallback, useMemo } from 'react'
import { 
  useAvailableLeagues, 
  useLeagueAnalyze, 
  useLeagueStatus, 
  useActivateLeague, 
  useHealthCheck,
  useAllLeaguesStatus,
  useLeagueCalendar,
  useMatchDay
} from './hooks/useLeagueApi'
import { LeagueList } from './components/LeagueList'
import { LeagueDetail } from './components/LeagueDetail'
import { LeagueStatus } from './components/LeagueStatus'
import { LeagueFilters } from './components/LeagueFilters'
import { Pagination } from './components/Pagination'
import { MatchCalendar } from './components/MatchCalendar'
import { MatchDayView, shiftDate } from './components/MatchDayView'
import { LoadingSpinner } from './components/LoadingSpinner'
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
  const [activeTab, setActiveTab] = useState('available')
  const [selectedLeague, setSelectedLeague] = useState(null)
  const [selectedExternalId, setSelectedExternalId] = useState(null)
  const [selectedSeason, setSelectedSeason] = useState(2026)
  const [selectedMatchDayDate, setSelectedMatchDayDate] = useState(() => getChileTodayISO())
  const [toasts, setToasts] = useState([])
  const [currentPage, setCurrentPage] = useState(1)
  const [showCalendar, setShowCalendar] = useState(false)
  const [filteredLeagues, setFilteredLeagues] = useState([])

  // API hooks
  const { leagues, loading, error, refetch: refetchLeagues } = useAvailableLeagues()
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
  const { health, loading: healthLoading, check: checkHealth } = useHealthCheck()

  // Filtered leagues with pagination
  const leaguesToDisplay = filteredLeagues.length > 0 ? filteredLeagues : leagues
  const paginatedLeagues = useMemo(() => {
    const start = (currentPage - 1) * ITEMS_PER_PAGE
    return leaguesToDisplay.slice(start, start + ITEMS_PER_PAGE)
  }, [leaguesToDisplay, currentPage])

  const handleFilterChange = useCallback((filtered) => {
    setFilteredLeagues(filtered)
    setCurrentPage(1)
  }, [])

  // Handlers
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
      await refetchLeagues()
      await refetchDbLeagues()
      setShowCalendar(true)
    } catch (err) {
      addToast(`Error al sincronizar: ${err.message}`, 'error')
    }
  }, [activate, selectedExternalId, selectedLeague, refetchLeagues, refetchAnalysis, refetchDbLeagues, refetchCalendar])

  const handleRefreshAll = useCallback(() => {
    checkHealth()
    refetchLeagues()
    refetchDbLeagues()
    if (selectedLeague) {
      refetchAnalysis()
    }
  }, [checkHealth, refetchLeagues, refetchDbLeagues, selectedLeague, refetchAnalysis])

  const handleViewCalendar = useCallback(() => {
    setShowCalendar(true)
    refetchCalendar()
  }, [refetchCalendar])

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

  // Render tabs
  const renderTabContent = () => {
    switch (activeTab) {
      case 'available':
        return (
          <>
            <LeagueFilters 
              leagues={leagues}
              onFilterChange={handleFilterChange}
              totalCount={leaguesToDisplay.length}
            />
            <LeagueList
              leagues={paginatedLeagues}
              loading={loading}
              error={error}
              onSelectLeague={handleSelectLeague}
              selectedLeagueId={selectedLeague}
              onRetry={refetchLeagues}
            />
            {leaguesToDisplay.length > ITEMS_PER_PAGE && (
              <Pagination
                currentPage={currentPage}
                totalItems={leaguesToDisplay.length}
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
          📡 Disponibles ({leagues.length})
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

      {/* Calendar Overlay - visible from any tab */}
      {showCalendar && (
        <MatchCalendar
          calendar={calendar}
          loading={loadingCalendar}
          error={errorCalendar}
          onClose={() => setShowCalendar(false)}
        />
      )}

      {/* Toasts */}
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
