import pytest

from core.extractor import (
    ExtractionError,
    extract_csv,
)


# ==================================================
# SYNTHETIC TEST DATA
# ==================================================

HEADER = "Date,Description,Debit,Credit,Balance\n"

SAMPLE_ROW = "01-12-2026,Sample Shop,100,,900\n"

VALID_CSV = HEADER + SAMPLE_ROW

INR_HEADER = "Date,Debit(INR),Balance(INR)\n"

USD_HEADER = "Date,Debit(USD),Balance(USD)\n"


def run(text: str, **kwargs):
    """Extract synthetic CSV data."""

    return extract_csv(
        text.encode("utf-8"),
        **kwargs,
    )


# ==================================================
# 1. FILE SIZE PROTECTION
# ==================================================


def test_exact_file_size_limit():

    file_bytes = VALID_CSV.encode("utf-8")

    result = extract_csv(
        file_bytes,
        max_file_size=len(file_bytes),
    )

    assert len(result.dataframe) == 1


def test_file_size_limit_exceeded():

    file_bytes = VALID_CSV.encode("utf-8")

    with pytest.raises(
        ExtractionError,
        match="size limit",
    ):
        extract_csv(
            file_bytes,
            max_file_size=len(file_bytes) - 1,
        )


# ==================================================
# 2. CONFIGURATION VALIDATION
# ==================================================


@pytest.mark.parametrize(
    "invalid_limit",
    [0, -1, True, False, 1.5, "100", None],
)
def test_invalid_scan_limits(invalid_limit):

    with pytest.raises(ExtractionError):

        run(
            VALID_CSV,
            max_scan_rows=invalid_limit,
        )


@pytest.mark.parametrize(
    "invalid_limit",
    [0, -1, True, False, 100.5, "1000", None],
)
def test_invalid_file_size_limits(invalid_limit):

    with pytest.raises(ExtractionError):

        run(
            VALID_CSV,
            max_file_size=invalid_limit,
        )


@pytest.mark.parametrize(
    "invalid_header",
    [-1, True, False, 0.5, "0"],
)
def test_invalid_header_types(invalid_header):

    with pytest.raises(ExtractionError):

        run(
            VALID_CSV,
            header_row=invalid_header,
        )


@pytest.mark.parametrize(
    "invalid_delimiter",
    ["", "::", "/", 1, True, []],
)
def test_invalid_delimiters(invalid_delimiter):

    with pytest.raises(ExtractionError):

        run(
            VALID_CSV,
            delimiter=invalid_delimiter,
        )


# ==================================================
# 3. MIXED CURRENCY PROTECTION
# ==================================================


def test_mixed_currency_headers():

    content = (
        INR_HEADER
        + "01-12-2026,100,900\n"
        + USD_HEADER
        + "02-12-2026,50,850\n"
    )

    with pytest.raises(ExtractionError):

        run(content)


def test_mixed_currency_header_beyond_scan_limit():

    transactions = "".join(
        f"01-12-2026,1,{1000 - i}\n"
        for i in range(150)
    )

    content = (
        INR_HEADER
        + transactions
        + USD_HEADER
        + "02-12-2026,50,850\n"
    )

    with pytest.raises(ExtractionError):

        run(content)


def test_mixed_currency_manual_override():

    content = (
        INR_HEADER
        + "01-12-2026,100,900\n"
        + USD_HEADER
        + "02-12-2026,50,850\n"
    )

    with pytest.raises(ExtractionError):

        run(
            content,
            delimiter=",",
            header_row=0,
        )


def test_mixed_currency_manual_later_header():

    content = (
        INR_HEADER
        + "01-12-2026,100,900\n"
        + USD_HEADER
        + "02-12-2026,50,850\n"
    )

    with pytest.raises(ExtractionError):

        run(
            content,
            delimiter=",",
            header_row=2,
        )


def test_same_currency_repeated_header():

    content = (
        INR_HEADER
        + "01-12-2026,100,900\n"
        + INR_HEADER
        + "02-12-2026,50,850\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2

    assert result.repeated_header_records == [3]

    assert result.source_records == [2, 4]

    assert result.has_data_loss is False


# ==================================================
# 4. CONFLICTING TRANSACTION SECTIONS
# ==================================================


def test_distinct_headers_with_equal_scores():

    content = (
        "Date,Debit,Balance\n"
        + "01-12-2026,100,900\n"
        + "Date,Credit,Balance\n"
        + "02-12-2026,50,950\n"
    )

    with pytest.raises(ExtractionError):

        run(content)


def test_distinct_header_beyond_scan_limit():

    transactions = "".join(
        f"01-12-2026,1,{1000 - i}\n"
        for i in range(150)
    )

    content = (
        "Date,Debit,Balance\n"
        + transactions
        + "Date,Credit,Balance\n"
        + "02-12-2026,50,950\n"
    )

    with pytest.raises(ExtractionError):

        run(content)


def test_later_higher_scoring_header():

    content = (
        "Date,Debit,Balance\n"
        + "01-12-2026,100,900\n"
        + HEADER
        + SAMPLE_ROW
    )

    with pytest.raises(ExtractionError):

        run(content)


def test_conflicting_header_with_manual_override():

    content = (
        "Date,Debit,Balance\n"
        + "01-12-2026,100,900\n"
        + "Date,Credit,Balance\n"
        + "02-12-2026,50,950\n"
    )

    with pytest.raises(ExtractionError):

        run(
            content,
            delimiter=",",
            header_row=0,
        )


# ==================================================
# 5. PRIVACY AND EXCEPTION HYGIENE
# ==================================================


def test_duplicate_sensitive_column_error():

    sample_marker = 'SYNTHETIC_FIELD_296'

    content = (
        f"Date,Debit,{sample_marker},{sample_marker},Balance\n"
        + "01-12-2026,100,X,Y,900\n"
    )

    with pytest.raises(ExtractionError) as error:

        run(content)

    message = str(error.value).lower()

    assert "duplicate" in message

    assert "private" not in message

    assert "987" not in message


def test_dataframe_privacy_with_retained_data():

    sample_marker = 'SYNTHETIC_FIELD_318'

    content = (
        HEADER
        + f"01-12-2026,{sample_marker},100,,900\n"
    )

    result = run(content)

    assert (
        result.dataframe.iloc[0]["description"]
        == sample_marker
    )

    assert sample_marker not in repr(result)


def test_rejected_record_privacy_with_retained_data():

    sample_marker = 'SYNTHETIC_FIELD_337'

    content = (
        HEADER
        + SAMPLE_ROW
        + f"02-12-2026,{sample_marker},50\n"
    )

    result = run(content)

    assert len(result.rejected_records) == 1

    record_number, fields = result.rejected_records[0]

    assert record_number == 3

    assert sample_marker in fields

    assert sample_marker not in repr(result)


def test_preamble_privacy_with_retained_data():

    sample_marker = 'SYNTHETIC_FIELD_360'

    content = (
        sample_marker
        + "\n"
        + HEADER
        + SAMPLE_ROW
    )

    result = run(content)

    assert result.preamble_records == [
        (1, [sample_marker])
    ]

    assert sample_marker not in repr(result)


def test_original_column_privacy():

    sample_marker = 'SYNTHETIC_FIELD_380'

    content = (
        f"Date,Debit,Balance,{sample_marker}\n"
        + "01-12-2026,100,900,Sample\n"
    )

    result = run(content)

    assert sample_marker in result.original_columns

    assert sample_marker.lower() not in repr(result).lower()


# ==================================================
# 6. COMPLETE RECORD ACCOUNTING
# ==================================================


def test_ignored_blank_records():

    content = (
        HEADER
        + SAMPLE_ROW
        + "\n"
        + ",,,,\n"
        + "   \n"
        + "02-12-2026,Sample Cafe,50,,850\n"
    )

    result = run(content)

    assert result.ignored_blank_records == [3, 4, 5]

    assert result.source_records == [2, 6]

    assert result.has_data_loss is False


def test_complete_record_accounting():

    content = (
        "Synthetic Bank Statement\n"
        + "Opening Balance: 1000\n"
        + HEADER
        + SAMPLE_ROW
        + "\n"
        + HEADER
        + "02-12-2026,Incomplete Record,50\n"
        + "03-12-2026,Sample Cafe,50,,850\n"
    )

    result = run(content)

    preamble_numbers = [
        number
        for number, _ in result.preamble_records
    ]

    rejected_numbers = [
        number
        for number, _ in result.rejected_records
    ]

    selected_header_number = result.header_row + 1

    accounted_records = (
        preamble_numbers
        + [selected_header_number]
        + result.source_records
        + rejected_numbers
        + result.repeated_header_records
        + result.ignored_blank_records
    )

    assert sorted(accounted_records) == list(
        range(1, 9)
    )

    assert len(accounted_records) == len(
        set(accounted_records)
    )

    assert result.has_data_loss is True


def test_multiline_record_traceability():

    content = (
        HEADER
        + '01-12-2026,"Sample Shop\nBranch 5",100,,900\n'
        + "\n"
        + "02-12-2026,Sample Cafe,50,,850\n"
    )

    result = run(content)

    assert len(result.dataframe) == 2

    assert result.source_records == [2, 4]

    assert result.ignored_blank_records == [3]

    assert (
        result.dataframe.iloc[0]["description"]
        == "Sample Shop\nBranch 5"
    )


def test_only_rejected_records():

    content = (
        HEADER
        + "01-12-2026,Incomplete Record,100\n"
    )

    result = run(content)

    assert result.dataframe.empty

    assert len(result.rejected_records) == 1

    assert result.has_data_loss is True


# ==================================================
# 7. UNNAMED COLUMN PROTECTION
# ==================================================


def test_generated_column_name_collision():

    content = (
        "Date,Debit,Balance,,unnamed 4\n"
        + "01-12-2026,100,900,First,Second\n"
    )

    result = run(content)

    columns = list(result.dataframe.columns)

    assert len(columns) == 5

    assert len(set(columns)) == 5

    assert result.dataframe.iloc[0].tolist() == [
        "01-12-2026",
        "100",
        "900",
        "First",
        "Second",
    ]


def test_unnamed_column_with_rejected_record():

    content = (
        "Date,Debit,Balance,\n"
        + "01-12-2026,100,900,\n"
        + "02-12-2026,50,850,Extra,Unexpected\n"
    )

    result = run(content)

    assert len(result.rejected_records) == 1

    assert result.has_data_loss is True

    assert len(result.dataframe.columns) == 4

    _, fields = result.rejected_records[0]

    assert "Extra" in fields

    assert "Unexpected" in fields


def test_multiple_empty_trailing_columns():

    content = (
        "Date,Debit,Balance,,\n"
        + "01-12-2026,100,900,,\n"
    )

    result = run(content)

    assert list(result.dataframe.columns) == [
        "date",
        "debit",
        "balance",
    ]


# ==================================================
# 8. MANUAL HEADER WARNINGS
# ==================================================


def test_manual_header_exclusion_warning():

    content = (
        "Synthetic Bank Statement\n"
        + "Opening Balance: 1000\n"
        + HEADER
        + SAMPLE_ROW
    )

    result = run(
        content,
        delimiter=",",
        header_row=2,
    )

    assert len(result.preamble_records) == 2

    assert any(
        "manual" in warning.lower()
        and "preamble" in warning.lower()
        for warning in result.warnings
    )


# ==================================================
# 9. MALFORMED CSV DIAGNOSTICS
# ==================================================


def test_malformed_csv_reports_physical_line():

    content = (
        HEADER
        + SAMPLE_ROW
        + '02-12-2026,"Unterminated description,50,,850\n'
    )

    with pytest.raises(
        ExtractionError,
        match=r"(?i)physical line\s+3\b",
    ):

        run(content)
