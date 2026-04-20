import React, { useState, useEffect, useCallback } from 'react'
import { useLeaguesByCountry, useActivateLeague, useActivationJob } from '../hooks/useLeagueApi'
import { LoadingSpinner } from './LoadingSpinner'

const CONTINENTS = [
  { id: 'europe', name: 'Europa', countries: ['England', 'Spain', 'Germany', 'France', 'Italy', 'Portugal', 'Netherlands', 'Belgium', 'Scotland', 'Turkey', 'Poland', 'Greece', 'Russia', 'Czech Republic', 'Austria', 'Switzerland', 'Denmark', 'Sweden', 'Norway', 'Finland'] },
  { id: 'south_america', name: 'Sudamérica', countries: ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Peru', 'Uruguay', 'Paraguay', 'Ecuador', 'Venezuela', 'Bolivia'] },
  { id: 'north_america', name: 'Norteamérica', countries: ['USA', 'Mexico', 'Canada', 'Costa Rica', 'Honduras', 'Jamaica'] },
  { id: 'asia', name: 'Asia', countries: ['Japan', 'South Korea', 'China', 'Saudi Arabia', 'United Arab Emirates', 'Qatar', 'Iran', 'Thailand', 'India', 'Indonesia'] },
  { id: 'africa', name: 'África', countries: ['South Africa', 'Nigeria', 'Morocco', 'Egypt', 'Cameroon', 'Ghana', 'Algeria', 'Tunisia', 'Ivory Coast', 'Senegal'] },
  { id: 'oceania', name: 'Oceanía', countries: ['Australia', 'New Zealand'] }
]

export function DiscoveryPanel({ isOpen, onClose, onSyncComplete }) {
  const [step, setStep] = useState('continent')
  const [selectedContinent, setSelectedContinent] = useState(null)
  const [selectedCountry, setSelectedCountry] = useState(null)
  
  const { leagues, loading, error, fetchByCountry } = useLeaguesByCountry()
  const { activate, loading: activating } = useActivateLeague()
  const { job, loading: jobLoading, connect, disconnect } = useActivationJob()
  const [syncingId, setSyncingId] = useState(null)

  const handleReset = useCallback(() => {
    setStep('continent')
    setSelectedContinent(null)
    setSelectedCountry(null)
    disconnect()
  }, [disconnect])

  const handleContinentSelect = (continent) => {
    setSelectedContinent(continent)
    setStep('country')
  }

  const handleCountrySelect = async (country) => {
    setSelectedCountry(country)
    setStep('leagues')
    await fetchByCountry(country)
  }

  const handleActivate = async (league) => {
    const leagueId = league.external_id
    setSyncingId(leagueId)
    try {
      const result = await activate(leagueId)
      if (result?.job_id) {
        connect(result.job_id)
      } else if (result?.success || result?.league_id) {
        if (onSyncComplete) {
          await onSyncComplete()
        }
        onClose()
      }
    } catch (err) {
      console.error('Activation failed:', err)
    } finally {
    }
  }

  useEffect(() => {
    if (job?.status === 'completed') {
      onSyncComplete?.()
      setTimeout(() => {
        onClose()
        handleReset()
      }, 2000)
    }
  }, [job?.status, onSyncComplete, onClose, handleReset])

  useEffect(() => {
    return () => disconnect()
  }, [disconnect])

  if (!isOpen) return null

  return (
    <div className="discovery-overlay">
      <div className="discovery-drawer">
        <div className="drawer-header">
          <h3>
            {step === 'continent' && 'Seleccionar Continente'}
            {step === 'country' && selectedContinent?.name}
            {step === 'leagues' && `Ligas de ${selectedCountry}`}
            {syncingId && job?.status !== 'completed' && 'Sincronizando...'}
          </h3>
          <button className="btn-close" onClick={() => { disconnect(); onClose(); }} aria-label="Cerrar panel">×</button>
        </div>

        <div className="drawer-content">
          {/* Progress Bar when syncing */}
          {syncingId && job && (
            <div className="activation-progress">
              <div className="progress-header">
                <span>{job.league_name || 'Liga'}</span>
                <span className={`status-badge status-${job.status}`}>
                  {job.status === 'completed' ? 'Completado' : 
                   job.status === 'failed' ? 'Error' : 
                   'Sincronizando...'}
                </span>
              </div>
              
              <div className="progress-bar-container">
                <div 
                  className="progress-bar"
                  style={{ width: `${job.fixtures_total > 0 ? (job.matches_imported / job.fixtures_total) * 100 : 0}%` }}
                />
                <span className="progress-percent">
                  {job.fixtures_total > 0 ? Math.round((job.matches_imported / job.fixtures_total) * 100) : 0}%
                </span>
              </div>
              
              <div className="progress-stats">
                <span>Partidos: {job.matches_imported || 0} de {job.fixtures_total || 0}</span>
                <span>xG: {job.xg_fetched || 0} de {job.finished_count || 0}</span>
                <span>Equipos: {job.teams_created || 0}</span>
              </div>

              {job.status === 'completed' && (
                <div className="progress-complete">
                  ✓ Sincronización completada con éxito
                </div>
              )}
              
              {job.error && (
                <div className="progress-error">
                  Error: {job.error}
                </div>
              )}
            </div>
          )}

          {/* Step 1: Continentes */}
          {step === 'continent' && !syncingId && (
            <div className="options-grid">
              {CONTINENTS.map(cont => (
                <button 
                  key={cont.id}
                  className="option-card"
                  onClick={() => handleContinentSelect(cont)}
                >
                  <span className="option-name">{cont.name}</span>
                  <span className="option-count">{cont.countries.length} países</span>
                </button>
              ))}
            </div>
          )}

          {/* Step 2: Países */}
          {step === 'country' && selectedContinent && !syncingId && (
            <>
              <button className="btn-back" onClick={handleReset}>
                ← Cambiar continente
              </button>
              <div className="options-grid">
                {selectedContinent.countries.map(country => (
                  <button 
                    key={country}
                    className="option-card"
                    onClick={() => handleCountrySelect(country)}
                  >
                    <span className="option-name">{country}</span>
                  </button>
                ))}
              </div>
            </>
          )}

          {/* Step 3: Ligas */}
          {step === 'leagues' && !syncingId && (
            <>
              <button className="btn-back" onClick={() => setStep('country')}>
                ← Cambiar país
              </button>
              
              {loading && (
                <div className="loading-state">
                  <LoadingSpinner size="medium" />
                  <p>Buscando ligas...</p>
                </div>
              )}

              {error && (
                <div className="error-state">
                  <p>Error: {error}</p>
                  <button className="btn btn-secondary" onClick={() => fetchByCountry(selectedCountry)}>
                    Reintentar
                  </button>
                </div>
              )}

              {!loading && !error && leagues.length === 0 && (
                <div className="empty-state">
                  <p>No se encontraron ligas</p>
                </div>
              )}

              {!loading && !error && leagues.map(league => (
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
                    {syncingId === league.external_id ? 'Sincronizando...' : 'Sincronizar'}
                  </button>
                </div>
              ))}
            </>
          )}
        </div>
      </div>
      <div className="discovery-backdrop" onClick={() => { disconnect(); onClose(); }} />
    </div>
  )
}