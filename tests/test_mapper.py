import pytest

from core.extractor import extract_csv

from core.mapper import (
    MappingError,
    map_columns,
)


# ==================================================
# TEST HELPER
# ==================================================


def run_mapping(
    text,
    manual_mapping=None,
    **extraction_options,
):

    extraction = extract_csv(
        text.encode("utf-8"),
        **extraction_options,
    )

    return map_columns(
        extraction,
        manual_mapping=manual_mapping,
    )


# ==================================================
# BASIC AUTOMATIC MAPPING
# ==================================================


def test_standard_mapping():

    result = run_mapping(
        "Date,Description,Debit,Credit,Balance\n"
        "01-12-2026,Sample Shop,100,,900\n"
    )

    assert list(result.dataframe.columns) == [
        "transaction_date",
        "description",
        "debit",
        "credit",
        "balance",
    ]

    assert result.amount_format == "separate"


def test_alternative_bank_headers():

    result = run_mapping(
        "Txn Date,Particulars,Withdrawal,Deposit,Running Balance\n"
        "01-12-2026,Sample Shop,100,,900\n"
    )

    assert result.mapping["transaction_date"] == "txn date"

    assert result.mapping["description"] == "particulars"

    assert result.mapping["debit"] == "withdrawal"

    assert result.mapping["credit"] == "deposit"

    assert result.mapping["balance"] == "running balance"


def test_original_statement_schema():

    result = run_mapping(
        "Transaction Date,Value Date,Description/Narration,"
        "Cheque/Reference No.,Debit (INR),Credit (INR),"
        "Balance (INR)\n"
        "01-12-2026,02-12-2026,Sample Shop,"
        "REF001,100,,900\n"
    )

    assert result.mapping["value_date"] == "value date"

    assert result.mapping["reference_number"] == (
        "cheque reference no"
    )

    assert result.currency == "INR"


# ==================================================
# RAW DATA PRESERVATION
# ==================================================


def test_raw_values_are_preserved():

    result = run_mapping(
        "Date,Description,Debit,Credit,Balance\n"
        '01-12-2026,"Sample, Shop","1,200.50",,00900\n'
    )

    assert result.dataframe.iloc[0].tolist() == [
        "01-12-2026",
        "Sample, Shop",
        "1,200.50",
        "",
        "00900",
    ]


def test_original_dataframe_not_modified():

    extraction = extract_csv(
        b"Date,Debit,Credit\n"
        b"01-12-2026,100,\n"
    )

    original = extraction.dataframe.copy(deep=True)

    result = map_columns(extraction)

    result.dataframe.iloc[0, 1] = "999"

    assert extraction.dataframe.equals(original)


def test_source_records_preserved():

    result = run_mapping(
        "Date,Debit,Credit\n"
        "01-12-2026,100,\n"
        "\n"
        "02-12-2026,,200\n"
    )

    assert result.source_records == [2, 4]


# ==================================================
# AMOUNT REPRESENTATIONS
# ==================================================


def test_combined_amount_format():

    result = run_mapping(
        "Date,Amount,Type,Balance\n"
        "01-12-2026,100,DR,900\n"
    )

    assert result.amount_format == "combined"

    assert result.dataframe.iloc[0]["amount"] == "100"

    assert result.dataframe.iloc[0]["transaction_type"] == "DR"


def test_amount_only_format():

    result = run_mapping(
        "Date,Amount,Balance\n"
        "01-12-2026,-100,900\n"
    )

    assert result.amount_format == "amount_only"

    assert result.dataframe.iloc[0]["amount"] == "-100"

    assert any(
        "direction convention" in warning
        for warning in result.warnings
    )


def test_debit_only_format():

    result = run_mapping(
        "Date,Debit\n"
        "01-12-2026,100\n"
    )

    assert result.amount_format == "separate"

    assert "credit" not in result.dataframe.columns


def test_credit_only_format():

    result = run_mapping(
        "Date,Credit\n"
        "01-12-2026,100\n"
    )

    assert result.amount_format == "separate"

    assert "debit" not in result.dataframe.columns


def test_conflicting_amount_formats():

    with pytest.raises(
        MappingError,
        match="Conflicting",
    ):

        run_mapping(
            "Date,Debit,Credit,Amount\n"
            "01-12-2026,100,,100\n"
        )


# ==================================================
# DATE HANDLING
# ==================================================


def test_transaction_and_value_date():

    result = run_mapping(
        "Transaction Date,Value Date,Debit\n"
        "01-12-2026,02-12-2026,100\n"
    )

    assert result.dataframe.iloc[0]["transaction_date"] == (
        "01-12-2026"
    )

    assert result.dataframe.iloc[0]["value_date"] == (
        "02-12-2026"
    )


def test_missing_transaction_date():

    with pytest.raises(
        MappingError,
        match="transaction date",
    ):

        run_mapping(
            "Value Date,Debit\n"
            "01-12-2026,100\n"
        )


def test_missing_amount_columns():

    with pytest.raises(
        MappingError,
        match="amount columns",
    ):

        run_mapping(
            "Date,Balance\n"
            "01-12-2026,900\n"
        )


# ==================================================
# AMBIGUITY AND MANUAL MAPPING
# ==================================================


def test_ambiguous_date_columns():

    with pytest.raises(
        MappingError,
        match="Ambiguous",
    ):

        run_mapping(
            "Transaction Date,Posting Date,Debit\n"
            "01-12-2026,02-12-2026,100\n"
        )


def test_ambiguous_debit_columns():

    with pytest.raises(
        MappingError,
        match="Ambiguous",
    ):

        run_mapping(
            "Date,Debit,Withdrawal\n"
            "01-12-2026,100,100\n"
        )


def test_manual_mapping_resolves_ambiguity():

    result = run_mapping(
        "Transaction Date,Posting Date,Debit\n"
        "01-12-2026,02-12-2026,100\n",
        manual_mapping={
            "transaction_date": "posting date",
        },
    )

    assert result.dataframe.iloc[0]["transaction_date"] == (
        "02-12-2026"
    )


def test_manual_mapping_unknown_headers():

    result = run_mapping(
        "Custom Date,Custom Payment\n"
        "01-12-2026,100\n",
        delimiter=",",
        header_row=0,
        manual_mapping={
            "transaction_date": "custom date",
            "debit": "custom payment",
        },
    )

    assert result.amount_format == "separate"
    assert result.mapping == {"transaction_date": "custom date", "debit": "custom payment"}
    assert result.dataframe.iloc[0].tolist() == ["01-12-2026", "100"]


def test_manual_mapping_disables_redundant_amount():

    result = run_mapping(
        "Date,Debit,Credit,Amount\n"
        "01-12-2026,100,,100\n",
        manual_mapping={
            "amount": None,
        },
    )

    assert result.amount_format == "separate"

    assert "amount" in result.unmapped_columns


def test_invalid_manual_target():

    with pytest.raises(MappingError, match="unsupported target"):

        run_mapping(
            "Date,Debit\n"
            "01-12-2026,100\n",
            manual_mapping={
                "invalid_field": "debit",
            },
        )


def test_invalid_manual_source():

    with pytest.raises(MappingError, match="does not exist"):

        run_mapping(
            "Date,Debit\n"
            "01-12-2026,100\n",
            manual_mapping={
                "debit": "missing_column",
            },
        )


def test_duplicate_manual_source():

    with pytest.raises(
        MappingError,
        match="multiple fields",
    ):

        run_mapping(
            "Date,Debit\n"
            "01-12-2026,100\n",
            manual_mapping={
                "debit": "debit",
                "credit": "debit",
            },
        )


def test_invalid_manual_configuration():

    with pytest.raises(MappingError, match="must be a dictionary"):

        run_mapping(
            "Date,Debit\n"
            "01-12-2026,100\n",
            manual_mapping="invalid",
        )


# ==================================================
# CURRENCY METADATA
# ==================================================


@pytest.mark.parametrize(
    "label,expected",
    [
        ("Debit (INR)", "INR"),
        ("Debit (USD)", "USD"),
        ("Debit (EUR)", "EUR"),
        ("Debit (GBP)", "GBP"),
        ("Debit (₹)", "INR"),
        ("Debit (€)", "EUR"),
        ("Debit (£)", "GBP"),
        ("Debit (Rs.)", "INR"),
    ],
)
def test_currency_detection(label, expected):

    result = run_mapping(
        f"Date,{label}\n"
        "01-12-2026,100\n"
    )

    assert result.currency == expected

    assert result.currency_by_field["debit"] == expected


def test_unknown_currency():

    result = run_mapping(
        "Date,Debit\n"
        "01-12-2026,100\n"
    )

    assert result.currency is None


def test_ambiguous_dollar_symbol():

    result = run_mapping(
        "Date,Debit ($)\n"
        "01-12-2026,100\n"
    )

    assert result.currency is None


def test_conflicting_currencies():

    with pytest.raises(
        MappingError,
        match="Multiple currencies",
    ):

        run_mapping(
            "Date,Debit (INR),Credit (USD)\n"
            "01-12-2026,100,200\n"
        )


def test_currency_column_preserved():

    result = run_mapping(
        "Date,Debit,Currency\n"
        "01-12-2026,100,INR\n"
    )

    assert result.dataframe.iloc[0]["currency"] == "INR"


# ==================================================
# OPTIONAL AND UNMAPPED FIELDS
# ==================================================


def test_optional_columns_missing():

    result = run_mapping(
        "Date,Debit\n"
        "01-12-2026,100\n"
    )

    assert "description" in result.missing_optional_fields

    assert "balance" in result.missing_optional_fields


def test_unmapped_columns_preserved():

    result = run_mapping(
        "Date,Debit,Branch Code,Extra Information\n"
        "01-12-2026,100,BR001,Sample Value\n"
    )

    assert result.unmapped_columns == [
        "branch code",
        "extra information",
    ]

    assert result.unmapped_dataframe.iloc[0].tolist() == [
        "BR001",
        "Sample Value",
    ]


def test_removed_trailing_column_metadata():

    result = run_mapping(
        "Date,Debit (INR),Balance (INR),\n"
        "01-12-2026,100,900,\n"
    )

    assert result.currency == "INR"

    assert result.unmapped_columns == []


def test_internal_unnamed_column_metadata():

    result = run_mapping(
        "Date,,Debit (INR),Balance (INR)\n"
        "01-12-2026,Sample Value,100,900\n"
    )

    assert result.currency == "INR"

    assert result.unmapped_columns == ["unnamed_2"]


# ==================================================
# EXTRACTION INTEGRATION
# ==================================================


def test_extraction_data_loss_propagation():

    result = run_mapping(
        "Date,Debit,Credit\n"
        "01-12-2026,100,\n"
        "02-12-2026,200\n"
    )

    assert result.has_extraction_data_loss is True
    assert any("rejected" in w.lower() for w in result.warnings)


def test_zero_transaction_statement():

    result = run_mapping(
        "Date,Debit,Credit\n"
    )

    assert result.dataframe.empty
    assert list(result.dataframe.columns) == ["transaction_date", "debit", "credit"]

    assert result.amount_format == "separate"


def test_invalid_extraction_input():

    with pytest.raises(MappingError, match="ExtractionResult"):

        map_columns("invalid")


# ==================================================
# PRIVACY
# ==================================================


def test_mapping_result_repr_privacy():

    result = run_mapping(
        "Date,Description,Debit\n"
        "01-12-2026,PRIVATE_REFERENCE_123,100\n"
    )

    assert result.dataframe.iloc[0]["description"] == (
        "PRIVATE_REFERENCE_123"
    )

    assert "PRIVATE_REFERENCE_123" not in repr(result)


def test_unmapped_data_repr_privacy():

    result = run_mapping(
        "Date,Debit,Extra Information\n"
        "01-12-2026,100,PRIVATE_VALUE_456\n"
    )

    assert result.unmapped_dataframe.iloc[0, 0] == (
        "PRIVATE_VALUE_456"
    )

    assert "PRIVATE_VALUE_456" not in repr(result)


def test_manual_mapping_error_privacy():

    with pytest.raises(MappingError) as error:

        run_mapping(
            "Date,Debit\n"
            "01-12-2026,100\n",
            manual_mapping={
                "debit": "PRIVATE_COLUMN_789",
            },
        )

    assert "PRIVATE_COLUMN_789" not in str(error.value)
