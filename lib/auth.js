import crypto from "node:crypto";
import { USERNAME, PASSWORD, SESSION_HOURS } from "../config.js";
// Changing the password signs everyone out.
const key = crypto.createHash("sha256").update(process.env.SESSION_SECRET || `nms:${USERNAME}:${PASSWORD}`).digest();
const sign = (v) => crypto.createHmac("sha256", key).update(v).digest("base64url");
const same = (a, b) => crypto.timingSafeEqual(crypto.createHash("sha256").update(String(a)).digest(), crypto.createHash("sha256").update(String(b)).digest());
export const checkLogin = (u, p) => same(u, USERNAME) & same(p, PASSWORD);
export function cookie(logout) {
  const exp = String(Date.now() + SESSION_HOURS * 36e5);
  const secure = process.env.VERCEL ? "; Secure" : "";
  return `nms=${logout ? "" : `${exp}.${sign(exp)}`}; HttpOnly; SameSite=Strict; Path=/; Max-Age=${logout ? 0 : SESSION_HOURS * 3600}${secure}`;
}
export function isAuthed(req) {
  const [exp, sig] = (/(?:^|;\s*)nms=([^;]+)/.exec(req.headers.cookie || "")?.[1] || "").split(".");
  return !!sig && same(sig, sign(exp)) && Number(exp) > Date.now();
}
