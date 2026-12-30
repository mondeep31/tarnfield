import { NextResponse, type NextRequest } from "next/server";

/** Sends /api/* to the Python API. Done here rather than in next.config.ts, where rewrites are fixed at build time,
    so one image can run anywhere with API_URL set when it starts. */
export function proxy(req: NextRequest) {
  return NextResponse.rewrite(new URL(req.nextUrl.pathname + req.nextUrl.search, process.env.API_URL || "http://127.0.0.1:8100"));
}
export const config = { matcher: "/api/:path*" };
