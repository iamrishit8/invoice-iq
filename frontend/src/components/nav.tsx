"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { accessCode } from "@/lib/access-code";

const LINKS = [
  { href: "/", label: "Upload" },
  { href: "/invoices", label: "Invoices" },
  { href: "/chat", label: "Chat" },
  { href: "/calls", label: "Calls" },
];

export function Nav() {
  const pathname = usePathname();

  return (
    <header className="border-b border-gray-500/30">
      <nav className="mx-auto flex max-w-4xl items-center gap-4 px-4 py-3 text-sm">
        <span className="font-semibold">InvoiceIQ</span>
        {LINKS.map(({ href, label }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link key={href} href={href} className={active ? "font-medium underline" : ""}>
              {label}
            </Link>
          );
        })}
        <button className="ml-auto cursor-pointer" onClick={() => accessCode.set(null)}>
          Sign out
        </button>
      </nav>
    </header>
  );
}
