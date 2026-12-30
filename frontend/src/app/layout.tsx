import type { Metadata } from "next";
import { Instrument_Sans, Martian_Mono } from "next/font/google";

import { Nav } from "@/components/nav";
import { OwnerAccess } from "@/components/owner-access";
import { WakingUp } from "@/components/waking-up";

import "./globals.css";

// next/font downloads these at build time and serves them from our own domain.
const sans = Instrument_Sans({ subsets: ["latin"], variable: "--font-instrument" });
const mono = Martian_Mono({ subsets: ["latin"], variable: "--font-martian" });

export const metadata: Metadata = {
  title: "InvoiceIQ",
  description: "Upload GST invoices and ask questions about your purchases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="flex min-h-screen flex-col font-sans antialiased">
        <WakingUp />
        <Nav />
        <div className="frame flex grow flex-col">
          <main className="flex grow flex-col">{children}</main>
          <footer className="band flex flex-col gap-4 border-t border-line text-sm text-muted sm:flex-row sm:items-start sm:justify-between">
            <p className="label">InvoiceIQ / a portfolio project</p>
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <a
                href="https://github.com/iamrishit8/invoice-iq"
                className="underline underline-offset-4 hover:text-coral"
              >
                Source code
              </a>
              <OwnerAccess />
            </div>
          </footer>
        </div>
      </body>
    </html>
  );
}
