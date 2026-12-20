"""GST checks done in code, never by the model.

Money is handled with Decimal. Every rule returns an Issue with a stable code,
so tests and evals can check exactly which rule fired.
"""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
GST_RATES = {Decimal(x) for x in ("0", "0.25", "1.5", "3", "5", "12", "18", "28")}
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
HSN_RE = re.compile(r"^(\d{4}|\d{6}|\d{8})$")
LINE_TOL = Decimal("0.05")
SPLIT_TOL = Decimal("0.01")
ROUND_OFF_TOL = Decimal("1.00")


@dataclass(frozen=True)
class Issue:
    code: str
    message: str


def money(value):
    """Convert to Decimal; None for blank or unreadable values."""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except InvalidOperation:
        return None


def gstin_check_char(first14):
    total = 0
    for i, ch in enumerate(first14):
        v = CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return CHARS[(36 - total % 36) % 36]


def make_gstin(state, pan, entity="1"):
    body = f"{state}{pan}{entity}Z"
    return body + gstin_check_char(body)


def check_gstin(gstin, label):
    if not gstin:
        return [Issue("GSTIN_MISSING", f"{label} GSTIN is missing")]
    g = str(gstin).strip().upper()
    if not GSTIN_RE.match(g):
        return [Issue("GSTIN_FORMAT", f"{label} GSTIN '{g}' is not in the 15-character GSTIN format")]
    issues = []
    if g[:2] not in STATE_CODES:
        issues.append(Issue("GSTIN_STATE", f"{label} GSTIN has an unknown state code {g[:2]}"))
    if not PAN_RE.match(g[2:12]):
        issues.append(Issue("GSTIN_PAN", f"{label} GSTIN has an invalid PAN part"))
    if gstin_check_char(g[:14]) != g[14]:
        issues.append(Issue("GSTIN_CHECKSUM", f"{label} GSTIN '{g}' fails its checksum (likely a typo)"))
    return issues


def _close(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def validate_invoice(inv):
    issues = []
    seller = inv.get("seller") or {}
    buyer = inv.get("buyer") or {}

    issues += check_gstin(seller.get("gstin"), "Seller")
    if buyer.get("gstin"):  # B2C invoices may have no buyer GSTIN
        issues += check_gstin(buyer.get("gstin"), "Buyer")

    try:
        date.fromisoformat(str(inv.get("invoice_date")))
    except ValueError:
        issues.append(Issue("DATE", f"Invoice date '{inv.get('invoice_date')}' is not a valid YYYY-MM-DD date"))

    seller_state = str(seller.get("gstin") or "")[:2]
    pos = str(inv.get("place_of_supply") or "").strip()
    intra = bool(seller_state) and seller_state == pos

    items = inv.get("items") or []
    if not items:
        issues.append(Issue("NO_ITEMS", "No line items found"))
    s_taxable = s_cgst = s_sgst = s_igst = Decimal(0)

    for n, it in enumerate(items, 1):
        qty, rate = money(it.get("quantity")), money(it.get("unit_price"))
        taxable = money(it.get("taxable_value"))
        gst_rate = money(it.get("gst_rate"))
        cgst = money(it.get("cgst")) or Decimal(0)
        sgst = money(it.get("sgst")) or Decimal(0)
        igst = money(it.get("igst")) or Decimal(0)
        tag = f"Line {n}"

        if not HSN_RE.match(str(it.get("hsn") or "")):
            issues.append(Issue("HSN", f"{tag}: HSN '{it.get('hsn')}' must be 4, 6 or 8 digits"))
        if qty is not None and rate is not None and not _close(qty * rate, taxable, LINE_TOL):
            issues.append(Issue("LINE_TAXABLE", f"{tag}: quantity x rate = {qty * rate:.2f} but taxable value is {taxable}"))
        if gst_rate is None or gst_rate not in GST_RATES:
            issues.append(Issue("GST_RATE", f"{tag}: GST rate '{it.get('gst_rate')}' is not a standard slab"))
        elif taxable is not None and not _close(taxable * gst_rate / 100, cgst + sgst + igst, LINE_TOL):
            issues.append(Issue("LINE_TAX", f"{tag}: tax should be {taxable * gst_rate / 100:.2f} at {gst_rate}% but is {cgst + sgst + igst:.2f}"))

        if intra and (igst != 0 or not _close(cgst, sgst, SPLIT_TOL)):
            issues.append(Issue("TAX_TYPE", f"{tag}: same-state supply should use equal CGST and SGST, not IGST"))
        elif seller_state and pos and not intra and (cgst != 0 or sgst != 0):
            issues.append(Issue("TAX_TYPE", f"{tag}: inter-state supply should use IGST, not CGST and SGST"))

        s_taxable += taxable or Decimal(0)
        s_cgst, s_sgst, s_igst = s_cgst + cgst, s_sgst + sgst, s_igst + igst

    totals = inv.get("totals") or {}
    for key, calc, code in [("taxable", s_taxable, "TOTAL_TAXABLE"), ("cgst", s_cgst, "TOTAL_TAX"),
                            ("sgst", s_sgst, "TOTAL_TAX"), ("igst", s_igst, "TOTAL_TAX")]:
        stated = money(totals.get(key))
        if stated is not None and not _close(stated, calc, LINE_TOL):
            issues.append(Issue(code, f"Stated {key} total {stated} does not match the line items ({calc:.2f})"))

    grand = money(totals.get("grand_total"))
    if grand is None:
        issues.append(Issue("GRAND_TOTAL", "Grand total is missing"))
    else:
        expected = s_taxable + s_cgst + s_sgst + s_igst
        if not _close(grand, expected, ROUND_OFF_TOL):
            issues.append(Issue("GRAND_TOTAL", f"Grand total {grand} does not equal taxable value plus tax ({expected:.2f})"))
    return issues
