import React, { useState } from 'react'

export function LeagueFilters({ leagues, onFilterChange, onCountryChange, totalCount }) {
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCountry, setSelectedCountry] = useState('')
  
  // Get unique countries from leagues
  const countries = React.useMemo(
    () => [...new Set(leagues.map(l => l.country).filter(Boolean))].sort(),
    [leagues]
  )
  
  // Filter function (Now only for search term, country is handled by API)
  const getFiltered = React.useCallback(() => {
    return leagues.filter(league => {
      const matchesSearch = !searchTerm || 
        league.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        league.external_id.toString().includes(searchTerm)
      
      return matchesSearch
    })
  }, [searchTerm, leagues])
  
  const handleSearchChange = (e) => {
    setSearchTerm(e.target.value)
    onFilterChange(getFiltered())
  }
  
  const handleCountryChange = (e) => {
    const country = e.target.value
    setSelectedCountry(country)
    onCountryChange(country)
  }
  
  const clearFilters = () => {
    setSearchTerm('')
    setSelectedCountry('')
    onFilterChange(leagues)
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
