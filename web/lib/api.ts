const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api";
export async function api<T>(path: string, user: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, { method, headers: { "content-type": "application/json", "x-user": user }, body: body === undefined ? undefined : JSON.stringify(body) });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error ?? "The server did not respond. Try again.");
  return json as T;
}
