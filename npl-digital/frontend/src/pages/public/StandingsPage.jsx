import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Trophy } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'

export function StandingsPage() {
  const [seasons, setSeasons] = useState([])
  const [seasonId, setSeasonId] = useState('')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    apiClient
      .get('/seasons')
      .then((res) => {
        setSeasons(res.data)
        if (res.data.length > 0) setSeasonId(String(res.data[0].season_id))
      })
      .catch(() => {})
  }, [])

  const loadStandings = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const params = seasonId ? { season_id: Number(seasonId) } : {}
      const res = await apiClient.get('/standings', { params })
      setData(res.data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to calculate points table.'))
    } finally {
      setLoading(false)
    }
  }, [seasonId])

  useEffect(() => {
    loadStandings()
  }, [loadStandings])

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <Trophy className="h-7 w-7 text-npl-gold" /> Points Table &amp; Net Run Rate
          </h1>
          <p className="text-slate-600 mt-1 text-sm">
            Dynamically computed in PostgreSQL from league-stage matches using ICC NRR all-out &amp; DLS rules
          </p>
        </div>

        <select
          value={seasonId}
          onChange={(e) => setSeasonId(e.target.value)}
          className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold focus:border-npl-blue focus:outline-none"
        >
          {seasons.map((s) => (
            <option key={s.season_id} value={s.season_id}>
              {s.name} ({s.year})
            </option>
          ))}
        </select>
      </div>

      {loading && <LoadingState message="Calculating official standings & Net Run Rate..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadStandings} />}
      {!loading && !error && (!data || data.standings.length === 0) && (
        <EmptyState
          title="No standings available"
          description="League stage matches have not been recorded for this season yet."
        />
      )}

      {!loading && !error && data && data.standings.length > 0 && (
        <div className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
          <div className="px-5 py-4 bg-npl-navy text-white flex items-center justify-between">
            <h2 className="font-bold text-base">{data.season_name} — League Standings</h2>
            <span className="text-xs text-slate-300">Top 4 qualify for Playoffs</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs font-bold uppercase text-slate-500">
                  <th className="py-3 px-4 text-left">Pos</th>
                  <th className="py-3 px-4 text-left">Team</th>
                  <th className="py-3 px-3 text-right">P</th>
                  <th className="py-3 px-3 text-right">W</th>
                  <th className="py-3 px-3 text-right">L</th>
                  <th className="py-3 px-3 text-right">NR</th>
                  <th className="py-3 px-3 text-right">NRR</th>
                  <th className="py-3 px-3 text-right">Pts</th>
                  <th className="py-3 px-4 text-right hidden md:table-cell">For / Against</th>
                  <th className="py-3 px-4 text-center hidden sm:table-cell">Form</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.standings.map((row) => {
                  const qualifies = row.position <= 4
                  return (
                    <tr
                      key={row.team_id}
                      className={`hover:bg-slate-50 ${qualifies ? 'bg-blue-50/25' : ''}`}
                    >
                      <td className="py-3.5 px-4 font-display font-bold text-slate-800">
                        <span className="inline-flex items-center gap-1.5">
                          {row.position}
                          {qualifies && (
                            <span className="text-[10px] font-extrabold bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded">
                              Q
                            </span>
                          )}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <Link
                          to={`/teams/${row.team_id}`}
                          className="flex items-center gap-2.5 group"
                        >
                          <span
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-xs font-display font-extrabold text-white shrink-0"
                            style={{ backgroundColor: row.primary_color || '#0A1628' }}
                          >
                            {row.short_name}
                          </span>
                          <span className="font-bold text-slate-900 group-hover:text-npl-blue">
                            {row.team_name}
                          </span>
                        </Link>
                      </td>
                      <td className="py-3.5 px-3 text-right font-medium text-slate-700">{row.played}</td>
                      <td className="py-3.5 px-3 text-right font-semibold text-emerald-700">{row.wins}</td>
                      <td className="py-3.5 px-3 text-right text-slate-600">{row.losses}</td>
                      <td className="py-3.5 px-3 text-right text-slate-500">{row.no_results}</td>
                      <td
                        className={`py-3.5 px-3 text-right font-mono font-bold ${
                          row.net_run_rate > 0
                            ? 'text-emerald-700'
                            : row.net_run_rate < 0
                              ? 'text-red-600'
                              : 'text-slate-600'
                        }`}
                      >
                        {row.net_run_rate >= 0
                          ? `+${row.net_run_rate.toFixed(3)}`
                          : row.net_run_rate.toFixed(3)}
                      </td>
                      <td className="py-3.5 px-3 text-right font-display text-base font-extrabold text-slate-900">
                        {row.points}
                      </td>
                      <td className="py-3.5 px-4 text-right text-xs text-slate-500 hidden md:table-cell">
                        {row.for_display} / {row.against_display}
                      </td>
                      <td className="py-3.5 px-4 hidden sm:table-cell">
                        <div className="flex items-center justify-center gap-1">
                          {row.recent_form.map((f, idx) => (
                            <span
                              key={`${row.team_id}-${idx}`}
                              className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold ${
                                f === 'W'
                                  ? 'bg-emerald-600 text-white'
                                  : f === 'L'
                                    ? 'bg-red-500 text-white'
                                    : 'bg-slate-300 text-slate-700'
                              }`}
                            >
                              {f}
                            </span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
