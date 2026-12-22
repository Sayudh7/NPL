import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  Title,
  Tooltip,
} from 'chart.js'
import { Bar } from 'react-chartjs-2'
import { Award, BarChart3, Shield, Swords } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend)

const BATTING_METRICS = [
  { key: 'most_runs', label: 'Most Runs (Orange Cap)' },
  { key: 'highest_score', label: 'Highest Individual Score' },
  { key: 'best_average', label: 'Best Batting Average' },
  { key: 'best_strike_rate', label: 'Best Strike Rate' },
  { key: 'most_fours', label: 'Most Fours' },
  { key: 'most_sixes', label: 'Most Sixes' },
  { key: 'most_fifties', label: 'Most Half-Centuries' },
  { key: 'most_hundreds', label: 'Most Centuries' },
]

const BOWLING_METRICS = [
  { key: 'most_wickets', label: 'Most Wickets (Purple Cap)' },
  { key: 'best_figures', label: 'Best Bowling Figures' },
  { key: 'best_economy', label: 'Best Economy Rate' },
  { key: 'best_average', label: 'Best Bowling Average' },
  { key: 'best_strike_rate', label: 'Best Bowling Strike Rate' },
  { key: 'most_maidens', label: 'Most Maiden Overs' },
]

export function StatsPage() {
  const [seasons, setSeasons] = useState([])
  const [teams, setTeams] = useState([])
  const [seasonId, setSeasonId] = useState('')
  const [activeTab, setActiveTab] = useState('batting')
  const [batMetric, setBatMetric] = useState('most_runs')
  const [bowlMetric, setBowlMetric] = useState('most_wickets')

  const [batRows, setBatRows] = useState([])
  const [bowlRows, setBowlRows] = useState([])
  const [teamStats, setTeamStats] = useState(null)

  const [h2hT1, setH2hT1] = useState('')
  const [h2hT2, setH2hT2] = useState('')
  const [h2hData, setH2hData] = useState(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([apiClient.get('/seasons'), apiClient.get('/teams')])
      .then(([sRes, tRes]) => {
        setSeasons(sRes.data)
        setTeams(tRes.data)
        if (tRes.data.length >= 2) {
          setH2hT1(String(tRes.data[0].team_id))
          setH2hT2(String(tRes.data[1].team_id))
        }
      })
      .catch(() => {})
  }, [])

  const loadStats = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const base = seasonId ? { season_id: Number(seasonId) } : {}
      const [bRes, bwRes, tRes] = await Promise.all([
        apiClient.get('/statistics/batting', {
          params: { ...base, metric: batMetric, limit: 15 },
        }),
        apiClient.get('/statistics/bowling', {
          params: { ...base, metric: bowlMetric, limit: 15 },
        }),
        apiClient.get('/statistics/teams', { params: base }),
      ])
      setBatRows(bRes.data)
      setBowlRows(bwRes.data)
      setTeamStats(tRes.data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load statistics & analytics.'))
    } finally {
      setLoading(false)
    }
  }, [batMetric, bowlMetric, seasonId])

  useEffect(() => {
    loadStats()
  }, [loadStats])

  useEffect(() => {
    if (!h2hT1 || !h2hT2 || h2hT1 === h2hT2) return
    const params = { team1_id: Number(h2hT1), team2_id: Number(h2hT2) }
    if (seasonId) params.season_id = Number(seasonId)
    apiClient
      .get('/statistics/head-to-head', { params })
      .then((res) => setH2hData(res.data))
      .catch(() => setH2hData(null))
  }, [h2hT1, h2hT2, seasonId])

  const topBatChart = {
    labels: batRows.slice(0, 8).map((r) => r.full_name),
    datasets: [
      {
        label: 'Runs',
        data: batRows.slice(0, 8).map((r) => r.runs),
        backgroundColor: '#1D4ED8',
        borderRadius: 6,
      },
      {
        label: 'Sixes (×6)',
        data: batRows.slice(0, 8).map((r) => r.sixes * 6),
        backgroundColor: '#F59E0B',
        borderRadius: 6,
      },
    ],
  }

  const topBowlChart = {
    labels: bowlRows.slice(0, 8).map((r) => r.full_name),
    datasets: [
      {
        label: 'Wickets',
        data: bowlRows.slice(0, 8).map((r) => r.wickets),
        backgroundColor: '#C81E3A',
        borderRadius: 6,
      },
    ],
  }

  const teamWinChart = teamStats
    ? {
        labels: teamStats.team_summaries.map((t) => t.short_name),
        datasets: [
          {
            label: 'Wins',
            data: teamStats.team_summaries.map((t) => t.wins),
            backgroundColor: '#10B981',
            borderRadius: 6,
          },
          {
            label: 'Losses',
            data: teamStats.team_summaries.map((t) => t.losses),
            backgroundColor: '#94A3B8',
            borderRadius: 6,
          },
        ],
      }
    : null

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <BarChart3 className="h-7 w-7 text-npl-blue" /> Statistics &amp; Analytics Hub
          </h1>
          <p className="text-slate-600 mt-1 text-sm">
            Real-time SQL leaderboards &amp; Chart.js performance comparisons derived from 21,800+ NPL deliveries
          </p>
        </div>

        <select
          value={seasonId}
          onChange={(e) => setSeasonId(e.target.value)}
          className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-sm font-semibold focus:border-npl-blue focus:outline-none"
        >
          <option value="">All NPL Seasons (Career)</option>
          {seasons.map((s) => (
            <option key={s.season_id} value={s.season_id}>
              {s.name} ({s.year})
            </option>
          ))}
        </select>
      </div>

      {/* Category Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { key: 'batting', label: 'Batting Leaders', icon: Award },
          { key: 'bowling', label: 'Bowling Leaders', icon: Award },
          { key: 'teams', label: 'Team Records', icon: Shield },
          { key: 'h2h', label: 'Head-to-Head', icon: Swords },
        ].map((t) => {
          const Icon = t.icon
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setActiveTab(t.key)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition ${
                activeTab === t.key
                  ? 'bg-npl-navy text-white'
                  : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <Icon className="h-4 w-4" /> {t.label}
            </button>
          )
        })}
      </div>

      {loading && <LoadingState message="Computing tournament statistics from PostgreSQL..." />}
      {!loading && error && <ErrorState message={error} onRetry={loadStats} />}

      {!loading && !error && activeTab === 'batting' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-bold text-slate-900">Batting Leaderboard</h2>
            <select
              value={batMetric}
              onChange={(e) => setBatMetric(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium"
            >
              {BATTING_METRICS.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
            <h3 className="text-sm font-bold text-slate-700 mb-3">
              Top 8 Batters — Runs vs Boundary Six Impact
            </h3>
            <div className="h-64">
              <Bar
                data={topBatChart}
                options={{ responsive: true, maintainAspectRatio: false }}
              />
            </div>
          </div>

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-xs font-bold uppercase text-slate-500">
                    <th className="py-3 px-4 text-left">#</th>
                    <th className="py-3 px-4 text-left">Player</th>
                    <th className="py-3 px-3 text-left">Team</th>
                    <th className="py-3 px-3 text-right">Mat</th>
                    <th className="py-3 px-3 text-right">Runs</th>
                    <th className="py-3 px-3 text-right">HS</th>
                    <th className="py-3 px-3 text-right">Avg</th>
                    <th className="py-3 px-3 text-right">SR</th>
                    <th className="py-3 px-3 text-right">4s</th>
                    <th className="py-3 px-3 text-right">6s</th>
                    <th className="py-3 px-4 text-right">50/100</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {batRows.map((r) => (
                    <tr key={r.player_id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-bold text-slate-500">{r.rank}</td>
                      <td className="py-3 px-4 font-bold">
                        <Link to={`/players/${r.player_id}`} className="text-slate-900 hover:text-npl-blue">
                          {r.full_name}
                        </Link>
                      </td>
                      <td className="py-3 px-3 text-xs font-semibold text-slate-500">
                        {r.team_short_name || '-'}
                      </td>
                      <td className="py-3 px-3 text-right text-slate-600">{r.matches}</td>
                      <td className="py-3 px-3 text-right font-extrabold text-npl-blue">{r.runs}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.highest_score}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.average.toFixed(2)}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.strike_rate.toFixed(2)}</td>
                      <td className="py-3 px-3 text-right text-slate-600">{r.fours}</td>
                      <td className="py-3 px-3 text-right text-slate-600">{r.sixes}</td>
                      <td className="py-3 px-4 text-right text-slate-600">
                        {r.fifties}/{r.hundreds}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {!loading && !error && activeTab === 'bowling' && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-bold text-slate-900">Bowling Leaderboard</h2>
            <select
              value={bowlMetric}
              onChange={(e) => setBowlMetric(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium"
            >
              {BOWLING_METRICS.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                </option>
              ))}
            </select>
          </div>

          <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
            <h3 className="text-sm font-bold text-slate-700 mb-3">
              Top 8 Bowlers — Wicket Tally Comparison
            </h3>
            <div className="h-64">
              <Bar
                data={topBowlChart}
                options={{ responsive: true, maintainAspectRatio: false }}
              />
            </div>
          </div>

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-xs font-bold uppercase text-slate-500">
                    <th className="py-3 px-4 text-left">#</th>
                    <th className="py-3 px-4 text-left">Bowler</th>
                    <th className="py-3 px-3 text-left">Team</th>
                    <th className="py-3 px-3 text-right">Mat</th>
                    <th className="py-3 px-3 text-right">Overs</th>
                    <th className="py-3 px-3 text-right">Wkts</th>
                    <th className="py-3 px-3 text-right">BBI</th>
                    <th className="py-3 px-3 text-right">Econ</th>
                    <th className="py-3 px-3 text-right">Avg</th>
                    <th className="py-3 px-3 text-right">SR</th>
                    <th className="py-3 px-4 text-right">Mdn</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {bowlRows.map((r) => (
                    <tr key={r.player_id} className="hover:bg-slate-50">
                      <td className="py-3 px-4 font-bold text-slate-500">{r.rank}</td>
                      <td className="py-3 px-4 font-bold">
                        <Link to={`/players/${r.player_id}`} className="text-slate-900 hover:text-npl-blue">
                          {r.full_name}
                        </Link>
                      </td>
                      <td className="py-3 px-3 text-xs font-semibold text-slate-500">
                        {r.team_short_name || '-'}
                      </td>
                      <td className="py-3 px-3 text-right text-slate-600">{r.matches}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.overs}</td>
                      <td className="py-3 px-3 text-right font-extrabold text-npl-crimson">
                        {r.wickets}
                      </td>
                      <td className="py-3 px-3 text-right font-semibold text-slate-800">
                        {r.best_figures}
                      </td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.economy.toFixed(2)}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.average.toFixed(2)}</td>
                      <td className="py-3 px-3 text-right text-slate-700">{r.strike_rate.toFixed(2)}</td>
                      <td className="py-3 px-4 text-right text-slate-600">{r.maidens}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {!loading && !error && activeTab === 'teams' && teamStats && (
        <div className="space-y-6">
          {teamWinChart && (
            <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-700 mb-3">
                Franchise Wins vs Losses Comparison
              </h3>
              <div className="h-64">
                <Bar
                  data={teamWinChart}
                  options={{ responsive: true, maintainAspectRatio: false }}
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
              <h3 className="text-base font-bold text-slate-900 mb-3">Highest Team Totals</h3>
              <div className="divide-y divide-slate-100 text-sm">
                {teamStats.highest_totals.map((t, i) => (
                  <Link
                    key={`${t.match_id}-${t.team_id}-${i}`}
                    to={`/matches/${t.match_id}`}
                    className="py-2.5 flex items-center justify-between hover:bg-slate-50 px-2 rounded"
                  >
                    <div>
                      <span className="font-bold text-slate-900">{t.team_name}</span>
                      <span className="text-xs text-slate-500 ml-2">
                        vs {t.opponent_short_name} ({t.season_name})
                      </span>
                    </div>
                    <span className="font-display font-extrabold text-npl-blue">
                      {t.runs}/{t.wickets} ({t.overs})
                    </span>
                  </Link>
                ))}
              </div>
            </div>

            <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
              <h3 className="text-base font-bold text-slate-900 mb-3">Lowest Completed Totals</h3>
              <div className="divide-y divide-slate-100 text-sm">
                {teamStats.lowest_totals.map((t, i) => (
                  <Link
                    key={`${t.match_id}-${t.team_id}-${i}`}
                    to={`/matches/${t.match_id}`}
                    className="py-2.5 flex items-center justify-between hover:bg-slate-50 px-2 rounded"
                  >
                    <div>
                      <span className="font-bold text-slate-900">{t.team_name}</span>
                      <span className="text-xs text-slate-500 ml-2">
                        vs {t.opponent_short_name} ({t.season_name})
                      </span>
                    </div>
                    <span className="font-display font-extrabold text-npl-crimson">
                      {t.runs}/{t.wickets} ({t.overs})
                    </span>
                  </Link>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {!loading && !error && activeTab === 'h2h' && (
        <div className="space-y-6">
          <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm flex flex-wrap items-center gap-4">
            <select
              value={h2hT1}
              onChange={(e) => setH2hT1(e.target.value)}
              className="px-3.5 py-2 rounded-lg border border-slate-300 text-sm font-semibold"
            >
              {teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.name}
                </option>
              ))}
            </select>
            <span className="text-xs font-extrabold uppercase text-slate-400">VS</span>
            <select
              value={h2hT2}
              onChange={(e) => setH2hT2(e.target.value)}
              className="px-3.5 py-2 rounded-lg border border-slate-300 text-sm font-semibold"
            >
              {teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  {t.name}
                </option>
              ))}
            </select>
          </div>

          {h2hData && (
            <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm space-y-6">
              <div className="grid grid-cols-3 gap-4 text-center">
                <div className="rounded-xl bg-blue-50 p-4">
                  <p className="text-xs font-bold uppercase text-npl-blue">{h2hData.team1_name}</p>
                  <p className="text-3xl font-display font-extrabold text-slate-900 mt-1">
                    {h2hData.team1_wins}
                  </p>
                  <p className="text-xs text-slate-500">Wins</p>
                </div>
                <div className="rounded-xl bg-slate-100 p-4">
                  <p className="text-xs font-bold uppercase text-slate-500">Total Matches</p>
                  <p className="text-3xl font-display font-extrabold text-slate-900 mt-1">
                    {h2hData.total_matches}
                  </p>
                  <p className="text-xs text-slate-500">{h2hData.no_results} No Result</p>
                </div>
                <div className="rounded-xl bg-red-50 p-4">
                  <p className="text-xs font-bold uppercase text-npl-crimson">{h2hData.team2_name}</p>
                  <p className="text-3xl font-display font-extrabold text-slate-900 mt-1">
                    {h2hData.team2_wins}
                  </p>
                  <p className="text-xs text-slate-500">Wins</p>
                </div>
              </div>

              <div className="divide-y divide-slate-100">
                {h2hData.matches.map((m) => (
                  <Link
                    key={m.match_id}
                    to={`/matches/${m.match_id}`}
                    className="py-3 flex flex-wrap items-center justify-between gap-2 text-sm hover:bg-slate-50 px-2 rounded"
                  >
                    <span className="font-semibold text-slate-800">
                      {m.season_name} • Match #{m.match_number} ({m.stage.replace('_', ' ')})
                    </span>
                    <span className="font-semibold text-npl-blue">{m.result_summary}</span>
                  </Link>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
