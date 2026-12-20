"""Two evaluations.

1. Validator (offline, no key): does it flag seeded errors, and stay silent on clean invoices?
2. Extraction (needs GEMINI_API_KEY): does the model read synthetic invoices correctly end to end?

    python evals.py            # validator only
    python evals.py --llm 20   # also test the model on 20 invoices
"""
import json
import sys
from decimal import Decimal

from gst.extract import extract_invoice
from gst.synth import EXPECTED_CODE, make_dataset, render_text, to_jsonable
from gst.validators import money, validate_invoice


def eval_validator():
    data = make_dataset(120)
    tp = fp = fn = clean_ok = clean_total = 0
    for inv, err in data:
        codes = {i.code for i in validate_invoice(inv)}
        if err is None:
            clean_total += 1
            clean_ok += not codes
            fp += bool(codes)
        elif EXPECTED_CODE[err] in codes:
            tp += 1
        else:
            fn += 1
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    print(f"Validator: {clean_ok}/{clean_total} clean invoices unflagged, {tp}/{tp + fn} seeded errors caught")
    print(f"  precision {p:.3f}  recall {r:.3f}  (seeded errors are synthetic: real invoices are messier)")


def same(a, b):
    ma, mb = money(a), money(b)
    return (ma is not None and mb is not None and abs(ma - mb) < Decimal("0.01")) or str(a) == str(b)


def eval_extraction(n):
    from gst.llm import GeminiLLM
    llm, rows = GeminiLLM(), []
    for inv, err in make_dataset(n, seed=11):
        got, issues = extract_invoice(llm, render_text(inv))
        t = to_jsonable(inv)
        fields = [("invoice_number", got.get("invoice_number"), t["invoice_number"]),
                  ("date", got.get("invoice_date"), t["invoice_date"]),
                  ("seller_gstin", (got.get("seller") or {}).get("gstin"), t["seller"]["gstin"]),
                  ("grand_total", (got.get("totals") or {}).get("grand_total"), t["totals"]["grand_total"])]
        gi, ti = got.get("items") or [], t["items"]
        fields.append(("item_count", len(gi), len(ti)))
        for a, b in zip(gi, ti):
            fields += [("hsn", a.get("hsn"), b["hsn"]), ("taxable", a.get("taxable_value"), b["taxable_value"])]
        ok = [same(x, y) for _, x, y in fields]
        codes = {i.code for i in issues}
        expected = EXPECTED_CODE.get(err)
        rows.append({"field_acc": sum(ok) / len(ok),
                     "flag_ok": (expected in codes) if err else not (codes - {"NOT_IN_DOCUMENT"})})
    acc = sum(r["field_acc"] for r in rows) / len(rows)
    flag = sum(r["flag_ok"] for r in rows) / len(rows)
    print(f"Extraction ({llm.model}, {n} invoices): field accuracy {acc:.3f}, correct flag/no-flag {flag:.3f}")


if __name__ == "__main__":
    eval_validator()
    if "--llm" in sys.argv:
        eval_extraction(int(sys.argv[sys.argv.index("--llm") + 1]))
