import pytest

from core.extractor import (
    ExtractionError,
    extract_csv,
    normalize_column_name,
)


HEADER = "Date,Description,Debit,Credit,Balance\n"

SAMPLE_ROW = "01-12-2026,Sample Shop,100,,900\n"


def run(text: str, encoding: str = "utf-8", **kwargs):
    """Helper function for extracting synthetic CSV data."""

    return extract_csv(text.encode(encoding), **kwargs)


# ==================================================
# SECTION 1: EXISTING BEHAVIOUR TO PRESERVE
# ==================================================


def test_raw_values_are_preserved():

    content = (
        HEADER
        + '01-12-2026,"Shop, X",0100,"1,234.50",900\n'
    )

    result = run(content)

    assert result.dataframe.iloc[0].tolist() == [
        "01-12-2026",
        "Shop, X",
        "0100",
        "1,234.50",
        "900",
    ]


def test_quoted_multiline_field():

    content = (
        HEADER
        + '01-12-2026,"ATM, MUMBAI\nBRANCH 5",100,,900\n'
        + "02-12-2026,Sample Cafe,,50,950\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2

    assert (
        result.dataframe.iloc[0]["description"]
        == "ATM, MUMBAI\nBRANCH 5"
    )

    assert result.warnings == []


def test_crlf_line_endings():

    content = (HEADER + SAMPLE_ROW).replace(
        "\n", "\r\n"
    )

    result = run(content)

    assert len(result.dataframe) == 1
    assert result.dataframe.iloc[0]["balance"] == "900"


def test_utf8_bom():

    result = run(
        HEADER + SAMPLE_ROW,
        encoding="utf-8-sig",
    )

    assert result.original_columns[0] == "Date"


def test_cp1252_encoding():

    content = (
        HEADER
        + "01-12-2026,Café,100,,900\n"
    )

    result = run(content, encoding="cp1252")

    assert result.encoding == "cp1252"
    assert result.dataframe.iloc[0]["description"] == "Café"


def test_utf16_big_endian_bom():

    raw = (
        b"\xfe\xff"
        + (HEADER + SAMPLE_ROW).encode("utf-16-be")
    )

    result = extract_csv(raw)

    assert len(result.dataframe) == 1


def test_blank_records_are_ignored():

    content = (
        HEADER
        + SAMPLE_ROW
        + "\n"
        + ",,,,\n"
        + "   \n"
        + "02-12-2026,Sample Cafe,,50,950\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2
    assert result.warnings == []


def test_unterminated_quote_is_rejected():

    content = (
        HEADER
        + '01-12-2026,"Sample Shop,100,,900\n'
        + "02-12-2026,Sample Cafe,,50,950\n"
    )

    with pytest.raises(
        ExtractionError,
        match="Malformed",
    ):
        run(content)


# ==================================================
# SECTION 2: DATA INTEGRITY
# ==================================================


def test_rejected_records_are_retained():

    content = (
        HEADER
        + SAMPLE_ROW
        + "02-12-2026,SHOP, MUMBAI,100,,800\n"
        + "03-12-2026,Sample Cafe,,50,850\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2
    assert len(result.rejected_records) == 1

    record_number, fields = result.rejected_records[0]

    assert record_number == 3
    assert "SHOP" in fields
    assert " MUMBAI" in fields


def test_data_loss_is_flagged():

    content = (
        HEADER
        + SAMPLE_ROW
        + "02-12-2026,Incomplete Record,50\n"
    )

    result = run(content)

    assert result.has_data_loss is True


def test_valid_file_has_no_data_loss():

    result = run(HEADER + SAMPLE_ROW)

    assert result.has_data_loss is False
    assert result.rejected_records == []


def test_source_record_traceability():

    content = (
        HEADER
        + SAMPLE_ROW
        + "\n"
        + "02-12-2026,Sample Cafe,,50,950\n"
    )

    result = run(content)

    assert result.source_records == [2, 4]


def test_preamble_is_preserved():

    content = (
        "Bank Statement\n"
        "Opening Balance: 1000\n"
        + HEADER
        + SAMPLE_ROW
    )

    result = run(content)

    assert len(result.preamble_records) == 2

    assert result.preamble_records[0] == (
        1,
        ["Bank Statement"],
    )


# ==================================================
# SECTION 3: HEADER AND COLUMN HANDLING
# ==================================================


@pytest.mark.parametrize(
    "column_name, expected",
    [
        ("Debit_INR", "debit"),
        ("Credit_USD", "credit"),
        ("Balance_INR", "balance"),
        ("Debit(INR)", "debit"),
        ("Debit-INR", "debit"),
    ],
)
def test_currency_suffix_normalization(
    column_name,
    expected,
):

    assert normalize_column_name(column_name) == expected


def test_repeated_header_inside_scan_window():

    content = (
        HEADER
        + SAMPLE_ROW
        + HEADER
        + "02-12-2026,Sample Cafe,,50,950\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2

    assert not (
        result.dataframe["date"] == "Date"
    ).any()


def test_repeated_header_beyond_scan_window():

    body = "".join(
        f"01-12-2026,Sample Shop {i},1,,900\n"
        for i in range(150)
    )

    content = (
        HEADER
        + body
        + HEADER
        + SAMPLE_ROW
    )

    result = run(content)

    assert len(result.dataframe) == 151

    assert not (
        result.dataframe["date"] == "Date"
    ).any()


def test_empty_trailing_column():

    content = (
        "Date,Debit,Credit,Balance,\n"
        "01-12-2026,100,,900,\n"
    )

    result = run(content)

    assert list(result.dataframe.columns) == [
        "date",
        "debit",
        "credit",
        "balance",
    ]


def test_nonempty_unnamed_column_is_preserved():

    content = (
        "Date,Debit,Credit,Balance,\n"
        "01-12-2026,100,,900,Extra Information\n"
    )

    result = run(content)

    assert "unnamed_5" in result.dataframe.columns

    assert (
        result.dataframe.iloc[0]["unnamed_5"]
        == "Extra Information"
    )


def test_duplicate_column_error():

    content = (
        "Date,Debit,Debit(INR),Balance\n"
        "01-12-2026,100,100,900\n"
    )

    with pytest.raises(
        ExtractionError,
        match="debit",
    ):
        run(content)


# ==================================================
# SECTION 4: MANUAL OVERRIDES
# ==================================================


def test_manual_header_selection():

    content = (
        "Sample Metadata\n"
        "More Metadata\n"
        "Unknown Date,Unknown Amount\n"
        "01-12-2026,100\n"
    )

    result = run(
        content,
        delimiter=",",
        header_row=2,
    )

    assert result.header_row == 2
    assert len(result.dataframe) == 1


def test_manual_delimiter_selection():

    content = (
        "Date|Debit|Credit|Balance\n"
        "01-12-2026|100||900\n"
    )

    result = run(
        content,
        delimiter="|",
    )

    assert result.delimiter == "|"


def test_invalid_manual_header():

    with pytest.raises(ExtractionError):

        run(
            HEADER + SAMPLE_ROW,
            delimiter=",",
            header_row=500,
        )


def test_custom_header_scan_limit():

    content = (
        "Sample Metadata\n" * 110
        + HEADER
        + SAMPLE_ROW
    )

    result = run(
        content,
        max_scan_rows=150,
    )

    assert result.header_row == 110


# ==================================================
# SECTION 5: ENCODING AND FILE STRUCTURE
# ==================================================


def test_utf16_without_bom():

    result = run(
        HEADER + SAMPLE_ROW,
        encoding="utf-16-le",
    )

    assert len(result.dataframe) == 1


def test_legacy_encoding_warning():

    content = (
        HEADER
        + "01-12-2026,Café,100,,900\n"
    )

    result = run(content, encoding="cp1252")

    assert any(
        "cp1252" in warning.lower()
        for warning in result.warnings
    )


def test_bare_carriage_return():

    content = (HEADER + SAMPLE_ROW).replace(
        "\n", "\r"
    )

    result = run(content)

    assert len(result.dataframe) == 1


def test_zero_transaction_statement():

    result = run(HEADER)

    assert result.dataframe.empty
    assert result.has_data_loss is False


# ==================================================
# SECTION 6: PRIVACY
# ==================================================


def test_dataframe_repr_privacy():

    content = (
        HEADER
        + "01-12-2026,PRIVATE_REFERENCE_123,100,,900\n"
    )

    result = run(content)

    assert "PRIVATE_REFERENCE_123" not in repr(result)


def test_rejected_record_repr_privacy():

    content = (
        HEADER
        + SAMPLE_ROW
        + "02-12-2026,PRIVATE_REJECTED_456,50\n"
    )

    result = run(content)

    assert "PRIVATE_REJECTED_456" not in repr(result)


def test_preamble_repr_privacy():

    content = (
        "PRIVATE_ACCOUNT_789\n"
        + HEADER
        + SAMPLE_ROW
    )

    result = run(content)

    assert "PRIVATE_ACCOUNT_789" not in repr(result)
