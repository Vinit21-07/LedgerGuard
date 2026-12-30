"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, Copy, RefreshCw, Trash2 } from "lucide-react";
import {
  deleteAllOrgData,
  fetchOrgSettings,
  linkGoogleAccount,
  OrgSettingsResponse,
  rotateInviteCode,
} from "@/lib/api";
import { formatDate } from "@/components/OverviewView";

const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID?.trim() || "";
const GOOGLE_CONFIGURED =
  Boolean(GOOGLE_CLIENT_ID) && !GOOGLE_CLIENT_ID.startsWith("your-id.");

interface SettingsViewProps {
  onDataDeleted: () => void;
}

export default function SettingsView({ onDataDeleted }: SettingsViewProps) {
  const [settings, setSettings] = useState<OrgSettingsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const [isRotating, setIsRotating] = useState(false);

  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [confirmText, setConfirmText] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isLinkingGoogle, setIsLinkingGoogle] = useState(false);
  const googleLinkBtnRef = useRef<HTMLDivElement | null>(null);

  const loadSettings = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await fetchOrgSettings();
      setSettings(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load organisation settings."
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  useEffect(() => {
    if (
      !GOOGLE_CONFIGURED ||
      !settings ||
      settings.is_demo ||
      settings.google_linked ||
      !googleLinkBtnRef.current
    ) {
      return;
    }

    const initGis = () => {
      if (!window.google?.accounts?.id || !googleLinkBtnRef.current) return;
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: async (resp) => {
          setError(null);
          setStatusMessage(null);
          setIsLinkingGoogle(true);
          try {
            const updated = await linkGoogleAccount(resp.credential);
            setSettings((prev) =>
              prev ? { ...prev, google_linked: Boolean(updated.google_linked) } : prev
            );
            setStatusMessage("Google account linked. You can now use Sign in with Google.");
          } catch (err) {
            setError(
              err instanceof Error ? err.message : "Failed to link Google account."
            );
          } finally {
            setIsLinkingGoogle(false);
          }
        },
      });
      googleLinkBtnRef.current.innerHTML = "";
      window.google.accounts.id.renderButton(googleLinkBtnRef.current, {
        theme: "outline",
        size: "medium",
        width: 260,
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
  }, [settings]);

  const handleCopyInvite = async () => {
    if (!settings?.invite_code) return;
    try {
      await navigator.clipboard.writeText(settings.invite_code);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 2000);
    } catch {
      setError("Could not copy invite code. Select and copy manually.");
    }
  };

  const handleRotateInvite = async () => {
    setError(null);
    setStatusMessage(null);
    setIsRotating(true);
    try {
      const updated = await rotateInviteCode();
      setSettings((prev) =>
        prev ? { ...prev, invite_code: updated.invite_code ?? null } : prev
      );
      setStatusMessage("Invite code rotated. Previous code is no longer valid.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to rotate invite code."
      );
    } finally {
      setIsRotating(false);
    }
  };

  const handleDeleteAll = async () => {
    setError(null);
    setStatusMessage(null);
    setIsDeleting(true);
    try {
      const res = await deleteAllOrgData();
      setShowDeleteConfirm(false);
      setConfirmText("");
      setStatusMessage(
        `Deleted all organisation data (${res.deleted_documents} document${
          res.deleted_documents === 1 ? "" : "s"
        } removed).`
      );
      onDataDeleted();
      await loadSettings();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to delete organisation data."
      );
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-4" aria-label="Loading organisation settings">
        {[0, 1].map((i) => (
          <div key={i} className="rounded border border-slate-200 bg-white space-y-3 p-5">
            <div className="h-5 w-44 animate-pulse rounded bg-slate-200" />
            <div className="grid gap-3 sm:grid-cols-3">
              {[0, 1, 2].map((j) => (
                <div key={j} className="h-10 animate-pulse rounded bg-slate-100" />
              ))}
            </div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {error && (
        <div
          role="alert"
          className="rounded border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800"
        >
          <strong>Error: </strong>
          {error}
        </div>
      )}

      {statusMessage && (
        <div
          role="status"
          className="rounded border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900"
        >
          {statusMessage}
        </div>
      )}

      {settings && (
        <>
          {/* Organisation overview */}
          <div className="rounded border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Organisation Profile
                </h2>
                <p className="text-xs text-slate-500">
                  All documents, findings, and audit logs are strictly scoped to this organisation.
                </p>
              </div>
              <span className="rounded border border-slate-300 bg-slate-50 px-2 py-0.5 text-[11px] font-semibold uppercase text-slate-700">
                Your role: {settings.role}
              </span>
            </div>

            <dl className="grid gap-3 border-t border-slate-100 pt-3 text-xs sm:grid-cols-3">
              <div>
                <dt className="text-slate-500">Organisation Name</dt>
                <dd className="mt-0.5 font-semibold text-slate-900">
                  {settings.organization_name}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Organisation ID</dt>
                <dd className="mt-0.5 font-mono text-[11px] text-slate-700">
                  {settings.organization_id}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Account Mode</dt>
                <dd className="mt-0.5 text-slate-800">
                  {settings.is_demo ? "Demo workspace" : "Standard organisation"}
                </dd>
              </div>
            </dl>
          </div>

          {/* Link Google account (explicit opt-in for signed-in users) */}
          <div className="rounded border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Link Google account
                </h2>
                <p className="text-xs text-slate-500">
                  Connect Google Sign-In to this account after signing in with your password. Your Google email must match your account email.
                </p>
              </div>
              {settings.google_linked && (
                <span className="inline-flex items-center gap-1 rounded border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Google account linked
                </span>
              )}
            </div>

            {settings.is_demo ? (
              <p className="text-xs text-slate-500">
                Linking a Google account is disabled in demo mode.
              </p>
            ) : settings.google_linked ? (
              <p className="text-xs text-slate-600">
                You can sign in using either your password or Sign in with Google.
              </p>
            ) : GOOGLE_CONFIGURED ? (
              <div className="space-y-2">
                <div ref={googleLinkBtnRef} />
                {isLinkingGoogle && (
                  <p className="text-xs text-slate-500">Verifying Google account…</p>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                Google Sign-In is not configured for this environment.
              </p>
            )}
          </div>

          {/* Invite code (admin only) */}
          <div className="rounded border border-slate-200 bg-white p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Invite Code</h2>
            {settings.role === "admin" && settings.invite_code ? (
              <div className="flex flex-wrap items-center gap-2">
                <code className="rounded border border-slate-300 bg-slate-50 px-3 py-1.5 font-mono text-sm font-semibold tracking-wider text-slate-900">
                  {settings.invite_code}
                </code>
                <button
                  type="button"
                  onClick={() => void handleCopyInvite()}
                  className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Copy className="h-3.5 w-3.5" />
                  <span>{copiedCode ? "Copied!" : "Copy"}</span>
                </button>
                <button
                  type="button"
                  disabled={isRotating}
                  onClick={() => void handleRotateInvite()}
                  className="inline-flex items-center gap-1.5 rounded border border-blue-700 bg-white px-3 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-50 disabled:opacity-50"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>{isRotating ? "Rotating…" : "Rotate code"}</span>
                </button>
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                Only organisation admins can view or rotate the invite code.
              </p>
            )}
          </div>

          {/* Members table */}
          <div className="overflow-hidden rounded border border-slate-200 bg-white">
            <div className="border-b border-slate-200 bg-slate-50 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-600">
              Members ({settings.members.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-2">Name</th>
                    <th className="px-4 py-2">Email</th>
                    <th className="px-4 py-2">Role</th>
                    <th className="px-4 py-2">Joined</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {settings.members.map((m) => (
                    <tr key={m.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 font-medium text-slate-900">
                        {m.full_name}
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">{m.email}</td>
                      <td className="px-4 py-2.5">
                        <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-700">
                          {m.role}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {formatDate(m.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Danger Zone: Delete all my data (admin only) */}
          <div className="rounded border border-red-200 bg-red-50/60 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-red-900">
                  Delete all my data
                </h2>
                <p className="text-xs text-red-800/80">
                  Permanently removes all documents, stored files, and extracted text for{" "}
                  <strong>{settings.organization_name}</strong>. Audit log history is{" "}
                  <strong>kept intact</strong> and a deletion event is appended to the chain.
                  Admin only (enforced on server).
                </p>
              </div>
              {settings.role === "admin" ? (
                <button
                  type="button"
                  onClick={() => setShowDeleteConfirm(true)}
                  className="inline-flex items-center gap-1.5 rounded bg-red-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-red-800"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>Delete all my data</span>
                </button>
              ) : (
                <span className="rounded border border-red-200 bg-white px-2.5 py-1 text-[11px] font-medium text-red-700">
                  Admin role required
                </span>
              )}
            </div>

            {showDeleteConfirm && (
              <div
                role="dialog"
                aria-modal="true"
                className="rounded border border-red-300 bg-white p-4 space-y-3"
              >
                <p className="text-xs text-slate-700">
                  Type <code className="font-mono font-semibold">DELETE</code> to permanently erase all documents and history in this organisation.
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={confirmText}
                    onChange={(e) => setConfirmText(e.target.value)}
                    placeholder="Type DELETE"
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs font-mono text-slate-900"
                  />
                  <button
                    type="button"
                    disabled={confirmText !== "DELETE" || isDeleting}
                    onClick={() => void handleDeleteAll()}
                    className="rounded bg-red-700 px-3 py-1 text-xs font-medium text-white hover:bg-red-800 disabled:opacity-50"
                  >
                    {isDeleting ? "Deleting…" : "Confirm permanent delete"}
                  </button>
                  <button
                    type="button"
                    disabled={isDeleting}
                    onClick={() => {
                      setShowDeleteConfirm(false);
                      setConfirmText("");
                    }}
                    className="rounded border border-slate-300 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-50"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
