import React from 'react'
import { LoadingSpinner, ErrorMessage } from './LoadingSpinner'

export function LeagueDetail({ analysis, loading, error, onActivate, onRefresh, isActivating, onViewCalendar }) {
  if (loading) {
    return (
      <div className="league-detail-loading">
        <LoadingSpinner />
        <p>Analizando liga...</p>
      </div>
    )
  }

  if (error) {
    return (
      <ErrorMessage 
        message={error} 
        onRetry={onRefresh} 
      />
    )
  }

  if (!analysis) {
    return (
      <div className="league-detail-empty">
        <p>Selecciona una liga para ver el análisis</p>
      </div>
    )
  }

  const readinessClass = analysis.is_ready_for_picks 
    ? 'readiness-ready' 
    : analysis.readiness_level === 'NOT_FOUND'
      ? 'readiness-not-found'
      : 'readiness-partial'

  const syncClass = analysis.readiness_level === 'READY'
    ? 'sync-ready'
    : analysis.readiness_level === 'NOT_FOUND'
      ? 'sync-missing'
      : 'sync-pending'

  return (
    <div className="league-detail">
      <div className="league-detail-header">
        <h2>{analysis.name}</h2>
        <div className="league-badges">
          <span className={`readiness-badge ${readinessClass}`}>
            {analysis.readiness_level}
          </span>
          <span className={`sync-badge ${syncClass}`}>
            {analysis.readiness_level === 'READY' ? 'Lista' : 'Pendiente de sync'}
          </span>
        </div>
      </div>

      {analysis.readiness_level === 'NOT_FOUND' && (
        <div className="league-detail-section">
          <p className="missing-data-list">
            Esta liga todavía no está importada en la base de datos.
            Usa <strong>Sincronizar</strong> para traer sus equipos, partidos y jornadas.
          </p>
        </div>
      )}

      <div className="league-detail-info">
        <p><strong>País:</strong> {analysis.country}</p>
        <p><strong>Temporada:</strong> {analysis.season}</p>
        <p><strong>ID Externo:</strong> {analysis.external_id}</p>
      </div>

      <div className="league-detail-section">
        <h3>📊 Equipos</h3>
        <div className="stats-row">
          <div className="stat">
            <span className="stat-value">{analysis.total_teams}</span>
            <span className="stat-label">Total</span>
          </div>
          <div className="stat stat-success">
            <span className="stat-value">{analysis.teams_with_mapping}</span>
            <span className="stat-label">Con Mapping</span>
          </div>
          <div className="stat stat-warning">
            <span className="stat-value">{analysis.teams_without_mapping?.length || 0}</span>
            <span className="stat-label">Sin Mapping</span>
          </div>
        </div>
        
        {analysis.teams_without_mapping?.length > 0 && (
          <div className="teams-without-mapping">
            <h4>Equipos sin mapping:</h4>
            <ul>
              {analysis.teams_without_mapping.map((team, idx) => (
                <li key={idx}>
                  <span className="team-name">{team.provider_name}</span>
                  <span className="team-external-id">ID: {team.external_id}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="league-detail-section">
        <h3>⚽ Partidos</h3>
        <div className="stats-row">
          <div className="stat">
            <span className="stat-value">{analysis.total_matches}</span>
            <span className="stat-label">Total</span>
          </div>
          <div className="stat stat-success">
            <span className="stat-value">{analysis.finished_matches}</span>
            <span className="stat-label">Finalizados</span>
          </div>
          <div className="stat stat-info">
            <span className="stat-value">{analysis.not_started_matches}</span>
            <span className="stat-label">Por jugar</span>
          </div>
        </div>
      </div>

      {analysis.missing_data?.length > 0 && (
        <div className="league-detail-section">
          <h3>⚠️ Datos Faltantes</h3>
          <ul className="missing-data-list">
            {analysis.missing_data.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      {analysis.recommendations?.length > 0 && (
        <div className="league-detail-section">
          <h3>💡 Recomendaciones</h3>
          <ul className="recommendations-list">
            {analysis.recommendations.map((rec, idx) => (
              <li key={idx}>{rec}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="league-detail-actions">
        {analysis.is_ready_for_picks ? (
          <button className="btn btn-success" disabled>
            ✅ Lista para generar picks
          </button>
        ) : (
          <button 
            className="btn btn-primary" 
            onClick={() => onActivate(analysis.external_id, analysis.season)}
            disabled={isActivating}
          >
            {isActivating ? '🔄 Sincronizando...' : '🔄 Sincronizar'}
          </button>
        )}
        <button className="btn btn-secondary" onClick={onRefresh}>
          🔄 Actualizar
        </button>
        {onViewCalendar && (
          <button className="btn btn-secondary" onClick={onViewCalendar}>
            📅 Ver Calendario
          </button>
        )}
      </div>
    </div>
  )
}
