import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, MapPin, Shield, Users } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'

export function TeamDetailPage() {
  const { teamId } = useParams()
  const [team, setTeam] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadTeam = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await apiClient.get(`/teams/${teamId}`)
      setTeam(data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load team details.'))
    } finally {
      setLoading(false)
    }
  }, [teamId])

  useEffect(() => {
    loadTeam()
  }, [loadTeam])

  if (loading) return <LoadingState message="Loading franchise profile..." />
  if (error) return <ErrorState message={error} onRetry={loadTeam} />
  if (!team) return null

  const stats = [
    { label: 'Played', value: team.record.matches_played },
    { label: 'Wins', value: team.record.wins },
    { label: 'Losses', value: team.record.losses },
    { label: 'No Result', value: team.record.no_results },
  ]

  return (
    <div>
      <section
        className="text-white"
        style={{ backgroundColor: team.primary_color || '#0A1628' }}
      >
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
          <Link
            to="/teams"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-white/80 hover:text-white mb-6"
          >
            <ArrowLeft className="h-4 w-4" /> Back to Teams
          </Link>
          <span className="inline-block rounded bg-black/25 px-2.5 py-0.5 text-xs font-bold tracking-widest uppercase">
            {team.short_name}
          </span>
          <h1 className="text-3xl sm:text-4xl font-extrabold mt-2">{team.name}</h1>
          <div className="flex flex-wrap items-center gap-4 text-sm text-white/85 mt-2">
            <span className="inline-flex items-center gap-1.5">
              <MapPin className="h-4 w-4" />
              {team.city} • Est. {team.founded_year || 2024}
            </span>
            {team.captain_name && (
              <span className="inline-flex items-center gap-1.5">
                <Shield className="h-4 w-4" /> Captain: {team.captain_name}
              </span>
            )}
          </div>
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          {stats.map((s) => (
            <div
              key={s.label}
              className="rounded-xl bg-white border border-slate-200 p-5 text-center shadow-sm"
            >
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                {s.label}
              </p>
              <p className="text-3xl font-display font-bold text-slate-900 mt-1">{s.value}</p>
            </div>
          ))}
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
          <h2 className="text-lg font-bold text-slate-900">About {team.name}</h2>
          <p className="text-slate-600 mt-2 text-sm leading-relaxed">
            {team.description || 'Official franchise competing in the Nepal Premier League.'}
          </p>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <Users className="h-5 w-5 text-npl-blue" />
              {team.season_name ? `${team.season_name} Squad` : 'Squad'}
            </h2>
            <span className="text-xs font-semibold text-slate-500">
              {team.squad.length} players
            </span>
          </div>
          {team.squad.length === 0 ? (
            <p className="text-sm text-slate-500">No squad players registered for this season yet.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {team.squad.map((p) => (
                <Link
                  key={p.squad_id}
                  to={`/players/${p.player_id}`}
                  className="rounded-lg border border-slate-200 px-4 py-3 hover:border-npl-blue/50 hover:bg-slate-50 transition flex items-center justify-between"
                >
                  <div>
                    <p className="text-sm font-bold text-slate-900">
                      {p.full_name}
                      {p.is_captain && (
                        <span className="ml-2 text-[10px] bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded font-bold">
                          CAPTAIN
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-slate-500 capitalize">
                      {p.playing_role.replace('_', ' ')}
                    </p>
                  </div>
                  {p.jersey_number !== null && (
                    <span className="text-xs font-display font-bold text-slate-400">
                      #{p.jersey_number}
                    </span>
                  )}
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
