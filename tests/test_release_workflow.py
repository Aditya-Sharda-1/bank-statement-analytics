"""Check complete dashboard flows with synthetic financial data."""

from base64 import b64decode
import csv
from io import BytesIO, StringIO

from openpyxl import load_workbook
import pytest

from statement_ui.session import Desk

HEADER = "Transaction Date,Value Date,Description/Narration,Cheque/Reference No.,Debit(INR),Credit(INR),Balance(INR)"
TRANSACTIONS = [
    "13/03/2026,13/03/2026,Payroll,S1,,3250.50,4250.50",
    "14/03/2026,14/03/2026,Metro,S2,199.99,,4050.51",
    "14/03/2026,14/03/2026,Restaurant,S3,200.00,,3850.51",
    "14/03/2026,14/03/2026,Loan to friend,PAIR01,650.00,,3200.51",
    "15/03/2026,15/03/2026,Repayment,PAIR01,,650.00,3850.51",
]
COLUMNS = ["Transaction Date", "Debit(INR)", "Credit(INR)", "Balance(INR)"]


def load(order):
    rows = TRANSACTIONS if order == "ascending" else TRANSACTIONS[::-1]
    raw = "\r\n".join([HEADER, *rows]).encode("utf-8-sig")
    d = Desk(raw, {"balance": order})
    assert d.view()["ready"]
    assert d.valid.balance_pairs_checked == 4
    assert "Checked 4 of 4" in " ".join(d.info["notes"])
    return d


def export_table(d, fmt):
    _, response = d.change({"kind": "export", "format": fmt})
    blob = b64decode(response["download"])
    if fmt == "csv":
        return list(csv.reader(StringIO(blob.decode("utf-8-sig"))))
    book = load_workbook(BytesIO(blob), read_only=True)
    try:
        return [list(row) for row in book.active.values]
    finally:
        book.close()


@pytest.mark.parametrize("order", ["ascending", "descending"])
@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_export_preserves_chronological_balance_order_with_same_day_rows(order, fmt):
    d = load(order)
    d, _ = d.change(
        {"kind": "filters", "start": "2026-03-14", "end": "2026-03-14", "min": "200", "top": 1}
    )
    view = d.view()
    assert view["latest"] == "3200.51"
    assert view["summary"]["total_debit"] == "1049.99"
    assert len(view["top"]) == 1
    assert [r["amount"] for r in view["rows"] if r["major"]] == (
        ["-200.00", "-650.00"] if order == "ascending" else ["-650.00", "-200.00"]
    )
    assert export_table(d, fmt) == [
        COLUMNS,
        ["2026-03-14", "199.99", "0", "4050.51"],
        ["2026-03-14", "200.00", "0", "3850.51"],
        ["2026-03-14", "650.00", "0", "3200.51"],
    ]


def test_confirmed_pair_keeps_bank_totals_and_export_reconciles():
    d = load("descending")
    (candidate,) = d.view()["candidates"]
    d, _ = d.change({"kind": "confirm", "debit": candidate["d"], "credit": candidate["c"]})
    summary = d.view()["summary"]
    assert summary["total_debit"] == "1049.99"
    assert summary["adjusted_debit"] == "399.99"
    assert summary["net_cash_flow"] == summary["adjusted_net_flow"] == "2850.51"
    _, export = d.change({"kind": "export", "format": "csv"})
    again = Desk(b64decode(export["download"]), {"balance": "ascending"})
    assert again.valid.balance_pairs_checked == 4
    assert again.view()["summary"]["total_credit"] == "3900.50"
    assert again.view()["summary"]["total_debit"] == "1049.99"


def test_balance_report_discloses_incomplete_coverage():
    csv_bytes = b"Date,Debit(INR),Credit(INR),Balance(INR)\n2026-03-11,0,50,50\n2026-03-12,10,0,40\n2026-03-13,5,0,"
    d = Desk(csv_bytes, {"balance": "ascending"})
    assert d.view()["ready"]
    assert d.valid.balance_pairs_checked == 1
    assert "Checked 1 of 2" in " ".join(d.info["notes"])


def test_balance_report_distinguishes_mismatches():
    rows = [HEADER, TRANSACTIONS[0], TRANSACTIONS[1].replace("4050.51", "4050.50")]
    d = Desk("\n".join(rows).encode(), {"balance": "ascending"})
    assert not d.view()["ready"]
    assert any(i["code"] == "balance_mismatch" for i in d.info["issues"])
    assert "0 matched" in " ".join(d.info["notes"])
