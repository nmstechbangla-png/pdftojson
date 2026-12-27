#!/usr/bin/env python3
"""
Bangladesh Election Commission Voter List PDF → JSON Converter
Web UI with simple login (nmsadmin / password)
"""

import os
import json
import io
import zipfile
from pathlib import Path

# Ensure Tesseract finds Bengali data
os.environ["TESSDATA_PREFIX"] = "/usr/share/tesseract-ocr/5/tessdata"

import streamlit as st

# Local converter
from converter import process_pdf

# ------------------------------------------------------------------
# Auth
# ------------------------------------------------------------------
VALID_USER = "nmsadmin"
VALID_PASS = "password"

def check_login():
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    return st.session_state.logged_in

def login_page():
    st.set_page_config(page_title="Voter List Converter", page_icon="🗳️", layout="centered")
    st.markdown("""
    <style>
    .main { background: linear-gradient(135deg, #f5f7fa 0%, #e4e8f0 100%); }
    .stTextInput > div > div > input { border-radius: 8px; }
    .stButton > button { border-radius: 8px; background: #1a56db; color: white; width: 100%; }
    </style>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("## 🗳️ Voter List Converter")
        st.markdown("বাংলাদেশ নির্বাচন কমিশনের ভোটার তালিকা PDF → JSON")
        st.divider()
        with st.form("login_form"):
            user = st.text_input("Username", placeholder="nmsadmin")
            pwd = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Sign in")
            if submitted:
                if user == VALID_USER and pwd == VALID_PASS:
                    st.session_state.logged_in = True
                    st.rerun()
                else:
                    st.error("Invalid username or password")
        st.caption("Demo credentials: nmsadmin / password")

def main_app():
    st.set_page_config(page_title="Voter List Converter", page_icon="🗳️", layout="wide")
    st.markdown("""
    <style>
    .stButton > button { border-radius: 8px; }
    </style>
    """, unsafe_allow_html=True)

    # Header
    col_h1, col_h2 = st.columns([4, 1])
    with col_h1:
        st.title("🗳️ Voter List PDF → JSON")
        st.caption("বাংলাদেশ নির্বাচন কমিশন • ছবি ছাড়া ভোটার তালিকা কনভার্টার")
    with col_h2:
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.rerun()

    st.divider()

    # Sidebar options
    with st.sidebar:
        st.header("Settings")
        dpi = st.slider("OCR DPI (higher = better accuracy, slower)", 120, 300, 180, 10)
        st.info("Recommended: 180–220 for balance. 250+ needs more RAM.")
        st.markdown("---")
        st.markdown("**Supported**")
        st.markdown("- Male / Female lists (Form-1 without photo)")
        st.markdown("- Multi-column layout")
        st.markdown("- Multiple PDFs at once")
        st.markdown("---")
        st.caption("All PDFs follow the same fixed format from Bangladesh Election Commission.")

    # Upload
    uploaded = st.file_uploader(
        "Upload one or more Voter List PDFs",
        type=["pdf"],
        accept_multiple_files=True,
        help="Same format as the official চূড়ান্ত ভোটার তালিকা (পুরুষ/মহিলা, ছবি ছাড়া)"
    )

    if not uploaded:
        st.info("👆 PDF আপলোড করুন। প্রসেস শেষে JSON ডাউনলোড পাবেন।")
        st.markdown("""
        ### Features
        - Automatic metadata extraction (ward, union, upazila, district)
        - Structured voter records matching the standard JSON schema
        - Handles old font encoding via OCR + যুক্তাক্ষর corrections
        - `status: "active"` and Bangla digits preserved
        """)
        return

    if st.button("🚀 Convert to JSON", type="primary", use_container_width=True):
        results = {}
        progress = st.progress(0)
        status = st.empty()

        for idx, f in enumerate(uploaded):
            status.text(f"Processing {f.name} ({idx+1}/{len(uploaded)}) … this may take several minutes")
            try:
                data = f.read()
                res = process_pdf(data, filename=f.name, dpi=dpi)
                # strip debug for final output
                clean = {
                    "metadata": res["metadata"],
                    "voters": res["voters"],
                }
                results[f.name] = {
                    "json": clean,
                    "debug": res.get("_debug", {}),
                    "error": None,
                }
            except Exception as e:
                results[f.name] = {"json": None, "debug": {}, "error": str(e)}
            progress.progress((idx + 1) / len(uploaded))

        status.text("Done!")
        st.success(f"Processed {len(results)} file(s)")

        # Show summary + downloads
        for name, r in results.items():
            with st.expander(f"📄 {name}", expanded=True):
                if r["error"]:
                    st.error(r["error"])
                    continue
                meta = r["json"]["metadata"]
                voters = r["json"]["voters"]
                dbg = r["debug"]

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Voters", len(voters))
                c2.metric("Ward", meta.get("ward", "—"))
                c3.metric("Union", meta.get("union", "—"))
                c4.metric("District", meta.get("district", "—"))

                st.json(meta, expanded=False)

                # Download button
                json_str = json.dumps(r["json"], ensure_ascii=False, indent=2)
                st.download_button(
                    label=f"⬇️ Download {Path(name).stem}.json",
                    data=json_str.encode("utf-8"),
                    file_name=f"{Path(name).stem}.json",
                    mime="application/json",
                    key=f"dl_{name}",
                )

                if voters:
                    st.markdown("**Sample records (first 3)**")
                    st.dataframe(voters[:3], use_container_width=True)

        # Zip all if multiple
        if len(results) > 1 and any(r["json"] for r in results.values()):
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, r in results.items():
                    if r["json"]:
                        zf.writestr(
                            f"{Path(name).stem}.json",
                            json.dumps(r["json"], ensure_ascii=False, indent=2).encode("utf-8"),
                        )
            st.download_button(
                "⬇️ Download all as ZIP",
                data=zip_buffer.getvalue(),
                file_name="voter_lists_json.zip",
                mime="application/zip",
            )


# ------------------------------------------------------------------
# Entry
# ------------------------------------------------------------------
if not check_login():
    login_page()
else:
    main_app()
