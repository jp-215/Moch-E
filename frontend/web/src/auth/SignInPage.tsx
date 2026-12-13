import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  confirmResetPassword,
  confirmSignIn,
  resetPassword,
  signIn,
} from "aws-amplify/auth";
import { homeFor, useAuth } from "./AuthProvider";

type Mode =
  | "signIn"
  | "newPassword"
  | "totp"
  | "forgotRequest"
  | "forgotConfirm";

export default function SignInPage() {
  const { refresh, activeRole } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<Mode>("signIn");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function finishSignIn() {
    await refresh();
    navigate(homeFor(activeRole ?? null) === "/sign-in" ? "/" : "/", { replace: true });
  }

  function handleNextStep(step: string) {
    if (step === "DONE") return finishSignIn();
    if (step === "CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED") setMode("newPassword");
    else if (step === "CONFIRM_SIGN_IN_WITH_TOTP_CODE") setMode("totp");
    else setError(`Unsupported sign-in step: ${step}`);
    return undefined;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "signIn") {
        const result = await signIn({ username: email, password });
        await handleNextStep(result.nextStep.signInStep);
      } else if (mode === "newPassword") {
        const result = await confirmSignIn({ challengeResponse: newPassword });
        await handleNextStep(result.nextStep.signInStep);
      } else if (mode === "totp") {
        const result = await confirmSignIn({ challengeResponse: code });
        await handleNextStep(result.nextStep.signInStep);
      } else if (mode === "forgotRequest") {
        await resetPassword({ username: email });
        setMode("forgotConfirm");
      } else if (mode === "forgotConfirm") {
        await confirmResetPassword({
          username: email,
          confirmationCode: code,
          newPassword,
        });
        setMode("signIn");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-4 rounded-xl bg-white p-8 shadow"
      >
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Moch-E</h1>
          <p className="text-sm text-slate-500">
            {mode === "signIn" && "Sign in with your invited account."}
            {mode === "newPassword" && "Choose a new password to finish setup."}
            {mode === "totp" && "Enter the code from your authenticator app."}
            {mode === "forgotRequest" && "We'll email you a reset code."}
            {mode === "forgotConfirm" && "Enter the code and a new password."}
          </p>
        </div>

        {(mode === "signIn" || mode === "forgotRequest" || mode === "forgotConfirm") && (
          <label className="block text-sm">
            <span className="text-slate-700">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
            />
          </label>
        )}

        {mode === "signIn" && (
          <label className="block text-sm">
            <span className="text-slate-700">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
            />
          </label>
        )}

        {(mode === "newPassword" || mode === "forgotConfirm") && (
          <label className="block text-sm">
            <span className="text-slate-700">New password</span>
            <input
              type="password"
              required
              minLength={12}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
            />
          </label>
        )}

        {(mode === "totp" || mode === "forgotConfirm") && (
          <label className="block text-sm">
            <span className="text-slate-700">Code</span>
            <input
              inputMode="numeric"
              required
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
            />
          </label>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-slate-900 px-4 py-2 text-white disabled:opacity-50"
        >
          {busy ? "Working…" : "Continue"}
        </button>

        {mode === "signIn" && (
          <button
            type="button"
            onClick={() => setMode("forgotRequest")}
            className="w-full text-sm text-slate-500 hover:text-slate-700"
          >
            Forgot password?
          </button>
        )}
      </form>
    </div>
  );
}
