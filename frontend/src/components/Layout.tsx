import {
  Building2,
  ChartNoAxesColumn,
  ClipboardCheck,
  FileUp,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  X,
} from 'lucide-react'
import { Dialog } from 'radix-ui'
import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useMeta, useSession, useSignOut } from '@/api/hooks'
import { useNavigatingDialog } from '@/lib/focus'
import { formatMoment } from '@/lib/format'
import { ApplicationSheet } from './ApplicationSheet'
import { Button, buttonClass } from './ui'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/verification', label: 'Verification', icon: ClipboardCheck },
  { to: '/drives', label: 'Drives', icon: Building2 },
  { to: '/imports', label: 'Imports', icon: FileUp },
  { to: '/reports', label: 'Reports', icon: ChartNoAxesColumn },
]

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2.5 leading-tight font-bold">
      <img src="/favicon.svg" alt="" className="size-8" />
      <span>
        Campus Placement
        <br />
        Operations
      </span>
    </Link>
  )
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <ul className="space-y-1">
      {NAV.map(({ to, label, icon: Icon }) => (
        <li key={to}>
          <NavLink
            to={to}
            end={to === '/'}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex min-h-10 items-center gap-3 rounded-md px-3 text-sm font-semibold ${
                isActive ? 'bg-accent-wash text-accent-deep' : 'text-ink-soft hover:bg-well hover:text-ink'
              }`
            }
          >
            <Icon aria-hidden className="size-[1.15rem]" />
            {label}
          </NavLink>
        </li>
      ))}
    </ul>
  )
}

function Account() {
  const { user } = useSession()
  const signOut = useSignOut()
  if (!user) {
    return (
      <div className="text-sm">
        <p className="text-ink-soft mb-2">You are viewing the public demo. It is read-only.</p>
        <Link to="/sign-in" className={buttonClass('quiet', '-ml-4')}>
          <LogIn aria-hidden className="size-4" /> Staff sign-in
        </Link>
      </div>
    )
  }
  return (
    <div className="text-sm">
      <p className="font-semibold">{user.display_name}</p>
      <p className="text-ink-soft mb-2 capitalize">{user.role}</p>
      <Button variant="quiet" className="-ml-4" onClick={() => signOut.mutate()}>
        <LogOut aria-hidden className="size-4" /> Sign out
      </Button>
    </div>
  )
}

function SyntheticLabel() {
  const { data } = useMeta()
  return (
    <p className="text-ink-soft text-sm">
      <strong className="bg-amber-wash text-amber-ink mr-2 inline-block rounded px-1.5 py-0.5 text-xs font-bold">
        Synthetic demo
      </strong>
      {data && (
        <span>
          {data.clock_mode === 'demo' ? 'Demo date ' : 'As of '}
          <time dateTime={data.as_of}>{formatMoment(data.as_of)}</time> IST
        </span>
      )}
    </p>
  )
}

function MobileNav() {
  const [open, setOpen] = useState(false)
  const { markNavigated, onCloseAutoFocus } = useNavigatingDialog()
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger className={buttonClass('secondary', 'lg:hidden')}>
        <Menu aria-hidden className="size-4" /> Menu
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="bg-ink/40 animate-fade fixed inset-0 z-40" />
        <Dialog.Content
          aria-describedby={undefined}
          onCloseAutoFocus={onCloseAutoFocus}
          className="bg-paper animate-sheet fixed inset-y-0 right-0 z-50 flex w-72 max-w-[85vw] flex-col gap-6 overflow-y-auto p-5 shadow-xl"
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="font-bold">Menu</Dialog.Title>
            <Dialog.Close className={buttonClass('quiet', '-mr-3 px-3')} aria-label="Close menu">
              <X aria-hidden className="size-5" />
            </Dialog.Close>
          </div>
          <nav aria-label="Main">
            <NavLinks
              onNavigate={() => {
                markNavigated()
                setOpen(false)
              }}
            />
          </nav>
          <div className="border-rule mt-auto border-t pt-4">
            <Account />
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

export function Layout() {
  const { pathname } = useLocation()
  const main = useRef<HTMLElement>(null)
  const previous = useRef(pathname)
  useEffect(() => {
    if (previous.current === pathname) return
    previous.current = pathname
    window.scrollTo(0, 0)
    // Move screen reader and keyboard users to the new page's heading.
    main.current?.querySelector('h1')?.focus({ preventScroll: true })
  }, [pathname])

  return (
    <div className="lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="bg-ink sr-only rounded-md px-4 py-2 text-white focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50"
      >
        Skip to content
      </a>
      <div className="border-rule sticky top-0 hidden h-dvh flex-col gap-8 overflow-y-auto p-5 lg:flex">
        <Brand />
        <nav aria-label="Main">
          <NavLinks />
        </nav>
        <div className="border-rule mt-auto border-t pt-4">
          <Account />
        </div>
      </div>
      <div className="border-rule flex min-h-dvh min-w-0 flex-col lg:border-l">
        <div className="bg-paper border-rule sticky top-0 z-30 flex items-center justify-between border-b px-4 py-2.5 sm:px-6 lg:hidden">
          <Brand />
          <MobileNav />
        </div>
        <main
          id="main"
          ref={main}
          tabIndex={-1}
          className="mx-auto w-full max-w-[82rem] flex-1 px-4 py-6 outline-none sm:px-6 lg:px-10 lg:py-8"
        >
          <div className="mb-4">
            <SyntheticLabel />
          </div>
          <Outlet />
        </main>
        <footer className="text-ink-soft mx-auto w-full max-w-[82rem] px-4 pt-4 pb-8 text-xs sm:px-6 lg:px-10">
          Independent portfolio project by Kunal Kapoor. Every student, employer, drive and
          application is fictional. Not affiliated with any institute. <a className="link" href="/api/docs">API reference</a>
        </footer>
      </div>
      <ApplicationSheet />
    </div>
  )
}
