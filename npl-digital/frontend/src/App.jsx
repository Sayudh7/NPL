import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { ProtectedRoute } from './components/common/ProtectedRoute'
import { AuthProvider } from './context/AuthContext'
import { PublicLayout } from './layouts/PublicLayout'
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage'
import { HomePage } from './pages/public/HomePage'
import { LoginPage } from './pages/public/LoginPage'
import { MatchDetailPage } from './pages/public/MatchDetailPage'
import { MatchesPage } from './pages/public/MatchesPage'
import { PlayerDetailPage } from './pages/public/PlayerDetailPage'
import { PlayersPage } from './pages/public/PlayersPage'
import { StandingsPage } from './pages/public/StandingsPage'
import { StatsPage } from './pages/public/StatsPage'
import { TeamDetailPage } from './pages/public/TeamDetailPage'
import { TeamsPage } from './pages/public/TeamsPage'
import { LiveScoringConsolePage } from './pages/scorer/LiveScoringConsolePage'
import { ScorerMatchesPage } from './pages/scorer/ScorerMatchesPage'

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/teams" element={<TeamsPage />} />
            <Route path="/teams/:teamId" element={<TeamDetailPage />} />
            <Route path="/players" element={<PlayersPage />} />
            <Route path="/players/:playerId" element={<PlayerDetailPage />} />
            <Route path="/matches" element={<MatchesPage />} />
            <Route path="/matches/:matchId" element={<MatchDetailPage />} />
            <Route path="/standings" element={<StandingsPage />} />
            <Route path="/stats" element={<StatsPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/admin"
              element={
                <ProtectedRoute allowedRoles={['admin']}>
                  <AdminDashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/scorer"
              element={
                <ProtectedRoute allowedRoles={['scorer', 'admin']}>
                  <ScorerMatchesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/scorer/matches/:matchId"
              element={
                <ProtectedRoute allowedRoles={['scorer', 'admin']}>
                  <LiveScoringConsolePage />
                </ProtectedRoute>
              }
            />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
