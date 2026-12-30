"use client";

/** For a failed action whose button may be far from any message on the page. Problems with a field or a file are shown beside it instead. */
export function Toast({ text, close }: { text: string; close: () => void }) {
  return <div className="toast-area" role="alert">{text && <div className="toast"><p>{text}</p><button className="link" onClick={close}>Dismiss</button></div>}</div>;
}
