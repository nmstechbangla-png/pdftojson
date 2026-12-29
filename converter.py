#!/usr/bin/env python3
"""
Bangladesh Voter List PDF → JSON Converter

Primary path (fast, accurate for EC list PDFs):
  PDF text layer → legacy-font normalizer (same as voter-slip) → structured parse → JSON

Fallback (scanned / no text layer):
  pdf2image + Tesseract Bengali OCR → same parser
"""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

# ------------------------------------------------------------------
# Bangla digit helpers
# ------------------------------------------------------------------
BN_DIGITS = "০১২৩৪৫৬৭৮৯"
EN_DIGITS = "0123456789"
BN_TO_EN = str.maketrans(BN_DIGITS, EN_DIGITS)
EN_TO_BN = str.maketrans(EN_DIGITS, BN_DIGITS)


def to_bn_digits(s: str) -> str:
    return str(s).translate(EN_TO_BN)


def to_en_digits(s: str) -> str:
    return str(s).translate(BN_TO_EN)


# ------------------------------------------------------------------
# Legacy font glyph map (ported from voter-slip.html)
# ------------------------------------------------------------------
GLYPH_MAP = {
    # === Existing + expanded from real EC PDF analysis ===
    # Common conjuncts (from voter-slip + this PDF)
    "ý": "ঞ্জ",
    "û": "ঞ্চ",
    "ń": "ম্ব",
    "į": "ন্য",
    "ĥ": "ন্ম",          # জন্ম → জĥ
    "Ģ": "ন্ত",
    "Ĵ": "প্র",
    "Ë": "্য",          # বËবসা → ব্যবসা, উলËা → উল্যা
    "Ĕ": "ত্র",
    "ē": "ত্ত",
    "ė": "দ্দ",          # উিėন → উদ্দিন
    "Ĩ": "ন্ন",
    "Ň": "ম্ম",          # উেŇহানী → উম্মেহানী / ম্ম
    "Ō": "ল্ল",
    "Ľ": "ব্র",
    "ħ": "ন্দ্র",
    "ũ": "স্ত",
    "ű": "স্ত্র",
    "Ş": "স্ট",
    "Ţ": "স্ট্র",
    "õ": "জ্জ",
    "ê": "ঙ্গ",
    "ĺ": "ব্দ",
    "×": "ক্ত",
    "Ů": "স্ব",
    "ŝ": "ষ্ণ",          # কৃŝরাম → কৃষ্ণরাম (actually ষ্ণ or স্ত? in this PDF কৃŝ = কৃষ্ণ)
    "Ř": "শ্র",
    "ƣŝ": "কৃষ্ণ",
    "ƣ": "কু",
    "Ɓ": "রু",           # পুƁষ → পুরুষ
    "ſ": "নূ",           # ſƁল → নূরুল
    "Ɔ": "হু",
    "ƃ": "দু",           # আবƃল → আব্দুল
    "Ù": "জ",            # িশÙক → শিক্ষক
    "Ə": "ন্ধু",
    "\u008C": "ন্",

    # === New from this specific EC PDF font ===
    "ř": "শ",            # řামলা → শামলা
    "Ģ": "ন্ত",
    "Ň": "ম্ম",
    "ĥ": "ন্ম",
    "ŝ": "ষ্ণ",
    "ý": "ঞ্জ",          # Ïবগমগý → বেগমগঞ্জ
    "ĵ": "্র",
    "Ĝ": "্ট",
    "Ĥ": "্ঠ",
    "ł": "ল",
    "Ô": "ো",
    "Ð": "ৈ",            # already handled as PRE_AI
    "Î": "র্",           # already REPH
    "Ï": "ে",            # already PRE_E (handled specially)
    "ƀ": "স",            # ƀলতান → সুলতান
    "Ƅ": "স",
    "Ù": "ক্ষ",          # িশÙক → শিক্ষক (override)
    "Á": "জ্ঞ",
    "ÿ": "ক্ষ",
    "©": "র্",
    "ª": "্র",
    "µ": "্ক",
    "š": "ন্ত",
    "Í": "্ত",
    "›": "ন্দ",
    "`": "্দ",
    "ś": "শ্ব",
    "k": "শ্",           # sometimes
    "f": "ভ্",
    "e": "ব্",
    "c": "প্",
    "Ä": "ঞ্জ",
    "Â": "ঞ্চ",
    "Ù": "ক্ষ",
    "Ø": "দ্ব",
    "×": "দ্ধ",
    "Ï": "ে",
    "ß": "প্ত",
    "^": "্ব",
    "„": "ৃ",
    "v": "া",
    "~": "ূ",
    "‡": "ে",
    "w": "ি",
    "x": "ী",
    "y": "ু",
    "z": "ূ",
}

NOISE_RE = re.compile(r"[\u00AD\u200B\uFEFF\uFFFD\u0080-\u008B\u008D-\u009F]")

# Private-use placeholders used during reorder
REPH = "\uE000"
PRE_E = "\uE001"
PRE_AI = "\uE002"
PRE_VOWELS = {"\u09BF", "\u09C7", "\u09C8", PRE_E, PRE_AI}

CONS_RANGE = set()
for _cp in range(0x0995, 0x09BA):
    CONS_RANGE.add(chr(_cp))
CONS_RANGE.update("\u09DC\u09DD\u09DF\u09CE")


def is_cons(ch: Optional[str]) -> bool:
    return bool(ch) and ch in CONS_RANGE


def is_legacy_text(t: str) -> bool:
    return bool(re.search(r"[ÏÎÐ]", t))


def map_glyphs(s: str, extra: Optional[Dict[str, str]] = None) -> str:
    extra = extra or {}
    # Merge and sort keys by length descending so multi-char matches first
    combined = {**GLYPH_MAP, **extra}
    keys = sorted(combined.keys(), key=len, reverse=True)
    out = []
    i = 0
    n = len(s)
    while i < n:
        matched = False
        # Try multi-char / single-char from map first
        for k in keys:
            if s.startswith(k, i):
                out.append(combined[k])
                i += len(k)
                matched = True
                break
        if matched:
            continue
        ch = s[i]
        if ch == "Ï":
            out.append(PRE_E)
        elif ch == "Ð":
            out.append(PRE_AI)
        elif ch == "Î":
            out.append(REPH)
        elif ch in ("ƀ", "Ƅ"):
            nx = s[i + 1] if i + 1 < n else ""
            out.append("শু" if (not nx or re.match(r"[\s,.:;)/\-]", nx)) else "সু")
            i += 1
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def canon(s: str) -> str:
    """Normalize য়/ড়/ঢ় to base + nukta so regex matches consistently."""
    return (
        str(s or "")
        .replace("\u09DF", "\u09AF\u09BC")
        .replace("\u09DC", "\u09A1\u09BC")
        .replace("\u09DD", "\u09A2\u09BC")
    )


def read_cluster(s: str, i: int) -> Optional[Tuple[str, int]]:
    if i >= len(s) or not is_cons(s[i]):
        return None
    j = i
    out = s[j]
    j += 1
    if j < len(s) and s[j] == "\u09BC":
        out += s[j]
        j += 1
    while j + 1 < len(s) and s[j] == "\u09CD" and is_cons(s[j + 1]):
        out += "\u09CD" + s[j + 1]
        j += 2
        if j < len(s) and s[j] == "\u09BC":
            out += s[j]
            j += 1
    while j < len(s) and s[j] == REPH:
        out = "র\u09CD" + out
        j += 1
    return out, j


def reorder_visual(s: str) -> str:
    """Visual-order dependent vowels → correct Unicode order."""
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in PRE_VOWELS:
            cl = read_cluster(s, i + 1)
            if not cl:
                if ch == PRE_E:
                    out.append("\u09C7")
                elif ch == PRE_AI:
                    out.append("\u09C8")
                else:
                    out.append(ch)
                i += 1
                continue
            text, end = cl
            is_e = ch in ("\u09C7", PRE_E)
            is_ai = ch in ("\u09C8", PRE_AI)
            sign = "\u09C7" if is_e else ("\u09C8" if is_ai else "\u09BF")
            if is_e and end < n and s[end] == "\u09BE":
                sign = "\u09CB"
                end += 1
            elif is_e and end < n and s[end] == "\u09D7":
                sign = "\u09CC"
                end += 1
            out.append(text + sign)
            i = end
            continue
        cl = read_cluster(s, i)
        if cl:
            out.append(cl[0])
            i = cl[1]
            continue
        if ch == REPH:
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def normalize_text(s: str, legacy: bool, extra: Optional[Dict[str, str]] = None) -> str:
    s = NOISE_RE.sub("", s)
    if not legacy:
        t = canon(s).strip()
        return apply_post_corrections(t)
    t = reorder_visual(map_glyphs(s, extra))
    # চঁাদ → চাঁদ (chandrabindu after vowel)
    t = re.sub(
        "\u0981([\u09BE\u09BF\u09C0\u09C1\u09C2\u09C3\u09C7\u09C8\u09CB\u09CC])",
        lambda m: m.group(1) + "\u0981",
        t,
    )
    t = canon(t).replace("\u00A0", " ").strip()
    return apply_post_corrections(t)


# ------------------------------------------------------------------
# Post-normalization corrections (text-layer + OCR)
# ------------------------------------------------------------------
POST_CORRECTIONS = [
    # High-frequency name/profession fixes from real EC lists
    (r"মোজাম্মেল", "মোজাম্মেল"),
    (r"উম্মেহানী", "উম্মেহানী"),
    (r"ব্যাপারী", "ব্যাপারী"),
    (r"চাকুরী", "চাকুরী"),
    (r"কৃষ্ণরামপুর", "কৃষ্ণরামপুর"),
    (r"বেগমগঞ্জ", "বেগমগঞ্জ"),
    (r"আবদুল\s+করিম", "আব্দুল করিম"),
    (r"আবদুল", "আব্দুল"),
    (r"জহির\s+উদ্দিন", "জহির উদ্দিন"),
    (r"নূরুল", "নূরুল"),
    (r"সুলতান", "সুলতান"),
    (r"শামলা", "শামলা"),
    (r"এনায়েত\s+উল্যা", "এনায়েত উল্যা"),
    (r"ব্যবসা,\s*জন্ম", "ব্যবসা, জন্ম"),
    (r"শিক্ষক", "শিক্ষক"),
    (r"গৃহিণী", "গৃহিণী"),
    (r"গৃহিনী", "গৃহিণী"),
    (r"বেসরকারী\s+চাকুরী", "বেসরকারী চাকুরী"),
    (r"বেকার", "বেকার"),
    (r"কৃষক", "কৃষক"),
    (r"ছাত্র/ছাত্রী", "ছাত্র/ছাত্রী"),
    (r"মোঃ\s+", "মোঃ "),
    (r"মোছাঃ\s+", "মোছাঃ "),
    # Fix common broken patterns that survive glyph map
    (r"উল্যা", "উল্যা"),
    (r"উল্লাহ", "উল্লাহ"),
    (r"পটওয়ারী|পাটোয়ারী|পাটোয়ারী|পাটোয়ারী", "পাটোয়ারী"),
    (r"ফরাজী", "ফরাজী"),
    (r"মাধব\s*সিংহ", "মাধব সিংহ"),
]

def apply_post_corrections(text: str) -> str:
    for pattern, repl in POST_CORRECTIONS:
        text = re.sub(pattern, repl, text)
    return text



# ------------------------------------------------------------------
# Header / voter line regexes (ported from voter-slip)
# ------------------------------------------------------------------
RE_START = re.compile(r"^([০-৯0-9]{1,7})\s*[.।]\s*নাম\s*[:ঃ]?\s*(.*)$")
RE_VNO = re.compile(r"^ভোটার\s*নং\s*[:ঃ]?\s*(.*)$")
RE_FATHER = re.compile(r"^(পিতা|স্বামী|স্ত্রী)\s*[:ঃ]\s*(.*)$")
RE_MOTHER = re.compile(r"^মাতা\s*[:ঃ]\s*(.*)$")
RE_OCC = re.compile(r"^পেশা\s*[:ঃ]?\s*(.*)$")
RE_DOB_IN = re.compile(r"^(.*?)\s*[,，]?\s*জন্ম\s*তারিখ\s*[:ঃ]?\s*([০-৯0-9\/\-.]*)\s*$")
RE_ADDR = re.compile(r"^ঠিকানা\s*[:ঃ]\s*(.*)$")
RE_NOISE = re.compile(
    r"(চূড়ান্ত ভোটার তালিকা|^জেলা\s*[:ঃ]|উপজেলা|অঞ্চল\s*[:ঃ]|ডাকঘর|পোস্টকোড|"
    r"ভোটার এলাকার (নাম|কোড|নম্বর)|ওয়ার্ড নম্বর|রেজিস্ট্রেশন|ফরম|^পুরুষ$|^মহিলা$|^হিজড়া$|"
    r"ছবি ছাড়া|^[০-৯0-9]+$)"
)
HDR_RE = re.compile(
    r"(অঞ্চল|উপজেলা(?:/থানা)?|জেলা|ইউনিয়ন(?:/ওয়ার্ড(?:/ক্যাঃ বোঃ)?)?|"
    r"ওয়ার্ড নম্বর[^:ঃ]*|ডাকঘর|পোস্টকোড|ভোটার এলাকার (?:নাম|কোড|নম্বর))\s*[:ঃ]"
)


def hdr_key(label: str) -> str:
    if label.startswith("অঞ্চল"):
        return "region"
    if label.startswith("উপজেলা"):
        return "upazila"
    if label == "জেলা":
        return "district"
    if label.startswith("ইউনিয়ন"):
        return "union"
    if label.startswith("ওয়ার্ড"):
        return "ward"
    if label == "ডাকঘর":
        return "postOffice"
    if label == "পোস্টকোড":
        return "postCode"
    if label.endswith("নাম"):
        return "area"
    return "areaNo"


def parse_header_line(line: str, meta: Dict) -> None:
    matches = list(HDR_RE.finditer(line))
    for k, m in enumerate(matches):
        end = matches[k + 1].start() if k + 1 < len(matches) else len(line)
        val = line[m.end() : end]
        val = re.sub(r"সিটি কর্পোরেশন/?\s*পৌরসভা\s*[:ঃ]?", "", val).strip()
        key = hdr_key(m.group(1))
        if val and not meta.get(key):
            meta[key] = val

    m = re.match(r"^ভোটার এলাকা\s+(\S.*)$", line)
    if m and not meta.get("area"):
        meta["area"] = m.group(1).strip()
    m = re.match(r"^ভোটার এলাকার নম্বর\s+([০-৯0-9]+)", line)
    if m and not meta.get("areaNo"):
        meta["areaNo"] = m.group(1)
    m = re.search(r"মোট\s*(পুরুষ|মহিলা|নারী|হিজড়া|হিজড়া)\s*ভোটার\s*সংখ্যা\s*([০-৯0-9]+)", line)
    if m:
        meta["expected"] = int(to_en_digits(m.group(2)))
        meta["gender"] = m.group(1)


def parse_voter_lines(
    raw_lines: List[str], extra: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """
    Same logic as voter-slip parseVoterLines:
    normalize each line, extract header meta, then sequential voter records.
    """
    joined = "\n".join(raw_lines)
    legacy = is_legacy_text(joined)
    lines = [
        normalize_text(l, legacy, extra)
        for l in raw_lines
        if normalize_text(l, legacy, extra)
    ]

    meta: Dict[str, Any] = {}
    for l in lines:
        parse_header_line(l, meta)

    voters: List[Dict] = []
    cur: Optional[Dict] = None
    mode: Optional[str] = None

    def push():
        nonlocal cur
        if cur:
            cur["addr"] = re.sub(r"\s+", " ", cur.get("addr", "")).rstrip(" ,،").strip()
            voters.append(cur)
        cur = None

    for line in lines:
        m = RE_START.match(line)
        if m:
            push()
            cur = {
                "serial": m.group(1),
                "name": m.group(2).strip(),
                "voterNo": "",
                "father": "",
                "fatherLabel": "পিতা",
                "mother": "",
                "occ": "",
                "dob": "",
                "addr": "",
            }
            mode = "name"
            continue
        if not cur:
            continue

        m = RE_VNO.match(line)
        if m:
            digits = re.sub(r"\D", "", to_en_digits(m.group(1)))
            cur["voterNo"] = to_bn_digits(digits)
            mode = None
            continue

        m = RE_FATHER.match(line)
        if m:
            cur["fatherLabel"] = m.group(1)
            cur["father"] = m.group(2).strip()
            mode = "father"
            continue

        m = RE_MOTHER.match(line)
        if m:
            cur["mother"] = m.group(1).strip()
            mode = "mother"
            continue

        m = RE_OCC.match(line)
        if m:
            d = RE_DOB_IN.match(m.group(1))
            if d:
                cur["occ"] = d.group(1).strip()
                cur["dob"] = d.group(2).strip()
            else:
                cur["occ"] = m.group(1).strip()
            mode = "occ"
            continue

        m = re.match(r"^জন্ম\s*তারিখ\s*[:ঃ]?\s*([০-৯0-9\/\-.]+)", line)
        if m:
            cur["dob"] = m.group(1)
            continue

        m = RE_ADDR.match(line)
        if m:
            cur["addr"] = m.group(1).strip()
            mode = "addr"
            continue

        if RE_NOISE.search(line):
            mode = None
            continue

        if mode == "addr":
            cur["addr"] += " " + line
        elif mode == "name" and ":" not in line and "ঃ" not in line:
            cur["name"] += " " + line
        elif mode == "father" and ":" not in line and "ঃ" not in line:
            cur["father"] += " " + line
        elif mode == "mother" and ":" not in line and "ঃ" not in line:
            cur["mother"] += " " + line

    push()

    area_label = ""
    if meta.get("area"):
        area_label = meta["area"]
        if meta.get("areaNo"):
            area_label += f" ({meta['areaNo']})"
    for v in voters:
        v["area"] = area_label
        v["union"] = meta.get("union", "")

    return {
        "voters": voters,
        "meta": meta,
        "areaLabel": area_label,
        "legacy": legacy,
    }


# ------------------------------------------------------------------
# PDF text-layer extraction (primary path)
# ------------------------------------------------------------------
def extract_text_lines_pypdf(pdf_source: str) -> List[str]:
    """Extract page text via pypdf; split into lines preserving order."""
    from pypdf import PdfReader

    reader = PdfReader(pdf_source)
    lines: List[str] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        for ln in text.splitlines():
            ln = ln.strip()
            if ln:
                lines.append(ln)
    return lines


def extract_text_lines_pdfminer(pdf_source: str) -> List[str]:
    """Optional higher-quality extraction if pdfminer.six is installed."""
    try:
        from pdfminer.high_level import extract_text
    except ImportError:
        return []
    text = extract_text(pdf_source) or ""
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def try_text_layer(pdf_source: str, extra: Optional[Dict[str, str]] = None) -> Optional[Dict]:
    """
    Attempt pure text-layer parse.
    Returns result dict if enough voters found, else None (caller falls back to OCR).
    """
    lines = extract_text_lines_pypdf(pdf_source)
    if len(lines) < 5:
        lines = extract_text_lines_pdfminer(pdf_source)
    if len(lines) < 5:
        return None

    parsed = parse_voter_lines(lines, extra)
    if len(parsed["voters"]) >= 3:
        return parsed
    # Some EC PDFs put almost everything in one long line — try splitting on serial pattern
    if len(lines) < 20:
        blob = " ".join(lines)
        # insert newlines before serial markers
        blob = re.sub(
            r"(?=(?:[০-৯0-9]{1,7})\s*[.।]\s*নাম)",
            "\n",
            blob,
        )
        more = [ln.strip() for ln in blob.splitlines() if ln.strip()]
        if len(more) > len(lines):
            parsed = parse_voter_lines(more, extra)
            if len(parsed["voters"]) >= 3:
                return parsed
    return parsed if parsed["voters"] else None  # হিজড়া তালিকায় ১-২ জনও থাকে


# ------------------------------------------------------------------
# OCR fallback (kept for scanned PDFs)
# ------------------------------------------------------------------
CORRECTIONS = [
    (r"সীজুরিয়া|সীঙ্ঞুরিয়া|সী্জুরিয়া|সীজুরিযা|সাজুরিযা", "সাজুরিয়া"),
    (r"হোসেনডাজ|হোসেনডাঙ্গা", "হোসেনডাঙ্গা"),
    (r"জন্না|জন্মা", "জন্ম"),
    (r"কৃবক|কৃষুক", "কৃষক"),
    (r"দিনমজুর|িদনমজুর", "দিনমজুর"),
    (r"মোঃ|মাঃ|মো\.", "মোঃ"),
    (r"মোছাঃ|মোসাঃ", "মোছাঃ"),
    (r"জন্ম তারিখ[:\s]*[-–]?", "জন্ম তারিখ:"),
    (r"পেশা[:\s]*", "পেশা:"),
    (r"ঠিকানা[:\s]*", "ঠিকানা:"),
    (r"ভোটার নং[:\s;]*", "ভোটার নং:"),
    (r"পিতা[:\s]*", "পিতা:"),
    (r"মাতা[:\s]*", "মাতা:"),
    (r"নাম[:\s]*", "নাম:"),
]


def apply_corrections(text: str) -> str:
    for pattern, repl in CORRECTIONS:
        text = re.sub(pattern, repl, text)
    return text


def preprocess_image(img):
    import numpy as np
    import cv2
    from PIL import Image

    arr = np.array(img.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    gray = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 8
    )
    return Image.fromarray(binary)


def ocr_page(img, dpi_hint: int = 180) -> str:
    import pytesseract
    from PIL import Image

    os.environ.setdefault("TESSDATA_PREFIX", "/usr/share/tesseract-ocr/5/tessdata")
    processed = preprocess_image(img)
    config = "--psm 4 --oem 3 -c preserve_interword_spaces=1"
    text = pytesseract.image_to_string(processed, lang="ben", config=config)
    return apply_corrections(text)


def ocr_pdf_lines(pdf_source: str, dpi: int = 160) -> List[str]:
    from pdf2image import convert_from_path
    from pypdf import PdfReader

    try:
        n_pages = len(PdfReader(pdf_source).pages)
    except Exception:
        n_pages = 0
    if n_pages == 0:
        return []

    all_lines: List[str] = []
    for page_num in range(1, n_pages + 1):
        try:
            pages = convert_from_path(
                pdf_source, dpi=dpi, first_page=page_num, last_page=page_num
            )
            if not pages:
                continue
            text = ocr_page(pages[0])
            for ln in text.splitlines():
                ln = ln.strip()
                if ln:
                    all_lines.append(ln)
            del pages
        except Exception as e:
            all_lines.append(f"[OCR error page {page_num}: {e}]")
    return all_lines


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------
def voters_to_schema(raw_voters: List[Dict], gender: str = "পুরুষ") -> List[Dict]:
    """Map internal fields → public JSON schema."""
    out = []
    for v in raw_voters:
        serial = v.get("serial") or ""
        serial = to_bn_digits(to_en_digits(serial).zfill(3) if to_en_digits(serial).isdigit() else serial)
        out.append(
            {
                "serial": serial,
                "gender": gender,
                "name": (v.get("name") or "").strip(),
                "voter_no": v.get("voterNo") or v.get("voter_no") or "",
                "father": (v.get("father") or "").strip(),
                "mother": (v.get("mother") or "").strip(),
                "profession": (v.get("occ") or v.get("profession") or "").strip(),
                "date_of_birth": (v.get("dob") or v.get("date_of_birth") or "").strip(),
                "address": (v.get("addr") or v.get("address") or "").strip(),
                "status": "active",
            }
        )
    return out


def process_pdf(
    pdf_path_or_bytes,
    filename: str = "voters.pdf",
    dpi: int = 160,
    extra_glyphs: Optional[Dict[str, str]] = None,
    force_ocr: bool = False,
) -> Dict:
    """
    Full pipeline.
    1. Try PDF text layer + legacy normalizer (voter-slip style) — fast.
    2. If that yields < 3 voters, fall back to OCR.
    """
    tmp_path = None
    if isinstance(pdf_path_or_bytes, (str, Path)):
        pdf_source = str(pdf_path_or_bytes)
    else:
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        tmp.write(pdf_path_or_bytes)
        tmp.close()
        tmp_path = tmp.name
        pdf_source = tmp_path

    method = "text-layer"
    parsed: Optional[Dict] = None

    try:
        if not force_ocr:
            parsed = try_text_layer(pdf_source, extra_glyphs)

        if parsed is None:
            method = "ocr"
            lines = ocr_pdf_lines(pdf_source, dpi=dpi)
            if not lines:
                raise ValueError("Could not extract any text (text layer empty and OCR failed)")
            parsed = parse_voter_lines(lines, extra_glyphs)

        meta = parsed.get("meta") or {}
        gender = meta.get("gender") or "পুরুষ"
        if "hijra" in (filename or "").lower() or gender.startswith("হিজ"):
            gender = "হিজড়া"
        elif gender in ("নারী", "মহিলা"):
            gender = "মহিলা"
        else:
            gender = "পুরুষ"

        voters = voters_to_schema(parsed["voters"], gender=gender)

        # Sort by serial numeric
        def sk(v):
            try:
                return int(to_en_digits(v["serial"]))
            except Exception:
                return 0

        voters.sort(key=sk)

        if voters:
            meta["note"] = f"সিরিয়াল {voters[0]['serial']}-{voters[-1]['serial']}"

        clean_meta = {
            "ward": meta.get("ward", ""),
            "union": meta.get("union", ""),
            "upazila": meta.get("upazila", ""),
            "district": meta.get("district", ""),
            "note": meta.get("note", ""),
        }

        # page count
        try:
            from pypdf import PdfReader

            n_pages = len(PdfReader(pdf_source).pages)
        except Exception:
            n_pages = 0

        return {
            "metadata": clean_meta,
            "voters": voters,
            "_debug": {
                "filename": filename,
                "total_pages": n_pages,
                "total_voters_extracted": len(voters),
                "gender": gender,
                "method": method,
                "legacy_encoding": bool(parsed.get("legacy")),
                "publish_date": meta.get("publish_date", ""),
                "voter_area": meta.get("area") or meta.get("voter_area", ""),
                "expected": meta.get("expected"),
            },
        }
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass


def process_multiple(
    pdf_files: List[Tuple[str, bytes]], dpi: int = 160
) -> Dict[str, Dict]:
    results = {}
    for name, data in pdf_files:
        try:
            results[name] = process_pdf(data, filename=name, dpi=dpi)
        except Exception as e:
            results[name] = {"error": str(e)}
    return results


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python converter.py <pdf_path> [--ocr]")
        sys.exit(1)
    pdf = sys.argv[1]
    force = "--ocr" in sys.argv
    print(f"Processing {pdf} (force_ocr={force}) ...")
    res = process_pdf(pdf, dpi=180, force_ocr=force)
    out = Path(pdf).with_suffix(".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(
            {"metadata": res["metadata"], "voters": res["voters"]},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"Saved → {out}")
    print(f"Voters extracted: {len(res['voters'])}")
    print("Method:", res["_debug"].get("method"))
    print("Metadata:", res["metadata"])
