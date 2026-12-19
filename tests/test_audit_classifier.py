"""Independent rule, direction and description tests."""
import pandas as pd
import pytest

from core.classifier import CategoryRule, classify_transactions


def row(text="abc", direction="debit"):
    return pd.DataFrame({"description": [text], "transaction_type": [direction]})


def test_c01_unordered_priority():
    rules = {CategoryRule("A", ("abc",)), CategoryRule("B", ("abc",))}
    with pytest.raises(ValueError):
        classify_transactions(row(), rules)


@pytest.mark.parametrize("direction", ["", "typo", "credit "])
def test_c02_unknown_direction(direction):
    try:
        out = classify_transactions(row("UPI SALARY", direction))
    except ValueError:
        return
    assert out.category.iat[0] == "Uncategorized"


@pytest.mark.parametrize("rules", [None, CategoryRule("A", ("abc",)),
                                   [CategoryRule("A", ("abc",), pd.NA)]])
def test_c03_malformed_rules(rules):
    with pytest.raises(ValueError):
        classify_transactions(row(), rules)


@pytest.mark.parametrize("text", [pd.NA, float("nan"), 123, ["salary"], "  "])
def test_nontext_or_blank(text):
    assert classify_transactions(row(text, "credit")).category.iat[0] == "Uncategorized"


def test_literal_and_word_boundaries():
    rules = [CategoryRule("Literal", ("a+b",))]
    df = pd.concat([row(t) for t in ("A+B!", "aab", "a+b2", "x_a+b", "(a+b)")])
    result = classify_transactions(df, rules)
    assert result.category.tolist() == ["Literal", "Uncategorized", "Uncategorized",
                                        "Uncategorized", "Literal"]
    assert result.index.equals(df.index)


def test_conflict_and_zero_direction():
    assert classify_transactions(row("salary reversal", "credit")).category.iat[0] == "Refund"
    assert classify_transactions(row("salary", "zero")).category.iat[0] == "Uncategorized"
    rule = CategoryRule("Memo", ("UPI",), "zero")
    assert classify_transactions(row("UPI", "zero"), (rule,)).category.iat[0] == "Memo"


def test_nullable_description_and_original_category():
    df = row(pd.NA).assign(category="Manual")
    before = df.copy(deep=True)
    out = classify_transactions(df)
    assert out.category.iat[0] == "Uncategorized"  # current overwrite policy
    pd.testing.assert_frame_equal(df, before)


@pytest.mark.parametrize("text", ["NO REFUND", "REFUND FAILED", "refund not issued"])
def test_m06_failed_refund_category(text):
    assert classify_transactions(row(text, "credit")).category.iat[0] != "Refund"


def test_missing_direction_does_not_match_unrestricted_rule():
    assert classify_transactions(row("UPI", pd.NA)).category.iat[0] == "Uncategorized"
