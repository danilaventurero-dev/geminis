import React from 'react'
import { LoadingSpinner, ErrorMessage } from './LoadingSpinner'

export function LeagueStatus({ leagues, loading, error, onSelectLeague, onRetry, onViewCalendar }) {
  if (loading) {
    return (
      <div className="league-status-loading">
        <LoadingSpinner />
        <p>Cargando ligas en DB...</p>
      </div>
    )
  }

  if (error) {
    return (
      <ErrorMessage 
        message={error} 
        onRetry={onRetry} 
      />
    )
  }

  if (!leagues || leagues.length === 0) {
    return (
      <div className="league-status-empty">
        <p>No hay ligas en la base de datos</p>
      </div>
    )
  }

  return (
    <div className="league-status">
      <h3>Ligas en Base de Datos</h3>
      <div className="db-leagues-list">
        {leagues.map((seasonData, idx) => (
          <div 
            key={idx} 
            className="db-league-item"
            onClick={() => onSelectLeague(seasonData)}
          >
            <div className="db-league-main">
              <h4>{seasonData.name}</h4>
              <span className="season-badge">Temporada {seasonData.season}</span>
            </div>
            <div className="db-league-meta">
              <span className="league-type">{seasonData.league_type}</span>
              <span className="match-count">
                {seasonData.total_matches} partidos ({seasonData.finished_matches} FT)
              </span>
              <span className={`sync-badge ${seasonData.sincronizada ? 'sync-ready' : 'sync-pending'}`}>
                {seasonData.sincronizada ? 'Sincronizada' : 'Pendiente'}
              </span>
            </div>
            {seasonData.competition_type && (
              <div className="db-league-context">
                {seasonData.competition_type} / {seasonData.team_type} / {seasonData.importance}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
