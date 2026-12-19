"""Synthetic privacy regressions. Failed assertions describe the intended contract."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from core.anonymizer import anonymize_transactions
from core.mapper import STANDARD_FIELDS


@pytest.fixture
def frame():
    row = dict(transaction_date=date(2026, 12, 1), value_date=None,
               description="Private customer", reference_number="R-123",
               debit=Decimal("10.25"), credit=Decimal("0.00"),
               amount=Decimal("-10.25"), transaction_type="debit",
               balance=Decimal("45.25"), currency="INR")
    return pd.DataFrame([row], columns=STANDARD_FIELDS, dtype=object,
                        index=pd.Index([42], name="source_record"))


def test_a01_axis_names(frame):
    frame.index.name = "PRIVATE_OWNER"
    frame.columns.name = "PRIVATE_BRANCH"
    out = anonymize_transactions(frame)
    assert list(out.index) == [42]
    assert out.index.name in (None, "source_record") and out.columns.name is None


@pytest.mark.parametrize("mode", [False, True])
def test_a01_private_index(frame, mode):
    frame.index = pd.Index(["PRIVATE_EMAIL"])
    try:
        out = anonymize_transactions(frame, pseudonymize=mode)
    except ValueError as exc:
        assert "PRIVATE_EMAIL" not in repr(exc)
        return
    assert "PRIVATE_EMAIL" not in out.to_csv()


@pytest.mark.parametrize("axis", ["columns", "currency"])
def test_a01_hidden_categories(frame, axis):
    frame["PRIVATE_EXTRA"] = "value"
    frame.columns = pd.CategoricalIndex(frame.columns)
    frame["currency"] = pd.Categorical(["INR"], categories=["INR", "PRIVATE_UNUSED"])
    out = anonymize_transactions(frame)
    if axis == "columns":
        assert "PRIVATE_EXTRA" not in getattr(out.columns, "categories", ())
    else:
        assert "PRIVATE_UNUSED" not in getattr(out.currency.dtype, "categories", ())


@pytest.mark.parametrize("field,value", [
    ("currency", "PRIVATE_HOLDER"), ("transaction_type", "PRIVATE_HOLDER"),
    ("transaction_date", "PRIVATE_HOLDER"), ("balance", ["PRIVATE_HOLDER"]),
    ("amount", Decimal("NaN")),
])
def test_a02_invalid_retained_cells(frame, field, value):
    frame.at[42, field] = value
    with pytest.raises(ValueError) as caught:
        anonymize_transactions(frame)
    assert "PRIVATE_HOLDER" not in repr(caught.value)


def test_a03_encoding_error_is_private(frame):
    frame.at[42, "description"] = "PRIVATE_HOLDER\ud800"
    with pytest.raises(ValueError) as caught:
        anonymize_transactions(frame, pseudonymize=True)
    assert "PRIVATE_HOLDER" not in repr(caught.value)


def test_fresh_key_and_blank_handling(frame):
    frame.at[42, "reference_number"] = " \t"
    before = frame.copy(deep=True)
    a, b = [anonymize_transactions(frame, pseudonymize=True) for _ in range(2)]
    assert a.at[42, "description"] != b.at[42, "description"]
    assert a.at[42, "reference_number"] == b.at[42, "reference_number"] == ""
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("case", ["missing", "duplicate", "bad_mode", "mutable_key"])
def test_schema_and_mode_guards(frame, case):
    kwargs = {}
    if case == "missing":
        frame = frame.drop(columns=["balance"])
    elif case == "duplicate":
        frame = pd.concat([frame, frame[["description"]]], axis=1)
    elif case == "bad_mode":
        kwargs["pseudonymize"] = 1
    else:
        kwargs["key"] = bytearray(32)
    with pytest.raises(ValueError):
        anonymize_transactions(frame, **kwargs)


@pytest.mark.parametrize("mode", [False, True])
def test_a04_retained_array_storage(mode):
    """Inspect only this synthetic result. A visible-column scan alone misses this."""
    from core.cleaner import CleaningConfig, clean_transactions
    from core.extractor import extract_csv
    from core.mapper import map_columns
    from core.validator import validate_transactions

    data = (b"Date,Description,Reference Number,Debit(INR),Credit(INR)\n"
            b"2026-12-01,PRIVATE_BUY,PRIVATE_REF,10,\n"
            b"2026-12-02,Refund,REF2,,10")
    clean = clean_transactions(map_columns(extract_csv(data)),
                               CleaningConfig(blank_separate_is_zero=True))
    v = validate_transactions(clean)
    assert v.ready_for_analysis
    result = anonymize_transactions(v.dataframe, pseudonymize=mode)
    assert "PRIVATE_" not in result.to_csv()
    array = result["amount"].to_numpy(copy=False)
    while getattr(array, "base", None) is not None:
        array = array.base
    assert not any(isinstance(x, str) and x.startswith("PRIVATE_") for x in array.flat)


def test_unexpected_column_excluded_after_classification(frame):
    from core.classifier import CategoryRule, classify_transactions

    rules = (CategoryRule("PRIVATE_LABEL", ("customer",)),)
    categorized = classify_transactions(frame, rules)
    assert categorized.at[42, "category"] == "PRIVATE_LABEL"
    assert "PRIVATE_LABEL" not in anonymize_transactions(categorized).to_csv()
