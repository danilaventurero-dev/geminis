import React from 'react'
import { LeagueCard } from './LeagueCard'
import { LoadingSpinner, ErrorMessage } from './LoadingSpinner'

export function LeagueList({ leagues, loading, error, onSelectLeague, selectedLeagueId, onRetry }) {
  if (loading) {
    return (
      <div className="league-list-loading">
        <LoadingSpinner />
        <p>Cargando ligas disponibles...</p>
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
      <div className="league-list-empty">
        <p>No hay ligas disponibles</p>
      </div>
    )
  }

  return (
    <div className="league-list">
      <div className="league-grid">
        {leagues.map((league) => (
          <LeagueCard
            key={league.external_id}
            league={league}
            onClick={onSelectLeague}
            isSelected={selectedLeagueId === league.external_id}
          />
        ))}
      </div>
    </div>
  )
}