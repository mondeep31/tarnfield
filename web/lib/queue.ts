import type { Row, User } from "./types";

export type Tab = "mine" | "others" | "broker" | "decided";
/** Late files first, then the ones that have waited longest. */
const order = (a: Row, b: Row) => Number(b.late) - Number(a.late) || a.received.localeCompare(b.received);

export function groups(rows: Row[], user: User): Record<Tab, Row[]> {
  const sorted = [...rows].sort(order);
  const mine = (r: Row) => r.owner === user.name && r.status !== "preparing";
  const active = sorted.filter((r) => r.status !== "decided" && r.status !== "broker");
  return { mine: active.filter(mine), others: active.filter((r) => !mine(r)), broker: sorted.filter((r) => r.status === "broker"), decided: sorted.filter((r) => r.status === "decided") };
}
/** The next file that needs this person after `id`, going back to the top of the list at the end. */
export function nextFile(rows: Row[], user: User, id: string): Row | undefined {
  const mine = groups(rows, user).mine, at = mine.findIndex((r) => r.id === id);
  return [...mine.slice(at + 1), ...mine.slice(0, Math.max(at, 0))].find((r) => r.id !== id);
}
export const nameOf = (r: Row) => r.insured || `New submission ${r.id}`;
