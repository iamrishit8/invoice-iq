import type { Metadata } from "next";

import { AccessGate } from "@/components/access-gate";

import "./globals.css";

export const metadata: Metadata = {
  title: "InvoiceIQ",
  description: "Upload GST invoices and ask questions about your purchases.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="antialiased">
        <AccessGate>{children}</AccessGate>
      </body>
    </html>
  );
}
