import type { CurrentUser } from '../lib/types'

interface AppHeaderProps {
  currentView: 'welcome' | 'processing' | 'review' | 'history'
  disabled: boolean
  user: CurrentUser
  onNewReview: () => void
  onHistory: () => void
  onSignOut: () => void
}

export function AppHeader({
  currentView,
  disabled,
  user,
  onNewReview,
  onHistory,
  onSignOut,
}: AppHeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-white/70 bg-canvas/90 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[96rem] items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
        <button
          type="button"
          disabled={disabled}
          onClick={onNewReview}
          className="flex items-center gap-3 rounded-xl text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-forest-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-forest-900 text-sm font-bold text-white shadow-md shadow-forest-900/20">
            NF
          </span>
          <span className="hidden sm:block">
            <span className="block text-sm font-semibold text-stone-950">Northstar Facilities B.V.</span>
            <span className="block text-xs text-stone-500">Finance operations</span>
          </span>
        </button>

        <nav aria-label="Application" className="flex items-center gap-2">
          <HeaderAction
            active={currentView === 'welcome'}
            disabled={disabled}
            onClick={onNewReview}
          >
            New review
          </HeaderAction>
          <HeaderAction
            active={currentView === 'history'}
            disabled={disabled}
            onClick={onHistory}
          >
            History
          </HeaderAction>
          <span className="hidden max-w-56 text-right md:block">
            <span className="block truncate text-sm font-semibold text-stone-900">
              {user.displayName}
            </span>
            <span className="block truncate text-xs text-stone-500">{user.email}</span>
          </span>
          <button
            type="button"
            disabled={disabled}
            onClick={onSignOut}
            className="rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-sm font-semibold text-stone-700 transition hover:border-stone-300 hover:text-stone-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forest-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Sign out
          </button>
        </nav>
      </div>
    </header>
  )
}

function HeaderAction({
  active,
  children,
  disabled,
  onClick,
}: {
  active: boolean
  children: string
  disabled: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      aria-current={active ? 'page' : undefined}
      onClick={onClick}
      className={`rounded-xl px-4 py-2.5 text-sm font-semibold transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-forest-700 disabled:cursor-not-allowed disabled:opacity-50 ${
        active
          ? 'bg-forest-900 text-white shadow-sm'
          : 'text-stone-600 hover:bg-white hover:text-stone-950'
      }`}
    >
      {children}
    </button>
  )
}
