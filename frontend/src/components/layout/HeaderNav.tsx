import { Link, NavLink } from 'react-router-dom'
import { Settings } from 'lucide-react'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'Today' },
  { to: '/study', label: 'Study' },
  { to: '/words', label: 'Words' },
  { to: '/progress', label: 'Progress' },
]

const linkClass = ({ isActive }: { isActive: boolean }) =>
  cn(
    'grid h-11 place-items-center rounded-md px-2 text-sm font-medium sm:px-3 sm:text-base',
    isActive ? 'bg-blue-50 text-blue-700' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900',
  )

export function HeaderNav() {
  return (
    <header className="sticky top-0 z-30 border-b border-gray-200 bg-white pt-[env(safe-area-inset-top)]">
      <div className="mx-auto flex h-14 max-w-6xl items-center gap-1 px-3 sm:gap-6 sm:px-6">
        <Link to="/" className="font-word text-2xl leading-none font-semibold text-blue-600 max-[22.4rem]:hidden">
          <span className="stet-mark">stet</span>
        </Link>
        <nav className="flex flex-1 items-center sm:gap-1">
          {NAV_ITEMS.map(({ to, label }) => (
            <NavLink key={to} to={to} className={linkClass}>
              {label}
            </NavLink>
          ))}
          <NavLink to="/settings" aria-label="Settings" className={(state) => cn(linkClass(state), '-mr-2 ml-auto')}>
            <Settings className="size-5" />
          </NavLink>
        </nav>
      </div>
    </header>
  )
}
