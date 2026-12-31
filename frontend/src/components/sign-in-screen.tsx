import { Button } from '@/components/ui/button'

/** The address of the backend that starts the sign-in. The backend sends the browser to Google. */
const SIGN_IN_URL = '/api/auth/google/login'

/** The screen for a person who is not signed in. */
export function SignInScreen() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-2 p-6 text-center">
      <h1 className="font-heading text-4xl font-semibold tracking-tight">Stillwater</h1>
      <p className="text-muted-foreground">A personal finance manager.</p>
      {/* The browser must go to this address, so this is a link that looks like a button. */}
      <Button asChild size="lg" className="mt-4">
        <a href={SIGN_IN_URL}>Sign in with Google</a>
      </Button>
    </main>
  )
}
