# GST Invoice Extractor and Checker

Reads an Indian GST tax invoice (PDF or text), extracts the fields with an LLM, then **checks the GST rules in code**.
The model reads; it never does the arithmetic or decides what is valid.

```
PDF/text -> LLM extraction (JSON) -> grounding check -> GST validation in code -> issues list
```

## What the code checks
- GSTIN format, state code, embedded PAN and **checksum** (catches typos)
- Same-state supply uses equal CGST + SGST; inter-state supply uses IGST
- GST rate is a standard slab; tax = taxable value x rate on every line
- Quantity x rate = taxable value; line items add up to the stated totals
- Grand total = taxable value + tax (within Rs 1 round-off)
- HSN is 4, 6 or 8 digits; the date is valid
- **Grounding:** invoice number, GSTINs and grand total returned by the model must appear in the document, or they are flagged as invented

## Run
```bash
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export GEMINI_API_KEY=your_key                       # PowerShell: $env:GEMINI_API_KEY="your_key"
streamlit run app.py
pytest                      # offline, no key needed
python evals.py             # validator evaluation, offline
python evals.py --llm 20    # also tests the model on 20 synthetic invoices (needs key)
```

## Evaluation (read this before trusting the numbers)
- Data is **synthetic**: invented names, GSTINs and amounts. Half the invoices are clean, half have one seeded error.
- The validator catches every seeded error with no false alarms. **This is a self-test:** the same author wrote the errors and the rules, so real invoices (scans, discounts, cess, reverse charge, odd layouts) will be harder.
- Model extraction (gemini-3.5-flash-lite, 20 synthetic invoices, seed 11): field accuracy 1.000, correct flag/no-flag 1.000. The set is small and uses one clean template, so this shows the pipeline works end to end, **not real-world accuracy**. Next step: noisy and varied layouts.

## Limits
- Text-based PDFs only. Scanned invoices need OCR, which is not included.
- No discounts, cess, reverse charge, e-invoicing (IRN) or e-way bill checks.
- Does not verify that a GSTIN is registered or active: that needs the GST portal.
- A passed check does not prove an invoice is genuine. Not tax or legal advice.
- No login or rate limit: add both before exposing an API key on a server.
- Free Gemini tier: Google may use prompts and responses to improve its products. Use synthetic data only.

## Deploy (Google Cloud Run)
```bash
gcloud run deploy gst-extractor --source . --region asia-south1 --allow-unauthenticated --max-instances 1
```
Do not set your key on the server; visitors enter their own in the sidebar.
