"""Exercise the real extractor, mapper, cleaner and validator. No stubs."""
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal, Overflow, localcontext

import pandas as pd
import pytest

from core.anonymizer import anonymize_transactions
from core.classifier import classify_transactions
from core.cleaner import CleaningConfig, clean_transactions
from core.extractor import extract_csv
from core.mapper import map_columns
from core.matcher import MatchConfig, find_repayment_candidates as match
from core.validator import validate_transactions


def cleaned(*rows):
    csv = "Date,Description,Reference Number,Debit(INR),Credit(INR)\n" + "\n".join(rows)
    return clean_transactions(map_columns(extract_csv(csv.encode())),
                              CleaningConfig(blank_separate_is_zero=True))


def checked(*rows):
    v = validate_transactions(cleaned(*rows))
    assert v.ready_for_analysis
    return v


def pair(debit="100", credit="100", days=1, desc="Refund", refs=("ORD1", "ORD2")):
    start = date(2026, 12, 1)
    return checked(f"{start},Purchase,{refs[0]},{debit},",
                   f"{start + timedelta(days=days)},{desc},{refs[1]},,{credit}")


def no_suggestion(v):
    try:
        candidates = match(v)
    except ValueError:
        return
    assert not candidates


@pytest.mark.parametrize("mode,refs", [(False, ("ORD1", "ORD2")), (True, ("N/A", "N/A"))])
def test_m01_privacy_output_is_not_evidence(mode, refs):
    original = cleaned(f"2026-12-01,Purchase,{refs[0]},100,",
                       f"2026-12-02,Salary,{refs[1]},,100")
    valid = validate_transactions(original)
    assert valid.ready_for_analysis and match(valid) == []
    private = anonymize_transactions(original.dataframe, pseudonymize=mode)
    no_suggestion(validate_transactions(replace(original, dataframe=private)))


@pytest.mark.parametrize("ref", ["000000", "NULL", "[REDACTED]"])
def test_m01_placeholder(ref):
    no_suggestion(pair(desc="Salary", refs=(ref, ref)))


@pytest.mark.parametrize("field,value", [
    ("currency", "   "), ("currency", "XXX-PRIVATE"),
    ("transaction_type", "credit"), ("debit", Decimal("50")),
])
def test_m02_stale_validation(field, value):
    v = pair()
    if field == "currency":
        v.dataframe[field] = value
    else:
        v.dataframe.at[2, field] = value
    with pytest.raises(ValueError):
        match(v)


def test_m02_changed_amount():
    v = pair(credit="80")
    assert not match(v)
    v.dataframe.at[3, "amount"] = Decimal("100")
    with pytest.raises(ValueError):
        match(v)


def test_m02_missing_required_column():
    v = pair()
    v.dataframe = v.dataframe.drop(columns="reference_number")
    with pytest.raises(ValueError):
        match(v)


@pytest.mark.parametrize("ids", [[2.1, 2.9], ["2", "02"], [0, -1], [True, 3]])
def test_m03_record_ids(ids):
    v = pair()
    v.dataframe.index = ids
    v.source_records = ids.copy()
    with pytest.raises(ValueError):
        match(v)


def test_m04_exponent_context():
    v = pair("1000", "900")
    cfg = MatchConfig(amount_tolerance=Decimal("100"))
    expected = match(v, cfg)
    assert len(expected) == 1 and expected[0].amount_difference == Decimal("100")
    with localcontext() as ctx:
        ctx.Emax = 1
        ctx.traps[Overflow] = False
        assert match(v, cfg) == expected


@pytest.mark.parametrize("days,limit,accepted", [
    (0, 0, True), (1, 0, False), (30, 30, True), (31, 30, False), (366, 366, True),
])
def test_exact_date_limits(days, limit, accepted):
    result = match(pair(days=days), MatchConfig(max_days=limit))
    assert bool(result) == accepted
    if accepted:
        assert result[0].days_elapsed == days


@pytest.mark.parametrize("credit,accepted", [
    ("99999999999999999999999999.989", False),
    ("99999999999999999999999999.990", True),
    ("100000000000000000000000000.01", True),
    ("100000000000000000000000000.02", False),
])
def test_high_precision_both_sides(credit, accepted):
    v = pair("100000000000000000000000000.00", credit)
    with localcontext() as ctx:
        ctx.prec = 4
        found = match(v, MatchConfig(amount_tolerance=Decimal("0.01")))
    assert bool(found) == accepted
    if accepted:
        assert found[0].amount_difference == Decimal("0.01")


@pytest.mark.parametrize("config", [
    MatchConfig(max_days=True), MatchConfig(max_days=367),
    MatchConfig(max_candidates=0), MatchConfig(max_candidates=True),
    MatchConfig(amount_tolerance=0.01), MatchConfig(amount_tolerance=Decimal("-0.01")),
    MatchConfig(amount_tolerance=Decimal("NaN")), MatchConfig(amount_tolerance=Decimal("Inf")),
    MatchConfig(amount_tolerance=Decimal("1E-65")),
])
def test_config_on_valid_input(config):
    v = pair()
    with pytest.raises(ValueError):
        match(v, config)


def test_duplicate_credits_and_exact_limit():
    v = checked("2026-12-01,Purchase,A,100,", "2026-12-03,Refund,B,,100",
                "2026-12-03,Refund,B,,100")
    assert any(i.code == "potential_duplicate" for i in v.issues)
    result = match(v, MatchConfig(max_candidates=2))
    assert {(m.debit_record, m.credit_record) for m in result} == {(2, 3), (2, 4)}
    assert all(m.ambiguous for m in result)
    with pytest.raises(ValueError):
        match(v, MatchConfig(max_candidates=1))


def test_overlapping_candidates_both_sides():
    v = checked("2026-12-01,Buy,A,5,", "2026-12-02,Refund,B,,5",
                "2026-12-03,Buy,C,5,", "2026-12-04,Refund,D,,5")
    edges = match(v)
    assert {(e.debit_record, e.credit_record) for e in edges} == {(2, 3), (2, 5), (4, 5)}
    assert all(e.ambiguous for e in edges)


def test_mixed_currencies_blocked():
    base = cleaned("2026-12-01,Purchase,A,100,", "2026-12-02,Refund,B,,100")
    base.dataframe.at[3, "currency"] = "USD"
    v = validate_transactions(base)
    assert not v.ready_for_analysis
    with pytest.raises(ValueError):
        match(v)


def test_normalized_reference_and_preservation():
    v = pair("10.250", "10.25", desc="Return", refs=("AbC123", "abc123"))
    before = v.dataframe.copy(deep=True)
    ids = v.source_records.copy()
    classified = classify_transactions(v.dataframe)
    private = anonymize_transactions(classified)
    matches = match(v)
    assert len(matches) == 1 and matches[0].evidence == "shared_reference"
    assert "AbC123" not in repr(matches) and "Purchase" not in repr(v)
    assert "category" not in private
    assert ids == v.source_records
    pd.testing.assert_frame_equal(v.dataframe, before)
    pd.testing.assert_frame_equal(classified.drop(columns="category"), before)
    for col in ("amount", "debit", "credit", "balance", "currency", "transaction_date"):
        pd.testing.assert_series_equal(private[col], before[col])
    assert private.at[2, "amount"].as_tuple() == Decimal("-10.250").as_tuple()


def test_invalid_cleaning_blocked():
    v = validate_transactions(cleaned("2026-12-01,Purchase,A,bad,", "2026-12-02,Refund,B,,100"))
    assert not v.ready_for_analysis
    with pytest.raises(ValueError):
        match(v)


def test_m05_sparse_scan_budget(monkeypatch):
    """Operation-count guard for the existing pandas inner loop, not a timing SLA."""
    n = 80
    v = checked(*[f"2026-12-01,Buy {i},A{i},{i+1}," for i in range(n)],
                *[f"2026-12-02,Other {i},B{i},,{i+n+1}" for i in range(n)])
    reads = 0
    original = pd.Series.__getattr__

    def count_dates(series, name):
        nonlocal reads
        if name == "transaction_date":
            reads += 1
        return original(series, name)

    monkeypatch.setattr(pd.Series, "__getattr__", count_dates)
    assert match(v, MatchConfig(max_candidates=1)) == []
    # Generous allowance for row preparation and validation on disjoint amounts.
    # Use the separate scaling benchmark too if the storage or accessor changes.
    assert reads <= 20 * len(v.dataframe)


@pytest.mark.parametrize("desc", ["NO REFUND", "REFUND FAILED", "refund not issued"])
def test_m06_explicitly_unsuccessful_credit(desc):
    v = pair(desc=desc)
    assert not match(v)


def test_traceability_with_nonconsecutive_records():
    original = cleaned("2026-12-01,Purchase,A,100,", "2026-12-02,Refund,B,,100")
    original.dataframe.index = [13, 29]
    original.source_records = [13, 29]
    v = validate_transactions(original)
    assert [(m.debit_record, m.credit_record) for m in match(v)] == [(13, 29)]
    v.source_records.reverse()
    with pytest.raises(ValueError):
        match(v)


def test_zero_amount_has_no_side():
    v = checked("2026-12-01,Purchase,C,0,0", "2026-12-02,Refund,C,,1")
    assert not match(v, MatchConfig(amount_tolerance=Decimal("1")))
