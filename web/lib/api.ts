import type { RecordEvent } from "./types";

export class ApiError extends Error { constructor(public status: number, message: string) { super(message); } }

/** Called when the API says nobody is signed in, whichever request found out. */
let onSignedOut = () => {};
export const whenSignedOut = (f: () => void) => { onSignedOut = f; };
export function failed(status: number, message: string) { if (status === 401) onSignedOut(); return new ApiError(status, message); }

async function call(path: string, user: string, method = "GET", body?: unknown): Promise<Response> {
  const headers: Record<string, string> = { "x-user": user };
  if (body !== undefined) headers["content-type"] = "application/json";
  const res = await fetch("/api" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) }).catch(() => { throw new ApiError(0, "We couldn’t connect. Check your connection and try again."); });
  if (res.ok) return res;
  const json = await res.json().catch(() => ({}));
  throw failed(res.status, typeof json.error === "string" ? json.error : "Something went wrong. Try again.");
}
export const api = async <T,>(path: string, user: string, method?: string, body?: unknown) => (await call(path, user, method, body)).json() as Promise<T>;
/** The server recomputes the chain of entries on every read and says whether it still holds. */
export async function fetchRecord(path: string, user: string) {
  const res = await call(`${path}/record`, user), intact = res.headers.get("x-record-intact");
  return { events: (await res.json()) as RecordEvent[], intact: intact === null ? null : intact === "true" };
}
export const fetchFile = async (path: string, user: string) => (await call(path, user)).arrayBuffer();
export const fileUrl = (id: string, name: string) => `/submissions/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}`;
