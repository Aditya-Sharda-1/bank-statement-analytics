from decimal import Decimal
import pandas as pd
import pytest

from core.cleaner import (
    CleaningConfig,
    CleaningError,
    clean_transactions,
    parse_date,
    parse_money,
)
from core.extractor import extract_csv
from core.mapper import MappingResult, STANDARD_FIELDS, map_columns


def _clean_csv(text: str, **cfg_kwargs):
    extraction = extract_csv(text.encode("utf-8"))
    mapped = map_columns(extraction)
    return clean_transactions(mapped, CleaningConfig(**cfg_kwargs))


def test_parse_money_precision_and_zero_vs_blank():
    val, ccy = parse_money("0.00", "western")
    assert val == Decimal("0.00")
    assert ccy is None

    blank_val, blank_ccy = parse_money("   ", "western")
    assert blank_val is None
    assert blank_ccy is None


def test_parse_money_rejects_non_finite_and_malformed():
    for bad in ("NaN", "-Infinity", "1,00,00", "USD 10 EUR"):
        with pytest.raises(ValueError):
            parse_money(bad, "western")


def test_parse_date_leap_year_and_invalid_calendar():
    assert parse_date("2024-02-29", None) == parse_date("29/02/2024", "DMY")
    with pytest.raises(ValueError):
        parse_date("2023-02-29", "DMY")


def test_clean_preserves_input_mapping_and_source_records():
    csv_text = (
        "Date,Description,Debit (INR),Credit (INR),Balance (INR)\n"
        "2026-12-01,Coffee,50.00,,950.00\n"
        "2026-12-02,Salary,,1000.00,1950.00\n"
    )
    extraction = extract_csv(csv_text.encode("utf-8"))
    mapped = map_columns(extraction)
    snapshot = mapped.dataframe.copy(deep=True)

    result = clean_transactions(
        mapped,
        CleaningConfig(blank_separate_is_zero=True),
    )

    assert mapped.dataframe.equals(snapshot)
    assert result.source_records == extraction.source_records
    assert list(result.dataframe.columns) == list(STANDARD_FIELDS)


def test_clean_rejects_invalid_mapping_contract():
    bad_df = pd.DataFrame(
        [{"transaction_date": "2026-12-01", "amount": "10"}],
        index=[1],
    )
    bad_mapping = MappingResult(
        dataframe=bad_df,
        mapping={"transaction_date": "transaction_date", "amount": "amount"},
        amount_format="amount_only",
        source_records=[999],
    )
    with pytest.raises(CleaningError):
        clean_transactions(bad_mapping)


def test_combined_negative_amount_distinct_issue():
    csv_text = "Date,Amount (INR),Type\n2026-12-01,-100,DR\n"
    result = _clean_csv(csv_text, combined_direction_confirmed=True)
    assert any(i.code == "negative_combined_amount" for i in result.issues)


def test_fractional_precision():
    assert parse_money("12.345")[0] == Decimal("12.345")


def test_currency_field_attribution():
    r = _clean_csv("Date,Debit (INR),Credit (INR)\n2026-12-01,USD 100,\n", blank_separate_is_zero=True)
    assert any(i.code == "row_currency_conflict" and i.field == "debit" and i.source_record == 2 for i in r.issues)
    assert r.dataframe.loc[2,"currency"] is None


def test_config_header_conflict():
    r = _clean_csv("Date,Debit (INR)\n2026-12-01,100\n", currency="USD", blank_separate_is_zero=True)
    assert any(i.code == "configured_currency_conflict" for i in r.issues)
    assert r.dataframe.loc[2,"currency"] is None


def test_invalid_currency_config():
    with pytest.raises(CleaningError):
        _clean_csv("Date,Debit\n2026-12-01,100\n", currency=[])
