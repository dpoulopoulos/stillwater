import type { UserPublic } from '@/api'

/** The first page for a person who is signed in. */
export function HomePage({ user }: { user: UserPublic }) {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-2 p-6 text-center">
      {/* Google does not always send a name. Each user has an email. */}
      <h1 className="font-heading text-4xl font-semibold tracking-tight">
        Welcome, {user.name ?? user.email}
      </h1>
      <p className="text-muted-foreground">Stillwater, a personal finance manager.</p>
    </main>
  )
}
