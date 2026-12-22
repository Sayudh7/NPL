import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, User } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'

const ROLE_LABELS = {
  batter: 'Batter',
  bowler: 'Bowler',
  all_rounder: 'All-Rounder',
  wicketkeeper_batter: 'WK-Batter',
}

export function PlayersPage() {
  const [players, setPlayers] = useState([])
  const [meta, setMeta] = useState({ page: 1, total_pages: 1, total_items: 0 })
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadPlayers = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = { page, page_size: 24 }
      if (search.trim()) params.search = search.trim()
      if (role) params.role = role
      const { data } = await apiClient.get('/players', { params })
      setPlayers(data.items)
      setMeta(data.meta)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load players directory.'))
    } finally {
      setLoading(false)
    }
  }, [page, role, search])

  useEffect(() => {
    const timer = setTimeout(loadPlayers, 200)
    return () => clearTimeout(timer)
  }, [loadPlayers])

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">NPL Players Directory</h1>
          <p className="text-slate-600 mt-1">
            {meta.total_items} registered cricketers across Nepal Premier League seasons
          </p>
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder="Search player name..."
              className="pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-sm bg-white focus:border-npl-blue focus:outline-none w-full sm:w-64"
            />
          </div>
          <select
            value={role}
            onChange={(e) => {
              setRole(e.target.value)
              setPage(1)
            }}
            className="px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white focus:border-npl-blue focus:outline-none"
          >
            <option value="">All Roles</option>
            <option value="batter">Batter</option>
            <option value="bowler">Bowler</option>
            <option value="all_rounder">All-Rounder</option>
            <option value="wicketkeeper_batter">WK-Batter</option>
          </select>
        </div>
      </div>

      {loading && <LoadingState message="Loading players..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadPlayers} />}
      {!loading && !error && players.length === 0 && (
        <EmptyState
          title="No matching players found"
          description="Try adjusting your search query or role filter."
        />
      )}

      {!loading && !error && players.length > 0 && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {players.map((p) => (
              <Link
                key={p.player_id}
                to={`/players/${p.player_id}`}
                className="group rounded-xl bg-white border border-slate-200 p-4 shadow-sm hover:shadow-md hover:border-npl-blue/40 transition flex items-center gap-3.5"
              >
                <div className="h-12 w-12 rounded-full bg-npl-navy text-white flex items-center justify-center font-display font-bold text-sm shrink-0">
                  {p.photo_url ? (
                    <img
                      src={p.photo_url}
                      alt={p.full_name}
                      className="h-12 w-12 rounded-full object-cover"
                    />
                  ) : (
                    <User className="h-5 w-5 text-npl-gold" />
                  )}
                </div>
                <div className="min-w-0">
                  <h2 className="text-sm font-bold text-slate-900 truncate group-hover:text-npl-blue transition">
                    {p.full_name}
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {ROLE_LABELS[p.playing_role] || p.playing_role}
                  </p>
                </div>
              </Link>
            ))}
          </div>

          {meta.total_pages > 1 && (
            <div className="flex items-center justify-center gap-3 mt-8">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold disabled:opacity-40 hover:bg-slate-50"
              >
                Previous
              </button>
              <span className="text-sm font-medium text-slate-600">
                Page {meta.page} of {meta.total_pages}
              </span>
              <button
                type="button"
                disabled={page >= meta.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold disabled:opacity-40 hover:bg-slate-50"
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
