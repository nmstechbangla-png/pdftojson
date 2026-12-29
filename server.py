#!/usr/bin/env python3
"""
Full-stack Voter List Converter
- Serves the modern HTML frontend
- Provides /api/convert endpoint that runs real OCR + parsing
"""

import os
import io
import json
import tempfile
import traceback
from pathlib import Path
from typing import List

os.environ["TESSDATA_PREFIX"] = "/usr/share/tesseract-ocr/5/tessdata"

from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from converter import process_pdf
from merge import merge, db_bytes, sql_text

app = FastAPI(
    title="Voter List Converter",
    description="Bangladesh Election Commission Voter List PDF → JSON",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent

# Serve static assets (logo etc.)
if (BASE_DIR / "static").is_dir():  # ফোল্ডার না থাকলেও সার্ভার চলবে
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = BASE_DIR / "index.html"
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


@app.post("/api/convert")
async def convert_pdfs(
    files: List[UploadFile] = File(...),
    dpi: int = Form(180),
):
    """
    Accept one or more PDF files, run OCR + parse, return JSON results.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    # Clamp DPI for safety (low RAM environment)
    dpi = max(120, min(dpi, 220))

    results = []

    for f in files:
        if not f.filename.lower().endswith(".pdf"):
            results.append({
                "filename": f.filename,
                "success": False,
                "error": "Only PDF files are supported",
            })
            continue

        try:
            content = await f.read()
            if len(content) < 100:
                raise ValueError("File too small or empty")

            # Run converter
            res = process_pdf(content, filename=f.filename, dpi=dpi)

            clean = {
                "metadata": res.get("metadata", {}),
                "voters": res.get("voters", []),
            }
            dbg = res.get("_debug", {}) or {}

            results.append({
                "filename": f.filename,
                "success": True,
                "data": clean,
                "debug": {
                    "total_voters": len(clean["voters"]),
                    "total_pages": dbg.get("total_pages"),
                    "gender": dbg.get("gender"),
                    "method": dbg.get("method", "unknown"),
                    "legacy_encoding": dbg.get("legacy_encoding"),
                },
            })
        except Exception as e:
            traceback.print_exc()
            results.append({
                "filename": f.filename,
                "success": False,
                "error": str(e),
            })

    return JSONResponse(content={"results": results})


@app.post("/api/export")
def export_merged(payload: dict):
    """সব ফাইলের ফলাফল মিলিয়ে একটি JSON বা .db ফেরত দেয়।"""
    items = payload.get("items") or []
    if not items:
        raise HTTPException(status_code=400, detail="No data")
    merged = merge(items)
    if payload.get("format") == "db":
        body, mime = db_bytes(merged), "application/octet-stream"
    elif payload.get("format") == "sql":
        body, mime = sql_text(merged).encode("utf-8"), "application/sql"
    else:
        body = json.dumps(merged, ensure_ascii=False, indent=2).encode("utf-8")
        mime = "application/json"
    info = merged["metadata"]
    return Response(body, media_type=mime, headers={
        "X-Total-Voters": str(info["total_voters"]),
        "X-Duplicates": str(info["duplicates_removed"]),
    })


@app.get("/encrypt", response_class=HTMLResponse)
async def encrypt_tool():
    return HTMLResponse(content=(BASE_DIR / "encrypt.html").read_text(encoding="utf-8"))


@app.get("/api/health")
async def health():
    return {"status": "ok", "tessdata": os.environ.get("TESSDATA_PREFIX")}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8080, reload=False)
