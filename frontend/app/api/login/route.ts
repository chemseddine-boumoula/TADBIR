import { NextResponse } from "next/server";
import { COOKIE, createToken } from "../../../lib/auth";

export async function POST(req: Request) {
  const body = await req.json().catch(() => ({}));
  const user = String(body.username ?? "");
  const pass = String(body.password ?? "");
  const wantUser = process.env.ADMIN_USERNAME ?? "";
  const wantPass = process.env.ADMIN_PASSWORD ?? "";
  const ok = wantPass !== "" && user === wantUser && pass === wantPass;
  if (!ok) {
    return NextResponse.json({ error: "invalid" }, { status: 401 });
  }
  const res = NextResponse.json({ ok: true });
  res.cookies.set(COOKIE, await createToken(), {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 12,
  });
  return res;
}
