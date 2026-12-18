import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from make_invoice import build_invoice, to_html, to_markdown  # noqa: E402

BASE = {
    "business_name": "Shop", "customer_name": "Customer",
    "invoice_number": "INV-1", "issue_date": "2026-12-18",
    "items": [{"description": "Widget", "quantity": 2, "unit_price": 100}],
}


class InvoiceTests(unittest.TestCase):
    def test_discount_before_tax(self):
        inv = build_invoice({**BASE, "discount_percent": 10, "tax_percent": 5})
        self.assertEqual(inv["subtotal"], "200.00")
        self.assertEqual(inv["discount_amount"], "20.00")
        self.assertEqual(inv["tax_amount"], "9.00")  # 5% of 180, not 200
        self.assertEqual(inv["grand_total"], "189.00")

    def test_shipping_paid_and_balance(self):
        inv = build_invoice({**BASE, "shipping": 50, "amount_paid": 100})
        self.assertEqual(inv["grand_total"], "250.00")
        self.assertEqual(inv["balance_due"], "150.00")
        self.assertEqual(inv["status"], "Partially paid")

    def test_paid_status_and_words(self):
        inv = build_invoice({**BASE, "amount_paid": 200})
        self.assertEqual(inv["status"], "Paid")
        self.assertEqual(inv["amount_in_words"], "Two Hundred Taka Only")

    def test_decimal_rounding(self):
        inv = build_invoice({**BASE, "items": [
            {"description": "Cable", "quantity": 3, "unit_price": 33.335}]})
        # Unit price rounds half-up to 33.34 first, then 3 x 33.34 = 100.02
        self.assertEqual(inv["items"][0]["amount"], "100.02")

    def test_validation_errors(self):
        with self.assertRaises(ValueError):
            build_invoice({**BASE, "items": []})
        with self.assertRaises(ValueError):
            build_invoice({**BASE, "discount_percent": 150})
        with self.assertRaises(ValueError):
            build_invoice({**BASE, "currency": "XYZ"})
        with self.assertRaises(ValueError):
            build_invoice({**BASE, "items": [
                {"description": "x", "quantity": -1, "unit_price": 5}]})

    def test_markdown_and_html_escape(self):
        inv = build_invoice({**BASE, "business_name": "A & B <Shop>"})
        self.assertIn("Grand total", to_markdown(inv))
        html_out = to_html(inv)
        self.assertIn("A &amp; B &lt;Shop&gt;", html_out)
        self.assertNotIn("<Shop>", html_out)

    def test_cli_example(self):
        root = Path(__file__).resolve().parents[1]
        out = subprocess.run(
            [sys.executable, str(root / "scripts" / "make_invoice.py"),
             str(root / "examples" / "shop-invoice.json")],
            capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        # (6000+3600)=9600, -5%=9120, +5% tax=9576, +200 ship=9776
        self.assertEqual(data["grand_total"], "9776.00")
        self.assertEqual(data["balance_due"], "4776.00")


if __name__ == "__main__":
    unittest.main()
