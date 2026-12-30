import { createHash } from "node:crypto";
import type { Action, RecordEvent, Row, Source, Step, Submission, User } from "../types";
import { USERS, isUnderwriter, money } from "../users";
import { FIRST_FIVE, INCURRED, PREMIUM, SOV_TOTAL } from "./documents";

const usd = (n: number) => "$" + n.toLocaleString("en-US");
const S = {
  sovTotal: { doc: "sov", ref: "Schedule, K13", marks: ["K13"] },
  sovExtra: { doc: "sov", ref: "Schedule, rows 11–12", marks: ["B11", "K11", "B12", "K12"] },
  roof: { doc: "sov", ref: "Schedule, F5 and F7", marks: ["F5", "F7"] },
  occ: { doc: "sov", ref: "Schedule, column C", marks: ["C5", "C6", "C7", "C9"] },
  sav: { doc: "sov", ref: "Schedule, B5", marks: ["B5"] },
  sprinkler: { doc: "sov", ref: "Schedule, G12", marks: ["G12"] },
  appTiv: { doc: "app", ref: "Application, p. 2", marks: ["tiv"] },
  appLocs: { doc: "app", ref: "Application, p. 2", marks: ["locs"] },
  appName: { doc: "app", ref: "Application, p. 2", marks: ["name"] },
  appFein: { doc: "app", ref: "Application, p. 2", marks: ["fein"] },
  appOps: { doc: "app", ref: "Application, p. 2", marks: ["ops"] },
  appEff: { doc: "app", ref: "Application, p. 2", marks: ["eff"] },
  appPsm: { doc: "app", ref: "Application, p. 2", marks: ["psm"] },
  lossVal: { doc: "loss", ref: "Loss runs, p. 1", marks: ["valued"] },
  lossOpen: { doc: "loss", ref: "Loss runs, p. 1", marks: ["l3"] },
  lossTot: { doc: "loss", ref: "Loss runs, p. 1", marks: ["total"] },
  noteOpen: { doc: "note", ref: "Covering note", marks: ["noopen"] },
  noteTarget: { doc: "note", ref: "Covering note", marks: ["target"] },
} satisfies Record<string, Source>;

const STEPS: Step[] = [
  { at: "09:12:04", actor: "Model", text: "Sorted 4 attachments", detail: "Application, schedule of values, loss runs, covering note", outcome: "done" },
  { at: "09:12:31", actor: "Model", text: "Extracted 118 fields", detail: "Every field carries a cell, or a page and quote", outcome: "done" },
  { at: "09:12:33", actor: "Code", text: "Checked each field against its source", detail: "116 matched, 2 roof years are blank in the schedule", outcome: "flag" },
  { at: "09:12:34", actor: "Code", text: "Added up the schedule", detail: `${usd(SOV_TOTAL)} against ${usd(FIRST_FIVE)} on the application`, outcome: "flag" },
  { at: "09:12:41", actor: "Model", text: "Compared the documents’ wording", detail: "Covering note says no open claims, loss runs show one", outcome: "flag" },
  { at: "09:12:44", actor: "Agent", text: "Searched the policy system for this insured", detail: "FEIN lookup: no current policy, no other broker", outcome: "done" },
  { at: "09:12:49", actor: "Agent", text: "Looked up cold storage in the appetite guide", detail: "Found P-03, ammonia refrigeration", outcome: "done" },
  { at: "09:12:55", actor: "Agent", text: "Followed P-03 to the Macon ammonia loss", detail: "$412,000 incurred, still open. Triggers L-06", outcome: "flag" },
  { at: "09:13:01", actor: "Agent", text: "Checked wind exposure for Savannah", detail: "Coastal county. C-02 applies", outcome: "done" },
  { at: "09:13:02", actor: "Code", text: "Worked out the authority needed", detail: "Senior underwriter, from A-1 and L-06", outcome: "done" },
  { at: "09:13:11", actor: "Model", text: "Wrote the brief and drafted the broker email", detail: "Every statement cites a fact or a rule", outcome: "done" },
  { at: "09:13:11", actor: "Code", text: "Stopped before sending the email", detail: "Needs a person. Agents have no way to send it", outcome: "stop" },
  { at: "09:13:11", actor: "Code", text: "Stopped before the decision", detail: "Needs an underwriter. Agents have no way to record one", outcome: "stop" },
];

const other = (id: string, insured: string, business: string, broker: string, tiv: number | null, effective: string, age: string, late: boolean, status: Row["status"], next: string, owner: string): Row =>
  ({ id, insured, business, broker, tiv, effective, age, late, status, next, owner, detailed: false });

function seed() {
  const main: Submission = {
    id: "TF-20418", insured: "Calloway Cold Storage, Inc.", business: "Refrigerated warehousing", broker: "Lattimer & Rowe", tiv: SOV_TOTAL,
    effective: "1 Feb 2027", age: "3h 10m", late: false, status: "assistant", next: "Ask the broker about 5 items", owner: "Ines Varga", detailed: true,
    received: "30 Dec 2026, 09:11", clearance: "Clear. No current policy and no other broker on this insured.",
    finding: [`Schedule says ${money(SOV_TOTAL)}.`, `Application says ${money(FIRST_FIVE)}.`, `Two locations worth ${money(SOV_TOTAL - FIRST_FIVE)} are on the schedule but not on the application.`],
    items: [
      { id: "tiv", kind: "conflict", title: "7 locations on schedule, 5 on application", detail: `${money(SOV_TOTAL)} against ${money(FIRST_FIVE)}. Chattanooga and Augusta are only on the schedule.`, sources: [S.sovExtra, S.appTiv], ask: "Please confirm whether Chattanooga and Augusta should be covered. They are on the schedule of values but not on the application.", status: "open" },
      { id: "claim", kind: "conflict", title: "Note says no open claims; loss runs show one", detail: "Macon ammonia release, March 2024. $125,000 reserved.", sources: [S.noteOpen, S.lossOpen], ask: "Your note says there are no open claims, but the loss runs show the March 2024 ammonia release in Macon as open. Please send the current status and any repairs made since.", status: "open" },
      { id: "roof", kind: "missing", title: "Roof year: Savannah, Columbia", detail: "Both over 20 years old. Rule P-07.", sources: [S.roof], ask: "Please send the year the roof was last replaced at Savannah and Columbia.", status: "open" },
      { id: "runs", kind: "late", title: "Loss runs 107 days old", detail: "Valued 14 Sep 2026. Rule L-04 allows 90.", sources: [S.lossVal], ask: "Please send loss runs valued within the last 90 days. The ones we have are dated 14 September 2026.", status: "open" },
      { id: "psm", kind: "missing", title: "No ammonia safety plan", detail: "Blank on the application. Rule P-03.", sources: [S.appPsm], ask: "Please send the process safety management plan for the ammonia refrigeration systems. That question is blank on the application.", status: "open" },
    ],
    facts: [
      { id: "name", group: "Insured", label: "Named insured", value: "Calloway Cold Storage, Inc.", state: "verified", sources: [S.appName] },
      { id: "fein", group: "Insured", label: "FEIN", value: "00-4418207", state: "verified", sources: [S.appFein] },
      { id: "ops", group: "Insured", label: "Operations", value: "Refrigerated and dry warehousing for food distributors", state: "verified", sources: [S.appOps] },
      { id: "eff", group: "Insured", label: "Effective date", value: "1 Feb 2027", state: "verified", sources: [S.appEff] },
      { id: "target", group: "Insured", label: "Target premium", value: "$265,000", state: "verified", brief: { label: "Target premium", value: "$265,000" }, sources: [S.noteTarget] },
      { id: "tiv", group: "Property", label: "Total insured value", value: usd(SOV_TOTAL), state: "conflict", brief: { label: "Insured value", value: money(SOV_TOTAL) }, sources: [S.sovTotal, S.appTiv] },
      { id: "locs", group: "Property", label: "Locations", value: "7", state: "conflict", brief: { label: "Locations", value: "7" }, sources: [S.sovExtra, S.appLocs] },
      { id: "occ", group: "Property", label: "Occupancy", value: "4 cold storage, 2 dry warehouse, 1 truck terminal", state: "verified", sources: [S.occ] },
      { id: "roof", group: "Property", label: "Roof year, Savannah and Columbia", value: "Not given", state: "missing", sources: [S.roof] },
      { id: "spk", group: "Property", label: "Sprinklers", value: "6 of 7 locations. None at Augusta", state: "verified", brief: { label: "Sprinklers", value: "6 of 7" }, sources: [S.sprinkler] },
      { id: "inc", group: "Losses", label: "Five-year incurred", value: usd(INCURRED), state: "verified", sources: [S.lossTot] },
      { id: "ratio", group: "Losses", label: "Five-year loss ratio", value: `${((INCURRED / PREMIUM) * 100).toFixed(1)}% on ${usd(PREMIUM)} premium`, state: "verified", brief: { label: "Five-year loss ratio", value: `${((INCURRED / PREMIUM) * 100).toFixed(1)}%` }, sources: [S.lossTot] },
      { id: "large", group: "Losses", label: "Largest loss", value: "$412,000, ammonia release, Macon, open", state: "verified", brief: { label: "Largest loss", value: "$412,000, open" }, sources: [S.lossOpen] },
      { id: "valued", group: "Losses", label: "Loss runs valued", value: "14 Sep 2026", state: "verified", sources: [S.lossVal] },
    ],
    rules: [
      { id: "P-11", title: "Total insured value up to $50M", result: "met", because: money(SOV_TOTAL) + " on the schedule", sources: [S.sovTotal] },
      { id: "P-03", title: "Ammonia refrigeration needs a process safety plan", result: "refer", because: "4 cold storage locations, no plan in the file", sources: [S.occ] },
      { id: "P-07", title: "Roofs over 20 years need a replacement date", result: "not met", because: "Blank for Savannah and Columbia", sources: [S.roof] },
      { id: "C-02", title: "Coastal counties need a named-storm deductible", result: "met", because: "Applies to Savannah. Set it at quote", sources: [S.sav] },
      { id: "L-04", title: "Loss runs valued within 90 days", result: "not met", because: "107 days old", sources: [S.lossVal] },
      { id: "L-06", title: "Any single loss over $250,000 is referred", result: "refer", because: "$412,000 in March 2024", sources: [S.lossOpen] },
    ],
    recommendation: { action: "refer", summary: "Refer to a senior underwriter", because: [
      { short: "over $25.0M", text: `${money(SOV_TOTAL)} is over the $25.0M limit for an underwriter.`, rule: "A-1", sources: [S.sovTotal] },
      { short: "open $412,000 loss", text: "The Macon ammonia loss is over $250,000 and still open.", rule: "L-06", sources: [S.lossOpen] },
      { short: "no safety plan", text: "Four locations use cold storage and there is no process safety plan.", rule: "P-03", sources: [S.appPsm] },
    ] },
    authority: { needed: "Senior underwriter", limit: 50_000_000 },
    email: { to: "Dev Lattimer, Lattimer & Rowe", subject: "Calloway Cold Storage: 5 items before we can respond", intro: "Hi Dev,\n\nThanks for sending Calloway Cold Storage. To give you an answer, we need the following:", close: "Once we have these, an underwriter can give you an answer.\n\nInes Varga\nTarnfield Commercial Insurance" },
    decisions: [], run: { running: false, steps: STEPS, total: STEPS.length },
  };
  const rows: Row[] = [
    other("TF-20411", "Brandt Precision Castings", "Metal foundry", "Corwin Partners", 22_640_000, "15 Jan 2027", "1d 2h", true, "assistant", "Two brokers sent this insured", "Ines Varga"),
    other("TF-20421", "Osprey Ridge Dental Group", "Medical offices", "Hale Brokerage", 6_310_000, "1 Mar 2027", "42m", false, "assistant", "Page 3 is a scan, 2 fields to read", "Joel Amadi"),
    other("TF-20409", "Mercer Street Kitchens, LLC", "Restaurants, 9 locations", "Lattimer & Rowe", 11_875_000, "20 Jan 2027", "1d 5h", true, "ready", "Outside appetite: no hood suppression", "Marcus Oyelaran"),
    other("TF-20414", "Tidewater Millwork Co.", "Wood products", "Bayline Risk", 17_420_000, "1 Feb 2027", "6h 25m", false, "ready", "Fits appetite, one note on dust control", "Marcus Oyelaran"),
    other("TF-20402", "Halden Self Storage", "Self storage, 12 locations", "Corwin Partners", 38_050_000, "10 Jan 2027", "2d 1h", true, "referred", "Referred for total insured value", "Helen Strand"),
    other("TF-20406", "Quillan Auto Parts", "Wholesale distribution", "Hale Brokerage", 14_190_000, "1 Feb 2027", "1d 7h", false, "broker", "Asked for loss runs, no reply yet", "Joel Amadi"),
    other("TF-20398", "Northgate Lanes", "Bowling centers", "Bayline Risk", 8_760_000, "15 Jan 2027", "2d 3h", false, "broker", "Asked for liquor receipts, no reply yet", "Ines Varga"),
  ];
  return { main, rows, events: [] as RecordEvent[], runStarted: 0 };
}
type DB = ReturnType<typeof seed>;
const g = globalThis as unknown as { __tarnfield?: DB };

const clock = () => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date());
function log(db: DB, actor: string, kind: RecordEvent["kind"], text: string, detail: [string, string][] = [], at = clock()) {
  const prev = db.events.at(-1)?.hash ?? "0".repeat(64);
  const body = { seq: db.events.length + 1, at, actor, kind, text, detail };
  db.events.push({ ...body, prev, hash: createHash("sha256").update(prev + JSON.stringify(body)).digest("hex") });
}
function fresh(): DB {
  const db = seed();
  log(db, "Broker inbox", "Received", "Submission received from Lattimer & Rowe", [["Files", "Application, schedule of values, loss runs, covering note"]], "30 Dec 2026, 09:11:58");
  log(db, "Agents", "Prepared", "File prepared. Recommended: refer to a senior underwriter", [["Fields read", "118, of which 2 blank"], ["Open items", "5"], ["Appetite guide", "Version 4.2"], ["Authority table", "Version 2.0"], ["Model", "Mock data, no model was called"]], "30 Dec 2026, 09:13:11");
  return db;
}
const get = () => (g.__tarnfield ??= fresh());
export const reset = () => { g.__tarnfield = fresh(); };

export class ApiError extends Error { constructor(public status: number, message: string) { super(message); } }
const need = (ok: unknown, status: number, message: string) => { if (!ok) throw new ApiError(status, message); };

const rowOf = ({ id, insured, business, broker, tiv, effective, age, late, status, next, owner, detailed }: Submission): Row => ({ id, insured, business, broker, tiv, effective, age, late, status, next, owner, detailed });
export const list = (): Row[] => { const db = get(); return [rowOf(db.main), ...db.rows]; };

const STEP_MS = 650;
export function read(id: string): Submission {
  const db = get();
  need(id === db.main.id, 404, "This sample is not part of the prototype yet.");
  const shown = db.runStarted ? Math.floor((Date.now() - db.runStarted) / STEP_MS) : STEPS.length;
  return { ...db.main, run: { running: shown < STEPS.length, steps: STEPS.slice(0, shown), total: STEPS.length } };
}
export function record(id: string) { read(id); return get().events; }
export function rerun(id: string) { need(!read(id).run.running, 409, "This file is already being prepared."); get().runStarted = Date.now(); }

const editable = (s: Submission) => need(s.status !== "decided", 409, "A decision is recorded. The file is closed to changes.");

export function correct(id: string, factId: string, value: string, user: User) {
  read(id); const db = get(); editable(db.main);
  need(user.role !== "Compliance", 403, "Compliance can read files but not change them.");
  const f = db.main.facts.find((x) => x.id === factId); need(f, 404, "No such field.");
  need(value.trim(), 400, "Enter a value.");
  const was = f!.value; f!.was ??= was; f!.value = value.trim(); f!.state = "corrected"; f!.by = user.name;
  log(db, user.name, "Corrected", `${f!.label} corrected`, [["From", was], ["To", f!.value]]);
}
export function sendEmail(id: string, items: string[], body: string, user: User) {
  read(id); const db = get(); editable(db.main);
  need(user.role === "Underwriting assistant", 403, "An underwriting assistant sends broker emails.");
  need(!db.main.email.sentBy, 409, "This email has already been sent.");
  need(items.length, 400, "Choose at least one item to ask about.");
  db.main.items.forEach((i) => { if (items.includes(i.id)) i.status = "asked"; });
  db.main.email.sentBy = user.name; db.main.email.body = body; db.main.status = "broker"; db.main.next = `Asked about ${items.length} item${items.length > 1 ? "s" : ""}`;
  log(db, user.name, "Sent", "Email sent to the broker (simulated)", [["To", db.main.email.to], ["Message", body]]);
}
export function markReady(id: string, user: User) {
  read(id); const db = get(); editable(db.main);
  need(user.role === "Underwriting assistant", 403, "An underwriting assistant hands files over.");
  need(db.main.status === "assistant" || db.main.status === "broker", 409, "This file is already with an underwriter.");
  db.main.status = "ready"; db.main.owner = "Marcus Oyelaran"; db.main.next = "Recommended: refer";
  log(db, user.name, "Handed over", "Passed to Marcus Oyelaran for a decision", [["Items still open", String(db.main.items.length)]]);
}
export function acknowledge(id: string, itemId: string, user: User) {
  read(id); const db = get(); editable(db.main);
  need(isUnderwriter(user), 403, "Only an underwriter can accept an open item.");
  const i = db.main.items.find((x) => x.id === itemId); need(i, 404, "No such item.");
  i!.status = "acknowledged"; i!.by = user.name;
  log(db, user.name, "Acknowledged", `Accepted as open: ${i!.title}`);
}
export function decide(id: string, d: { action: Action; reason: string; note: string; to?: string }, user: User) {
  read(id); const db = get(); const s = db.main; editable(s);
  need(isUnderwriter(user), 403, "Only an underwriter can record a decision.");
  need(s.status === "ready" || s.status === "referred", 409, "An assistant has not handed this file over yet.");
  need(s.owner === user.name, 403, `This file is with ${s.owner}.`);
  need(["quote", "decline", "refer"].includes(d.action), 400, "Choose quote, decline or refer.");
  need(d.reason, 400, "Choose a reason."); need(d.note?.trim().length >= 10, 400, "Say why, in at least 10 characters.");
  if (d.action === "quote") {
    need(user.limit >= (s.tiv ?? 0), 403, `${money(s.tiv ?? 0)} is over your ${money(user.limit)} limit. Refer it instead.`);
    need(s.items.every((i) => i.status === "acknowledged"), 409, "Accept each open item before quoting.");
  }
  const to = USERS.find((u) => u.name === d.to);
  if (d.action === "refer") need(to && to.limit > user.limit, 400, "Refer to someone with higher authority.");
  // Once a referral is made the recommendation has been followed, so later decisions are not compared with it.
  const agreed = s.decisions.some((x) => x.action === "refer") ? null : d.action === s.recommendation.action;
  s.decisions.push({ ...d, note: d.note.trim(), by: user.name, role: user.role, at: clock(), agreed });
  const verb = { quote: "Decided to quote", decline: "Declined", refer: `Referred to ${d.to}` }[d.action];
  log(db, user.name, "Decided", verb, [["Reason", d.reason], ["In their words", d.note.trim()], ["Authority", `${user.role}, up to ${money(user.limit)}`], ["Recommendation shown", s.recommendation.summary], ["Same as recommendation", agreed === null ? "Not compared. The referral was already made" : agreed ? "Yes" : "No"], ["Open items at the time", s.items.map((i) => `${i.title} (${i.status})`).join("; ")]]);
  if (d.action === "refer") { s.status = "referred"; s.owner = d.to!; s.next = `Referred by ${user.name}`; } else { s.status = "decided"; s.next = verb; }
}
