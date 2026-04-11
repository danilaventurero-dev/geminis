import React from 'react'
import { LoadingSpinner, ErrorMessage } from './LoadingSpinner'

const CHILE_TIME_ZONE = 'America/Santiago'

function formatChileDate(dateStr) {
  if (!dateStr) return ''
  const date = new Date(`${dateStr}T12:00:00`)
  return new Intl.DateTimeFormat('es-CL', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    timeZone: CHILE_TIME_ZONE,
  }).format(date)
}

function shiftDate(dateStr, deltaDays) {
  const date = new Date(`${dateStr}T12:00:00`)
  date.setDate(date.getDate() + deltaDays)
  return new Intl.DateTimeFormat('en-CA', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    timeZone: CHILE_TIME_ZONE,
  }).format(date)
}

function MatchRow({ match }) {
  const isFinished = match.status === 'FT'
  const isLive = ['1H', 'HT', '2H', 'ET', 'P', 'LIVE', 'INT', 'BT', 'PEN'].includes(match.status)
  const score = isFinished
    ? `${match.home_goals ?? 0} - ${match.away_goals ?? 0}`
    : isLive
      ? 'EN VIVO'
      : 'vs'

  const kickoff = match.kickoff_time
    ? new Date(match.kickoff_time).toLocaleTimeString('es-CL', {
        hour: '2-digit',
        minute: '2-digit',
      })
    : '--:--'

  return (
    <div className="day-match-card">
      <div className="day-match-time">{kickoff}</div>
      <div className="day-match-teams">
        <span className="day-team home-team">{match.home_team}</span>
        <span className="day-match-score">{score}</span>
        <span className="day-team away-team">{match.away_team}</span>
      </div>
      <div className={`day-match-status status-${match.status.toLowerCase()}`}>
        {match.status}
      </div>
    </div>
  )
}

function LeagueSection({ league }) {
  return (
    <section className="day-league-section">
      <header className="day-league-header">
        <div>
          <h3>{league.league_name}</h3>
          <p>
            {league.country} · Temporada {league.season}
          </p>
        </div>
        <span className="day-league-count">{league.matches.length} partidos</span>
      </header>
      <div className="day-matches-list">
        {league.matches.map((match) => (
          <MatchRow key={match.match_id} match={match} />
        ))}
      </div>
    </section>
  )
}

export function MatchDayView({
  schedule,
  loading,
  error,
  selectedDate,
  onDateChange,
  onToday,
  onPrev,
  onNext,
  onRetry,
}) {
  if (loading) {
    return (
      <div className="day-loading">
        <LoadingSpinner />
        <p>Cargando partidos del día...</p>
      </div>
    )
  }

  if (error) {
    return <ErrorMessage message={error} onRetry={onRetry} />
  }

  if (!schedule) {
    return null
  }

  const displayDate = formatChileDate(schedule.target_date)

  return (
    <div className="match-day-module">
      <div className="match-day-toolbar">
        <div className="day-nav-controls">
          <button className="nav-btn" onClick={onPrev}>← Anterior</button>
          <button className="nav-btn" onClick={onToday}>Hoy</button>
          <button className="nav-btn" onClick={onNext}>Siguiente →</button>
        </div>

        <div className="day-date-picker">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => onDateChange(e.target.value)}
          />
        </div>
      </div>

      <div className="match-day-header">
        <div>
          <h2>Partidos del día</h2>
          <p>{displayDate}</p>
        </div>
        <span className="day-total-count">{schedule.total_matches} partidos</span>
      </div>

      {schedule.total_matches === 0 ? (
        <div className="day-empty">
          <p>No hay partidos para esta fecha en ligas sincronizadas.</p>
        </div>
      ) : (
        <div className="day-leagues-list">
          {schedule.leagues.map((league) => (
            <LeagueSection key={league.league_id} league={league} />
          ))}
        </div>
      )}
    </div>
  )
}

export { formatChileDate, shiftDate }
