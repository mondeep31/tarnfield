/** Mirrors api/tarnfield/contract.py. Change that first. */
export type DocKind = "application" | "schedule" | "loss_runs" | "covering_note" | "other";
export type Action = "quote" | "decline" | "refer";
export type Status = "preparing" | "failed" | "assistant" | "broker" | "ready" | "referred" | "decided";

export type Source = { kind: "file" | "record" | "guide"; file: string; label: string; page: number | null; sheet: string | null; cells: string[]; quote: string };
export type Fact = {
  id: string; group: "Insured" | "Property" | "Liability" | "Losses"; label: string; value: string;
  state: "verified" | "unverified" | "conflict" | "missing" | "corrected";
  problem: string; sources: Source[]; headline: string | null; was: string | null; by: string | null;
};
export type Item = {
  id: string; kind: "conflict" | "missing" | "old" | "unverified"; title: string; detail: string; sources: Source[];
  ask: string | null; status: "open" | "asked" | "acknowledged"; by: string | null;
};
export type Finding = {
  id: string; headline: string; detail: string; link: "certain" | "likely" | "possible"; rules: string[]; sources: Source[];
  ask: string | null; quotes_checked: boolean; problem: string;
};
export type Rule = { id: string; title: string; result: "met" | "refer" | "not met" | "decline"; because: string; sources: Source[] };
export type Reason = { short: string; text: string; rule: string | null; sources: Source[] };
export type Recommendation = { action: Action; summary: string; because: Reason[] };
export type ValueBar = { label: string; total: number; parts: number[]; extra_from: number | null };
export type Email = { to: string; subject: string; intro: string; close: string; sent_by: string | null; body: string | null };
export type Step = { at: string; actor: "Code" | "Model" | "Agent"; text: string; detail: string; outcome: "done" | "flag" | "stop" };
export type ModelCall = { step: string; model: string; request_id: string | null; input_tokens: number; output_tokens: number };
export type File = { name: string; kind: DocKind };
export type Prepared = {
  id: string; insured: string; business: string; broker: string; broker_contact: string; effective: string;
  tiv: number | null; badge: string | null; finding: string; files: File[]; facts: Fact[]; items: Item[]; findings: Finding[];
  rules: Rule[]; recommendation: Recommendation; authority: string | null; bars: ValueBar[]; email: Email;
  steps: Step[]; calls: ModelCall[]; guide_version: string; authority_version: string;
};
export type Decision = { action: Action; by: string; role: string; reason: string; note: string; to: string | null; at: string; agreed: boolean | null };
export type Row = {
  id: string; insured: string; business: string; broker: string; tiv: number | null; effective: string;
  received: string; late: boolean; fit: "outside" | "complete" | ""; status: Status; next: string; owner: string;
};
export type Run = { state: "queued" | "running" | "done" | "failed"; steps: Step[]; error: string | null };
export type Change = { kind: "recommendation" | "authority" | "new" | "settled" | "answer"; label: string; was: string; now: string; why: string; sources: Source[] };
export type Reply = { at: string; files: string[]; changes: Change[] };
export type Submission = Row & { prepared: Prepared | null; decisions: Decision[]; run: Run; reply: Reply | null; goes_to: string };
export type RecordEvent = {
  seq: number; at: string; actor: string; kind: "Received" | "Prepared" | "Failed" | "Corrected" | "Sent" | "Handed over" | "Acknowledged" | "Decided";
  text: string; detail: [string, string][]; hash: string; prev: string;
};

/* Shapes the API serves that contract.py does not name. See CONTRACT.md. */
export type SheetFile = { sheets: { name: string; rows: { row: number; cells: { ref: string; value: string | number | boolean | null }[] }[] }[] };
export type Reference = { ref: string; title: string; lines: [string, string][] };
export type User = { id: string; name: string; role: "Underwriting assistant" | "Underwriter" | "Senior underwriter" | "Chief Underwriting Officer" | "Compliance"; limit: number };
