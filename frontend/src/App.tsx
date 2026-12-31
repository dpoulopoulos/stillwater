import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { HomePage } from '@/components/home-page'
import { SignInScreen } from '@/components/sign-in-screen'
import { failureText } from '@/lib/api-error'

/** A screen with one message in its center. */
function Message({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-2 p-6 text-center">
      {children}
    </main>
  )
}

function App() {
  // The session cookie tells the backend who the person is, so a reload of the page
  // keeps the person signed in.
  const { data: user, error, isPending } = useQuery(usersMeOptions())

  if (isPending) {
    return (
      <Message>
        <p role="status" className="text-muted-foreground">
          Loading…
        </p>
      </Message>
    )
  }
  if (error) {
    // Nobody is signed in. This is not a failure.
    if (error.status === 401) return <SignInScreen />
    return (
      <Message>
        <p role="alert" className="text-destructive">
          {failureText(error)}
        </p>
      </Message>
    )
  }
  return <HomePage user={user} />
}

export default App
