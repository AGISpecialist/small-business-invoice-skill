---
name: small-business-invoice
description: Create accurate small-business invoices from structured details — line items, discount, tax/VAT, shipping, amount paid and balance due — and output JSON, Markdown, or a print-ready HTML invoice with the total in words. Use when a user asks to make, calculate, check, or format an invoice, bill, or quotation total for a shop, freelancer, or small business.
---

# Small Business Invoice

Build the invoice with the bundled offline calculator. Never do invoice
arithmetic in your head and never invent prices, tax rates, business
details, or payment details the user did not provide.

## Workflow

1. Collect: business name, customer name, invoice number, issue date,
   line items (description, quantity, unit price). Optional: due date,
   currency (BDT default; USD, EUR, GBP, INR supported), discount %,
   tax/VAT %, shipping, amount already paid, payment terms, notes.
2. If any required field or a price is missing, ask for it. Do not guess
   a tax rate — ask, or use 0% and say so.
3. Write the details as JSON (see `examples/shop-invoice.json`) and run:

   ```bash
   python3 scripts/make_invoice.py invoice.json --format markdown
   python3 scripts/make_invoice.py invoice.json --format html --output invoice.html
   python3 scripts/make_invoice.py invoice.json            # JSON totals
   ```

4. Show the user the totals the script returned: subtotal, discount,
   tax/VAT, shipping, grand total, amount paid, balance due, status,
   and the amount in words. If validation fails, fix the input with the
   user instead of editing totals by hand.

## Calculation rules

- Line amount = quantity × unit price, rounded to cents.
- Discount is applied first; tax/VAT is charged on the discounted
  amount. Shipping is added after tax and is not taxed.
- All money maths uses exact decimal arithmetic, half-up rounding.
- Balance due = grand total − amount paid. Status is Paid,
  Partially paid, or Unpaid.
- Amount in words is generated from the grand total.

## Safety

- This skill only formats and calculates. It does not send invoices,
  collect payment, or file taxes. Tell the user to check local tax and
  invoicing rules (for example VAT/Mushak requirements in Bangladesh)
  before issuing.
- Keep customer data local: the script runs fully offline and stores
  nothing.
