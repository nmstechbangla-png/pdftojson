import fs from "node:fs";
import path from "node:path";
import { checkLogin, cookie, isAuthed } from "../lib/auth.js";
import { locations, search } from "../lib/search.js";
const file = (n) => fs.readFileSync(path.join(process.cwd(), "private", n));
const fails = new Map();

async function body(req) {
  if (req.body) return typeof req.body === "string" ? JSON.parse(req.body) : req.body;
  let s = ""; for await (const c of req) { s += c; if (s.length > 5000) break; }
  return JSON.parse(s || "{}");
}
export default async function handler(req, res) {
  const url = new URL(req.url, "http://x");
  const p = url.searchParams.get("route") ?? url.pathname.slice(1);
  const send = (code, data, type = "application/json") => {
    res.statusCode = code;
    res.setHeader("Content-Type", `${type}; charset=utf-8`);
    res.setHeader("Cache-Control", "no-store");
    res.end(type === "application/json" ? JSON.stringify(data) : data);
  };
  try {
    if (p === "style.css") return send(200, file(p), "text/css"); // needed by the login page, holds no data
    if (p === "api/login" && req.method === "POST") {
      const ip = req.headers["x-forwarded-for"] || req.socket.remoteAddress;
      const f = fails.get(ip) || { n: 0, t: Date.now() };
      if (Date.now() - f.t > 9e5) Object.assign(f, { n: 0, t: Date.now() });
      if (f.n >= 8) return send(429, { error: "Too many attempts. Try again in 15 minutes." });
      const { username, password } = await body(req);
      if (!checkLogin(username, password)) { f.n++; fails.set(ip, f); return send(401, { error: "Wrong username or password." }); }
      fails.delete(ip); res.setHeader("Set-Cookie", cookie()); return send(200, { ok: true });
    }
    if (!isAuthed(req)) return p.startsWith("api/") ? send(401, { error: "Sign in required" }) : send(200, file("login.html"), "text/html");
    if (p === "api/logout" && req.method === "POST") { res.setHeader("Set-Cookie", cookie(true)); return send(200, { ok: true }); }
    if (p === "api/locations") return send(200, locations());
    if (p === "api/search" && req.method === "POST") return send(200, await search(await body(req)));
    if (p === "app.js") return send(200, file(p), "text/javascript");
    if (p === "" || p === "index.html") return send(200, file("index.html"), "text/html");
    send(404, { error: "Not found" });
  } catch (e) {
    if (Array.isArray(e)) return send(e[0], { error: e[1] });
    console.error(e); send(500, { error: "Server error" });
  }
}
