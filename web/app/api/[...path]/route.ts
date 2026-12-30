/* Mock of the future FastAPI service. Same paths and shapes, in-memory data.
   The x-user header stands in for a signed-in session and is not security. */
import { NextResponse } from "next/server";
import * as db from "@/lib/mock/store";
import { USERS } from "@/lib/users";

type Ctx = { params: Promise<{ path: string[] }> };
async function handle(req: Request, ctx: Ctx) {
  const [root, id, sub, subId, verb] = (await ctx.params).path;
  const user = USERS.find((u) => u.id === req.headers.get("x-user")) ?? USERS[0];
  try {
    if (req.method === "GET") {
      await new Promise((r) => setTimeout(r, 180));
      if (root === "submissions" && !id) return NextResponse.json(db.list());
      if (root === "submissions" && !sub) return NextResponse.json(db.read(id));
      if (root === "submissions" && sub === "record") return NextResponse.json(db.record(id));
      throw new db.ApiError(404, "Not found.");
    }
    const body = await req.json().catch(() => ({}));
    if (root === "reset") { db.reset(); return NextResponse.json({ ok: true }); }
    if (sub === "facts" && subId && req.method === "PATCH") db.correct(id, subId, String(body.value ?? ""), user);
    else if (sub === "broker-email") db.sendEmail(id, body.items ?? [], String(body.body ?? ""), user);
    else if (sub === "ready") db.markReady(id, user);
    else if (sub === "items" && verb === "acknowledge") db.acknowledge(id, subId, user);
    else if (sub === "decisions") db.decide(id, body, user);
    else if (sub === "runs") db.rerun(id);
    else throw new db.ApiError(404, "Not found.");
    return NextResponse.json(db.read(id));
  } catch (e) {
    if (e instanceof db.ApiError) return NextResponse.json({ error: e.message }, { status: e.status });
    throw e;
  }
}
export { handle as GET, handle as POST, handle as PATCH };
