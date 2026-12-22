import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ArrowRight, Award, Calendar, Megaphone, Trophy, Users } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../../components/common/StatusStates'
import { MatchCard } from './MatchesPage'

export function HomePage() {
  const [home, setHome] = useState(null)
  const [standings, setStandings] = useState(null)
  const [topBatters, setTopBatters] = useState([])
  const [topBowlers, setTopBowlers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadHome = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data: homeData } = await apiClient.get('/home')
      setHome(homeData)
      const sid = homeData.active_season?.season_id
      const params = sid ? { season_id: sid } : {}
      const [stRes, batRes, bowlRes] = await Promise.all([
        apiClient.get('/standings', { params }).catch(() => ({ data: null })),
        apiClient.get('/statistics/batting', { params: { ...params, limit: 3 } }).catch(() => ({ data: [] })),
        apiClient.get('/statistics/bowling', { params: { ...params, limit: 3 } }).catch(() => ({ data: [] })),
      ])
      setStandings(stRes.data)
      setTopBatters(batRes.data)
      setTopBowlers(bowlRes.data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Could not connect to NPL Digital backend API.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadHome()
  }, [loadHome])

  return (
    <div>
      <section className="bg-npl-navy text-white border-b border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14 sm:py-16">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-npl-gold mb-4">
              <Activity className="h-3.5 w-3.5" />
              {home?.active_season
                ? `${home.active_season.name} • Live Scoring & Analytics Platform`
                : 'Nepal Premier League Digital Platform'}
            </div>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-tight">
              The Digital Home of the Nepal Premier League
            </h1>
            <p className="mt-4 text-slate-300 text-base sm:text-lg leading-relaxed">
              Verified ball-by-ball scorecards, live WebSocket updates, automated Net Run Rate
              standings, and interactive T20 match visualizations across all NPL seasons.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link
                to="/matches"
                className="inline-flex items-center gap-2 rounded-lg bg-npl-crimson px-5 py-2.5 text-sm font-semibold text-white hover:bg-red-700 transition"
              >
                Match Centre
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/standings"
                className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-5 py-2.5 text-sm font-semibold text-white hover:bg-white/20 transition"
              >
                Points Table
              </Link>
              <Link
                to="/stats"
                className="inline-flex items-center gap-2 rounded-lg bg-white/10 px-5 py-2.5 text-sm font-semibold text-white hover:bg-white/20 transition"
              >
                Stats &amp; Charts
              </Link>
            </div>
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
        {loading && <LoadingState message="Loading live Nepal Premier League data..." />}
        {!loading && error && <ErrorState message={error} onRetry={loadHome} />}

        {!loading && !error && home && (
          <div className="space-y-12">
            {/* Live KPI Strip */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
              {[
                { label: 'Seasons', value: home.counts.seasons, icon: Trophy, color: 'text-amber-600 bg-amber-50' },
                { label: 'Franchises', value: home.counts.teams, icon: Users, color: 'text-npl-blue bg-blue-50' },
                { label: 'Players', value: home.counts.players, icon: Users, color: 'text-emerald-600 bg-emerald-50' },
                { label: 'Matches Recorded', value: home.counts.matches, icon: Calendar, color: 'text-npl-crimson bg-red-50' },
              ].map((kpi) => {
                const Icon = kpi.icon
                return (
                  <div
                    key={kpi.label}
                    className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm flex items-center gap-4"
                  >
                    <div className={`h-11 w-11 rounded-lg flex items-center justify-center ${kpi.color}`}>
                      <Icon className="h-5 w-5" />
                    </div>
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        {kpi.label}
                      </p>
                      <p className="text-2xl font-display font-bold text-slate-900">{kpi.value}</p>
                    </div>
                  </div>
                )
              })}
            </div>

            {home.live_matches.length > 0 && (
              <section>
                <h2 className="text-2xl font-bold text-slate-900 mb-4">Live Matches</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  {home.live_matches.map((m) => (
                    <MatchCard key={m.match_id} match={m} />
                  ))}
                </div>
              </section>
            )}

            {/* Points Table Preview + Stat Highlights */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {standings && standings.standings.length > 0 && (
                <div className="lg:col-span-2 rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
                  <div className="px-5 py-3.5 bg-npl-navy text-white flex items-center justify-between">
                    <h2 className="font-bold text-sm">
                      {standings.season_name} Points Table Preview
                    </h2>
                    <Link to="/standings" className="text-xs font-semibold text-npl-gold hover:underline">
                      Full Table →
                    </Link>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-slate-200 bg-slate-50 text-xs font-bold uppercase text-slate-500">
                          <th className="py-2.5 px-4 text-left">#</th>
                          <th className="py-2.5 px-4 text-left">Team</th>
                          <th className="py-2.5 px-3 text-right">P</th>
                          <th className="py-2.5 px-3 text-right">W</th>
                          <th className="py-2.5 px-3 text-right">NRR</th>
                          <th className="py-2.5 px-4 text-right">Pts</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {standings.standings.slice(0, 5).map((r) => (
                          <tr key={r.team_id} className="hover:bg-slate-50">
                            <td className="py-2.5 px-4 font-bold text-slate-600">{r.position}</td>
                            <td className="py-2.5 px-4 font-bold text-slate-900">
                              <Link to={`/teams/${r.team_id}`} className="hover:text-npl-blue">
                                {r.team_name}
                              </Link>
                            </td>
                            <td className="py-2.5 px-3 text-right text-slate-600">{r.played}</td>
                            <td className="py-2.5 px-3 text-right text-emerald-700 font-semibold">{r.wins}</td>
                            <td className="py-2.5 px-3 text-right font-mono text-xs font-bold text-slate-700">
                              {r.net_run_rate >= 0 ? `+${r.net_run_rate.toFixed(3)}` : r.net_run_rate.toFixed(3)}
                            </td>
                            <td className="py-2.5 px-4 text-right font-extrabold text-slate-900">{r.points}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Statistical Highlights */}
              <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm space-y-5">
                <div className="flex items-center justify-between">
                  <h2 className="font-bold text-sm text-slate-900 flex items-center gap-1.5">
                    <Award className="h-4 w-4 text-npl-gold" /> Season Leaders
                  </h2>
                  <Link to="/stats" className="text-xs font-semibold text-npl-blue hover:underline">
                    All Stats →
                  </Link>
                </div>

                <div>
                  <p className="text-[11px] font-bold uppercase tracking-wider text-amber-600 mb-2">
                    Top Run Scorers
                  </p>
                  <div className="space-y-2">
                    {topBatters.map((b) => (
                      <Link
                        key={b.player_id}
                        to={`/players/${b.player_id}`}
                        className="flex items-center justify-between text-xs hover:text-npl-blue"
                      >
                        <span className="font-semibold text-slate-800">
                          {b.rank}. {b.full_name} ({b.team_short_name})
                        </span>
                        <span className="font-display font-extrabold text-slate-900">{b.runs} runs</span>
                      </Link>
                    ))}
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-100">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-npl-crimson mb-2">
                    Top Wicket Takers
                  </p>
                  <div className="space-y-2">
                    {topBowlers.map((b) => (
                      <Link
                        key={b.player_id}
                        to={`/players/${b.player_id}`}
                        className="flex items-center justify-between text-xs hover:text-npl-blue"
                      >
                        <span className="font-semibold text-slate-800">
                          {b.rank}. {b.full_name} ({b.team_short_name})
                        </span>
                        <span className="font-display font-extrabold text-npl-crimson">
                          {b.wickets} wkts
                        </span>
                      </Link>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* Recent Results */}
            <section>
              <div className="flex items-center justify-between mb-5">
                <div>
                  <h2 className="text-2xl font-bold text-slate-900">Recent Match Results</h2>
                  <p className="text-sm text-slate-500">
                    Latest verified results from {home.active_season?.name || 'NPL'}
                  </p>
                </div>
                <Link
                  to="/matches"
                  className="text-sm font-semibold text-npl-blue hover:underline inline-flex items-center gap-1"
                >
                  Full Match Centre <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
              {home.recent_results.length === 0 ? (
                <EmptyState
                  title="No completed matches yet"
                  description="Import verified historical seasons or score a match to see results."
                />
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                  {home.recent_results.map((m) => (
                    <MatchCard key={m.match_id} match={m} />
                  ))}
                </div>
              )}
            </section>

            {/* Announcements */}
            {home.announcements.length > 0 && (
              <section>
                <h2 className="text-2xl font-bold text-slate-900 mb-4 flex items-center gap-2">
                  <Megaphone className="h-5 w-5 text-npl-crimson" /> Latest Announcements
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {home.announcements.map((a) => (
                    <div key={a.announcement_id} className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-npl-blue">
                        {a.category.replace('_', ' ')}
                      </span>
                      <h3 className="text-base font-bold text-slate-900 mt-1">{a.title}</h3>
                      <p className="text-sm text-slate-600 mt-1.5 line-clamp-2">
                        {a.summary || a.content}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Participating Franchises */}
            <section>
              <div className="flex items-center justify-between mb-5">
                <h2 className="text-2xl font-bold text-slate-900">NPL Franchises</h2>
                <Link
                  to="/teams"
                  className="text-sm font-semibold text-npl-blue hover:underline inline-flex items-center gap-1"
                >
                  All Teams <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {home.teams.map((team) => (
                  <Link
                    key={team.team_id}
                    to={`/teams/${team.team_id}`}
                    className="group rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm hover:shadow-md transition"
                  >
                    <div
                      className="h-2 w-full"
                      style={{ backgroundColor: team.primary_color || '#0A1628' }}
                    />
                    <div className="p-5">
                      <div className="flex items-center justify-between">
                        <span
                          className="inline-flex h-10 w-10 items-center justify-center rounded-lg font-display font-extrabold text-sm text-white"
                          style={{ backgroundColor: team.primary_color || '#0A1628' }}
                        >
                          {team.short_name}
                        </span>
                        <span className="text-xs font-medium text-slate-500">{team.city}</span>
                      </div>
                      <h3 className="mt-4 text-base font-bold text-slate-900 group-hover:text-npl-blue transition">
                        {team.name}
                      </h3>
                    </div>
                  </Link>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>
    </div>
  )
}
