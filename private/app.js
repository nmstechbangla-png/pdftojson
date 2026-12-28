const $ = (s) => document.querySelector(s);
const el = (tag, text, props = {}) => Object.assign(document.createElement(tag), { textContent: text ?? "", ...props });
const L = { name: "নাম", father_name: "পিতার নাম", mother_name: "মাতার নাম", birth_year: "জন্মসাল (1995)", dob: "জন্মতারিখ (15/08/1995)", voter_no: "ভোটার নম্বর", serial_no: "সিরিয়াল নম্বর", address: "ঠিকানা", occupation: "পেশা", gender: "লিঙ্গ" };
const modes = [["নাম + পিতা", "name father_name"], ["নাম + জন্মসাল", "name birth_year"], ["নাম + জন্মতারিখ", "name dob"], ["ভোটার / সিরিয়াল নং", "voter_no serial_no"], ["পিতা + মাতা + এলাকা", "father_name mother_name"], ["অ্যাডভান্সড", "name father_name mother_name birth_year address occupation gender"]];
let tree = {}, mode = 0, last, offset = 0;

document.documentElement.dataset.theme = localStorage.theme || "dark";
$("#theme").onclick = () => { const r = document.documentElement; localStorage.theme = r.dataset.theme = r.dataset.theme === "dark" ? "light" : "dark"; };
$("#logout").onclick = async () => { await fetch("/api/logout", { method: "POST" }); location.reload(); };

function setMode(i) {
  mode = i;
  [...$("#tabs").children].forEach((b, j) => b.setAttribute("aria-selected", i === j));
  $("#fields").replaceChildren(...modes[i][1].split(" ").map((n) => el("input", "", { name: n, placeholder: L[n] })));
}
$("#tabs").append(...modes.map(([t], i) => el("button", t, { type: "button", role: "tab", onclick: () => setMode(i) })));
setMode(0);

const fill = (s, items) => s.replaceChildren(...items.map(([v, t]) => el("option", t, { value: v })));
function onDiv() { fill($("#dist"), Object.keys(tree[$("#div").value]).map((d) => [d, d])); onDist(); }
function onDist() { fill($("#seat"), tree[$("#div").value][$("#dist").value].map((s) => [s.no, `${s.no} · ${s.name}`])); onSeat(); }
function onSeat() {
  const s = tree[$("#div").value][$("#dist").value].find((x) => x.no === $("#seat").value);
  $("#badge").textContent = s.active ? "Active" : "Not Uploaded";
  $("#badge").className = "badge" + (s.active ? " on" : "");
}
fetch("/api/locations").then((r) => r.json()).then((t) => {
  tree = t; fill($("#div"), Object.keys(t).map((d) => [d, d])); onDiv();
  const all = Object.values(t).flatMap(Object.values).flat();
  $("#count").textContent = `${all.filter((s) => s.active).length} of ${all.length} seats active`;
});
$("#div").onchange = onDiv; $("#dist").onchange = onDist; $("#seat").onchange = onSeat;

function card(v) {
  const rows = [["ভোটার নং", v.voter_no], ["সিরিয়াল", v.serial_no], ["পিতা", v.father_name], ["মাতা", v.mother_name], ["জন্মতারিখ", v.dob], ["পেশা", v.occupation], ["ঠিকানা", v.address], ["এলাকা", [v.village_area, v.ward && "ওয়ার্ড " + v.ward, v.union_pourashava, v.upazila, v.district].filter(Boolean).join(", ")], ["কেন্দ্র", v.center_name], ["আসন", v.seat_no]];
  const a = el("article");
  a.append(el("h4", v.name), ...rows.filter((r) => r[1]).map(([k, x]) => el("p", `${k}: ${x}`)));
  const copy = el("button", "Copy Details", { onclick: async () => { await navigator.clipboard.writeText([v.name, ...rows.filter((r) => r[1]).map((r) => r.join(": "))].join("\n")); copy.textContent = "Copied"; } });
  const bar = el("div", "", { className: "actions" });
  bar.append(copy, ...["JPG", "PNG", "PDF", "Print"].map((t) => el("button", t, { onclick: () => exportSlip(v, rows.filter((r) => r[1]), t) })));
  a.append(bar);
  return a;
}
const SITE = "https://voterlist-nms.vercel.app/";
const FONT = '"Hind Siliguri", "Noto Sans Bengali", sans-serif';

async function drawSlip(v, rows) {
  await Promise.all([400, 600].map((w) => document.fonts.load(`${w} 30px "Hind Siliguri"`, "ভোটার")));
  const W = 1000, c = document.createElement("canvas"), g = c.getContext("2d");
  const font = (size, w = 400) => (g.font = `${w} ${size}px ${FONT}`);
  const wrap = (text, width) => {
    const lines = [""];
    for (const word of String(text).split(/\s+/)) {
      const i = lines.length - 1, next = lines[i] ? `${lines[i]} ${word}` : word;
      if (g.measureText(next).width > width && lines[i]) lines.push(word); else lines[i] = next;
    }
    return lines;
  };
  font(30);
  const body = rows.map(([k, x]) => [k, wrap(x, 600)]);
  font(48, 600);
  const name = wrap(v.name || "", 860);
  const H = 300 + name.length * 64 + body.reduce((n, [, l]) => n + l.length * 46 + 22, 0) + 170;
  c.width = W; c.height = H;
  const text = (t, x, y, color, size, w, align = "left") => { font(size, w); g.fillStyle = color; g.textAlign = align; g.fillText(t, x, y, 900); };
  const orange = g.createLinearGradient(0, 0, W, 0);
  orange.addColorStop(0, "#FF5500"); orange.addColorStop(1, "#FF8C00");

  g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#0A0A0C"; g.fillRect(0, 0, W, 200);
  g.fillStyle = orange; g.fillRect(0, 200, W, 10);
  text("ভোটার তথ্য স্লিপ", W / 2, 100, "#fff", 54, 600, "center");
  text("NMS Voter List Pro", W / 2, 160, "#FF8C00", 30, 600, "center");

  let y = 290;
  for (const line of name) { text(line, W / 2, y, "#17171a", 48, 600, "center"); y += 64; }
  y += 30;
  for (const [k, lines] of body) {
    text(k, 80, y, "#B33C00", 30, 600);
    for (const line of lines) { text(line, 320, y, "#17171a", 30, 400); y += 46; }
    g.fillStyle = "#eee"; g.fillRect(80, y - 20, 840, 2);
    y += 22;
  }
  g.fillStyle = "#0A0A0C"; g.fillRect(0, H - 130, W, 130);
  text(SITE, W / 2, H - 72, "#FF8C00", 32, 600, "center");
  text("NMS Tech Bangla", W / 2, H - 30, "#fff", 24, 400, "center");
  g.strokeStyle = orange; g.lineWidth = 12; g.strokeRect(6, 6, W - 12, H - 12);
  return c;
}

async function exportSlip(v, rows, type) {
  try {
    const c = await drawSlip(v, rows);
    const file = `voter-slip-${String(v.voter_no || v.serial_no || v.id).replace(/[^\p{L}\p{N}-]/gu, "")}`;
    if (type === "JPG" || type === "PNG") {
      el("a", "", { href: c.toDataURL(type === "JPG" ? "image/jpeg" : "image/png", 0.95), download: `${file}.${type.toLowerCase()}` }).click();
    } else if (type === "PDF") {
      const w = 105, h = (c.height * w) / c.width;
      const pdf = new window.jspdf.jsPDF({ unit: "mm", format: [w, h], orientation: h > w ? "p" : "l" });
      pdf.addImage(c.toDataURL("image/jpeg", 0.95), "JPEG", 0, 0, w, h);
      pdf.link(0, h - (130 * w) / c.width, w, (130 * w) / c.width, { url: SITE });
      pdf.save(`${file}.pdf`);
    } else {
      $("#slip")?.remove();
      const img = el("img", "", { id: "slip", alt: "" });
      img.src = c.toDataURL("image/png");
      document.body.append(img);
      await img.decode();
      window.print();
    }
  } catch { $("#status").textContent = "স্লিপ তৈরি করা যায়নি। পেজ রিফ্রেশ করে আবার চেষ্টা করুন।"; }
}

async function run(append) {
  const start = performance.now();
  $("#status").textContent = "খোঁজা হচ্ছে…"; $("#more").hidden = true;
  if (!append) $("#results").replaceChildren();
  try {
    const r = await fetch("/api/search", { method: "POST", body: JSON.stringify({ ...last, offset }) });
    if (r.status === 401) return location.reload();
    const d = await r.json();
    if (!r.ok) return ($("#status").textContent = d.error);
    $("#results").append(...d.rows.map(card));
    offset += d.rows.length; $("#more").hidden = !d.more;
    $("#status").textContent = offset ? `${offset} জন দেখানো হচ্ছে। Found in ${((performance.now() - start) / 1000).toFixed(2)}s via Edge D1` : "কোনো ভোটার পাওয়া যায়নি। বানান বা ফিল্টার বদলে দেখুন।";
  } catch { $("#status").textContent = "সংযোগ পাওয়া যায়নি। আবার চেষ্টা করুন।"; }
}
$("#form").onsubmit = (e) => {
  e.preventDefault();
  last = { seat: $("#seat").value, ...Object.fromEntries(new FormData(e.target)) };
  document.querySelectorAll("[data-loc]").forEach((i) => (last[i.dataset.loc] = i.value));
  offset = 0; run(false);
};
$("#more").onclick = () => run(true);
window.lucide?.createIcons();
