import { type FormEvent, useRef, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useSession, useSignIn } from '@/api/hooks'
import { Alert, Button, PageHeader } from '@/components/ui'

export function SignInPage() {
  const { user } = useSession()
  const signIn = useSignIn()
  const navigate = useNavigate()
  const form = useRef<HTMLFormElement>(null)
  const [problems, setProblems] = useState<Record<string, string>>({})

  if (user && !signIn.isPending) return <Navigate to="/" replace />

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const username = String(data.get('username') ?? '').trim()
    const password = String(data.get('password') ?? '')
    const found: Record<string, string> = {}
    if (!username) found.username = 'Enter your username.'
    if (!password) found.password = 'Enter your password.'
    setProblems(found)
    const first = Object.keys(found)[0]
    if (first) {
      form.current?.querySelector<HTMLInputElement>(`[name=${first}]`)?.focus()
      return
    }
    signIn.mutate(
      { username, password },
      { onSuccess: (session) => void navigate(session.user?.role === 'reviewer' ? '/verification' : '/') },
    )
  }

  return (
    <div className="max-w-md">
      <PageHeader title="Staff sign-in">
        For coordinators and reviewers. You do not need an account to{' '}
        <Link className="link" to="/">
          explore the demo
        </Link>
        .
      </PageHeader>
      <form ref={form} onSubmit={submit} noValidate className="sheet space-y-4 p-5">
        {signIn.error && <Alert title={signIn.error.message} />}
        {(['username', 'password'] as const).map((name) => (
          <div key={name}>
            <label htmlFor={name} className="mb-1 block text-sm font-semibold capitalize">
              {name}
            </label>
            <input
              id={name}
              name={name}
              type={name === 'password' ? 'password' : 'text'}
              autoComplete={name === 'password' ? 'current-password' : 'username'}
              autoCapitalize="none"
              className="control w-full"
              aria-invalid={!!problems[name]}
              aria-describedby={problems[name] ? `${name}-error` : undefined}
            />
            {problems[name] && (
              <p id={`${name}-error`} className="text-red-ink mt-1 text-sm font-medium">
                {problems[name]}
              </p>
            )}
          </div>
        ))}
        <Button type="submit" variant="primary" className="w-full" disabled={signIn.isPending}>
          {signIn.isPending ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
    </div>
  )
}
