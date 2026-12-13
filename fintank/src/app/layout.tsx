import type { Metadata } from 'next'
import './globals.css'
import { AppProviders } from '@/components/app-providers'
import { AppLayout } from '@/components/app-layout'
import { WALLET_NOISE_FILTER_SCRIPT } from '@/lib/wallet-noise-filter'
import React from 'react'

// The App Router serves only the wallet pages (/account, /dashboard) and the
// not-found page for unmatched URLs; none of them belong in search.
export const metadata: Metadata = {
  title: 'Fintank',
  description: 'Stock and market research for investors in the US and Canada.',
  robots: { index: false, follow: true },
}

const links: { label: string; path: string }[] = [
  // More links...
  { label: 'Home', path: '/' },
  { label: 'Account', path: '/account' },
]

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Must run before Next's client bundle installs its error handlers. */}
        <script dangerouslySetInnerHTML={{ __html: WALLET_NOISE_FILTER_SCRIPT }} />
      </head>
      <body className={`antialiased`}>
        <AppProviders>
          <AppLayout links={links}>{children}</AppLayout>
        </AppProviders>
      </body>
    </html>
  )
}
// Patch BigInt so we can log it using JSON.stringify without any errors
declare global {
  interface BigInt {
    toJSON(): string
  }
}

BigInt.prototype.toJSON = function () {
  return this.toString()
}
