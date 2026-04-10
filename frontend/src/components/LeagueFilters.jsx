import React, { useState, useEffect } from 'react'

export function LeagueFilters({ leagues, onFilterChange, totalCount }) {
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCountry, setSelectedCountry] = useState('')

  // Get unique countries from leagues
  const countries = [...new Set(leagues.map(l => l.country).filter(Boolean))].sort()

  useEffect(() => {
    const filtered = leagues.filter(league => {
      const matchesSearch = !searchTerm || 
        league.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        league.external_id.toString().includes(searchTerm)
      
      const matchesCountry = !selectedCountry || league.country === selectedCountry
      
      return matchesSearch && matchesCountry
    })
    
    onFilterChange(filtered)
  }, [searchTerm, selectedCountry, leagues, onFilterChange])

  const handleSearchChange = (e) => {
    setSearchTerm(e.target.value)
  }

  const handleCountryChange = (e) => {
    setSelectedCountry(e.target.value)
  }

  const clearFilters = () => {
    setSearchTerm('')
    setSelectedCountry('')
  }

  const hasFilters = searchTerm || selectedCountry

  return (
    <div className="league-filters">
      <div className="filter-row">
        <div className="search-input">
          <span className="search-icon">🔍</span>
          <input
            type="text"
            placeholder="Buscar por nombre o ID..."
            value={searchTerm}
            onChange={handleSearchChange}
          />
        </div>
        
        <select 
          className="country-select"
          value={selectedCountry}
          onChange={handleCountryChange}
        >
          <option value="">Todos los países</option>
          {countries.map(country => (
            <option key={country} value={country}>{country}</option>
          ))}
        </select>

        {hasFilters && (
          <button className="btn-clear" onClick={clearFilters}>
            Limpiar
          </button>
        )}
      </div>
      
      {hasFilters && (
        <div className="filter-info">
          Mostrando {totalCount} de {leagues.length} ligas
        </div>
      )}
    </div>
  )
}