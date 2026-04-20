import React from 'react'

export function LeagueCard({ league, onClick, isSelected }) {
  const existsInDb = league.exists_in_db !== false && league.external_id != null
  const statusClass = existsInDb ? 'status-db' : 'status-new'
  const statusText = existsInDb ? 'En DB' : 'Nueva'

  return (
    <div 
      className={`league-card ${isSelected ? 'selected' : ''}`}
      onClick={() => onClick(league)}
    >
      <div className="league-card-header">
        <span className={`status-badge ${statusClass}`}>{statusText}</span>
      </div>
      <h3 className="league-name">{league.name}</h3>
      <p className="league-country">{league.country}</p>
      <div className="league-meta">
        <span className="league-id">ID: {league.external_id}</span>
        <span className="league-matches">{league.match_count} partidos</span>
      </div>
    </div>
  )
}