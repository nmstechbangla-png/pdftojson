"""নির্বাচন কমিশনের ভোটার তালিকার এমবেডেড 'Bangla' ফন্ট থেকে নির্ভুল লেখা।

PDF-এর টেক্সট লেয়ারে যুক্তাক্ষরের Unicode নেই, তাই গ্লিফ নম্বর (CID) থেকে সরাসরি পড়া হয়।
"""
import re

from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdffont import PDFUnicodeNotDefined
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage

_PAIRS = """128 ঙ্|139 ধ্|140 ন্|142 ফ্|150 ষ্|203 ্য|204 ্র|209 ক্ক|210 ক্ট|212 ক্স|215 ক্ত|216 ক্র|217 ক্ষ
218 ক্ষ্ম|229 গ্র|234 ঙ্গ|238 চ্চ|245 জ্জ|248 জ্ঞ|251 ঞ্চ|253 ঞ্জ|254 ঞ্চ|256 ট্র|259 ড্র|272 ত্ন|275 ত্ত
276 ত্র|279 দ্দ|281 দ্র|283 দ্ব|284 দ্ধ|290 ন্ত|292 ন্দ|293 ন্ম|294 ন্ধ|295 ন্দ্র|296 ন্ন|297 ন্স|302 ন্ত্র
303 ন্য|304 প্ত|305 প্ল|306 প্প|307 প্ন|308 প্র|314 ব্দ|316 ব্ব|317 ব্র|322 ম্প|324 ম্ব|325 ম্ভ|326 ম্র
327 ম্ম|332 ল্ল|336 ল্প|344 শ্র|345 শ্য|347 শ্ব|349 ষ্ণ|350 ষ্ট|353 ষ্প|354 ষ্ট্র|360 স্ট|361 স্ত|363 স্ন
366 স্ব|367 স্ম|368 স্র|369 স্ত্র|376 হ্ম|381 গু|382 ন্তু|383 নু|384 সু|385 রু|386 রু|387 দু|388 শু|389 হৃ
390 হু|398 স্তু|399 ন্ধু|419 কু"""
GLYPHS = {int(a): b for a, b in (p.split(" ", 1) for p in re.split(r"[|\n]", _PAIRS))}
GLYPHS.update({206: "\uE000", 207: "\uE001", 208: "\uE002"})  # রেফ, ে, ৈ (দৃশ্যক্রম)


class _Collect(PDFTextDevice):
    def __init__(self, rsrc):
        super().__init__(rsrc)
        self.chars, self.unknown, self.found = [], set(), False

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, gs):
        width = font.char_width(cid) * fontsize * scaling
        a, b, _, _, x, y = matrix
        if b == 0:  # তির্যক জলছাপ বাদ
            ec = font.is_multibyte() and str(font.fontname).endswith("Bangla")
            text = GLYPHS.get(cid) if ec else None
            if text is None:
                try:
                    text = font.to_unichr(cid)
                except PDFUnicodeNotDefined:
                    self.unknown.add(cid)
                    text = "\uFFFD"
            self.found = self.found or ec
            self.chars.append((x, y, a * width, text))
        return width


def extract_lines(path, reorder, unknown=None):
    """সঠিক ক্রমের লাইন; এই ফন্ট না হলে None। reorder = converter.reorder_visual"""
    rsrc = PDFResourceManager()
    device = _Collect(rsrc)
    interpreter = PDFPageInterpreter(rsrc, device)
    lines = []
    with open(path, "rb") as fh:
        for page in PDFPage.get_pages(fh):
            device.chars = []
            interpreter.process_page(page)
            width = page.mediabox[2] - page.mediabox[0]  # ঘর শুরু ≈ ৮%, ৩৬%, ৬৫%
            segments = []  # [x0, y, x1, text]
            for x, y, w, t in device.chars:
                s = segments[-1] if segments else None
                if s and abs(s[1] - y) < 2 and -3 < x - s[2] < 8:
                    s[2], s[3] = x + w, s[3] + t
                else:
                    segments.append([x, y, x + w, t])
            first = max((s[1] for s in segments
                         if re.match(r"\s*[০-৯]{3,}\s*\.", s[3])), default=None)
            if first is None:
                head, body = segments, []
            else:
                head = [s for s in segments if s[1] > first + 2]
                body = [s for s in segments if s[1] <= first + 2]
            # নিচের স্বাক্ষর ও পাতা নম্বরের অংশ বাদ
            foot = max((s[1] for s in body if "অফিসার" in reorder(s[3])), default=None)
            if foot is not None:
                body = [s for s in body if s[1] > foot + 10]
            body = [s for s in body if not re.search("কর.?তন করা হয়|কর্তন করা", reorder(s[3]))]  # কাটা ভোটারের ঘর
            body = [s for s in body if not re.fullmatch(r"\s*[০-৯]+\s*\.?\s*", s[3])]  # একা থাকা নম্বর
            head.sort(key=lambda s: (-round(s[1]), s[0]))
            body.sort(key=lambda s: (int((s[0] - 0.06 * width) // (0.28 * width)), -round(s[1]), s[0]))
            for s in head + body:
                text = reorder(s[3]).replace("ষ্ঞ", "ষ্ণ").strip()
                if text:
                    lines.append(text)
    if unknown is not None:
        unknown.update(device.unknown)
    return lines if device.found else None
