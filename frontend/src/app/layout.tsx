import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LedgerGuard — Contract & Invoice Risk Screening (Demo)",
  description:
    "Contract and invoice risk-screening prototype for Indian MSMEs. Demo workspace.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
