import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Calendar, CheckCircle2, MapPin, Radio } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'

const TABS = [
  { key: 'completed', label: 'Completed' },
  { key: 'live', label: 'Live' },
  { key: 'upcoming', label: 'Upcoming' },
]

export function MatchCard({ match }) {
  const innByTeam = {}
  for (const inn of match.innings_scores || []) {
    if (!inn.is_super_over) innByTeam[inn.batting_team_id] = inn
  }

  const renderRow = (team) => {
    const score = innByTeam[team.team_id]
    const isWinner = match.winner_team_id === team.team_id
    return (
      <div className="flex items-center justify-between py-1.5">
        <div className="flex items-center gap-2.5">
          <span
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[11px] font-display font-extrabold text-white"
            style={{ backgroundColor: team.primary_color || '#0A1628' }}
          >
            {team.short_name}
          </span>
          <span className={`text-sm ${isWinner ? 'font-bold text-slate-900' : 'font-medium text-slate-700'}`}>
            {team.name}
          </span>
        </div>
        <div className="text-right">
          {score ? (
            <span className={`font-display text-sm ${isWinner ? 'font-extrabold text-slate-900' : 'font-semibold text-slate-700'}`}>
              {score.total_runs}/{score.total_wickets}{' '}
              <span className="text-xs font-normal text-slate-500">({score.overs_display})</span>
            </span>
          ) : (
            <span className="text-xs text-slate-400">Yet to bat</span>
          )}
        </div>
      </div>
    )
  }

  return (
    <Link
      to={`/matches/${match.match_id}`}
      className="block rounded-xl bg-white border border-slate-200 p-5 shadow-sm hover:shadow-md hover:border-npl-blue/40 transition"
    >
      <div className="flex items-center justify-between text-xs mb-3">
        <span className="font-semibold text-slate-500 uppercase tracking-wider">
          {match.season_name} • Match {match.match_number}
          {match.stage !== 'league' ? ` (${match.stage.replace('_', ' ')})` : ''}
        </span>
        {match.status === 'live' ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 font-bold text-red-700">
            <Radio className="h-3 w-3 animate-pulse" /> LIVE
          </span>
        ) : match.status === 'completed' ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-700">
            <CheckCircle2 className="h-3 w-3" /> Completed
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 font-semibold text-npl-blue capitalize">
            {match.status.replace('_', ' ')}
          </span>
        )}
      </div>

      <div className="divide-y divide-slate-100">
        {renderRow(match.team1)}
        {renderRow(match.team2)}
      </div>

      <div className="mt-3 pt-3 border-t border-slate-100 flex flex-col gap-1 text-xs">
        {match.result_summary ? (
          <p className="font-semibold text-npl-blue">{match.result_summary}</p>
        ) : (
          <p className="text-slate-500 inline-flex items-center gap-1">
            <Calendar className="h-3.5 w-3.5" />
            {new Date(match.scheduled_start_utc).toLocaleDateString(undefined, {
              year: 'numeric',
              month: 'short',
              day: 'numeric',
            })}
          </p>
        )}
        <p className="text-slate-400 inline-flex items-center gap-1 truncate">
          <MapPin className="h-3 w-3 shrink-0" /> {match.venue.name}
        </p>
      </div>
    </Link>
  )
}

export function MatchesPage() {
  const [seasons, setSeasons] = useState([])
  const [seasonId, setSeasonId] = useState('')
  const [category, setCategory] = useState('completed')
  const [matches, setMatches] = useState([])
  const [meta, setMeta] = useState({ page: 1, total_pages: 1, total_items: 0 })
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    apiClient.get('/seasons').then((res) => setSeasons(res.data)).catch(() => {})
  }, [])

  const loadMatches = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = { category, page, page_size: 12 }
      if (seasonId) params.season_id = seasonId
      const { data } = await apiClient.get('/matches', { params })
      setMatches(data.items)
      setMeta(data.meta)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load Match Centre fixtures.'))
    } finally {
      setLoading(false)
    }
  }, [category, page, seasonId])

  useEffect(() => {
    loadMatches()
  }, [loadMatches])

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">Match Centre</h1>
          <p className="text-slate-600 mt-1">
            Official NPL fixtures, live matches, and verified historical scorelines
          </p>
        </div>

        <select
          value={seasonId}
          onChange={(e) => {
            setSeasonId(e.target.value)
            setPage(1)
          }}
          className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium focus:border-npl-blue focus:outline-none"
        >
          <option value="">All Seasons</option>
          {seasons.map((s) => (
            <option key={s.season_id} value={s.season_id}>
              {s.name} ({s.year})
            </option>
          ))}
        </select>
      </div>

      {/* Category Tabs */}
      <div className="flex gap-2 border-b border-slate-200 mb-6">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => {
              setCategory(t.key)
              setPage(1)
            }}
            className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
              category === t.key
                ? 'border-npl-blue text-npl-blue'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading && <LoadingState message="Loading matches..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadMatches} />}
      {!loading && !error && matches.length === 0 && (
        <EmptyState
          title={`No ${category} matches`}
          description="Try switching tabs or selecting another NPL season."
        />
      )}

      {!loading && !error && matches.length > 0 && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {matches.map((m) => (
              <MatchCard key={m.match_id} match={m} />
            ))}
          </div>

          {meta.total_pages > 1 && (
            <div className="flex items-center justify-center gap-3 mt-8">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold disabled:opacity-40"
              >
                Previous
              </button>
              <span className="text-sm text-slate-600">
                Page {meta.page} of {meta.total_pages} ({meta.total_items} matches)
              </span>
              <button
                type="button"
                disabled={page >= meta.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold disabled:opacity-40"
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
