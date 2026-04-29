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

function MatchRow({ match, onGenerateMatch, predictingMatchId, prediction, predictionBusy }) {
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

  // Usar picks existentes del API si no hay predicción en memoria
  const existingPicks = match.existing_picks || []
  const hasExistingPicks = existingPicks.length > 0
  
  // Encontrar el mejor pick existente (mayor edge)
  const bestExistingPick = hasExistingPicks 
    ? existingPicks.reduce((best, pick) => 
        (!best || (pick.edge || 0) > (best.edge || 0)) ? pick : best, null)
    : null

  console.log('[MatchRow] render:', match.home_team, 'prediction:', prediction ? 'YES' : 'NO', 'existingPicks:', existingPicks.length, 'best_line:', prediction?.best_line ? 'YES' : 'NO')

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
      <button
        className="btn btn-secondary day-predict-btn"
        onClick={() => onGenerateMatch(match.match_id)}
        disabled={predictionBusy || predictingMatchId === match.match_id}
      >
        {predictingMatchId === match.match_id ? 'Calculando...' : hasExistingPicks ? 'Regenerar pick' : 'Generar pick'}
      </button>

      {/* Mostrar predicción en memoria (recién generada) */}
      {prediction && (
        <div className="day-match-picks">
          <div className="day-picks-header">
            <strong>
              {prediction.status === 'running'
                ? 'Calculando pick...'
                : prediction.best_line
                  ? '✓ Mejor pick'
                  : prediction.lines && prediction.lines.length > 0
                    ? 'Sin valor suficiente'
                    : prediction.errors && prediction.errors.length > 0
                      ? 'Sin pick'
                      : 'Sin resultado'}
            </strong>
          </div>

          {prediction.best_line && (
            <div className="day-picks-list">
              <div className="day-pick-line day-pick-best">
                <span className="day-pick-main">
                  {prediction.best_line.value_bet_type} {prediction.best_line.goal_line}
                </span>
                <span>Edge: {(Number(prediction.best_line.value_edge || 0) * 100).toFixed(1)}%</span>
                <span>Cuota: {prediction.best_line.over_odds}/{prediction.best_line.under_odds}</span>
                <span>{prediction.best_line.bookmaker}</span>
              </div>
            </div>
          )}

          {prediction.errors && prediction.errors.length > 0 && (
            <div className="day-picks-errors">
              {prediction.errors.slice(0, 3).map((error, i) => (
                <div key={i}>{error}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Mostrar picks existentes de la DB (si no hay predicción en memoria) */}
      {!prediction && hasExistingPicks && (
        <div className="day-match-picks">
          <div className="day-picks-header">
            <strong>✓ Pick guardado</strong>
          </div>
          <div className="day-picks-list">
            {bestExistingPick && (
              <div className={`day-pick-line day-pick-best ${bestExistingPick.result ? `pick-${bestExistingPick.result}` : ''}`}>
                <span className="day-pick-main">
                  {bestExistingPick.bet_type.toUpperCase()} {bestExistingPick.goal_line}
                </span>
                <span>Edge: {((bestExistingPick.edge || 0) * 100).toFixed(1)}%</span>
                <span>Cuota: {bestExistingPick.opening_odds?.toFixed(2) || '-'}</span>
                {bestExistingPick.result && (
                  <span className={`pick-result pick-${bestExistingPick.result}`}>
                    {bestExistingPick.result.toUpperCase()}
                  </span>
                )}
              </div>
            )}
            {existingPicks.length > 1 && (
              <div className="day-picks-more">
                +{existingPicks.length - 1} líneas más
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function LeagueSection({ league, onGenerateMatch, predictingMatchId, predictionBusy, predictionMatchesById }) {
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
          <MatchRow
            key={match.match_id}
            match={match}
            onGenerateMatch={onGenerateMatch}
            predictingMatchId={predictingMatchId}
            prediction={predictionMatchesById?.[match.match_id]}
            predictionBusy={predictionBusy}
          />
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
  onGenerateDay,
  onGenerateMatch,
  predictingDay,
  predictingMatchId,
  predictionBusy,
  predictionJob,
  predictionMatchesById,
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

        <button className="btn btn-primary" onClick={() => onGenerateDay(selectedDate)} disabled={predictingDay}>
          {predictingDay ? 'Calculando picks...' : 'Generar picks del día'}
        </button>

        <div className="day-date-picker">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => onDateChange(e.target.value)}
          />
        </div>
      </div>

      {predictionJob && (
        <div className="day-job-banner">
          <span>
            Job {predictionJob.status} · {predictionJob.matches_processed}/{predictionJob.matches_total} partidos · {predictionJob.predictions_generated} picks
          </span>
        </div>
      )}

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
            <LeagueSection
              key={league.league_id}
              league={league}
              onGenerateMatch={onGenerateMatch}
              predictingMatchId={predictingMatchId}
              predictionBusy={predictionBusy}
              predictionMatchesById={predictionMatchesById}
            />
          ))}
        </div>
      )}
    </div>
  )
}

export { formatChileDate, shiftDate }
