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
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#0B1026]/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Link href="/" className="inline-flex items-center">
            <Logo variant="dark" subtitle="Parakho, phir pay karo" />
          </Link>

          <nav className="hidden items-center gap-6 text-xs font-medium text-slate-300 md:flex">
            <a href="#how-it-works" className="hover:text-[#22D3EE]">
              How it works
            </a>
            <a href="#features" className="hover:text-[#22D3EE]">
              Preview
            </a>
            <a href="#security" className="hover:text-[#22D3EE]">
              Security
            </a>
            <a href="#limitations" className="hover:text-[#22D3EE]">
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
            className="pointer-events-none absolute -top-28 left-1/4 h-96 w-96 rounded-full opacity-25 blur-3xl"
            style={{ background: "#2F6BFF" }}
          />
          <div
            className="pointer-events-none absolute bottom-0 right-10 h-80 w-80 rounded-full opacity-20 blur-3xl"
            style={{ background: "#7C4DFF" }}
          />
          <div
            className="pointer-events-none absolute top-1/2 left-0 h-60 w-60 rounded-full opacity-10 blur-3xl"
            style={{ background: "#EC4899" }}
          />

          <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-6 py-14 lg:grid-cols-12">
            <div className="space-y-5 lg:col-span-6">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1 text-[11px] font-medium text-[#22D3EE]">
                Private MSME prototype · Demo workspace included
              </span>
              <h1 className="text-4xl font-bold leading-tight tracking-tight text-white sm:text-5xl">
                Screen invoices &amp; contracts with{" "}
                <span
                  className="bg-clip-text text-transparent"
                  style={{
                    backgroundImage:
                      "linear-gradient(90deg, #22D3EE 0%, #2F6BFF 50%, #7C4DFF 100%)",
                  }}
                >
                  deterministic precision.
                </span>
              </h1>
              <p className="text-sm leading-relaxed text-slate-300">
                Upload purchase orders, tax invoices, and vendor agreements. PayParakh
                checks arithmetic in fixed-point{" "}
                <code className="font-mono text-xs text-[#22D3EE]">Decimal</code> math,
                highlights risky clauses with verbatim page quotes, and protects every
                record with a tamper-evident audit log.
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  href="/app"
                  style={{
                    background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
                  }}
                  className="inline-flex items-center gap-1.5 rounded-md px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-600/25 hover:opacity-95"
                >
                  <span>Sign in</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/app"
                  className="rounded-md border border-white/20 bg-white/5 px-5 py-2.5 text-sm font-medium text-white hover:bg-white/10"
                >
                  Try demo workspace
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
          <div className="mx-auto max-w-6xl px-6 space-y-10">
            <motion.div {...reveal} className="mx-auto max-w-2xl text-center">
              <span className="inline-block rounded-full bg-blue-50 px-3 py-1 text-[11px] font-semibold text-[#2F6BFF]">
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
              className="mx-auto max-w-4xl lg-tilt-card transition-transform duration-300 [transform:perspective(1200px)_rotateX(7deg)_rotateY(-5deg)] hover:[transform:perspective(1200px)_rotateX(0deg)_rotateY(0deg)]"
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
                  {/* Invoice audit table preview */}
                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-2.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-[#0B1026]">
                      Invoice vs PO Line Comparison
                    </div>
                    <table className="w-full text-left text-[11px] border border-slate-200">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-2 py-1.5">Item</th>
                          <th className="px-2 py-1.5 text-right">PO</th>
                          <th className="px-2 py-1.5 text-right">Inv</th>
                          <th className="px-2 py-1.5 text-right">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        <tr>
                          <td className="px-2 py-1.5 font-medium">Laptop stand</td>
                          <td className="px-2 py-1.5 text-right font-mono">1200.00</td>
                          <td className="px-2 py-1.5 text-right font-mono">1200.00</td>
                          <td className="px-2 py-1.5 text-right font-semibold text-emerald-700">Match</td>
                        </tr>
                        <tr className="bg-red-50/70">
                          <td className="px-2 py-1.5 font-medium">USB-C dock</td>
                          <td className="px-2 py-1.5 text-right font-mono">3500.00</td>
                          <td className="px-2 py-1.5 text-right font-mono font-semibold text-red-700">3800.00</td>
                          <td className="px-2 py-1.5 text-right font-semibold text-red-700">Mismatch</td>
                        </tr>
                      </tbody>
                    </table>
                    <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-900">
                      <strong>CRITICAL:</strong> Grand total 36850.00 vs 36580.00 (+270.00)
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
          <div className="mx-auto max-w-6xl px-6">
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
                  desc: "PDF, PNG, or JPG checked by magic signature, 10 MB cap, and 20-page limit under random UUID filenames.",
                },
                {
                  step: "02",
                  icon: FileSearch,
                  color: "#7C4DFF",
                  title: "Extract & confirm",
                  desc: "Template parser runs first; optional LLM/vision fallback highlights ungrounded values and requires confirmation.",
                },
                {
                  step: "03",
                  icon: FileSpreadsheet,
                  color: "#22D3EE",
                  title: "Screen deterministically",
                  desc: "Decimal checks flag line-total, tax, grand-total, GSTIN format, duplicate, and PO variance issues.",
                },
                {
                  step: "04",
                  icon: FileText,
                  color: "#EC4899",
                  title: "Review & export",
                  desc: "Highlight exact contract quotes, draft template vendor emails, verify the audit log chain, and export PDFs.",
                },
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <motion.div
                    key={item.step}
                    {...reveal}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-2"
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
          <div className="mx-auto max-w-6xl px-6">
            <motion.div {...reveal} className="mb-8 flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#2F6BFF] text-white">
                <Lock className="h-4 w-4" />
              </span>
              <h2 className="text-2xl font-bold">Security &amp; integrity</h2>
            </motion.div>

            <div className="grid gap-4 text-xs sm:grid-cols-2 lg:grid-cols-3">
              {[
                "Passwords hashed with scrypt + random 16-byte salt and verified in constant time.",
                "HTTP-only session cookies with double-submit CSRF protection and rate limiting.",
                "Tamper-evident SHA-256 hash chain on metadata-only audit logs (not a blockchain).",
                "Magic-byte file signature checks for PDF, PNG, and JPG; spoofed extensions rejected.",
                "Prompt-injection defense: document text is isolated as untrusted data and rendered safely.",
                "Any LLM quote not found verbatim in extracted page text is discarded automatically.",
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
          <div className="mx-auto max-w-6xl px-6">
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
                "GSTIN checks validate format and mod-36 checksum only — not government portal verification.",
                "No ITC eligibility determinations and no legal or tax advice. Flags mean \"review required\".",
                "Image and scanned PDF extraction require an optional LLM_API_KEY configured on the server.",
                "Template parsing targets PayParakh's layout; other layouts fall back to LLM or manual editing.",
                "Vendor email drafts are editable templates only — PayParakh never sends emails automatically.",
                "Uses a single-process local database suitable for prototype and demo scale, not concurrent production traffic.",
              ].map((item) => (
                <li
                  key={item}
                  className="rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-2.5"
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
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 text-xs">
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
