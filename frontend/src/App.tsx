import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { usersMeOptions } from '@/api/@tanstack/react-query.gen'
import { HomePage } from '@/components/home-page'
import { SignInScreen } from '@/components/sign-in-screen'
import type { ApiError } from '@/lib/api-error'

/** A screen with one message in its center. */
function Message({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-2 p-6 text-center">
      {children}
    </main>
  )
}

/** Make the text for a request for the user that failed. */
function failureText(error: ApiError): string {
  // No answer came, or the backend failed. The message of such an error is not for a person.
  if (error.status === undefined || error.status >= 500) {
    return 'The server does not answer. Load the page again in a moment.'
  }
  // The backend refused the person, and its message tells the reason.
  return error.message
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
