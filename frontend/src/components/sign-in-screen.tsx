import { ChartPie, Target, UserPlus, Users, Wallet, type LucideIcon } from 'lucide-react'

import { Logo, LogoMark } from '@/components/logo'
import { Button } from '@/components/ui/button'

/** The address of the backend that starts the sign-in. The backend sends the browser to Google. */
const SIGN_IN_URL = '/api/auth/google/login'

/** The things that the app does for a person. Each one has an icon, a title, and one sentence. */
const FEATURES: { icon: LucideIcon; title: string; text: string }[] = [
  {
    icon: Wallet,
    title: 'All your accounts',
    text: 'Cash, current, savings, and credit cards. Each account keeps its own currency.',
  },
  {
    icon: Users,
    title: 'Share what you choose',
    text: 'Own an account together with another person, or give an expense to a household.',
  },
  {
    icon: Target,
    title: 'Budgets and goals',
    text: 'Set a limit for each category each month, and save for a target.',
  },
  {
    icon: ChartPie,
    title: 'The month on one page',
    text: 'See where the money came from, and where it went.',
  },
]

/** The screen for a person who is not signed in. */
export function SignInScreen() {
  return (
    <main className="flex min-h-svh items-center justify-center p-6 py-12">
      {/* One card holds all: the facts about the app on one side, and the sign-in on the other. */}
      <section
        aria-labelledby="sign-in-title"
        className="grid w-full max-w-5xl overflow-hidden rounded-2xl border bg-card text-card-foreground shadow-sm lg:grid-cols-[minmax(0,1fr)_22rem]"
      >
        <div className="flex flex-col gap-8 p-8 sm:p-10">
          <div className="flex flex-col gap-4">
            <h1 className="text-2xl">
              <Logo />
            </h1>
            <p className="font-heading text-4xl font-semibold tracking-tight text-balance">
              Calm, clear money.
            </p>
            <p className="max-w-prose text-muted-foreground">
              Stillwater is a personal finance manager. It shows you what you have, what you spend,
              and what you save.
            </p>
          </div>
          <ul className="grid gap-6 sm:grid-cols-2">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-3">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-primary">
                  <Icon aria-hidden="true" className="size-5" />
                </span>
                <div className="flex flex-col gap-1">
                  <h2 className="font-medium">{title}</h2>
                  <p className="text-sm text-muted-foreground">{text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        {/* The side with the sign-in has the primary color, so the eye goes to it first. */}
        <div className="relative flex flex-col justify-between gap-10 overflow-hidden bg-primary p-8 text-primary-foreground sm:p-10">
          {/* A large mark in the corner, as a decoration. */}
          <LogoMark className="pointer-events-none absolute -right-16 -bottom-20 size-72 opacity-10" />
          <div className="relative flex flex-col gap-3">
            <h2 id="sign-in-title" className="font-heading text-2xl font-semibold tracking-tight">
              Sign in to Stillwater
            </h2>
            {/* The browser must go to this address, so this is a link that looks like a button. */}
            <Button
              asChild
              className="mt-3 h-11 w-full bg-card text-[0.9375rem] text-card-foreground hover:bg-card/90"
            >
              <a href={SIGN_IN_URL}>Continue with Google</a>
            </Button>
          </div>
          <p className="relative flex items-start gap-3 border-t border-primary-foreground/20 pt-6 text-sm text-primary-foreground/85">
            <UserPlus aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            Your first sign-in makes your account.
          </p>
        </div>
      </section>
    </main>
  )
}
