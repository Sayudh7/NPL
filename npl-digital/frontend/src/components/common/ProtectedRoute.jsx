import { Navigate } from 'react-router-dom'
import { useAuth } from '../../context/useAuth'
import { LoadingState } from './StatusStates'

export function ProtectedRoute({ allowedRoles, children }) {
  const { user, loading } = useAuth()

  if (loading) {
    return <LoadingState message="Verifying official permissions..." />
  }

  if (!user) {
    return <Navigate to="/login" replace />
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="max-w-lg mx-auto my-16 rounded-xl border border-red-200 bg-red-50 p-6 text-center">
        <h2 className="text-lg font-bold text-red-900">Access Restricted</h2>
        <p className="text-sm text-red-700 mt-1">
          Your role (<strong>{user.role}</strong>) does not have permission to access this console.
        </p>
      </div>
    )
  }

  return children
}
