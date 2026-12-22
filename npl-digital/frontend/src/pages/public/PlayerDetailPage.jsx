import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Award, Shield, User } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'

export function PlayerDetailPage() {
  const { playerId } = useParams()
  const [player, setPlayer] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadPlayer = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await apiClient.get(`/players/${playerId}`)
      setPlayer(data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load player profile.'))
    } finally {
      setLoading(false)
    }
  }, [playerId])

  useEffect(() => {
    loadPlayer()
  }, [loadPlayer])

  if (loading) return <LoadingState message="Loading player statistics..." />
  if (error) return <ErrorState message={error} onRetry={loadPlayer} />
  if (!player) return null

  const { stats } = player
  const battingCards = [
    { label: 'Matches', value: stats.matches_played },
    { label: 'Runs', value: stats.runs },
    { label: 'Highest', value: stats.highest_score },
    { label: 'Average', value: stats.batting_average.toFixed(2) },
    { label: 'Strike Rate', value: stats.strike_rate.toFixed(2) },
    { label: '4s / 6s', value: `${stats.fours} / ${stats.sixes}` },
  ]
  const bowlingCards = [
    { label: 'Overs', value: stats.overs_bowled },
    { label: 'Wickets', value: stats.wickets },
    { label: 'Best Figures', value: stats.best_bowling_figures },
    { label: 'Economy', value: stats.bowling_economy.toFixed(2) },
    { label: 'Runs Conceded', value: stats.runs_conceded },
    { label: 'Maidens', value: stats.maidens },
  ]

  return (
    <div>
      <section className="bg-npl-navy text-white border-b border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
          <Link
            to="/players"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white mb-6"
          >
            <ArrowLeft className="h-4 w-4" /> Back to Players
          </Link>
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-5">
            <div className="h-20 w-20 rounded-2xl bg-npl-deep border border-white/15 flex items-center justify-center">
              <User className="h-10 w-10 text-npl-gold" />
            </div>
            <div>
              <h1 className="text-3xl sm:text-4xl font-extrabold">{player.full_name}</h1>
              <div className="flex flex-wrap items-center gap-2.5 mt-2 text-xs font-medium text-slate-300">
                <span className="rounded-full bg-white/10 px-3 py-1 uppercase tracking-wider text-npl-gold">
                  {player.playing_role.replace('_', ' ')}
                </span>
                {player.current_team && (
                  <Link
                    to={`/teams/${player.current_team.team_id}`}
                    className="inline-flex items-center gap-1 rounded-full bg-npl-blue/80 px-3 py-1 text-white hover:bg-npl-blue"
                  >
                    <Shield className="h-3 w-3" /> {player.current_team.name}
                  </Link>
                )}
                {player.batting_style && <span>Bat: {player.batting_style.replace('_', ' ')}</span>}
                {player.bowling_style && <span>Bowl: {player.bowling_style}</span>}
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-10">
        <section>
          <h2 className="text-xl font-bold text-slate-900 mb-4 flex items-center gap-2">
            <Award className="h-5 w-5 text-npl-blue" /> Batting Record (Calculated from Match Ledger)
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            {battingCards.map((c) => (
              <div key={c.label} className="rounded-xl bg-white border border-slate-200 p-4 text-center shadow-sm">
                <p className="text-xs font-semibold uppercase text-slate-500">{c.label}</p>
                <p className="text-2xl font-display font-bold text-slate-900 mt-1">{c.value}</p>
              </div>
            ))}
          </div>
        </section>

        <section>
          <h2 className="text-xl font-bold text-slate-900 mb-4">Bowling Record</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            {bowlingCards.map((c) => (
              <div key={c.label} className="rounded-xl bg-white border border-slate-200 p-4 text-center shadow-sm">
                <p className="text-xs font-semibold uppercase text-slate-500">{c.label}</p>
                <p className="text-2xl font-display font-bold text-slate-900 mt-1">{c.value}</p>
              </div>
            ))}
          </div>
        </section>

        {player.team_history.length > 0 && (
          <section className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
            <h2 className="text-lg font-bold text-slate-900 mb-4">Season Franchise History</h2>
            <div className="divide-y divide-slate-100">
              {player.team_history.map((h) => (
                <div
                  key={`${h.season_id}-${h.team_id}`}
                  className="py-3 flex items-center justify-between text-sm"
                >
                  <div>
                    <span className="font-bold text-slate-900">{h.season_name}</span>
                    <span className="mx-2 text-slate-300">•</span>
                    <Link
                      to={`/teams/${h.team_id}`}
                      className="font-semibold text-npl-blue hover:underline"
                    >
                      {h.team_name}
                    </Link>
                  </div>
                  <span className="text-xs uppercase font-semibold text-slate-500">
                    {h.acquisition_type}
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  )
}
