export type DocId = "sov" | "app" | "loss" | "note";
/** `marks` are ids of the cells or passages to highlight in the document viewer. */
export type Source = { doc: DocId; ref: string; marks: string[] };
export type FactState = "verified" | "conflict" | "missing" | "corrected";
export type Fact = { id: string; group: "Insured" | "Property" | "Losses"; label: string; value: string; state: FactState; sources: Source[]; brief?: { label: string; value: string }; was?: string; by?: string };
export type OpenItem = { id: string; kind: "conflict" | "missing" | "late"; title: string; detail: string; sources: Source[]; ask: string; status: "open" | "asked" | "acknowledged"; by?: string };
export type Rule = { id: string; title: string; result: "met" | "refer" | "not met"; because: string; sources: Source[] };
export type Step = { at: string; actor: "Code" | "Model" | "Agent"; text: string; detail: string; outcome: "done" | "flag" | "stop" };
export type Status = "assistant" | "broker" | "ready" | "referred" | "decided";
export type Action = "quote" | "decline" | "refer";
export type User = { id: string; name: string; role: "Underwriting assistant" | "Underwriter" | "Senior underwriter" | "Compliance"; limit: number };
export type Decision = { action: Action; by: string; role: string; reason: string; note: string; to?: string; at: string; agreed: boolean | null };
export type Row = { id: string; insured: string; business: string; broker: string; tiv: number | null; effective: string; age: string; late: boolean; status: Status; next: string; owner: string; detailed: boolean };
export type Submission = Row & {
  finding: string[]; received: string; clearance: string;
  facts: Fact[]; items: OpenItem[]; rules: Rule[];
  recommendation: { action: Action; summary: string; because: { short: string; text: string; rule?: string; sources: Source[] }[] };
  authority: { needed: string; limit: number };
  email: { to: string; subject: string; intro: string; close: string; sentBy?: string; body?: string };
  decisions: Decision[]; run: { running: boolean; steps: Step[]; total: number };
};
export type RecordEvent = { seq: number; at: string; actor: string; kind: "Received" | "Prepared" | "Corrected" | "Sent" | "Handed over" | "Acknowledged" | "Decided"; text: string; detail: [string, string][]; hash: string; prev: string };
