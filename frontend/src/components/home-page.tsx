import type { UserPublic } from '@/api'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'

/** The address of the backend that signs the person out. It accepts only POST. */
const SIGN_OUT_URL = '/api/auth/google/logout'

/** The first page for a person who is signed in. */
export function HomePage({ user }: { user: UserPublic }) {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-2 p-6 text-center">
      <Logo className="mb-6 text-2xl" />
      {/* Google does not always send a name. Each user has an email. */}
      <h1 className="font-heading text-4xl font-semibold tracking-tight">
        Welcome, {user.name ?? user.email}
      </h1>
      <p className="text-muted-foreground">Stillwater, a personal finance manager.</p>
      {/* The backend answers with a redirect to the start page, so the browser must send the
          request. The page loads again, and the app then shows the sign-in screen. */}
      <form method="post" action={SIGN_OUT_URL} className="mt-4">
        <Button type="submit" variant="outline">
          Sign out
        </Button>
      </form>
    </main>
  )
}
