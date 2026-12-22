import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ClipboardEdit, Radio } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'

export function ScorerMatchesPage() {
  const [matches, setMatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadAssigned = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await apiClient.get('/scorer/matches')
      setMatches(data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load assigned matches.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAssigned()
  }, [loadAssigned])

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex items-center gap-3 mb-8">
        <div className="h-11 w-11 rounded-xl bg-npl-crimson text-white flex items-center justify-center">
          <ClipboardEdit className="h-6 w-6" />
        </div>
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">Official Scorer Console</h1>
          <p className="text-sm text-slate-500">
            Select an assigned match to record toss, manage innings, and enter ball-by-ball deliveries
          </p>
        </div>
      </div>

      {loading && <LoadingState message="Loading assigned matches..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadAssigned} />}
      {!loading && !error && matches.length === 0 && (
        <EmptyState
          title="No matches assigned"
          description="Ask an Administrator to assign you to a scheduled match in the Admin Dashboard."
        />
      )}

      {!loading && !error && matches.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {matches.map((m) => (
            <div
              key={m.match_id}
              className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm flex items-center justify-between gap-4"
            >
              <div>
                <p className="text-xs font-semibold uppercase text-slate-500">
                  {m.season_name} • Match #{m.match_number} •{' '}
                  <span className="text-npl-blue">{m.status}</span>
                </p>
                <h2 className="text-base font-bold text-slate-900 mt-1">
                  {m.team1.name} vs {m.team2.name}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">{m.venue.name}</p>
              </div>
              <Link
                to={`/scorer/matches/${m.match_id}`}
                className="inline-flex items-center gap-1.5 rounded-lg bg-npl-navy px-4 py-2 text-xs font-semibold text-white hover:bg-npl-deep shrink-0"
              >
                <Radio className="h-3.5 w-3.5 text-npl-gold" /> Open Pad
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
