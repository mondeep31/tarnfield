import type { User } from "./types";
export const USERS: User[] = [
  { id: "ines", name: "Ines Varga", role: "Underwriting assistant", limit: 0 },
  { id: "marcus", name: "Marcus Oyelaran", role: "Underwriter", limit: 25_000_000 },
  { id: "helen", name: "Helen Strand", role: "Senior underwriter", limit: 50_000_000 },
  { id: "tomasz", name: "Tomasz Reid", role: "Compliance", limit: 0 },
];
export const isUnderwriter = (u: User) => u.limit > 0;
export const money = (n: number) => n >= 1e6 ? `$${(n / 1e6).toFixed(1)}M` : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
