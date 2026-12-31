import { ApiError } from "./api";
import type { Submission } from "./types";

export const ACCEPT = [".pdf", ".xlsx", ".xls", ".csv", ".docx", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".heic", ".eml", ".msg", ".txt"];
export const MAX_FILES = 10, MAX_EACH = 10 * 1024 * 1024, MAX_ALL = 25 * 1024 * 1024;
export const size = (n: number) => n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`;

/** What can be seen from the name and size alone. The server looks inside and has the last word. */
export function check(f: File): string {
  if (!ACCEPT.some((x) => f.name.toLowerCase().endsWith(x))) return "This type of file isn’t accepted.";
  if (!f.size) return "This file is empty.";
  return f.size > MAX_EACH ? "This file is over 10 MB." : "";
}

export class Refused extends ApiError { constructor(message: string, public files: { name: string; problem: string }[]) { super(400, message); } }

/** Uses XMLHttpRequest because fetch can't report how much has been sent. */
export function upload(files: File[], user: string, onSent: (share: number) => void, replyTo?: string): { done: Promise<Submission>; stop: () => void } {
  const x = new XMLHttpRequest();
  const done = new Promise<Submission>((ok, no) => {
    x.open("POST", "/api/submissions" + (replyTo ? `?reply_to=${encodeURIComponent(replyTo)}` : "")); x.setRequestHeader("x-user", user); x.responseType = "json";
    x.upload.onprogress = (e) => e.lengthComputable && onSent(e.loaded / e.total);
    x.onerror = () => no(new ApiError(0, "The files didn’t arrive. Check your connection and try again."));
    x.onabort = () => no(new ApiError(0, "Stopped. Nothing was saved."));
    x.onload = () => {
      const r = x.response as { error?: unknown; files?: unknown } | null, text = typeof r?.error === "string" ? r.error : "Something went wrong on the server. Try again.";
      if (x.status < 300 && r) ok(r as unknown as Submission);
      else no(Array.isArray(r?.files) ? new Refused(text, r.files) : new ApiError(x.status, text));
    };
    const body = new FormData(); for (const f of files) body.append("files", f, f.name);
    x.send(body);
  });
  return { done, stop: () => x.abort() };
}
