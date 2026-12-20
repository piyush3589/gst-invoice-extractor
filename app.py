import json
import os
import random
import tempfile

import pandas as pd
import streamlit as st

from gst.extract import extract_invoice, pdf_to_text
from gst.llm import GeminiLLM
from gst.synth import ERRORS, generate_invoice, render_text

st.set_page_config(page_title="GST Invoice Extractor")
st.title("GST Invoice Extractor and Checker")
st.caption("Demo on synthetic invoices. The model reads the invoice; GST rules are checked in code. "
           "Not tax or legal advice. Do not upload real invoices on a free API tier.")

key = os.getenv("GEMINI_API_KEY") or st.sidebar.text_input("Gemini API key", type="password")
mode = st.sidebar.radio("Input", ["Sample invoice", "Upload PDF or text"])

text = ""
if mode == "Sample invoice":
    err = st.sidebar.selectbox("Seed an error", ["none"] + ERRORS)
    seed = st.sidebar.number_input("Seed", 0, 9999, 1)
    inv = generate_invoice(random.Random(int(seed)), None if err == "none" else err)
    text = render_text(inv)
    st.text_area("Invoice text", text, height=260, disabled=True)
else:
    up = st.file_uploader("Invoice (PDF or .txt)", type=["pdf", "txt"])
    if up:
        text = pdf_to_text(up) if up.name.lower().endswith(".pdf") else up.getvalue().decode(errors="ignore")
        st.text_area("Extracted text", text, height=260)

if st.button("Extract and check", type="primary") and text:
    if not key:
        st.error("Add a Gemini API key in the sidebar.")
        st.stop()
    try:
        with st.spinner("Reading invoice..."):
            got, issues = extract_invoice(GeminiLLM(api_key=key), text)
    except Exception as e:
        st.error(f"Run failed: {type(e).__name__}: {e}")
        st.stop()
    if got:
        st.subheader("Extracted fields")
        st.json({k: v for k, v in got.items() if k != "items"})
        st.dataframe(pd.DataFrame(got.get("items") or []))
    st.subheader("Checks")
    if issues:
        for i in issues:
            st.warning(f"{i.code}: {i.message}")
    else:
        st.success("All checks passed. This does not prove the invoice is genuine.")
