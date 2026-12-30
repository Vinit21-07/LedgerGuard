"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import Logo from "@/components/Logo";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileSearch,
  FileSpreadsheet,
  FileText,
  Lock,
  Upload,
} from "lucide-react";
import HeroFallbackIllustration from "@/components/landing/HeroFallbackIllustration";

const HeroScene3D = dynamic(
  () => import("@/components/landing/HeroScene3D"),
  {
    ssr: false,
    loading: () => <HeroFallbackIllustration />,
  }
);

const reveal = {
  initial: { opacity: 0, y: 18 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, amount: 0.2 },
  transition: { duration: 0.45, ease: "easeOut" as const },
};

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-[#0B1026] text-white">
      {/* Sticky Header */}
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#0B1026]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link href="/" className="inline-flex items-center">
            <Logo variant="dark" subtitle="Parakho, phir pay karo" />
          </Link>

          <nav className="hidden items-center gap-6 text-xs font-medium text-slate-300 md:flex">
            <a href="#how-it-works" className="hover:text-white">
              How it works
            </a>
            <a href="#features" className="hover:text-white">
              Preview
            </a>
            <a href="#security" className="hover:text-white">
              Security
            </a>
            <a href="#limitations" className="hover:text-white">
              Limitations
            </a>
          </nav>

          <Link
            href="/app"
            style={{
              background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
            }}
            className="rounded-md px-4 py-1.5 text-xs font-semibold text-white shadow-sm hover:opacity-95"
          >
            Sign in
          </Link>
        </div>
      </header>

      <main>
        {/* Dark Navy Hero with Floating 3D Scene */}
        <section className="relative overflow-hidden border-b border-white/10 bg-[#0B1026]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-24 left-1/4 h-80 w-80 rounded-full bg-[#2F6BFF]/20 blur-3xl"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute top-20 right-1/4 h-80 w-80 rounded-full bg-[#7C4DFF]/20 blur-3xl"
          />
          <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-4 sm:px-6 py-14 lg:grid-cols-12">
            <div className="space-y-5 lg:col-span-6">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3.5 py-1 text-[11px] font-medium text-[#22D3EE]">
                Private MSME prototype · Demo workspace included
              </span>
              <h1 className="text-4xl font-bold leading-tight tracking-tight text-white sm:text-5xl">
                Catch billing mistakes{" "}
                <span className="bg-gradient-to-r from-[#22D3EE] via-[#60A5FA] to-[#A78BFA] bg-clip-text text-transparent">
                  before you pay a vendor.
                </span>
              </h1>
              <p className="text-sm leading-relaxed text-slate-300">
                Built for Indian MSME owners and accounts teams. Upload purchase orders,
                invoices, and vendor contracts to spot overcharges, tax errors, duplicate
                bills, and risky clauses with exact page quotes before approving payment.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  href="/app?demo=1"
                  style={{
                    background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-900/30 hover:opacity-95"
                >
                  <span>Try demo</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/app"
                  className="rounded-md border border-white/25 bg-white/5 px-5 py-2.5 text-sm font-semibold text-white hover:bg-white/10"
                >
                  Sign in
                </Link>
              </div>
              <p className="text-[11px] text-slate-400">
                Not a government service. Screening output is not legal or tax advice.
              </p>
            </div>

            <div className="lg:col-span-6">
              <HeroScene3D />
            </div>
          </div>
        </section>

        {/* Product preview on a 3D-tilted monitor */}
        <section id="features" className="border-b border-slate-200 bg-[#f5f7fc] py-16 text-[#0B1026]">
          <div className="mx-auto max-w-6xl px-4 sm:px-6 space-y-10">
            <motion.div {...reveal} className="mx-auto max-w-2xl text-center">
              <span className="inline-block rounded-full border border-blue-200 bg-blue-50 px-3.5 py-1 text-[11px] font-semibold text-[#2F6BFF]">
                Live workspace preview
              </span>
              <h2 className="mt-3 text-2xl font-bold text-[#0B1026] sm:text-3xl">
                Built for calm, accurate financial review
              </h2>
              <p className="mt-2 text-sm text-slate-600">
                Mirrors the actual Invoice Audit and Contract Review views inside{" "}
                <code className="font-mono text-xs">/app</code> using clearly labelled synthetic demo data.
              </p>
            </motion.div>

            {/* 3D-tilted monitor frame */}
            <motion.div
              {...reveal}
              className="mx-auto max-w-4xl lg-tilt-card"
            >
              <div className="overflow-hidden rounded-2xl border-[6px] border-[#0B1026] bg-white shadow-2xl shadow-blue-900/20">
                {/* Browser chrome bar */}
                <div className="flex items-center justify-between bg-[#0B1026] px-4 py-2 text-[11px] text-slate-300">
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full bg-[#EC4899]" />
                    <span className="h-2.5 w-2.5 rounded-full bg-[#7C4DFF]" />
                    <span className="h-2.5 w-2.5 rounded-full bg-[#22D3EE]" />
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">
                    PayParakh /app — Synthetic Demo Preview
                  </span>
                  <span className="rounded bg-[#2F6BFF]/30 px-2 py-0.5 text-[10px] font-semibold text-[#22D3EE]">
                    SYNTHETIC
                  </span>
                </div>

                <div className="grid gap-4 p-5 md:grid-cols-2">
                  {/* Invoice audit table preview (reconciled totals) */}
                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-2.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-[#0B1026]">
                      Invoice vs PO Comparison (₹)
                    </div>
                    <table className="w-full text-left text-[10.5px] border border-slate-200">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-2 py-1">Item</th>
                          <th className="px-1.5 py-1 text-right">Qty</th>
                          <th className="px-1.5 py-1 text-right">PO Total</th>
                          <th className="px-1.5 py-1 text-right">Inv Total</th>
                          <th className="px-1.5 py-1 text-right">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        <tr>
                          <td className="px-2 py-1 font-medium">Laptop stand</td>
                          <td className="px-1.5 py-1 text-right font-mono">10</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹12,000.00</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹12,000.00</td>
                          <td className="px-1.5 py-1 text-right font-semibold text-emerald-700">Match</td>
                        </tr>
                        <tr className="bg-red-50/70">
                          <td className="px-2 py-1 font-medium">USB-C dock</td>
                          <td className="px-1.5 py-1 text-right font-mono">5</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹17,500.00</td>
                          <td className="px-1.5 py-1 text-right font-mono font-semibold text-red-700">₹19,000.00</td>
                          <td className="px-1.5 py-1 text-right font-semibold text-red-700">Mismatch</td>
                        </tr>
                      </tbody>
                      <tfoot className="border-t border-slate-200 bg-slate-50 text-[10px]">
                        <tr>
                          <td colSpan={2} className="px-2 py-1 text-slate-600">Subtotal</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹29,500.00</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹31,000.00</td>
                          <td className="px-1.5 py-1" />
                        </tr>
                        <tr>
                          <td colSpan={2} className="px-2 py-1 text-slate-600">GST (18%)</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹5,310.00</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹5,580.00</td>
                          <td className="px-1.5 py-1" />
                        </tr>
                        <tr className="font-semibold text-[#0B1026]">
                          <td colSpan={2} className="px-2 py-1">Calculated Total</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹34,810.00</td>
                          <td className="px-1.5 py-1 text-right font-mono">₹36,580.00</td>
                          <td className="px-1.5 py-1" />
                        </tr>
                      </tfoot>
                    </table>
                    <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-[10.5px] text-red-900">
                      <strong>CRITICAL:</strong> Printed ₹36,850.00 vs calculated ₹36,580.00 (+₹270.00)
                    </div>
                  </div>

                  {/* Contract review preview */}
                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-2.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-[#0B1026]">
                      Contract Quote Highlighting
                    </div>
                    <div className="rounded border border-slate-200 bg-slate-50 p-2.5 font-mono text-[10px] leading-relaxed text-slate-700">
                      …shall{" "}
                      <mark className="rounded bg-amber-200 px-0.5 text-slate-950">
                        automatically renew for successive 12-month renewal terms
                      </mark>{" "}
                      unless written notice is provided…
                    </div>
                    <div className="rounded border border-orange-200 bg-orange-50 px-2.5 py-1.5 text-[11px] text-orange-900">
                      <strong>HIGH · RENEWAL:</strong> Auto-renewal clause (review required) · Ref: CL-REN-01
                    </div>
                  </div>
                </div>
              </div>
              {/* Monitor stand */}
              <div className="mx-auto h-4 w-28 rounded-b-md bg-[#0B1026]" />
              <div className="mx-auto h-1.5 w-48 rounded-full bg-slate-300" />
            </motion.div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="border-b border-slate-200 bg-white py-14 text-[#0B1026]">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <motion.div {...reveal} className="mb-8 max-w-xl">
              <h2 className="text-2xl font-bold text-[#0B1026]">How it works</h2>
              <p className="mt-1 text-sm text-slate-600">
                Every calculation runs deterministically in code. Models never calculate or approve totals.
              </p>
            </motion.div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {[
                {
                  step: "01",
                  icon: Upload,
                  color: "#2F6BFF",
                  title: "Upload documents",
                  desc: "PDF, JPG, PNG, WEBP, or DOCX up to 4 MB in production (20-page PDF limit). Large photos compress in your browser.",
                },
                {
                  step: "02",
                  icon: FileSearch,
                  color: "#7C4DFF",
                  title: "Extract & confirm",
                  desc: "Built-in reading runs first; if a photo or layout needs AI assistance, highlighted fields ask for your confirmation.",
                },
                {
                  step: "03",
                  icon: FileSpreadsheet,
                  color: "#22D3EE",
                  title: "Check every rupee",
                  desc: "Exact code calculations flag line-total, tax, grand-total, duplicate, GSTIN format, and PO mismatch issues.",
                },
                {
                  step: "04",
                  icon: FileText,
                  color: "#EC4899",
                  title: "Review & export",
                  desc: "Highlight exact contract quotes, draft template vendor emails, track price changes, and download PDF reports.",
                },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <motion.div
                    key={item.step}
                    {...reveal}
                    className="lg-tilt-card rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className="font-mono text-xs font-bold"
                        style={{ color: item.color }}
                      >
                        {item.step}
                      </span>
                      <span
                        className="flex h-7 w-7 items-center justify-center rounded-lg text-white"
                        style={{ backgroundColor: item.color }}
                      >
                        <Icon className="h-3.5 w-3.5" />
                      </span>
                    </div>
                    <h3 className="text-sm font-semibold text-[#0B1026]">
                      {item.title}
                    </h3>
                    <p className="text-xs leading-relaxed text-slate-600">
                      {item.desc}
                    </p>
                  </motion.div>
                );
              })}
            </div>
          </div>
        </section>

        {/* Security */}
        <section id="security" className="border-b border-white/10 bg-[#0B1026] py-14 text-white">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <motion.div {...reveal} className="mb-8 flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#2F6BFF] text-white">
                <Lock className="h-4 w-4" />
              </span>
              <h2 className="text-2xl font-bold">Security &amp; integrity</h2>
            </motion.div>

            <div className="grid gap-4 text-xs sm:grid-cols-2 lg:grid-cols-3">
              {[
                "Passwords hashed with scrypt + random 16-byte salt and verified in constant time.",
                "HTTP-only session cookies with double-submit CSRF protection and rate limiting.",
                "Tamper-evident SHA-256 hash chain on metadata-only audit logs (not a blockchain).",
                "Magic-byte file signature checks for PDF, JPG, PNG, WEBP, and DOCX; spoofed extensions and old .doc files rejected.",
                "GSTIN checks verify format and mod-36 checksum only — not government portal registration.",
                "Storage: uploaded files are stored in private Supabase Storage (or local disk in development) with metadata in PostgreSQL (SQLite locally).",
                "When AI is used: extracted text/images are sent to the configured AI provider only for image/scanned-PDF reading, non-template extraction fallback, contract clause review, or AI Document Check — never for total calculations.",
                "Prompt-injection defense: document text is isolated as untrusted data and unverified AI quotes are discarded.",
              ].map((point) => (
                <motion.div
                  key={point}
                  {...reveal}
                  className="flex items-start gap-2.5 rounded-xl border border-white/10 bg-white/5 p-4 text-slate-200"
                >
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#22D3EE]" />
                  <span>{point}</span>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        {/* Limitations */}
        <section id="limitations" className="border-b border-slate-200 bg-white py-14 text-[#0B1026]">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <motion.div {...reveal} className="mb-6 flex items-center gap-2">
              <AlertTriangle className="h-5 w-5 text-amber-600" />
              <h2 className="text-2xl font-bold text-[#0B1026]">
                Honest limitations
              </h2>
            </motion.div>

            <motion.ul
              {...reveal}
              className="grid gap-3 text-xs text-slate-700 sm:grid-cols-2"
            >
              {[
                "GSTIN checks validate format and checksum only — not government portal verification.",
                "No ITC eligibility determinations and no legal or tax advice. Flags mean \"review required\".",
                "Image and scanned PDF reading is available when optional smart reading is enabled.",
                "Vendor email drafts are editable templates only — PayParakh never sends emails automatically.",
                "Demo workspaces are temporary, isolated per session, and expire automatically.",
                "Test suite status: 127 automated backend tests passing plus Next.js production build verified locally.",
              ].map((item) => (
                <li
                  key={item}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs font-medium"
                >
                  {item}
                </li>
              ))}
            </motion.ul>
          </div>
        </section>
      </main>

      {/* Footer with uploaded logo */}
      <footer className="bg-[#0B1026] py-7 text-slate-300">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 sm:px-6 text-xs">
          <div className="flex items-center gap-4">
            <Logo variant="dark" size="sm" subtitle="Parakho, phir pay karo" />
            <span className="text-slate-400">
              Contract &amp; invoice risk-screening prototype (not legal or tax advice).
            </span>
          </div>
          <Link
            href="/app"
            className="font-semibold text-[#22D3EE] hover:underline"
          >
            Open workspace →
          </Link>
        </div>
      </footer>
    </div>
  );
}
