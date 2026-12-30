"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import Logo from "@/components/Logo";
import { useEffect, useRef, useState } from "react";
import {
  authDemo,
  authGoogle,
  authLogin,
  authRegister,
  AuthUser,
} from "@/lib/api";
import HeroFallbackIllustration from "@/components/landing/HeroFallbackIllustration";

const HeroScene3D = dynamic(() => import("@/components/landing/HeroScene3D"), {
  ssr: false,
  loading: () => <HeroFallbackIllustration compact />,
});

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (cfg: {
            client_id: string;
            callback: (resp: { credential: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: { theme?: string; size?: string; width?: number }
          ) => void;
        };
      };
    };
  }
}

interface AuthScreenProps {
  onAuthenticated: (user: AuthUser) => void;
}

const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID?.trim() || "";
const GOOGLE_CONFIGURED =
  Boolean(GOOGLE_CLIENT_ID) && !GOOGLE_CLIENT_ID.startsWith("your-id.");

export default function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [orgMode, setOrgMode] = useState<"create" | "join">("create");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const googleBtnRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!GOOGLE_CONFIGURED || !googleBtnRef.current) return;

    const initGis = () => {
      if (!window.google?.accounts?.id || !googleBtnRef.current) return;
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: async (resp) => {
          setError(null);
          setIsLoading(true);
          try {
            const user = await authGoogle({
              credential: resp.credential,
              organization_name: orgMode === "create" ? orgName || undefined : undefined,
              invite_code: orgMode === "join" ? inviteCode || undefined : undefined,
            });
            onAuthenticated(user);
          } catch (err) {
            setError(
              err instanceof Error ? err.message : "Google Sign-In failed."
            );
          } finally {
            setIsLoading(false);
          }
        },
      });
      googleBtnRef.current.innerHTML = "";
      window.google.accounts.id.renderButton(googleBtnRef.current, {
        theme: "outline",
        size: "large",
        width: 340,
      });
    };

    if (window.google?.accounts?.id) {
      initGis();
      return;
    }

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = initGis;
    document.head.appendChild(script);
  }, [inviteCode, onAuthenticated, orgMode, orgName]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      const user =
        mode === "login"
          ? await authLogin({ email, password })
          : await authRegister({
              email,
              password,
              full_name: fullName,
              organization_name: orgMode === "create" ? orgName : undefined,
              invite_code: orgMode === "join" ? inviteCode : undefined,
            });
      onAuthenticated(user);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Authentication failed. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleDemo = async () => {
    setError(null);
    setIsLoading(true);
    try {
      const user = await authDemo();
      onAuthenticated(user);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to start demo session."
      );
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen bg-[#f5f7fc] lg:grid-cols-12">
      {/* Left: Form */}
      <div className="flex flex-col items-center justify-center px-6 py-8 lg:col-span-6">
        <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <Link href="/" className="inline-flex items-center">
              <Logo variant="light" subtitle="Parakho, phir pay karo" />
            </Link>
            <Link
              href="/"
              className="text-[11px] font-medium text-slate-500 hover:text-[#2F6BFF]"
            >
              ← Home
            </Link>
          </div>

          <div className="mt-4 flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`flex-1 rounded-md py-1.5 ${
                mode === "login"
                  ? "bg-white text-[#0B1026] shadow-sm border border-slate-200"
                  : "text-slate-600 hover:text-[#0B1026]"
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`flex-1 rounded-md py-1.5 ${
                mode === "register"
                  ? "bg-white text-[#0B1026] shadow-sm border border-slate-200"
                  : "text-slate-600 hover:text-[#0B1026]"
              }`}
            >
              Sign up
            </button>
          </div>

          <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-3">
            {mode === "register" && (
              <>
                <label className="block text-xs">
                  <span className="font-medium text-slate-700">Full name</span>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-[#2F6BFF] focus:outline-none"
                  />
                </label>

                <div className="flex gap-2 text-[11px] font-medium">
                  <button
                    type="button"
                    onClick={() => setOrgMode("create")}
                    className={`flex-1 rounded-md border py-1 ${
                      orgMode === "create"
                        ? "border-[#2F6BFF] bg-blue-50 text-[#2F6BFF]"
                        : "border-slate-300 bg-white text-slate-600"
                    }`}
                  >
                    Create organisation (Admin)
                  </button>
                  <button
                    type="button"
                    onClick={() => setOrgMode("join")}
                    className={`flex-1 rounded-md border py-1 ${
                      orgMode === "join"
                        ? "border-[#2F6BFF] bg-blue-50 text-[#2F6BFF]"
                        : "border-slate-300 bg-white text-slate-600"
                    }`}
                  >
                    Join by invite code (Member)
                  </button>
                </div>

                {orgMode === "create" ? (
                  <label className="block text-xs">
                    <span className="font-medium text-slate-700">Organisation name</span>
                    <input
                      type="text"
                      required
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-[#2F6BFF] focus:outline-none"
                    />
                  </label>
                ) : (
                  <label className="block text-xs">
                    <span className="font-medium text-slate-700">Invite code</span>
                    <input
                      type="text"
                      required
                      placeholder="LG-XXXX-XXXX"
                      value={inviteCode}
                      onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-sm text-slate-900 focus:border-[#2F6BFF] focus:outline-none"
                    />
                  </label>
                )}
              </>
            )}

            <label className="block text-xs">
              <span className="font-medium text-slate-700">Work email</span>
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-[#2F6BFF] focus:outline-none"
              />
            </label>

            <label className="block text-xs">
              <span className="font-medium text-slate-700">Password</span>
              <input
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-[#2F6BFF] focus:outline-none"
              />
              {mode === "register" && (
                <span className="mt-0.5 block text-[11px] text-slate-500">
                  Minimum 8 characters. Stored as a salted scrypt hash.
                </span>
              )}
            </label>

            {error && (
              <div
                role="alert"
                className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
              >
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={isLoading}
              style={{
                background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
              }}
              className="w-full rounded-md py-2 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
            >
              {isLoading
                ? "Please wait…"
                : mode === "login"
                ? "Sign in"
                : orgMode === "create"
                ? "Create organisation & sign in"
                : "Join organisation & sign in"}
            </button>
          </form>

          <div className="my-4 flex items-center gap-3 text-[11px] text-slate-400">
            <div className="h-px flex-1 bg-slate-200" />
            <span>OR</span>
            <div className="h-px flex-1 bg-slate-200" />
          </div>

          <div className="mb-2.5 flex justify-center">
            {GOOGLE_CONFIGURED ? (
              <div ref={googleBtnRef} />
            ) : (
              <div className="w-full rounded-md border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-center text-[11px] text-slate-500">
                Sign in with Google unavailable — set{" "}
                <code className="font-mono">NEXT_PUBLIC_GOOGLE_CLIENT_ID</code> in{" "}
                <code className="font-mono">frontend/.env.local</code>.
              </div>
            )}
          </div>

          <button
            type="button"
            disabled={isLoading}
            onClick={() => void handleDemo()}
            className="w-full rounded-md border border-slate-300 bg-slate-50 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:opacity-50"
          >
            Continue with Demo Account (works offline)
          </button>

          <p className="mt-4 text-center text-[11px] text-slate-500">
            HTTP-only session cookies with CSRF protection. Each organisation&apos;s data is isolated on the server.
          </p>
        </div>
      </div>

      {/* Right: Dark Navy 3D Split Panel */}
      <div className="relative hidden flex-col justify-between bg-[#0B1026] p-8 text-white lg:col-span-6 lg:flex">
        <div>
          <span className="inline-flex rounded-full border border-white/15 bg-white/5 px-3 py-1 text-[11px] font-medium text-[#22D3EE]">
            Deterministic Invoice &amp; Contract Screening
          </span>
          <h2 className="mt-4 max-w-md text-2xl font-semibold leading-snug">
            Spot billing errors and risky contract clauses before you pay or sign.
          </h2>
          <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-300">
            Fixed-point Decimal arithmetic, exact page-level quotes, and tamper-evident audit logs for Indian MSMEs.
          </p>
        </div>

        <div className="my-6 flex-1 min-h-[300px]">
          <HeroScene3D compact />
        </div>

        <p className="text-[11px] text-slate-400">
          Screening output is not legal or tax advice. Demo workspace uses clearly labelled synthetic sample documents.
        </p>
      </div>
    </div>
  );
}
