import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MapPin } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'

export function TeamsPage() {
  const [teams, setTeams] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const fetchTeams = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await apiClient.get('/teams')
      setTeams(data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to fetch NPL teams.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchTeams()
  }, [fetchTeams])

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-extrabold text-slate-900">NPL Franchise Teams</h1>
        <p className="text-slate-600 mt-1">
          Select a franchise to view its squad, venue, and tournament statistics.
        </p>
      </div>

      {loading && <LoadingState message="Loading franchises..." />}
      {!loading && error && <ErrorState message={error} onRetry={fetchTeams} />}
      {!loading && !error && teams.length === 0 && (
        <EmptyState
          title="No teams available"
          description="Seed the database or add teams via the Admin Dashboard."
        />
      )}

      {!loading && !error && teams.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {teams.map((team) => (
            <Link
              key={team.team_id}
              to={`/teams/${team.team_id}`}
              className="group rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition flex flex-col"
            >
              <div
                className="p-6 text-white flex items-center justify-between"
                style={{ backgroundColor: team.primary_color || '#0A1628' }}
              >
                <span className="font-display text-2xl font-extrabold tracking-wider">
                  {team.short_name}
                </span>
                <span className="inline-flex items-center gap-1 text-xs font-medium bg-black/25 px-2.5 py-1 rounded-full">
                  <MapPin className="h-3 w-3" />
                  {team.city}
                </span>
              </div>
              <div className="p-5 flex-1 flex flex-col justify-between">
                <div>
                  <h2 className="text-lg font-bold text-slate-900 group-hover:text-npl-blue transition">
                    {team.name}
                  </h2>
                  <p className="text-sm text-slate-600 mt-2">
                    {team.description || 'Official Nepal Premier League franchise.'}
                  </p>
                </div>
                <p className="text-xs font-semibold text-npl-blue mt-4">
                  View Franchise Profile →
                </p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
