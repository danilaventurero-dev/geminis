import React, { useState, useEffect } from 'react'
import { useLeaguesByCountry, useActivateLeague } from '../hooks/useLeagueApi'
import { LoadingSpinner } from './LoadingSpinner'

export function DiscoveryPanel({ isOpen, onClose, onSyncComplete }) {
  const [selectedCountry, setSelectedCountry] = useState('')
  const { leagues, loading, error, fetchByCountry } = useLeaguesByCountry()
  const { activate, loading: activating } = useActivateLeague()
  const [syncingId, setSyncingId] = useState(null)

  useEffect(() => {
    if (isOpen && selectedCountry) {
      fetchByCountry(selectedCountry)
    }
  }, [isOpen, selectedCountry, fetchByCountry])

  const handleActivate = async (league) => {
    const leagueId = league.external_id
    setSyncingId(leagueId)
    try {
      const result = await activate(leagueId, league.season || 2026)
      if (result?.success || result?.league_id) {
        if (onSyncComplete) {
          await onSyncComplete()
        }
      }
    } catch (err) {
      console.error('Activation failed:', err)
    } finally {
      setSyncingId(null)
    }
  }

  if (!isOpen) return null

  return (
    <div className="discovery-overlay">
      <div className="discovery-drawer">
        <div className="drawer-header">
          <h3>Descubrir Ligas</h3>
          <button className="btn-close" onClick={onClose} aria-label="Cerrar panel">×</button>
        </div>

        <div className="drawer-content">
          <div className="filter-section">
            <label htmlFor="country-select">Filtrar por País</label>
            <input 
              id="country-select"
              type="text" 
              placeholder="Ej: España, Argentina..." 
              value={selectedCountry}
              onChange={(e) => setSelectedCountry(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && fetchByCountry(selectedCountry)}
            />
            <button 
              className="btn btn-primary btn-sm" 
              onClick={() => fetchByCountry(selectedCountry)}
              disabled={!selectedCountry}
              style={{ marginTop: '10px', width: '100%' }}
            >
              Buscar Ligas
            </button>
          </div>

          <div className="results-section">
            {loading && (
              <div className="loading-state">
                <LoadingSpinner size="medium" />
                <p>Buscando ligas en API-Football...</p>
              </div>
            )}

            {error && (
              <div className="error-state">
                <p>Error al cargar ligas: {error}</p>
              </div>
            )}

            {!loading && !error && leagues.length === 0 && selectedCountry && (
              <div className="empty-state">
                <p>No se encontraron ligas para "{selectedCountry}"</p>
              </div>
            )}

            {!loading && leagues.map(league => (
              <div key={league.external_id} className="league-discovery-item">
                <div className="league-info">
                  <span className="league-name">{league.name}</span>
                  <span className="league-country">{league.country}</span>
                </div>
                <button 
                  className={`btn-sync ${syncingId === league.external_id ? 'loading' : ''}`}
                  onClick={() => handleActivate(league)}
                  disabled={syncingId !== null}
                >
                  {syncingId === league.external_id ? '...' : 'Sincronizar'}
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="discovery-backdrop" onClick={onClose} />
    </div>
  )
}
