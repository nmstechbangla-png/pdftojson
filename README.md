# Bangladesh Voter List Converter

বাংলাদেশ নির্বাচন কমিশনের চূড়ান্ত ভোটার তালিকা PDF → JSON কনভার্টার।

## কিভাবে কাজ করে (voter-slip স্টাইল)

1. **প্রাথমিক পথ (দ্রুত ও সঠিক)**  
   PDF-এর টেক্সট লেয়ার পড়া → পুরনো (non-Unicode) ফন্ট এনকোডিং নরমালাইজ (`GLYPH_MAP` + visual-order vowel reorder — একই লজিক যা voter-slip মেকারে আছে) → স্ট্রাকচার্ড পার্স → JSON।

2. **ফলব্যাক**  
   টেক্সট লেয়ার খালি/স্ক্যানড হলে: pdf2image + Tesseract Bengali OCR → একই পার্সার।

এতে বেশিরভাগ EC ভোটার তালিকা PDF সেকেন্ডে JSON হয়; OCR শুধু প্রয়োজনে চলে।

## Features

- Modern HTML frontend (login + drag-drop upload)
- FastAPI backend
- Legacy font encoding + যুক্তাক্ষর corrections (voter-slip থেকে পোর্ট)
- Multi-PDF support
- Standard JSON schema (`metadata` + `voters[]` with `status: "active"`)

## Login

- Username: `nmsadmin`
- Password: `password`

## Setup

```bash
# System packages (OCR fallback এর জন্য)
sudo apt-get update
sudo apt-get install -y tesseract-ocr tesseract-ocr-ben poppler-utils

# Python
cd voter_list_converter
pip install -r requirements.txt

export TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
```

## Run

```bash
cd voter_list_converter
export TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
python server.py
```

Open: **http://localhost:8080**

CLI:

```bash
python converter.py path/to/list.pdf
# force OCR:
python converter.py path/to/list.pdf --ocr
```

## API

`POST /api/convert` — multipart form, field `files` (one or more PDF), optional `dpi` (OCR fallback only).

Response includes `debug.method`: `"text-layer"` or `"ocr"`.

## Backend changes (summary)

| আগে | এখন |
|-----|-----|
| সবসময় OCR (ধীর, RAM বেশি) | আগে টেক্সট লেয়ার + legacy normalizer |
| voter-slip এর গ্লিফ/রিঅর্ডার নেই | `GLYPH_MAP`, `reorder_visual`, `parse_voter_lines` পোর্ট করা |
| UI | অপরিবর্তিত (`index.html` + login) |

`server.py` / `index.html` একই API কন্ট্রাক্ট ব্যবহার করে — মূল পরিবর্তন `converter.py`-তে।

## একত্রিত আউটপুট (JSON / .db)

লগইনের পর টুল বেছে নিন, সব PDF একসাথে দিন, একটি `voters_merged.json` বা `voters_merged.db` পাবেন।

কমান্ড লাইনে পুরো ফোল্ডার:

```bash
python merge.py pdf_folder        # JSON
python merge.py pdf_folder --db   # SQLite
python merge.py pdf_folder --sql  # SQL
```
