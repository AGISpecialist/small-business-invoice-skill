#!/usr/bin/env python3
"""Offline small-business invoice builder for AI agents.

Reads invoice JSON, validates it, computes totals with Decimal arithmetic
(discount first, tax/VAT on the discounted amount), and emits JSON,
Markdown, or a self-contained print-ready HTML invoice. No network,
no dependencies beyond the Python 3 standard library.
"""
import argparse
import html
import json
import sys
from decimal import Decimal, ROUND_HALF_UP

CURRENCIES = {
    "BDT": ("৳", "Taka"), "USD": ("$", "Dollars"), "EUR": ("€", "Euros"),
    "GBP": ("£", "Pounds"), "INR": ("₹", "Rupees"),
}
CENT = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(amount, currency):
    symbol = CURRENCIES[currency][0]
    return f"{symbol}{amount:,.2f}"


ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
        "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
        "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
        "Eighty", "Ninety"]


def _words_under_1000(n):
    parts = []
    if n >= 100:
        parts.append(ONES[n // 100] + " Hundred")
        n %= 100
    if n >= 20:
        parts.append(TENS[n // 10] + (("-" + ONES[n % 10]) if n % 10 else ""))
    elif n:
        parts.append(ONES[n])
    return " ".join(parts)


def amount_in_words(amount, currency):
    whole = int(amount)
    cents = int((amount - whole) * 100)
    if whole == 0:
        words = "Zero"
    else:
        scales = [(10**9, "Billion"), (10**6, "Million"), (10**3, "Thousand")]
        parts, rest = [], whole
        for value, name in scales:
            if rest >= value:
                parts.append(_words_under_1000(rest // value) + " " + name)
                rest %= value
        if rest:
            parts.append(_words_under_1000(rest))
        words = " ".join(parts)
    result = f"{words} {CURRENCIES[currency][1]}"
    if cents:
        result += f" and {_words_under_1000(cents)} Cents"
    return result + " Only"


def validate(data):
    errors = []
    if not isinstance(data, dict):
        return ["Invoice must be a JSON object."]
    for field in ("business_name", "customer_name", "invoice_number", "issue_date"):
        if not str(data.get(field, "")).strip():
            errors.append(f"Missing required field: {field}")
    currency = str(data.get("currency", "BDT")).upper()
    if currency not in CURRENCIES:
        errors.append(f"Unsupported currency: {currency} (use {', '.join(CURRENCIES)})")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        errors.append("At least one line item is required.")
        items = []
    for i, item in enumerate(items, 1):
        if not str(item.get("description", "")).strip():
            errors.append(f"Item {i}: description is required.")
        for key in ("quantity", "unit_price"):
            try:
                if Decimal(str(item.get(key))) < 0:
                    errors.append(f"Item {i}: {key} cannot be negative.")
            except Exception:
                errors.append(f"Item {i}: {key} must be a number.")
    for key in ("discount_percent", "tax_percent"):
        try:
            value = Decimal(str(data.get(key, 0)))
            if value < 0 or value > 100:
                errors.append(f"{key} must be between 0 and 100.")
        except Exception:
            errors.append(f"{key} must be a number.")
    for key in ("shipping", "amount_paid"):
        try:
            if Decimal(str(data.get(key, 0))) < 0:
                errors.append(f"{key} cannot be negative.")
        except Exception:
            errors.append(f"{key} must be a number.")
    return errors


def build_invoice(data):
    errors = validate(data)
    if errors:
        raise ValueError("; ".join(errors))
    currency = str(data.get("currency", "BDT")).upper()
    lines = []
    subtotal = Decimal("0")
    for item in data["items"]:
        qty = Decimal(str(item["quantity"]))
        price = money(item["unit_price"])
        amount = money(qty * price)
        subtotal += amount
        lines.append({"description": str(item["description"]).strip(),
                      "quantity": str(int(qty)) if qty == qty.to_integral() else str(qty.normalize()),
                      "unit_price": str(price), "amount": str(amount)})
    discount_pct = Decimal(str(data.get("discount_percent", 0)))
    tax_pct = Decimal(str(data.get("tax_percent", 0)))
    discount = money(subtotal * discount_pct / 100)
    taxable = subtotal - discount
    tax = money(taxable * tax_pct / 100)
    shipping = money(data.get("shipping", 0))
    grand = taxable + tax + shipping
    paid = money(data.get("amount_paid", 0))
    balance = grand - paid
    status = "Paid" if balance <= 0 and grand > 0 else (
        "Partially paid" if paid > 0 else "Unpaid")
    return {
        "business_name": data["business_name"], "customer_name": data["customer_name"],
        "invoice_number": data["invoice_number"], "issue_date": data["issue_date"],
        "due_date": data.get("due_date", ""), "currency": currency,
        "items": lines, "subtotal": str(subtotal),
        "discount_percent": str(discount_pct), "discount_amount": str(discount),
        "tax_percent": str(tax_pct), "tax_amount": str(tax),
        "shipping": str(shipping), "grand_total": str(grand),
        "amount_paid": str(paid), "balance_due": str(balance),
        "status": status, "notes": data.get("notes", ""),
        "payment_terms": data.get("payment_terms", ""),
        "amount_in_words": amount_in_words(grand, currency),
    }


def to_markdown(inv):
    cur = inv["currency"]
    rows = "\n".join(
        f"| {i['description']} | {i['quantity']} | {fmt(Decimal(i['unit_price']), cur)} "
        f"| {fmt(Decimal(i['amount']), cur)} |" for i in inv["items"])
    out = [f"# Invoice {inv['invoice_number']}", "",
           f"**From:** {inv['business_name']}  ", f"**To:** {inv['customer_name']}  ",
           f"**Issue date:** {inv['issue_date']}"]
    if inv["due_date"]:
        out.append(f"**Due date:** {inv['due_date']}")
    out += ["", "| Description | Qty | Unit price | Amount |", "|---|---:|---:|---:|",
            rows, "",
            f"Subtotal: {fmt(Decimal(inv['subtotal']), cur)}  ",
            f"Discount ({inv['discount_percent']}%): −{fmt(Decimal(inv['discount_amount']), cur)}  ",
            f"Tax/VAT ({inv['tax_percent']}%): {fmt(Decimal(inv['tax_amount']), cur)}  "]
    if Decimal(inv["shipping"]) > 0:
        out.append(f"Shipping: {fmt(Decimal(inv['shipping']), cur)}  ")
    out += [f"**Grand total: {fmt(Decimal(inv['grand_total']), cur)}**  ",
            f"Amount paid: {fmt(Decimal(inv['amount_paid']), cur)}  ",
            f"**Balance due: {fmt(Decimal(inv['balance_due']), cur)}** ({inv['status']})",
            "", f"Amount in words: {inv['amount_in_words']}"]
    if inv["payment_terms"]:
        out += ["", f"Payment terms: {inv['payment_terms']}"]
    if inv["notes"]:
        out += ["", inv["notes"]]
    return "\n".join(out) + "\n"


def to_html(inv):
    cur = inv["currency"]
    esc = html.escape
    rows = "".join(
        f"<tr><td>{esc(i['description'])}</td><td class='n'>{esc(i['quantity'])}</td>"
        f"<td class='n'>{fmt(Decimal(i['unit_price']), cur)}</td>"
        f"<td class='n'>{fmt(Decimal(i['amount']), cur)}</td></tr>" for i in inv["items"])
    due = f"<p>Due date: {esc(str(inv['due_date']))}</p>" if inv["due_date"] else ""
    ship = (f"<tr><td>Shipping</td><td class='n'>{fmt(Decimal(inv['shipping']), cur)}</td></tr>"
            if Decimal(inv["shipping"]) > 0 else "")
    notes = f"<p>{esc(str(inv['notes']))}</p>" if inv["notes"] else ""
    terms = f"<p>Payment terms: {esc(str(inv['payment_terms']))}</p>" if inv["payment_terms"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Invoice {esc(str(inv['invoice_number']))}</title>
<style>body{{font-family:Arial,sans-serif;margin:40px;color:#222}}
table{{width:100%;border-collapse:collapse;margin:16px 0}}
th,td{{border-bottom:1px solid #ddd;padding:8px;text-align:left}}
.n{{text-align:right}} .totals{{width:320px;margin-left:auto}}
@media print{{body{{margin:12mm}}}}</style></head><body>
<h1>{esc(str(inv['business_name']))}</h1>
<p><strong>Invoice {esc(str(inv['invoice_number']))}</strong> · {esc(str(inv['issue_date']))}</p>
{due}<p>Billed to: {esc(str(inv['customer_name']))}</p>
<table><tr><th>Description</th><th class="n">Qty</th><th class="n">Unit price</th>
<th class="n">Amount</th></tr>{rows}</table>
<table class="totals">
<tr><td>Subtotal</td><td class="n">{fmt(Decimal(inv['subtotal']), cur)}</td></tr>
<tr><td>Discount ({esc(inv['discount_percent'])}%)</td><td class="n">−{fmt(Decimal(inv['discount_amount']), cur)}</td></tr>
<tr><td>Tax/VAT ({esc(inv['tax_percent'])}%)</td><td class="n">{fmt(Decimal(inv['tax_amount']), cur)}</td></tr>
{ship}
<tr><td><strong>Grand total</strong></td><td class="n"><strong>{fmt(Decimal(inv['grand_total']), cur)}</strong></td></tr>
<tr><td>Amount paid</td><td class="n">{fmt(Decimal(inv['amount_paid']), cur)}</td></tr>
<tr><td><strong>Balance due</strong></td><td class="n"><strong>{fmt(Decimal(inv['balance_due']), cur)}</strong></td></tr>
</table>
<p>Amount in words: {esc(inv['amount_in_words'])} · Status: {esc(inv['status'])}</p>
{terms}{notes}</body></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Invoice JSON file, or - for stdin")
    parser.add_argument("--format", choices=("json", "markdown", "html"), default="json")
    parser.add_argument("--output", help="Write to this file instead of stdout")
    args = parser.parse_args(argv)
    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    try:
        invoice = build_invoice(json.loads(raw))
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    text = {"json": json.dumps(invoice, indent=2, ensure_ascii=False) + "\n",
            "markdown": to_markdown(invoice), "html": to_html(invoice)}[args.format]
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
