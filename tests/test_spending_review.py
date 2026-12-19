"""Synthetic transactions for the spending breakdown and full-statement pair review."""

import json
from copy import copy
from decimal import Decimal
from random import Random

import pytest

from statement_ui.session import Desk
from core.spending_review import PAGE_SIZE, pair_page

HEADER = "Date,Description,Reference Number,Debit(INR),Credit(INR)"
ROWS = [
    "2024-02-11,Payroll,HiddenRef,0,24300",
    "2024-02-12,Studio rent,B,5200,0",
    "2024-02-13,Bill,C,1350,0",
    "2024-02-14,Cafe,D,150,0",
    "2024-02-15,Metro,E,200,0",
    "2024-02-16,UPI transfer,A1,1380,0",
    "2024-02-16,UPI transfer,B2,0,1380.00",
    "2024-02-17,UPI transfer,C3,1380,0",
    "2024-02-18,UPI transfer,D4,0,1380",
    "2024-02-19,Snack,REF75,75,0",
    "2024-02-20,Refund,REF75,0,75",
]


def bank(rows=ROWS, order=None):
    d = Desk(("\n".join([HEADER, *rows])).encode(), {"balance": order})
    assert d.valid is not None
    return d


def change(d, kind, **data):
    return copy(d).change(dict(kind=kind, **data))[0]


def confirmed():
    d = change(bank(), "confirm", debit=9, credit=10)
    d = change(d, "confirm", debit=7, credit=8)
    return change(d, "budget", funds="24300", reserve="1250")


def test_full_statement_keeps_amount_only_alternatives_and_labels_them():
    d = bank()
    view = d.view()
    pairs = {(m["d"], m["c"]): m for m in view["candidates"]}
    assert set(pairs) == {(7, 8), (7, 10), (9, 10), (11, 12)}
    assert pairs[9, 10]["days"] == 1 and pairs[9, 10]["ambiguous"]
    assert pairs[9, 10]["evidence"] == "amount_only"
    assert pairs[11, 12]["evidence"] == "shared_reference"
    assert view["pairs"] == []
    assert view["summary"]["total_debit"] == view["summary"]["adjusted_debit"]
    assert "Studio rent" not in json.dumps(view) and "HiddenRef" not in json.dumps(view)
    shown = json.dumps(change(d, "reveal").view())
    assert "Studio rent" in shown and "HiddenRef" not in shown


def test_dismissal_has_no_financial_effect_and_is_reversible():
    d = bank()
    hidden = change(d, "dismiss", debit=11, credit=12)
    assert hidden.view()["pairTotal"] == 3
    assert hidden.view()["summary"] == d.view()["summary"]
    assert change(hidden, "restore-ignored").view()["pairTotal"] == 4
    assert d.view()["pairTotal"] == 4


@pytest.mark.parametrize("days,count", [("0", 1), ("1", 2), ("7", 3), ("", 3)])
def test_equal_amount_filter_and_day_boundaries(days, count):
    d = change(bank(), "pair-filter", days=days, amount="1380.0")
    assert d.view()["pairTotal"] == count
    assert all(x["d"] in (7, 9) for x in d.view()["candidates"])


def test_one_to_one_pairing_removes_competing_options_and_can_be_undone():
    d = change(bank(), "confirm", debit=9, credit=10)
    assert d.view()["pairTotal"] == 2 and not d.view()["candidates"][0]["ambiguous"]
    with pytest.raises(ValueError):
        change(d, "confirm", debit=7, credit=10)
    with pytest.raises(ValueError):
        change(bank(), "confirm", debit=9, credit=8)
    assert change(d, "undo", debit=9, credit=10).view()["pairTotal"] == 4


def test_credit_first_on_same_day_uses_confirmed_order():
    rows = [ROWS[6], ROWS[5]]
    assert bank(rows).view()["pairTotal"] == 1
    d = bank(rows, "ascending")
    assert d.view()["pairTotal"] == 0
    with pytest.raises(ValueError):
        change(d, "confirm", debit=3, credit=2)
    assert bank(rows, "descending").view()["pairTotal"] == 1


def test_whole_file_includes_late_returns_but_excludes_unequal_amounts():
    d = bank([ROWS[5], "2024-09-01,UPI,Q,0,1380.00", "2024-09-01,UPI,R,0,1380.01"])
    assert d.view()["pairTotal"] == 1
    assert change(d, "pair-filter", days="30").view()["pairTotal"] == 0


def test_fixed_budget_and_cutoff_count_each_transaction_once():
    d = change(confirmed(), "fixed-payments", records=[3, 4])
    view = d.view()
    b = view["spending"]
    assert Decimal(b["fixed"]) == 6550 and Decimal(b["personalBudget"]) == 16500
    assert Decimal(b["remaining"]) == 16075
    assert Decimal(b["personalSpent"]) == 425
    assert b["personal"]["below"] == dict(amount="225", count=2, ofFunds="1.36", ofSpending="52.94")
    assert b["personal"]["above"] == dict(amount="200", count=1, ofFunds="1.21", ofSpending="47.06")
    assert b["all"]["below"]["ofFunds"] == "0.93"
    assert Decimal(view["summary"]["total_debit"]) == 9735
    assert Decimal(view["summary"]["adjusted_debit"]) == 6975
    d = change(d, "filters", start=d.first.isoformat(), end=d.last.isoformat(), min="150", top=1)
    updated = d.view()["spending"]
    assert updated["personal"]["below"]["count"] == 1
    assert updated["remaining"] == b["remaining"] and updated["custom"] == "24300"


def test_personal_funds_follow_date_range_and_credit_defaults():
    d = change(confirmed(), "category", record=3, label="Rent", fixed=True)
    narrow = change(d, "filters", start="2024-02-14", end="2024-02-15", min="200", top=5)
    b = narrow.view()["spending"]
    assert b["custom"] is None and b["funds"] == "0" and b["reserve"] == "0"
    assert b["fixedCount"] == 0 and b["all"]["below"]["ofFunds"] is None
    assert b["remaining"] == "-350"
    restored = change(narrow, "filters", start="2024-02-11", end="2024-02-20", min="200", top=1)
    assert restored.view()["spending"] == d.view()["spending"]


def test_no_spending_or_nonpositive_budget_are_explicit():
    d = bank(ROWS[:1])
    b = d.view()["spending"]
    assert b["all"]["above"]["ofSpending"] is None
    assert b["all"]["above"]["ofFunds"] == "0.00"
    d = change(bank(), "budget", funds="0", reserve="500")
    assert d.view()["spending"]["personal"]["below"]["ofFunds"] is None


@pytest.mark.parametrize("value", ["-1", "NaN", "Infinity", "abc"])
def test_invalid_budget_does_not_change_state(value):
    d = bank()
    with pytest.raises(ValueError):
        change(d, "budget", funds=value, reserve="")
    assert d.view()["spending"]["custom"] is None


def test_confirmed_return_cannot_also_be_counted_as_a_fixed_payment():
    d = change(bank(), "fixed-payments", records=[7])
    d = change(d, "confirm", debit=7, credit=8)
    assert d.view()["spending"]["fixedCount"] == 0
    with pytest.raises(ValueError):
        change(d, "fixed-payments", records=[7])
    with pytest.raises(ValueError):
        change(d, "fixed-payments", records=[2])
    assert change(d, "undo", debit=7, credit=8).view()["spending"]["fixedCount"] == 1


@pytest.mark.parametrize("order", ["ascending", "descending", None])
def test_all_pages_match_an_independent_scan_with_repeated_amounts(order):
    rng = Random(2026)
    rows = [
        f"2024-03-{1+n//5:02d},Test,T{n}," + rng.choice(["1,0", "0,1", "0,2", "2,0"])
        for n in range(80)
    ]
    d = bank(rows[::-1] if order == "descending" else rows, order)
    frame = d.valid.dataframe
    data = list(frame.itertuples())
    all_pairs = {
        (a.Index, b.Index): (b.transaction_date - a.transaction_date).days
        for a in data
        for b in data
        if a.debit
        and a.debit == b.credit
        and (
            a.transaction_date < b.transaction_date
            or (
                a.transaction_date == b.transaction_date
                and (order is None or (a.Index < b.Index) == (order == "ascending"))
            )
        )
    }
    assert len(all_pairs) > 50
    dismissed = set(sorted(all_pairs)[::9])
    for window in (None, 0, 1, 7):
        expected = {
            p
            for p, days in all_pairs.items()
            if p not in dismissed and (window is None or days <= window)
        }
        seen = set()
        for idx in range((len(expected) + PAGE_SIZE - 1) // PAGE_SIZE):
            result = pair_page(frame, [], [], dismissed, order, days=window, page=idx)
            assert result["pairTotal"] == len(expected)
            for item in result["candidates"]:
                pair = item["d"], item["c"]
                assert pair not in seen
                seen.add(pair)
                assert item["ambiguous"] == any(
                    p != pair and (p[0] == pair[0] or p[1] == pair[1]) for p in expected
                )
        assert seen == expected
