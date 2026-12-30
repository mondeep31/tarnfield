"use client";
import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { Toast } from "@/components/toast";
import { api } from "@/lib/api";
import { clearDrafts } from "@/lib/draft";
import type { User } from "@/lib/types";
import { USERS } from "@/lib/users";

const Ctx = createContext<User>(USERS[0]);
export const useUser = () => useContext(Ctx);

export function useMedia(query: string) {
  const watch = useCallback((f: () => void) => { const m = matchMedia(query); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, [query]);
  return useSyncExternalStore(watch, () => matchMedia(query).matches, () => false);
}

function Reset({ user }: { user: string }) {
  const [busy, setBusy] = useState(false), [problem, setProblem] = useState("");
  return <><button className="link" disabled={busy} onClick={async () => { setBusy(true); setProblem(""); try { await api("/reset", user, "POST"); clearDrafts(); location.reload(); } catch (e) { setProblem((e as Error).message); setBusy(false); } }}>{busy ? "Resetting…" : "Reset sample data"}</button><Toast text={problem} close={() => setProblem("")} /></>;
}

export function Shell({ children }: { children: React.ReactNode }) {
  const [id, setId] = useState(USERS[0].id);
  useEffect(() => { const s = localStorage.getItem("tarnfield-user"); if (USERS.some((u) => u.id === s)) setId(s!); }, []);
  const user = USERS.find((u) => u.id === id)!;
  return (
    <Ctx.Provider value={user}>
      <a className="skip" href="#main">Skip to content</a>
      <header className="bar">
        <Link href="/" className="brand"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M1 4h16M4 9h10M7 14h4" stroke="currentColor" strokeWidth="2.4" /></svg>Tarnfield</Link>
        <nav aria-label="Main"><Link href="/">Submissions</Link></nav>
        <div className="bar-end">
          <label className="who"><span>Viewing as</span>
            <select value={id} onChange={(e) => { setId(e.target.value); localStorage.setItem("tarnfield-user", e.target.value); }}>
              {USERS.map((u) => <option key={u.id} value={u.id}>{u.name}, {u.role.toLowerCase()}</option>)}
            </select>
          </label>
        </div>
      </header>
      <main id="main">{children}</main>
      <footer className="foot"><span>Sample data, all invented</span><Link href="/accuracy">Accuracy</Link><Reset user={id} /></footer>
    </Ctx.Provider>
  );
}
