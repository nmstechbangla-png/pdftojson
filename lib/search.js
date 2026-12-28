import { CLOUDFLARE_CONFIG as CF, CONSTITUENCY_DATABASES as DB } from "../d1-config.js";
const seats = Object.values(DB).flatMap(Object.values).flat();
export const locations = () => Object.fromEntries(Object.entries(DB).map(([d, ds]) => [d,
  Object.fromEntries(Object.entries(ds).map(([n, l]) => [n, l.map((s) => ({ no: s.seatNo, name: s.seatName, active: !!s.d1DatabaseId }))]))]));

const norm = (s) => String(s ?? "").slice(0, 100).normalize("NFC").replace(/[\u200B-\u200D]/g, "").trim();
const en = (s) => s.replace(/[০-৯]/g, (c) => "০১২৩৪৫৬৭৮৯".indexOf(c));
const bn = (s) => s.replace(/\d/g, (c) => "০১২৩৪৫৬৭৮৯"[c]);
// Same Unicode normalization on the stored column (য়, ড়, ঢ়, zero-width joiners).
const col = (c) => `replace(replace(replace(replace(replace(COALESCE(${c},''),char(2527),char(2479,2492)),char(2524),char(2465,2492)),char(2525),char(2466,2492)),char(8204),''),char(8205),'')`;

export async function search(q) {
  const seat = seats.find((s) => s.seatNo === q.seat);
  if (!seat) throw [400, "আসন নির্বাচন করুন"];
  if (!seat.d1DatabaseId) throw [409, "এই আসনের ডাটাবেস আপলোড করা হয়নি"];
  const where = [], params = [];
  // instr() instead of LIKE: D1 limits LIKE patterns to 50 bytes, too short for Bengali names.
  const has = (c, v) => { for (const t of norm(v).split(/\s+/).filter(Boolean).slice(0, 5)) { where.push(`instr(${col(c)}, ?) > 0`); params.push(t); } };
  const any = (sql, vals) => { where.push(`(${vals.map(() => sql).join(" OR ")})`); params.push(...vals); };
  for (const f of ["name", "father_name", "mother_name", "upazila", "union_pourashava", "village_area", "address", "occupation"]) if (q[f]) has(f, q[f]);
  for (const f of ["ward", "voter_no", "serial_no", "gender"]) if (q[f]) { const v = norm(q[f]); any(`CAST(${f} AS TEXT) = ?`, [...new Set([v, en(v), bn(en(v))])]); }
  if (q.birth_year) { const y = en(norm(q.birth_year)); any("instr(dob, ?) > 0", [y, bn(y)]); }
  if (q.dob) {
    const v = en(norm(q.dob));
    let m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(v), y, mo, d;
    if (m) [, y, mo, d] = m;
    else if ((m = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(v))) [, d, mo, y] = m;
    else throw [400, "জন্মতারিখ লিখুন: 15/08/1995"];
    d = d.padStart(2, "0"); mo = mo.padStart(2, "0");
    const f = [`${d}/${mo}/${y}`, `${d}-${mo}-${y}`, `${y}-${mo}-${d}`];
    any("dob = ?", [...f, ...f.map(bn)]);
  }
  if (!where.length) throw [400, "অন্তত একটি তথ্য লিখুন"];
  const offset = Math.max(0, parseInt(q.offset) || 0);
  const account = process.env.CF_ACCOUNT_ID || CF.accountId, token = process.env.CF_API_TOKEN || CF.apiToken;
  const r = await fetch(`https://api.cloudflare.com/client/v4/accounts/${account}/d1/database/${seat.d1DatabaseId}/query`, {
    method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ sql: `SELECT * FROM voters WHERE ${where.join(" AND ")} ORDER BY id LIMIT 21 OFFSET ${offset}`, params }),
  });
  const data = await r.json();
  if (!data.success) { console.error(data.errors); throw [502, "ডাটাবেস থেকে উত্তর পাওয়া যায়নি। টোকেন ও Database ID যাচাই করুন"]; }
  const rows = data.result[0].results;
  return { rows: rows.slice(0, 20), more: rows.length > 20 };
}
