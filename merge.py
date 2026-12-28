#!/usr/bin/env python3
"""অনেকগুলো ভোটার তালিকা মিলিয়ে একটি JSON বা SQLite (.db) ফাইল।

CLI:  python merge.py <pdf ফোল্ডার> [--db | --sql]
"""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

META = ["ward", "union", "upazila", "district"]
FIELDS = ["serial", "gender", "name", "voter_no", "father", "mother",
          "profession", "date_of_birth", "address", "status"]
BN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def merge(items):
    """items: [{"filename": str, "data": {"metadata": {}, "voters": []}}]"""
    voters, sources, seen, duplicates = [], [], set(), 0
    for item in items:
        meta = item["data"].get("metadata", {})
        added = 0
        for v in item["data"].get("voters", []):
            # ভোটার নম্বর ও নাম দুটোই মিললে তবেই ডুপ্লিকেট
            key = (str(v.get("voter_no", "")).translate(BN), v.get("name", ""))
            if key[0]:
                if key in seen:
                    duplicates += 1
                    continue
                seen.add(key)
            row = {f: v.get(f, "") for f in FIELDS}
            row.update({k: meta.get(k, "") for k in META})
            row["source_file"] = item["filename"]
            voters.append(row)
            added += 1
        sources.append({"filename": item["filename"], "total": added,
                        **{k: meta.get(k, "") for k in META}})
    top = {k: ", ".join(dict.fromkeys(s[k] for s in sources if s[k])) for k in META}
    top.update(total_voters=len(voters), total_files=len(sources),
               duplicates_removed=duplicates, sources=sources)
    return {"metadata": top, "voters": voters}


def write_db(merged, path):
    cols = FIELDS + META + ["source_file"]
    quoted = ", ".join(f'"{c}"' for c in cols)  # "union" SQL-এর সংরক্ষিত শব্দ
    con = sqlite3.connect(path)
    try:
        with con:
            con.execute("DROP TABLE IF EXISTS voters")
            con.execute("DROP TABLE IF EXISTS sources")
            con.execute(f"CREATE TABLE voters (id INTEGER PRIMARY KEY, {quoted})")
            con.executemany(
                f"INSERT INTO voters ({quoted}) VALUES ({', '.join('?' * len(cols))})",
                [[v.get(c, "") for c in cols] for v in merged["voters"]])
            scols = ["filename", "total"] + META
            sq = ", ".join(f'"{c}"' for c in scols)
            con.execute(f"CREATE TABLE sources ({sq})")
            con.executemany(f"INSERT INTO sources VALUES ({', '.join('?' * len(scols))})",
                            [[s[c] for c in scols] for s in merged["metadata"]["sources"]])
            for c in ("voter_no", "name", "ward"):
                con.execute(f'CREATE INDEX idx_{c} ON voters("{c}")')
    finally:
        con.close()


def sql_text(merged):
    """MySQL/MariaDB ও SQLite দুটিতেই ইমপোর্ট করার মতো .sql"""
    def q(v):
        if isinstance(v, int):
            return str(v)
        return "'" + str(v).replace("\\", "/").replace("'", "''") + "'"

    def table(name, cols, rows):
        defs = ", ".join(
            f"`{c}` " + ("INTEGER PRIMARY KEY" if c == "id" else
                         "VARCHAR(255)" if c in ("voter_no", "name", "ward") else "TEXT")
            for c in cols)
        names = ", ".join(f"`{c}`" for c in cols)
        out = [f"DROP TABLE IF EXISTS `{name}`;", f"CREATE TABLE `{name}` ({defs});"]
        out += [f"INSERT INTO `{name}` ({names}) VALUES ({', '.join(map(q, r))});" for r in rows]
        return out

    cols = FIELDS + META + ["source_file"]
    scols = ["filename", "total"] + META
    lines = ["/*!40101 SET NAMES utf8mb4 */;", "BEGIN;"]
    lines += table("voters", ["id"] + cols,
                   [[i] + [v.get(c, "") for c in cols] for i, v in enumerate(merged["voters"], 1)])
    lines += table("sources", scols,
                   [[s[c] for c in scols] for s in merged["metadata"]["sources"]])
    lines += [f"CREATE INDEX idx_{c} ON `voters` (`{c}`);" for c in ("voter_no", "name", "ward")]
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def db_bytes(merged):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        write_db(merged, path)
        return Path(path).read_bytes()
    finally:
        os.unlink(path)


if __name__ == "__main__":
    from converter import process_pdf

    if len(sys.argv) < 2:
        sys.exit("Usage: python merge.py <pdf_folder> [--db | --sql]")
    items = []
    root = Path(sys.argv[1])
    for pdf in sorted(root.rglob("*")):
        if not pdf.is_file() or pdf.suffix.lower() != ".pdf" or pdf.name.startswith("._"):
            continue
        try:
            items.append({"filename": pdf.relative_to(root).as_posix(), "data": process_pdf(str(pdf), dpi=180)})
            print("OK  ", pdf.name)
        except Exception as e:
            print("FAIL", pdf.name, e)
    if not items:
        sys.exit("কোনো PDF প্রসেস হয়নি")
    merged = merge(items)
    if "--db" in sys.argv:
        write_db(merged, "voters_merged.db")
    elif "--sql" in sys.argv:
        Path("voters_merged.sql").write_text(sql_text(merged), encoding="utf-8")
    else:
        Path("voters_merged.json").write_text(
            json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print("মোট ভোটার:", len(merged["voters"]))
