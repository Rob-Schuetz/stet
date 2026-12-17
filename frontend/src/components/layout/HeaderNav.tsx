import { Link } from 'react-router-dom'
import { SettingsMenu } from './SettingsMenu'

export function HeaderNav() {
  return (
    <header className="sticky top-0 z-30 border-b border-gray-200 bg-white pt-[env(safe-area-inset-top)]">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link to="/words" className="font-word text-2xl leading-none font-semibold text-blue-600">
          <span className="stet-mark">stet</span>
        </Link>
        <SettingsMenu />
      </div>
    </header>
  )
}
