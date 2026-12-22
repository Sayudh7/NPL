import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Award, Calendar, Database, MapPin, Users, Wifi } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'
import { ScorecardView } from '../../components/match/ScorecardView'
import { CommentaryFeed } from '../../components/match/CommentaryFeed'
import { MatchCharts } from '../../components/charts/MatchCharts'
import { useLiveMatchWebSocket } from '../../hooks/useLiveMatchWebSocket'

const MATCH_TABS = [
  { key: 'scorecard', label: 'Scorecard' },
  { key: 'commentary', label: 'Ball-by-Ball Commentary' },
  { key: 'charts', label: 'Charts & Worm Graph' },
  { key: 'info', label: 'Match Info & Playing XI' },
]

export function MatchDetailPage() {
  const { matchId } = useParams()
  const [match, setMatch] = useState(null)
  const [scorecard, setScorecard] = useState(null)
  const [commentary, setCommentary] = useState([])
  const [commInnings, setCommInnings] = useState('')
  const [activeTab, setActiveTab] = useState('scorecard')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadMatchData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [matchRes, scRes, commRes] = await Promise.all([
        apiClient.get(`/matches/${matchId}`),
        apiClient.get(`/matches/${matchId}/scorecard`),
        apiClient.get(`/matches/${matchId}/commentary`, { params: { limit: 80 } }),
      ])
      setMatch(matchRes.data)
      setScorecard(scRes.data)
      setCommentary(commRes.data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load match details.'))
    } finally {
      setLoading(false)
    }
  }, [matchId])

  useEffect(() => {
    loadMatchData()
  }, [loadMatchData])

  const isLiveMatch = match && ['live', 'toss', 'innings_break'].includes(match.status)

  const handleWsUpdate = useCallback(
    (updatedScorecard) => {
      setScorecard(updatedScorecard)
      apiClient
        .get(`/matches/${matchId}/commentary`, { params: { limit: 80 } })
        .then((res) => setCommentary(res.data))
        .catch(() => {})
    },
    [matchId]
  )

  const { connectionState } = useLiveMatchWebSocket(matchId, Boolean(isLiveMatch), handleWsUpdate)

  const loadFilteredCommentary = async (innNum) => {
    setCommInnings(innNum)
    try {
      const params = { limit: 120 }
      if (innNum) params.innings_number = Number(innNum)
      const { data } = await apiClient.get(`/matches/${matchId}/commentary`, { params })
      setCommentary(data)
    } catch {
      // Retain current commentary on transient error
    }
  }

  if (loading) return <LoadingState message="Loading match scorecard & analytics..." />
  if (error) return <ErrorState message={error} onRetry={loadMatchData} />
  if (!match) return null

  const tossTeam =
    match.toss_winner_team_id === match.team1.team_id
      ? match.team1.name
      : match.toss_winner_team_id === match.team2.team_id
        ? match.team2.name
        : null

  return (
    <div>
      <section className="bg-npl-navy text-white border-b border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
          <div className="flex items-center justify-between mb-5">
            <Link
              to="/matches"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white"
            >
              <ArrowLeft className="h-4 w-4" /> Back to Match Centre
            </Link>
            {isLiveMatch && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 px-3 py-1 text-xs font-semibold text-emerald-300">
                <Wifi className="h-3.5 w-3.5" />
                Live Feed: {connectionState}
              </span>
            )}
          </div>

          <p className="text-xs font-bold uppercase tracking-widest text-npl-gold">
            {match.season_name} • Match {match.match_number} • {match.stage.replace('_', ' ')}
          </p>
          <h1 className="text-2xl sm:text-4xl font-extrabold mt-2">
            {match.team1.name} vs {match.team2.name}
          </h1>

          {scorecard?.innings?.length > 0 && (
            <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-2xl">
              {scorecard.innings.map((inn) => (
                <div
                  key={inn.innings_id}
                  className="rounded-xl bg-white/10 border border-white/15 px-4 py-3 flex items-center justify-between"
                >
                  <div>
                    <p className="text-xs text-slate-300">
                      {inn.is_super_over ? 'Super Over' : `Innings ${inn.innings_number}`}
                    </p>
                    <p className="font-bold text-white">{inn.batting_team_name}</p>
                  </div>
                  <p className="font-display text-2xl font-extrabold text-white">
                    {inn.total_runs}/{inn.total_wickets}{' '}
                    <span className="text-xs font-normal text-slate-300">({inn.overs})</span>
                  </p>
                </div>
              ))}
            </div>
          )}

          {(scorecard?.result_summary || match.result_summary) && (
            <p className="mt-5 text-base font-bold text-emerald-300">
              {scorecard?.result_summary || match.result_summary}
            </p>
          )}

          <div className="mt-4 flex flex-wrap gap-4 text-xs text-slate-300">
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5" /> {match.venue.name}, {match.venue.city}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5" />
              {new Date(match.scheduled_start_utc).toLocaleDateString()}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Database className="h-3.5 w-3.5 text-npl-gold" />
              Source: {match.data_source_name} ({match.provenance_status})
            </span>
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
        <div className="flex gap-2 border-b border-slate-200 overflow-x-auto">
          {MATCH_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setActiveTab(t.key)}
              className={`px-4 py-2.5 text-sm font-semibold border-b-2 whitespace-nowrap transition ${
                activeTab === t.key
                  ? 'border-npl-blue text-npl-blue'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {activeTab === 'scorecard' && <ScorecardView scorecard={scorecard} />}

        {activeTab === 'commentary' && (
          <CommentaryFeed
            items={commentary}
            inningsOptions={scorecard?.innings || []}
            selectedInnings={commInnings}
            onSelectInnings={loadFilteredCommentary}
          />
        )}

        {activeTab === 'charts' && <MatchCharts matchId={matchId} />}

        {activeTab === 'info' && (
          <div className="space-y-8">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {tossTeam && (
                <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
                  <p className="text-xs font-semibold uppercase text-slate-500">Toss</p>
                  <p className="text-sm font-bold text-slate-900 mt-1">
                    {tossTeam} won the toss and elected to {match.toss_decision} first.
                  </p>
                </div>
              )}
              {match.player_of_match_name && (
                <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm flex items-center gap-3">
                  <Award className="h-6 w-6 text-amber-500 shrink-0" />
                  <div>
                    <p className="text-xs font-semibold uppercase text-slate-500">
                      Player of the Match
                    </p>
                    <Link
                      to={`/players/${match.player_of_match_id}`}
                      className="text-sm font-bold text-npl-blue hover:underline"
                    >
                      {match.player_of_match_name}
                    </Link>
                  </div>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {[
                { team: match.team1, players: match.team1_playing_xi },
                { team: match.team2, players: match.team2_playing_xi },
              ].map(({ team, players }) => (
                <div
                  key={team.team_id}
                  className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm"
                >
                  <div
                    className="px-5 py-3.5 text-white flex items-center justify-between"
                    style={{ backgroundColor: team.primary_color || '#0A1628' }}
                  >
                    <h2 className="font-bold text-sm flex items-center gap-2">
                      <Users className="h-4 w-4" /> {team.name} Playing XI
                    </h2>
                    <span className="text-xs font-semibold bg-black/25 px-2 py-0.5 rounded">
                      {players.length} players
                    </span>
                  </div>
                  <div className="divide-y divide-slate-100">
                    {players.length === 0 ? (
                      <p className="p-5 text-sm text-slate-500">Playing XI not declared yet.</p>
                    ) : (
                      players.map((p, idx) => (
                        <div
                          key={p.player_id}
                          className="px-5 py-2.5 flex items-center justify-between text-sm"
                        >
                          <div className="flex items-center gap-2.5">
                            <span className="text-xs font-semibold text-slate-400 w-5">
                              {idx + 1}.
                            </span>
                            <Link
                              to={`/players/${p.player_id}`}
                              className="font-semibold text-slate-800 hover:text-npl-blue"
                            >
                              {p.full_name}
                            </Link>
                          </div>
                          <span className="text-xs text-slate-400 capitalize">
                            {p.playing_role.replace('_', ' ')}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ))}
            </div>

            {match.officials.length > 0 && (
              <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 mb-3">
                  Match Officials
                </h2>
                <div className="flex flex-wrap gap-3">
                  {match.officials.map((o) => (
                    <span
                      key={`${o.official_id}-${o.role}`}
                      className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-700"
                    >
                      <strong>{o.full_name}</strong> ({o.role.replaceAll('_', ' ')})
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
