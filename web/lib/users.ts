import type { User } from "./types";
export const USERS: User[] = [
  { id: "ines", name: "Ines Varga", role: "Underwriting assistant", limit: 0 },
  { id: "marcus", name: "Marcus Oyelaran", role: "Underwriter", limit: 10_000_000 },
  { id: "helen", name: "Helen Strand", role: "Senior underwriter", limit: 50_000_000 },
  { id: "renata", name: "Renata Falk", role: "Chief Underwriting Officer", limit: Infinity },
  { id: "tomasz", name: "Tomasz Reid", role: "Compliance", limit: 0 },
];
export const isUnderwriter = (u: User) => u.limit > 0;
const RANK: User["role"][] = ["Underwriter", "Senior underwriter", "Chief Underwriting Officer"];
export const aRole = (r: string) => r.startsWith("Chief") ? `the ${r}` : /^[AEIOU]/.test(r) ? `an ${r.toLowerCase()}` : `a ${r.toLowerCase()}`;
/** The first person above `u` who could quote this, or undefined when nobody is. */
export const referTo = (tiv: number | null, authority: string | null, u: User) => USERS.find((x) => x.limit > u.limit && !quoteBlock(tiv ?? 0, authority, x));
/** Why this person can't quote, or "" when they can. The server decides; this explains it beforehand. */
export function quoteBlock(tiv: number | null, authority: string | null, u: User): string {
  if (tiv === null) return "Add the total insured value before quoting.";
  if (tiv > u.limit) return `You can’t quote this. Your limit is ${money(u.limit)}.`;
  if (RANK.indexOf(u.role) < RANK.findIndex((r) => r === authority)) return `You can’t quote this. It needs ${aRole(authority ?? "")}.`;
  return "";
}
export const money = (n: number) => n >= 1e6 ? `$${(Math.round(n / 1e5) / 10).toFixed(1)}M` : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
