"""Synthetic invoices (all names, GSTINs and amounts are invented) with optional seeded errors."""
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .validators import STATE_CODES, make_gstin

ERRORS = ["bad_gstin", "wrong_tax_type", "tax_math", "total_mismatch", "bad_hsn", "invalid_rate"]
CATALOG = [("Laptop", "847130", 18), ("Rice, 25 kg bag", "1006", 5), ("Office chair", "9401", 18),
           ("Cotton shirts", "6205", 12), ("Mobile phone", "851713", 18), ("Packaged tea", "0902", 5),
           ("LED bulbs", "853950", 12), ("Notebook, 200 pages", "4820", 12), ("Air conditioner", "841510", 28)]
NAMES = ["Shree Traders", "Kothari Supplies", "Patil Enterprises", "Mehta Retail", "Sharma Hardware",
         "Iyer Distributors", "Gupta Stores", "Nair Agencies", "Desai Wholesale", "Khan Electronics"]
STATES = sorted(STATE_CODES - {"97", "99"})
Q = Decimal("0.01")


def d(x):
    return Decimal(str(x)).quantize(Q, rounding=ROUND_HALF_UP)


def _pan(rng):
    L = "ABCDEFGHJKLMNPRSTUVWXY"
    return "".join(rng.choice(L) for _ in range(5)) + f"{rng.randint(1000, 9999)}" + rng.choice(L)


def recompute_totals(inv):
    keys = ("taxable_value", "cgst", "sgst", "igst")
    s = {k: sum((Decimal(str(i[k])) for i in inv["items"]), Decimal(0)) for k in keys}
    inv["totals"] = {"taxable": d(s["taxable_value"]), "cgst": d(s["cgst"]), "sgst": d(s["sgst"]),
                     "igst": d(s["igst"]), "grand_total": d(sum(s.values()))}


def _apply_tax(item, intra):
    tax = d(Decimal(item["taxable_value"]) * Decimal(item["gst_rate"]) / 100)
    if intra:
        half = d(tax / 2)
        item.update(cgst=half, sgst=tax - half, igst=d(0))
    else:
        item.update(cgst=d(0), sgst=d(0), igst=tax)


def generate_invoice(rng, error=None, intra=None):
    seller_state = rng.choice(STATES)
    intra = rng.random() < 0.6 if intra is None else intra
    pos = seller_state if intra else rng.choice([s for s in STATES if s != seller_state])
    inv = {
        "invoice_number": f"INV/{rng.randint(2024, 2026)}/{rng.randint(100, 9999)}",
        "invoice_date": (date(2026, 4, 1) + timedelta(days=rng.randrange(240))).isoformat(),
        "seller": {"name": rng.choice(NAMES), "gstin": make_gstin(seller_state, _pan(rng))},
        "buyer": {"name": rng.choice(NAMES) + " Pvt Ltd", "gstin": make_gstin(pos, _pan(rng))},
        "place_of_supply": pos,
        "items": [],
    }
    for desc, hsn, rate in rng.sample(CATALOG, rng.randint(1, 4)):
        qty, price = rng.randint(1, 20), d(rng.randint(50, 5000))
        item = {"description": desc, "hsn": hsn, "quantity": qty, "unit_price": price,
                "gst_rate": rate, "taxable_value": d(qty * price)}
        _apply_tax(item, intra)
        inv["items"].append(item)
    recompute_totals(inv)

    if error == "bad_gstin":
        g = inv["seller"]["gstin"]
        inv["seller"]["gstin"] = g[:14] + ("A" if g[14] != "A" else "B")
    elif error == "wrong_tax_type":
        for it in inv["items"]:
            tax = it["cgst"] + it["sgst"] + it["igst"]
            if intra:
                it.update(cgst=d(0), sgst=d(0), igst=tax)
            else:
                half = d(tax / 2)
                it.update(cgst=half, sgst=tax - half, igst=d(0))
        recompute_totals(inv)
    elif error == "tax_math":
        it = inv["items"][0]
        wrong = d((it["cgst"] + it["sgst"] + it["igst"]) * Decimal("1.5") + Decimal(5))
        if intra:
            half = d(wrong / 2)
            it.update(cgst=half, sgst=wrong - half)
        else:
            it["igst"] = wrong
        recompute_totals(inv)
    elif error == "total_mismatch":
        inv["totals"]["grand_total"] = d(inv["totals"]["grand_total"] + 100)
    elif error == "bad_hsn":
        inv["items"][0]["hsn"] = inv["items"][0]["hsn"][:2]
    elif error == "invalid_rate":
        it = inv["items"][0]
        it["gst_rate"] = 15
        _apply_tax(it, intra)
        recompute_totals(inv)
    return inv


EXPECTED_CODE = {"bad_gstin": "GSTIN_CHECKSUM", "wrong_tax_type": "TAX_TYPE", "tax_math": "LINE_TAX",
                 "total_mismatch": "GRAND_TOTAL", "bad_hsn": "HSN", "invalid_rate": "GST_RATE"}


def make_dataset(n=60, seed=7):
    """Half clean, half with one seeded error each. Returns [(invoice, error_or_None)]."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        err = None if i % 2 == 0 else ERRORS[(i // 2) % len(ERRORS)]
        out.append((generate_invoice(rng, err), err))
    return out


def render_text(inv):
    """Plain-text rendering, laid out roughly like a printed tax invoice."""
    lines = ["TAX INVOICE", f"Invoice No: {inv['invoice_number']}", f"Date: {inv['invoice_date']}", "",
             f"Seller: {inv['seller']['name']}", f"GSTIN: {inv['seller']['gstin']}", "",
             f"Bill To: {inv['buyer']['name']}", f"Buyer GSTIN: {inv['buyer']['gstin']}",
             f"Place of Supply: {inv['place_of_supply']}", "",
             "Description | HSN | Qty | Rate | Taxable | GST% | CGST | SGST | IGST"]
    for it in inv["items"]:
        lines.append(" | ".join(str(x) for x in (it["description"], it["hsn"], it["quantity"], it["unit_price"],
                                                  it["taxable_value"], it["gst_rate"], it["cgst"], it["sgst"], it["igst"])))
    t = inv["totals"]
    lines += ["", f"Taxable Value: {t['taxable']}", f"CGST: {t['cgst']}", f"SGST: {t['sgst']}",
              f"IGST: {t['igst']}", f"Grand Total: {t['grand_total']}"]
    return "\n".join(lines)


def render_pdf(inv, path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in render_text(inv).split("\n"):
        c.drawString(40, y, line)
        y -= 16
    c.save()


def to_jsonable(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, dict):
        return {k: to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_jsonable(v) for v in obj]
    return obj
