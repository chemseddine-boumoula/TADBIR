import { SignJWT, jwtVerify } from "jose";

export const COOKIE = "tadbir_session";
const key = () => new TextEncoder().encode(process.env.AUTH_SECRET ?? "");

export async function createToken() {
  return new SignJWT({ role: "admin" })
    .setProtectedHeader({ alg: "HS256" })
    .setExpirationTime("12h")
    .sign(key());
}

export async function verifyToken(token?: string) {
  if (!token) return false;
  try {
    await jwtVerify(token, key());
    return true;
  } catch {
    return false;
  }
}
