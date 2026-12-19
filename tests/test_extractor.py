import pytest

from core.extractor import (
    ExtractionError,
    extract_csv,
    normalize_column_name,
)


def test_column_normalization():

    assert normalize_column_name("Debit(INR)") == "debit"

    assert normalize_column_name(
        " TRANSACTION DATE "
    ) == "transaction date"

    assert normalize_column_name(
        "Closing_Balance"
    ) == "closing balance"


def test_standard_csv():

    content = (
        "Date,Debit,Credit,Balance\n"
        "01-12-2026,100,,900\n"
        "02-12-2026,,500,1400\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert result.delimiter == ","
    assert result.header_row == 0
    assert len(result.dataframe) == 2

    assert list(result.dataframe.columns) == [
        "date",
        "debit",
        "credit",
        "balance",
    ]


def test_metadata_before_header():

    content = (
        "Bank Statement\n"
        "Account Holder: Sample User\n"
        "\n"
        "Date,Debit,Credit,Balance\n"
        "01-12-2026,100,,900\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert result.header_row == 3
    assert len(result.dataframe) == 1


def test_semicolon_delimiter():

    content = (
        "Date;Withdrawal;Deposit;Balance\n"
        "01-12-2026;100;;900\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert result.delimiter == ";"
    assert len(result.dataframe) == 1


def test_tab_delimiter():

    content = (
        "Date\tDebit\tCredit\tBalance\n"
        "01-12-2026\t100\t\t900\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert result.delimiter == "\t"


def test_footer_warning():

    content = (
        "Date,Debit,Credit,Balance\n"
        "01-12-2026,100,,900\n"
        "Computer-generated statement\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert len(result.dataframe) == 1
    assert len(result.warnings) == 1


def test_empty_file():

    with pytest.raises(ExtractionError):
        extract_csv(b"")


def test_invalid_header():

    content = "Hello,World\nExample,Data"

    with pytest.raises(ExtractionError):
        extract_csv(content.encode("utf-8"))


def test_combined_amount_format():

    content = (
        "Date,Amount,Type,Balance\n"
        "01-12-2026,100,DR,900\n"
    )

    result = extract_csv(content.encode("utf-8"))

    assert len(result.dataframe) == 1
    assert "amount" in result.dataframe.columns
    assert "type" in result.dataframe.columns


def test_utf16_encoding():

    content = (
        "Date,Debit,Credit,Balance\n"
        "01-12-2026,100,,900\n"
    )

    result = extract_csv(content.encode("utf-16"))

    assert result.encoding == "utf-16"
    assert len(result.dataframe) == 1


def test_duplicate_columns():

    content = (
        "Date,Debit,Debit(INR),Balance\n"
        "01-12-2026,100,100,900\n"
    )

    with pytest.raises(ExtractionError):
        extract_csv(content.encode("utf-8"))
