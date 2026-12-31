import type { ComponentProps } from 'react'
import { cn } from 'cn'

/** The mark of the brand: a circle that is half full of calm water. It has the color of the text. */
export function LogoMark({ className, ...props }: ComponentProps<'svg'>) {
  return (
    <svg
      viewBox="0 0 48 48"
      aria-hidden="true"
      className={cn('size-[1em] shrink-0', className)}
      {...props}
    >
      <circle cx="24" cy="24" r="20" fill="none" stroke="currentColor" strokeWidth="3" />
      <path d="M4 24a20 20 0 0 0 40 0z" fill="currentColor" />
    </svg>
  )
}

/** The mark and the name of the app. The size of the text sets the size of the mark. */
export function Logo({ className, ...props }: ComponentProps<'span'>) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-[0.3em] font-heading font-semibold tracking-tight',
        className,
      )}
      {...props}
    >
      <LogoMark className="text-primary" />
      {/* The brand writes its name in small letters. A screen reader gets the usual name. */}
      <span className="lowercase">Stillwater</span>
    </span>
  )
}
