"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { insforge } from "@/lib/insforge";

type Mode = "sign-in" | "sign-up" | "forgot" | "otp";
type Step = "request" | "verify";

export default function SignInPage() {
  const router = useRouter();

  const [mode, setMode] = useState<Mode>("sign-in");
  const [step, setStep] = useState<Step>("request");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [code, setCode] = useState("");
  const [needsVerification, setNeedsVerification] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Already signed in → go to the dashboard.
  useEffect(() => {
    let cancelled = false;
    insforge.auth.getCurrentUser().then(({ data }) => {
      if (!cancelled && data.user) router.replace("/");
    });
    return () => {
      cancelled = true;
    };
  }, [router]);

  function resetFields() {
    setPassword("");
    setNewPassword("");
    setCode("");
    setError(null);
    setInfo(null);
    setNeedsVerification(false);
    setStep("request");
  }

  function switchMode(next: Mode) {
    if (busy) return;
    setMode(next);
    resetFields();
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setInfo(null);
    try {
      // --- Email verification after sign-up ---
      if (needsVerification) {
        const { error: verifyError } = await insforge.auth.verifyEmail({
          email,
          otp: code,
        });
        if (verifyError) {
          setError(verifyError.message);
          return;
        }
        router.replace("/");
        return;
      }

      // --- Passwordless login (email OTP) ---
      if (mode === "otp") {
        if (step === "request") {
          const { error: sendError } = await insforge.auth.signInWithOtp({ email });
          if (sendError) {
            setError(sendError.message);
            return;
          }
          setInfo("Code sent — check your email.");
          setStep("verify");
          return;
        }
        const { error: otpError } = await insforge.auth.verifyOtp({ email, otp: code });
        if (otpError) {
          setError(otpError.message);
          return;
        }
        router.replace("/");
        return;
      }

      // --- Forgot password (code method) ---
      if (mode === "forgot") {
        if (step === "request") {
          const { error: sendError } = await insforge.auth.sendResetPasswordEmail({
            email,
            redirectTo: `${window.location.origin}/sign-in`,
          });
          if (sendError) {
            setError(sendError.message);
            return;
          }
          setInfo("Reset code sent — check your email.");
          setStep("verify");
          return;
        }
        const { data: exchangeData, error: exchangeError } =
          await insforge.auth.exchangeResetPasswordToken({ email, code });
        if (exchangeError || !exchangeData) {
          setError(exchangeError?.message ?? "Invalid or expired code.");
          return;
        }
        const { error: resetError } = await insforge.auth.resetPassword({
          newPassword,
          otp: exchangeData.token,
        });
        if (resetError) {
          setError(resetError.message);
          return;
        }
        setMode("sign-in");
        resetFields();
        setInfo("Password reset — sign in with your new password.");
        return;
      }

      // --- Regular sign in / sign up ---
      if (mode === "sign-in") {
        const { error: signInError } = await insforge.auth.signInWithPassword({
          email,
          password,
        });
        if (signInError) {
          setError(signInError.message);
          return;
        }
        router.replace("/");
        return;
      }

      const { data, error: signUpError } = await insforge.auth.signUp({
        email,
        password,
      });
      if (signUpError) {
        setError(signUpError.message);
        return;
      }
      if (data?.requireEmailVerification) {
        setNeedsVerification(true);
        return;
      }
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const subtitle = needsVerification
    ? "Enter the 6-digit code from your email"
    : mode === "sign-in"
      ? "Sign in to continue"
      : mode === "sign-up"
        ? "Create an account to continue"
        : mode === "forgot"
          ? step === "request"
            ? "Enter your email to receive a reset code"
            : "Enter the code and choose a new password"
          : step === "request"
            ? "Enter your email to receive a sign-in code"
            : "Enter the 6-digit code from your email";

  const submitLabel = needsVerification
    ? "Verify email"
    : mode === "sign-in"
      ? "Sign in"
      : mode === "sign-up"
        ? "Sign up"
        : mode === "forgot"
          ? step === "request"
            ? "Send reset code"
            : "Reset password"
          : step === "request"
            ? "Send code"
            : "Verify & sign in";

  const showEmail = true;
  const showPassword = !needsVerification && mode === "sign-in";
  const showSignUpPassword = !needsVerification && mode === "sign-up";
  const showCode =
    needsVerification || (mode === "otp" && step === "verify") || (mode === "forgot" && step === "verify");
  const showNewPassword = mode === "forgot" && step === "verify";

  return (
    <main className="flex min-h-screen items-center justify-center bg-zinc-50 px-6 py-12 dark:bg-black">
      <div className="w-full max-w-sm rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mb-6 text-center">
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            AI Kubernetes Agent
          </h1>
          <p className="mt-1 text-sm text-zinc-500 dark:text-zinc-400">{subtitle}</p>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {showEmail && (
            <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Email
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                disabled={needsVerification || (step === "verify" && (mode === "otp" || mode === "forgot"))}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-zinc-500 disabled:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100 dark:disabled:bg-zinc-800"
              />
            </label>
          )}

          {showPassword && (
            <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Password
              <input
                type="password"
                required
                minLength={8}
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-zinc-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              />
            </label>
          )}

          {showSignUpPassword && (
            <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Password
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-zinc-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              />
            </label>
          )}

          {showNewPassword && (
            <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
              New password
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 outline-none focus:border-zinc-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              />
            </label>
          )}

          {showCode && (
            <label className="flex flex-col gap-1 text-sm font-medium text-zinc-700 dark:text-zinc-300">
              {mode === "forgot" ? "Reset code" : "Verification code"}
              <input
                type="text"
                required
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                pattern="[0-9]{6}"
                placeholder="123456"
                value={code}
                onChange={(event) => setCode(event.target.value)}
                className="rounded-md border border-zinc-300 bg-white px-3 py-2 text-center font-mono tracking-widest text-zinc-900 outline-none focus:border-zinc-500 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              />
            </label>
          )}

          {error && (
            <p
              role="alert"
              className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
            >
              {error}
            </p>
          )}
          {info && (
            <p
              role="status"
              className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
            >
              {info}
            </p>
          )}

          <button
            type="submit"
            disabled={busy}
            className="flex items-center justify-center gap-2 rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            {busy && (
              <span
                aria-hidden
                className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"
              />
            )}
            {submitLabel}
          </button>
        </form>

        <div className="mt-4 flex flex-col gap-2 text-center text-sm">
          {mode === "sign-in" && (
            <>
              <button
                type="button"
                onClick={() => switchMode("otp")}
                className="text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
              >
                Sign in with email code instead
              </button>
              <button
                type="button"
                onClick={() => switchMode("forgot")}
                className="text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
              >
                Forgot password?
              </button>
              <button
                type="button"
                onClick={() => switchMode("sign-up")}
                className="text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
              >
                Need an account? Sign up
              </button>
            </>
          )}
          {mode === "sign-up" && (
            <button
              type="button"
              onClick={() => switchMode("sign-in")}
              className="text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
            >
              Already have an account? Sign in
            </button>
          )}
          {(mode === "forgot" || mode === "otp") && (
            <button
              type="button"
              onClick={() => switchMode("sign-in")}
              className="text-zinc-500 underline-offset-2 hover:underline dark:text-zinc-400"
            >
              ← Back to sign in
            </button>
          )}
        </div>
      </div>
    </main>
  );
}
