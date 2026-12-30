"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/invoices", label: "Invoices" },
  { href: "/chat", label: "Chat" },
  { href: "/calls", label: "Calls" },
];

export function Nav() {
  const pathname = usePathname();

  return (
    <header className="border-b border-line">
      {/* Two rows on a phone, one from the small breakpoint up. */}
      <nav aria-label="Main" className="frame flex flex-wrap items-stretch text-sm font-semibold">
        <Link href="/" className="flex h-12 items-center gap-2.5 border-r border-line px-4 text-base">
          <Logo />
          <span>
            Invoice<span className="text-coral">IQ</span>
          </span>
        </Link>
        <div className="order-last grid w-full grid-cols-3 border-t border-line sm:order-none sm:ml-auto sm:flex sm:w-auto sm:border-t-0">
          {LINKS.map(({ href, label }) => {
            const active = pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`relative flex h-11 items-center justify-center border-line not-first:border-l hover:bg-raised sm:h-12 sm:px-7 sm:first:border-l ${
                  active ? "bg-raised text-paper" : "text-muted"
                }`}
              >
                {label}
                {active && <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 bg-coral" />}
              </Link>
            );
          })}
        </div>
        <Link
          href="/upload"
          aria-current={pathname === "/upload" ? "page" : undefined}
          className="ml-auto flex h-12 items-center gap-5 bg-paper px-5 text-ink hover:bg-coral sm:ml-0"
        >
          Upload <span aria-hidden>›</span>
        </Link>
      </nav>
    </header>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 24 24" className="size-5" aria-hidden>
      <path d="M12 2 21 7 12 12 3 7Z" fill="var(--color-coral)" />
      <path d="M3 12l9 5 9-5M3 17l9 5 9-5" fill="none" stroke="currentColor" strokeWidth="1.8" />
    </svg>
  );
}
