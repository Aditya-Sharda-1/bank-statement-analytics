import dataclasses

import pytest

from core.extractor import ExtractionError, extract_csv, normalize_column_name
from core.mapper import (
    COLUMN_ALIASES,
    CURRENCY_CODES,
    MappingError,
    map_columns,
    recover_original_columns,
)


def extract(text: str, **kwargs):
    return extract_csv(text.encode("utf-8"), **kwargs)


def run(text: str, manual_mapping=None, **kwargs):
    return map_columns(extract(text, **kwargs), manual_mapping=manual_mapping)


STANDARD = "Date,Description,Debit,Credit,Balance\n01-12-2026,Sample Shop,100,,900\n"


# ==================================================
# BEHAVIOUR THAT IS CORRECT TODAY AND MUST BE PRESERVED
# ==================================================


def test_aliases_are_unique_across_targets_and_stable_under_normalisation():
    seen = {}
    for target, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            assert normalize_column_name(alias) == alias, alias
            assert alias not in seen, (alias, seen.get(alias), target)
            seen[alias] = target


@pytest.mark.parametrize(
    "header",
    [
        "Date,Narration,Remarks,Debit",
        "Date,Description,Debit,Withdrawal",
        "Date,Debit,Credit,Closing Balance,Available Balance",
    ],
)
def test_ambiguity_is_loud_not_guessed(header):
    with pytest.raises(MappingError, match="Ambiguous"):
        run(header + "\n" + ",".join(["x"] * len(header.split(","))) + "\n")


def test_transaction_date_is_never_inferred_from_value_date():
    with pytest.raises(MappingError, match="transaction date"):
        run("Value Date,Debit\n01-12-2026,100\n")


def test_manual_mapping_cannot_remove_required_date():
    with pytest.raises(MappingError, match="transaction date"):
        run(STANDARD, manual_mapping={"transaction_date": None})


def test_manual_swap_is_honoured_exactly_and_recorded():
    result = run(
        "Date,Debit,Credit\n01-12-2026,100,\n",
        manual_mapping={"debit": "credit", "credit": "debit"},
    )
    assert result.dataframe.iloc[0]["debit"] == ""
    assert result.dataframe.iloc[0]["credit"] == "100"
    assert sorted(result.manual_fields) == ["credit", "debit"]


def test_manual_mapping_requires_normalised_source_names():
    with pytest.raises(MappingError):
        run(
            "Transaction Date,Posting Date,Debit\n01-12-2026,02-12-2026,100\n",
            manual_mapping={"transaction_date": "Posting Date"},
        )


def test_empty_manual_mapping_behaves_like_none():
    assert run(STANDARD, manual_mapping={}).mapping == run(STANDARD).mapping


@pytest.mark.parametrize(
    "manual",
    [[], "x", 5, {1: "debit"}, {None: "debit"}, {"debit": ""}, {"debit": 5},
     {"debit": True}, {"debit": ["debit"]}, {"bogus": "debit"}],
)
def test_invalid_manual_mapping_always_raises_mapping_error(manual):
    with pytest.raises(MappingError):
        run(STANDARD, manual_mapping=manual)


@pytest.mark.parametrize("bad", [None, "text", 5, b"Date,Debit\n"])
def test_non_extraction_input_is_rejected(bad):
    with pytest.raises(MappingError):
        map_columns(bad)


def test_inconsistent_extraction_result_is_rejected():
    extraction = extract(STANDARD)
    with pytest.raises(MappingError, match="Source record"):
        map_columns(dataclasses.replace(extraction, source_records=[]))
    renamed = extraction.dataframe.rename(columns={"debit": "zzz"})
    with pytest.raises(MappingError, match="source column metadata"):
        map_columns(dataclasses.replace(extraction, dataframe=renamed))


def test_error_messages_and_repr_never_contain_source_content():
    text = "Date,Narration,Remarks,Debit\nPRIV_ROW,PRIV_A,PRIV_B,1\n"
    with pytest.raises(MappingError) as error:
        run(text)
    assert "PRIV" not in str(error.value)

    result = run("Date,Debit,PRIV_EXTRA\n01-12-2026,1,PRIV_VAL\n")
    assert result.unmapped_dataframe.iloc[0, 0] == "PRIV_VAL"
    assert "PRIV" not in repr(result)
    assert not any("PRIV" in w for w in result.warnings)


def test_result_containers_are_independent_copies():
    extraction = extract(STANDARD)
    result = map_columns(extraction)

    result.warnings.append("x")
    result.source_records.append(99)
    result.mapping["debit"] = "tampered"
    result.unmapped_dataframe.loc[:, :] = "tampered"

    assert "x" not in extraction.warnings
    assert extraction.source_records == [2]
    assert extraction.dataframe.iloc[0]["debit"] == "100"


@pytest.mark.parametrize(
    "header,columns_with_data",
    [
        ("Date,Debit,,Unnamed 2", True),
        ("Date,Debit,Unnamed 3,", False),
        ("Date,Debit,\u20b9,(INR)", True),
        ("Date,Debit,unnamed_3,", True),
    ],
)
def test_original_label_recovery_survives_placeholder_collisions(
    header, columns_with_data
):
    width = len(header.split(","))
    cells = [f"c{i}" if columns_with_data or i < 2 else "" for i in range(width)]
    extraction = extract(header + "\n" + ",".join(cells) + "\n")
    labels = recover_original_columns(extraction)
    for column in extraction.dataframe.columns:
        value = extraction.dataframe.iloc[0][column]
        if value.startswith("c"):
            assert labels[column] == extraction.original_columns[int(value[1:])]


def test_trailing_unnamed_column_kept_when_rejected_records_exist():
    result = run(
        "Date,Debit,Credit,\n01-12-2026,100,,\n02-12-2026,50\n"
    )
    assert result.has_extraction_data_loss is True
    assert "unnamed_4" in result.unmapped_columns


def test_statement_with_only_rejected_records_is_flagged_not_mapped_as_clean():
    result = run("Date,Debit,Credit\n01-12-2026,100\n02-12-2026,200\n")
    assert result.dataframe.empty
    assert result.has_extraction_data_loss is True
    assert any("rejected" in w.lower() for w in result.warnings)


def test_zero_row_statement_keeps_standard_columns():
    result = run("Date,Debit,Credit\n")
    assert list(result.dataframe.columns) == ["transaction_date", "debit", "credit"]
    assert result.source_records == []


def test_mixed_recognised_currencies_are_rejected():
    with pytest.raises(MappingError, match="Multiple currencies"):
        run("Date,Debit (INR),Credit (JPY)\n01-12-2026,1,2\n", delimiter=",", header_row=0)


def test_currency_header_is_not_used_to_modify_values():
    result = run("Date,Debit (INR),Balance (INR)\n01-12-2026,1.5,2\n")
    assert result.dataframe.iloc[0].tolist() == ["01-12-2026", "1.5", "2"]


# ==================================================
# REGRESSION TESTS FOR REVIEW FINDINGS
# ==================================================


@pytest.mark.parametrize("credit_header", ["Credit ($)", "Credit (US$)"])
def test_unresolved_currency_indicator_is_reported(credit_header):
    result = run(f"Date,Debit (INR),{credit_header},Balance (INR)\n01-12-2026,1,,9\n")
    assert any("credit" in w.lower() and "currency" in w.lower() for w in result.warnings)
    assert result.currency is None


def test_unsupported_currency_suffix_does_not_masquerade_as_missing_column():
    with pytest.raises(MappingError, match="Unresolved financial qualifier for credit") as error:
        run("Date,Debit (INR),Credit (BRL),Balance (INR)\n01-12-2026,1,,9\n")
    assert "BRL" not in str(error.value)


@pytest.mark.parametrize("code", sorted(CURRENCY_CODES))
def test_all_mapper_currency_codes_survive_automatic_header_detection(code):
    result = run(f"Date,Debit ({code}),Credit ({code}),Balance ({code})\n01-12-2026,1,,9\n")
    assert result.currency == code
    assert result.mapping["debit"] and result.mapping["credit"]


@pytest.mark.parametrize(
    "header",
    [
        "Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance",
        "Txn Date,Description,Debit Amt,Credit Amt,Balance",
    ],
)
def test_amt_abbreviations_map_to_debit_and_credit(header):
    width = len(header.split(","))
    result = run(header + "\n" + ",".join(["1"] * width) + "\n")
    assert result.amount_format == "separate"
    assert "debit" in result.mapping and "credit" in result.mapping


@pytest.mark.parametrize(
    "text",
    [
        "Date,Amount,Type,Balance\n01-12-2026,100,UPI,900\n",
        "Date,Description,Debit,Credit,Balance,Dr/Cr\n01-12-2026,S,100,,900,Cr\n",
    ],
)
def test_transaction_type_semantics_are_flagged(text):
    result = run(text)
    assert any("transaction_type" in w for w in result.warnings)


def test_row_alignment_survives_filtering_via_index():
    result = run("Date,Debit,Credit\n01-12-2026,100,\n\n02-12-2026,,200\n03-12-2026,,5\n")
    assert list(result.dataframe.index) == result.source_records
    assert list(result.unmapped_dataframe.index) == result.source_records


@pytest.mark.parametrize('header', ['Credit BRL', 'Credit [BRL]', 'Credit (INR in thousands)'])
def test_unknown_financial_qualifier_requires_manual_resolution(header):
    with pytest.raises(MappingError, match='Unresolved financial qualifier for credit'):
        run(f'Date,Debit,{header}\n01-12-2026,1,2\n')


def test_manual_exclusion_of_unknown_qualifier():
    result = run('Date,Debit,Credit (BRL)\n01-12-2026,1,2\n', manual_mapping={'credit': None})
    assert result.unmapped_columns == ['credit brl']


def test_source_index_preserves_values_after_filtering():
    result = run('Date,Debit,Extra\n01-12-2026,1,A\n\n02-12-2026,2,B\n')
    assert result.dataframe.loc[4, 'debit'] == '2'
    assert result.unmapped_dataframe.loc[4, 'extra'] == 'B'
    assert result.dataframe.index.name == 'source_record'


@pytest.mark.parametrize('date_header', ['Txn Dt', 'Transaction Dt'])
def test_abbreviated_date_and_amount_auto_extraction(date_header):
    result = run(f'{date_header},Debit Amt,Credit Amt\n01-12-2026,1,2\n')
    assert result.amount_format == 'separate'
    assert result.dataframe.iloc[0].tolist() == ['01-12-2026', '1', '2']
