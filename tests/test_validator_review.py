from decimal import Decimal
import pytest

from core.cleaner import CleaningConfig, clean_transactions
from core.extractor import extract_csv
from core.mapper import map_columns
from core.validator import (
    ValidationConfig,
    ValidationError,
    validate_transactions,
)


def _run_validation(csv_text: str, cfg: ValidationConfig | None = None):
    extraction = extract_csv(csv_text.encode("utf-8"))
    mapped = map_columns(extraction)
    cleaned = clean_transactions(
        mapped,
        CleaningConfig(blank_separate_is_zero=True),
    )
    return validate_transactions(cleaned, cfg)


def test_same_day_multiple_transactions_reconcile():
    csv_text = (
        "Date,Description,Debit (INR),Credit (INR),Balance (INR)\n"
        "2026-12-01,Tx1,100,,900\n"
        "2026-12-01,Tx2,,250,1150\n"
    )
    result = _run_validation(csv_text, ValidationConfig("ascending"))
    assert result.ready_for_analysis
    assert result.balance_pairs_checked == 1


def test_mixed_currency_blocks_ready_for_analysis():
    csv_text = (
        "Date,Description,Debit (INR),Credit (INR),Balance (INR)\n"
        "2026-12-01,Tx1,100,,900\n"
        "2026-12-02,Tx2,USD 50,,850\n"
    )
    result = _run_validation(csv_text, ValidationConfig("ascending"))
    assert not result.is_valid
    assert not result.ready_for_analysis
    assert any(i.code == "currency_conflict" for i in result.issues)


def test_date_order_conflict_flagged():
    csv_text = (
        "Date,Description,Debit (INR),Credit (INR),Balance (INR)\n"
        "2026-12-05,Later,100,,900\n"
        "2026-12-01,Earlier,50,,850\n"
    )
    result = _run_validation(csv_text, ValidationConfig("ascending"))
    assert not result.is_valid
    assert any(i.code == "date_order_conflict" for i in result.issues)


def test_invalid_validation_config_types():
    csv_text = (
        "Date,Description,Debit (INR),Credit (INR),Balance (INR)\n"
        "2026-12-01,Tx1,100,,900\n"
    )
    with pytest.raises(ValidationError):
        _run_validation(csv_text, ValidationConfig(balance_order="sideways"))
    with pytest.raises(ValidationError):
        _run_validation(csv_text, ValidationConfig(balance_tolerance=Decimal("-0.01")))


def test_reconciliation_skip_data_loss():
    r = _run_validation("Date,Debit (INR),Balance (INR)\n2026-12-01,100,900\n2026-12-02,50,850\nbad,row\n", ValidationConfig("ascending"))
    assert not r.ready_for_analysis and r.balance_pairs_checked == 0
    assert {"balance_reconciliation_skipped", "balance_skipped_data_loss"} <= {i.code for i in r.issues}


@pytest.mark.parametrize("tolerance", [Decimal("0"), Decimal("0.01")])
def test_tolerance_boundary(tolerance):
    r = _run_validation("Date,Debit (INR),Balance (INR)\n2026-12-01,100,900\n2026-12-02,50,850\n", ValidationConfig("ascending", tolerance))
    assert r.ready_for_analysis and r.balance_pairs_checked == 1


@pytest.mark.parametrize("tolerance", [Decimal("NaN"), Decimal("Infinity"), 0, Decimal("1e65")])
def test_bad_tolerance(tolerance):
    with pytest.raises(ValidationError):
        _run_validation("Date,Debit (INR)\n2026-12-01,100\n", ValidationConfig(balance_tolerance=tolerance))
