"""Synthetic dashboard adapter and integration tests."""

import base64
import json
from copy import copy

import pytest

from statement_ui.session import Desk


def file(*rows):
    return (
        "Transaction Date,Value Date,Description/Narration,Cheque/Reference No.,Debit(INR),Credit(INR),Balance(INR)\n"
        + "\n".join(rows)
    ).encode()


def test_demo_charts_and_overview():
    data = Desk().view()
    assert data["ready"] and data["demo"]
    assert data["summary"]["net_cash_flow"] == "28888"
    assert data["latest"] == "37638"
    assert data["monthly"] == [["2026-05", "79530", "50642"]]
    assert len(data["rows"]) == 34
    assert data["candidates"][0]["d"] == 14


def test_named_month_and_explicit_year():
    raw = file(
        "09-Dec-26,09 Dec 26,Secret,R1,,5000,5000", "10-December-26,10/DEC/26,Secret,R2,120,,4880"
    )
    desk = Desk(raw)
    assert desk.info["needs"] == ["century"]
    desk, _ = desk.change({"kind": "settings", "settings": {"century": "20"}})
    data = desk.view()
    assert data["start"] == "2026-12-09"
    assert data["latest"] == "4880"
    assert "Secret" not in json.dumps(data)
    assert "R1" not in json.dumps(data)


def test_mixed_numeric_date_evidence_blocks():
    d = Desk(file("31/01/2026,,X,R,,500,500", "01/31/2026,,Y,Q,100,,400"))
    assert not d.view()["ready"] and "order" in d.info["needs"]


def test_ambiguous_numeric_dates_need_explicit_order():
    raw = file("01/02/2026,,X,R,,500,500", "02/02/2026,,Y,Q,100,,400")
    assert "order" in Desk(raw).info["needs"]
    assert Desk(raw, {"order": "DMY"}).view()["start"] == "2026-02-01"
    assert Desk(raw, {"order": "MDY"}).view()["start"] == "2026-01-02"


def test_file_level_date_order():
    raw = file("01/02/2026,,X,R,,500,500", "13/02/2026,,Y,Q,100,,400")
    assert Desk(raw).view()["start"] == "2026-02-01"


def test_ask_before_one_sided_blank():
    raw = file("15/01/2026,,X,R,,500,500")
    assert "blanks" in Desk(raw).info["needs"]
    assert Desk(raw, {"blanks": "zero"}).view()["ready"]


def test_do_not_accept_both_blanks():
    raw = file("2026-01-01,,X,R,,,500")
    assert not Desk(raw, {"blanks": "zero"}).view()["ready"]


def test_currency_required_when_unknown():
    raw = b"Date,Debit,Credit\n2026-05-03,0,45"
    assert "currency" in Desk(raw).info["needs"]
    data = Desk(raw, {"currency": "INR"}).view()
    assert data["ready"] and data["latest"] is None


def test_invalid_or_empty_file():
    for raw in (b"", b"bad-header\n", b"Date,Debit(INR),Credit(INR)\n"):
        assert not Desk(raw).view()["ready"]


def test_failed_adjustment_leaves_workspace_intact():
    desk = Desk()
    with pytest.raises(ValueError):
        copy(desk).change({"kind": "confirm", "debit": 14, "credit": 2})
    assert not desk.pairs


def test_confirmation_and_undo():
    d = Desk()
    d, _ = d.change({"kind": "confirm", "debit": 14, "credit": 16})
    assert d.view()["summary"]["adjusted_debit"] == "47142"
    assert d.view()["summary"]["total_debit"] == "50642"
    assert not d.view()["candidates"]
    d, _ = d.change({"kind": "undo", "debit": 14, "credit": 16})
    assert d.view()["candidates"]


def test_dates_threshold_and_export():
    d = Desk()
    d, _ = d.change(
        {"kind": "filters", "start": "2026-05-01", "end": "2026-05-02", "min": "2000", "top": 1}
    )
    assert [r["id"] for r in d.view()["rows"] if r["major"]] == [3]
    _, res = d.change({"kind": "export", "format": "csv"})
    text = base64.b64decode(res["download"]).decode("utf-8-sig")
    assert len(text.splitlines()) == 4 and "Apartment" not in text
    assert "2026-05-03" not in text


def test_new_upload_clears_edits_and_hides_descriptions():
    d = Desk()
    d, _ = d.change({"kind": "category", "record": 2, "label": "My custom label"})
    raw = file("03.01.2026 12:35,,Private text,R,0,10,10")
    d, _ = d.change({"kind": "upload", "file": base64.b64encode(raw).decode()})
    assert not d.categories and not d.reveal and not d.demo
    assert "Private text" not in json.dumps(d.view())
    d, _ = d.change({"kind": "settings", "settings": {"order": "DMY"}})
    d, _ = d.change({"kind": "reveal"})
    assert d.view()["rows"][0]["name"] == "Private text"


def test_order_for_day_with_multiple_balances():
    raw = file("2026-05-01,,X,R,50,0,50", "2026-05-01,,Y,Q,0,100,100")
    assert Desk(raw).view()["latest"] is None
    assert Desk(raw, {"balance": "descending"}).view()["latest"] == "50"
