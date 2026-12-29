import React, { useState } from "react";
import { Lock, LogIn, ShieldCheck } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { ResearchDisclaimerBanner } from "../../components/layout/ResearchDisclaimerBanner";

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [slowWakeNotice, setSlowWakeNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    setSlowWakeNotice(false);
    const timer = window.setTimeout(() => setSlowWakeNotice(true), 3000);
    try {
      await login(email.trim(), password);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sign-in failed";
      setError(
        msg.includes("401")
          ? "Invalid email or password. Please check your invited credentials."
          : msg
      );
    } finally {
      window.clearTimeout(timer);
      setSlowWakeNotice(false);
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#EEF2F6] text-[#1B2938]">
      <ResearchDisclaimerBanner prominent />

      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md neu-card rounded-2xl p-6 sm:p-8 space-y-6">
          <div className="space-y-2 text-center">
            <div className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-[#D9F1EE] text-[#167D83] border border-[#9CD9D2]">
              <Lock className="h-5 w-5" />
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-[#1B2938]">AI-LATS Workstation</h1>
            <p className="text-xs text-[#526477]">
              Invite-only brain tumour MRI research &amp; radiotherapy simulation workspace
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="ailats-email" className="block text-xs font-semibold text-[#334155]">
                Researcher email
              </label>
              <input
                id="ailats-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="researcher@institution.org"
                className="neu-inset w-full rounded-xl px-3.5 py-2.5 text-sm text-[#1B2938] outline-none focus:ring-2 focus:ring-[#167D83]/40"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="ailats-password" className="block text-xs font-semibold text-[#334155]">
                Password
              </label>
              <input
                id="ailats-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your invited password"
                className="neu-inset w-full rounded-xl px-3.5 py-2.5 text-sm text-[#1B2938] outline-none focus:ring-2 focus:ring-[#167D83]/40"
              />
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-[#F2C3C0] bg-[#FBEAE9] px-3.5 py-2.5 text-xs text-[#991B1B]"
              >
                {error}
              </div>
            )}

            {slowWakeNotice && (
              <div className="rounded-xl border border-[#9CD9D2] bg-[#D9F1EE] px-3.5 py-2.5 text-xs text-[#115E63]">
                Waking up the private research API server (free tier cold start can take ~30 to 50 seconds)…
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="btn-primary-teal w-full min-h-11 inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold cursor-pointer disabled:opacity-60"
            >
              <LogIn className="h-4 w-4" />
              <span>{submitting ? "Signing in…" : "Sign in to Workstation"}</span>
            </button>
          </form>

          <div className="rounded-xl border border-[#DCE4EC] bg-[#F4F7FA] p-3 text-[11px] text-[#526477] flex items-start gap-2">
            <ShieldCheck className="h-4 w-4 shrink-0 text-[#167D83] mt-0.5" />
            <span>
              Private invite-only access. Public registration is disabled; contact the study lead for
              supervisor or reviewer credentials.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
