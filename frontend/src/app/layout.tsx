import type { Metadata } from "next";

import { Nav } from "@/components/nav";
import { OwnerAccess } from "@/components/owner-access";
import { WakingUp } from "@/components/waking-up";

import "./globals.css";

export const metadata: Metadata = {
  title: "InvoiceIQ",
  description: "Upload GST invoices and ask questions about your purchases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="antialiased">
        <WakingUp />
        <Nav />
        <main className="mx-auto w-full max-w-4xl px-4 py-6">{children}</main>
        <footer className="mx-auto w-full max-w-4xl px-4 py-6 text-xs text-gray-500">
          <OwnerAccess />
        </footer>
      </body>
    </html>
  );
}
