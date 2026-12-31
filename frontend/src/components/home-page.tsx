import type { UserPublic } from '@/api'
import { AccountList } from '@/components/account-list'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'

/** The address of the backend that signs the person out. It accepts only POST. */
const SIGN_OUT_URL = '/api/auth/google/logout'

/** The first page for a person who is signed in. */
export function HomePage({ user }: { user: UserPublic }) {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="border-b bg-card">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-4 px-6 py-3">
          <Logo className="text-xl" />
          {/* The backend answers with a redirect to the start page, so the browser must send the
              request. The page loads again, and the app then shows the sign-in screen. */}
          <form method="post" action={SIGN_OUT_URL}>
            <Button type="submit" variant="outline" size="sm">
              Sign out
            </Button>
          </form>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-6 py-10">
        <div className="flex flex-col gap-1">
          {/* Google does not always send a name. Each user has an email. */}
          <h1 className="font-heading text-3xl font-semibold tracking-tight text-balance">
            Welcome, {user.name ?? user.email}
          </h1>
          <p className="text-muted-foreground">Stillwater, a personal finance manager.</p>
        </div>
        <AccountList user={user} />
      </main>
    </div>
  )
}
