import { ArrowRight, Compass, X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { Meta } from '@/api/client'
import { useNavigatingDialog } from '@/lib/focus'
import { buttonClass } from './ui'

export function DemoGuide({ meta }: { meta: Meta }) {
  const [open, setOpen] = useState(false)
  const { markNavigated, onCloseAutoFocus } = useNavigatingDialog()
  const { overdue_application_id: overdue, upcoming_drive: drive } = meta.highlights
  const stops = [
    overdue && {
      to: `/verification?view=overdue&application=${overdue}`,
      title: 'An overdue review',
      text: 'See a record that has waited more than two business days, and its full history.',
    },
    drive && {
      to: `/drives/${drive}`,
      title: 'A busy upcoming drive',
      text: `${drive} has the most applications still to process. See where each one stands.`,
    },
    {
      to: '/reports#funnel',
      title: 'The application funnel',
      text: 'Follow one cohort from submission to offer, then export the numbers.',
    },
  ].filter((stop) => !!stop)

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger className={buttonClass('primary', 'max-sm:w-full')}>
        <Compass aria-hidden className="size-4" /> Explore the demo
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="bg-ink/40 animate-fade fixed inset-0 z-40" />
        <Dialog.Content onCloseAutoFocus={onCloseAutoFocus} className="bg-paper animate-fade fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[34rem] max-w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg p-6 shadow-xl">
          <div className="flex items-start justify-between gap-4">
            <Dialog.Title className="text-xl font-bold">Three things to look at</Dialog.Title>
            <Dialog.Close className={buttonClass('quiet', '-mt-1 -mr-3 px-3')} aria-label="Close">
              <X aria-hidden className="size-5" />
            </Dialog.Close>
          </div>
          <Dialog.Description className="text-ink-soft mb-4">
            No account needed. Nothing you do here changes the data.
          </Dialog.Description>
          <ul className="sheet divide-rule divide-y">
            {stops.map((stop) => (
              <li key={stop.to}>
                <Link
                  to={stop.to}
                  onClick={() => {
                    markNavigated()
                    setOpen(false)
                  }}
                  className="hover:bg-well group flex items-center justify-between gap-4 px-4 py-3.5"
                >
                  <span>
                    <span className="block font-semibold">{stop.title}</span>
                    <span className="text-ink-soft block text-sm">{stop.text}</span>
                  </span>
                  <ArrowRight aria-hidden className="text-accent size-5 shrink-0" />
                </Link>
              </li>
            ))}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
