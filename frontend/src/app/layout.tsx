import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PayParakh — Parakho, phir pay karo (Demo)",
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
