"use client";
import { useState } from "react";
import { api } from "@/lib/api";

export function SignIn({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false), [problem, setProblem] = useState("");
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true); setProblem("");
    try { await api("/session", "", "POST", { email: form.get("email"), password: form.get("password") }); onDone(); }
    catch (e) { setProblem((e as Error).message); setBusy(false); }
  }
  return (
    <form className="sign-in" method="post" onSubmit={submit}>
      <h1>Sign in</h1>
      <label className="field">Email<input name="email" type="email" autoComplete="username" autoCapitalize="none" spellCheck={false} required maxLength={200} /></label>
      <label className="field">Password<input name="password" type="password" autoComplete="current-password" required maxLength={200} /></label>
      <p className="sign-in-problem" role="alert">{problem}</p>
      <button className="button primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
    </form>
  );
}
