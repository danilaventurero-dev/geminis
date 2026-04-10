import React, { useState } from 'react'
import { LoadingSpinner } from './LoadingSpinner'

function MatchCard({ match }) {
  const isFinished = match.status === 'FT'
  const isPending = match.status === 'NS'
  
  const statusClass = isFinished 
    ? 'status-finished' 
    : isPending 
      ? 'status-pending' 
      : 'status-live'

  return (
    <div className="match-card">
      <div className="match-teams">
        <span className="team home-team">{match.home_team}</span>
        <span className="match-score">
          {isFinished 
            ? `${match.home_goals ?? 0} - ${match.away_goals ?? 0}`
            : 'vs'}
          </span>
        <span className="team away-team">{match.away_team}</span>
      </div>
      <div className="match-meta">
        <span className={`match-status ${statusClass}`}>
          {match.status}
        </span>
        {match.fecha && (
          <span className="match-time">
            {new Date(match.fecha).toLocaleTimeString('es-CL', { 
              hour: '2-digit', 
              minute: '2-digit' 
            })}
          </span>
        )}
      </div>
    </div>
  )
}

function JornadaSection({ jornada, matches }) {
  const finished = matches.filter(m => m.status === 'FT').length
  const pending = matches.filter(m => m.status === 'NS').length

  return (
    <div className="jornada-section">
      <div className="jornada-header">
        <h3>JORNADA {jornada}</h3>
        <span className="jornada-stats">
          {finished} jugados • {pending} pendientes
        </span>
      </div>
      <div className="jornada-matches">
        {matches.map(match => (
          <MatchCard key={match.id} match={match} />
        ))}
      </div>
    </div>
  )
}

export function MatchCalendar({ calendar, loading, error, onClose }) {
  const LIVE_STATUSES = new Set(['1H', 'HT', '2H', 'ET', 'P', 'LIVE', 'INT', 'BT', 'PEN'])

  // Start with the jornada that is being played, otherwise the next one pending
  const getInitialJornada = (jornadas) => {
    if (!jornadas || jornadas.length === 0) return 0
    
    // Prefer a jornada with a live match
    for (let i = 0; i < jornadas.length; i++) {
      const hasLive = jornadas[i].partidos.some(p => LIVE_STATUSES.has(p.status))
      if (hasLive) return i
    }

    // Otherwise find the first jornada with pending (NS) matches
    for (let i = 0; i < jornadas.length; i++) {
      const hasPending = jornadas[i].partidos.some(p => p.status === 'NS')
      if (hasPending) return i
    }
    
    // If all played, start from last jornada
    return jornadas.length - 1
  }

  const [currentJornada, setCurrentJornada] = useState(0)

  // Update initial jornada when calendar loads
  React.useEffect(() => {
    if (calendar?.jornadas) {
      const initial = typeof calendar.active_jornada === 'number'
        ? calendar.jornadas.findIndex(j => j.jornada === calendar.active_jornada)
        : getInitialJornada(calendar.jornadas)
      setCurrentJornada(initial >= 0 ? initial : getInitialJornada(calendar.jornadas))
    }
  }, [calendar])

  if (loading) {
    return (
      <div className="calendar-loading">
        <LoadingSpinner />
        <p>Cargando calendario...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="calendar-error">
        <p>Error cargando calendario: {error}</p>
        <button onClick={onClose}>Cerrar</button>
      </div>
    )
  }

  if (!calendar) {
    return null
  }

  const { league_name, season, jornadas, sincronizada } = calendar
  const totalJornadas = jornadas?.length || 0
  const currentJornadaData = jornadas?.[currentJornada]

  // Check if league needs synchronization
  if (sincronizada === false) {
    return (
      <div className="match-calendar-overlay">
        <div className="match-calendar">
          <div className="calendar-header">
            <h2>{league_name}</h2>
            <span className="season-badge">Temporada {season}</span>
            <button className="close-btn" onClick={onClose}>×</button>
          </div>
          <div className="calendar-content">
            <div className="calendar-not-synced">
              <div className="not-synced-icon">⚠️</div>
              <h3>Liga requiere sincronización</h3>
              <p>Esta liga no tiene los datos de jornadas completos.</p>
              <p>Para ver el calendario por jornadas, primero sincroniza laliga desde el módulo de sincronización.</p>
              <button className="btn btn-primary" onClick={onClose}>
                Entendido
              </button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  const handlePrev = () => {
    if (currentJornada > 0) {
      setCurrentJornada(currentJornada - 1)
    }
  }

  const handleNext = () => {
    if (currentJornada < totalJornadas - 1) {
      setCurrentJornada(currentJornada + 1)
    }
  }

  const isLiveJornada = currentJornadaData?.partidos?.some(p => LIVE_STATUSES.has(p.status))
  const isPendingJornada = currentJornadaData?.partidos?.some(p => p.status === 'NS')

  // Calculate next jornada label
  const nextJornada = currentJornadaData?.partidos?.find(p => p.status === 'NS')
  const nextMatchDate = nextJornada?.fecha 
    ? new Date(nextJornada.fecha).toLocaleDateString('es-CL', { weekday: 'short', day: 'numeric', month: 'short' })
    : null

  return (
    <div className="match-calendar-overlay">
      <div className="match-calendar">
        <div className="calendar-header">
          <h2>{league_name}</h2>
          <span className="season-badge">Temporada {season}</span>
          <button className="close-btn" onClick={onClose}>×</button>
        </div>
        
        {totalJornadas > 1 && (
          <div className="calendar-nav">
            <button 
              className="nav-btn" 
              onClick={handlePrev}
              disabled={currentJornada === 0}
            >
              ← Anterior
            </button>
            <span className="jornada-counter">
              {isLiveJornada
                ? 'Jornada en juego'
                : isPendingJornada && nextMatchDate
                  ? `Próxima: ${nextMatchDate}`
                  : `Jornada ${currentJornadaData?.jornada || currentJornada + 1}`}
              <small>({currentJornada + 1} de {totalJornadas})</small>
            </span>
            <button 
              className="nav-btn" 
              onClick={handleNext}
              disabled={currentJornada === totalJornadas - 1}
            >
              Siguiente →
            </button>
          </div>
        )}
        
        <div className="calendar-content">
          {totalJornadas > 0 && currentJornadaData ? (
            <JornadaSection 
              jornada={currentJornadaData.jornada} 
              matches={currentJornadaData.partidos} 
            />
          ) : (
            <p className="no-matches">No hay partidos en el calendario</p>
          )}
        </div>
      </div>
    </div>
  )
}
