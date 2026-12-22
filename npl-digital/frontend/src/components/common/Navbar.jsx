import { useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { LogOut, Menu, Shield, Trophy, X } from 'lucide-react'
import { useAuth } from '../../context/useAuth'

const NAV_LINKS = [
  { to: '/', label: 'Home' },
  { to: '/teams', label: 'Teams' },
  { to: '/players', label: 'Players' },
  { to: '/matches', label: 'Matches' },
  { to: '/standings', label: 'Points Table' },
  { to: '/stats', label: 'Stats' },
]

export function Navbar() {
  const { user, logout } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)

  const linkClass = ({ isActive }) =>
    `px-3 py-2 rounded-md text-sm font-semibold transition ${
      isActive
        ? 'bg-npl-blue text-white'
        : 'text-slate-200 hover:text-white hover:bg-white/10'
    }`

  return (
    <header className="sticky top-0 z-40 bg-npl-navy border-b border-white/10 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-npl-crimson flex items-center justify-center text-white shadow">
              <Trophy className="h-5 w-5" />
            </div>
            <div>
              <span className="font-display text-lg font-extrabold tracking-wide text-white block leading-none">
                NPL DIGITAL
              </span>
              <span className="text-[11px] font-medium uppercase tracking-widest text-npl-gold">
                Nepal Premier League
              </span>
            </div>
          </Link>

          <nav className="hidden md:flex items-center gap-1">
            {NAV_LINKS.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.to === '/'} className={linkClass}>
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="hidden md:flex items-center gap-3">
            {user ? (
              <div className="flex items-center gap-3">
                {user.role === 'admin' && (
                  <Link
                    to="/admin"
                    className="inline-flex items-center gap-1.5 rounded-lg bg-npl-crimson px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 transition"
                  >
                    Admin Console
                  </Link>
                )}
                {(user.role === 'scorer' || user.role === 'admin') && (
                  <Link
                    to="/scorer"
                    className="inline-flex items-center gap-1.5 rounded-lg bg-npl-blue px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 transition"
                  >
                    Scorer Pad
                  </Link>
                )}
                <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-slate-100">
                  <Shield className="h-3.5 w-3.5 text-npl-gold" />
                  {user.username} ({user.role})
                </span>
                <button
                  type="button"
                  onClick={logout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-white/20 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-white/10 transition"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Logout
                </button>
              </div>
            ) : (
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-lg bg-white/10 hover:bg-white/20 px-3.5 py-2 text-xs font-semibold text-white transition"
              >
                <Shield className="h-3.5 w-3.5 text-npl-gold" />
                Official Portal
              </Link>
            )}
          </div>

          <button
            type="button"
            className="md:hidden p-2 rounded-md text-slate-200 hover:bg-white/10"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-label="Toggle navigation menu"
          >
            {mobileOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-white/10 bg-npl-deep px-4 py-3 space-y-1">
          {NAV_LINKS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `block px-3 py-2 rounded-md text-sm font-semibold ${
                  isActive ? 'bg-npl-blue text-white' : 'text-slate-200 hover:bg-white/10'
                }`
              }
              onClick={() => setMobileOpen(false)}
            >
              {item.label}
            </NavLink>
          ))}
          <div className="pt-2 border-t border-white/10">
            {user ? (
              <button
                type="button"
                onClick={() => {
                  logout()
                  setMobileOpen(false)
                }}
                className="w-full text-left px-3 py-2 text-sm font-semibold text-red-300"
              >
                Logout ({user.username})
              </button>
            ) : (
              <Link
                to="/login"
                onClick={() => setMobileOpen(false)}
                className="block px-3 py-2 text-sm font-semibold text-npl-gold"
              >
                Official Portal Login
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  )
}
