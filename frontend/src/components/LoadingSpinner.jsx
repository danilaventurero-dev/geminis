import React from 'react'

export function LoadingSpinner({ size = 'medium' }) {
  const sizeClass = size === 'small' ? 'spinner-small' : 'spinner-medium'
  
  return (
    <div className={`spinner-container ${sizeClass}`}>
      <div className="spinner"></div>
    </div>
  )
}

export function LoadingOverlay({ message = 'Cargando...' }) {
  return (
    <div className="loading-overlay">
      <LoadingSpinner />
      <p>{message}</p>
    </div>
  )
}

export function ErrorMessage({ message, onRetry }) {
  return (
    <div className="error-message">
      <span className="error-icon">⚠️</span>
      <p>{message}</p>
      {onRetry && (
        <button className="btn btn-secondary" onClick={onRetry}>
          Reintentar
        </button>
      )}
    </div>
  )
}

export function SuccessToast({ message }) {
  return (
    <div className="toast toast-success">
      <span className="toast-icon">✅</span>
      <p>{message}</p>
    </div>
  )
}

export function ToastContainer({ toasts, onDismiss }) {
  return (
    <div className="toast-container">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast toast-${toast.type}`}>
          <p>{toast.message}</p>
          <button onClick={() => onDismiss(toast.id)}>×</button>
        </div>
      ))}
    </div>
  )
}