# Column Mapping Engine

## 1. Overview

The mapping engine converts extracted column roles into a standard schema
without changing raw transaction values. It runs after CSV extraction and
before financial cleaning and validation.

| Property | Value |
|---|---|
| Module | `core/mapper.py` |
| Version | 2.0 |
| Status | Implemented; local regression verified |
| Dependencies | pandas, `core.extractor` |
| Mapping and integration tests | 116 |

## 2. Processing architecture

```text
ExtractionResult
  -> Validate input and source record metadata
  -> Recover original labels
  -> Validate manual overrides
  -> Detect and resolve column candidates
  -> Check unresolved financial qualifiers
  -> Identify amount representation and currency metadata
  -> Copy mapped and unmapped data with source record indexes
  -> MappingResult
```

The engine does not parse dates, convert amounts, fill missing values,
interpret transaction direction, reconcile balances or convert currencies.

## 3. Public interface

```python
from core.mapper import map_columns, MappingError

# map_columns(extraction: ExtractionResult,
#             manual_mapping: dict[str, str | None] | None = None)
#             -> MappingResult
```

The input must be an `ExtractionResult` with a pandas DataFrame, unique
column labels and matching, unique positive integer source record numbers.
Original label reconstruction must agree with extracted columns.

## 4. Standard schema

Columns appear in the following order when mapped. Absent fields are not
created or filled with zeros.

| Field | Role | Example aliases |
|---|---|---|
| transaction_date | Required transaction date | Date, Txn Dt, Posting Date |
| value_date | Optional settlement/value date | Value Dt, Effective Date |
| description | Transaction narrative | Narration, Particulars, Memo |
| reference_number | Reference identifier | Chq./Ref.No., UTR |
| debit | Outgoing amount candidate | Withdrawal Amt, Dr Amt |
| credit | Incoming amount candidate | Deposit Amt, Cr Amt |
| amount | Single amount candidate | Transaction Amount, Net Amount |
| transaction_type | Unverified type/direction candidate | Type, Dr/Cr |
| balance | Balance candidate | Closing Balance, Running Balance |
| currency | Raw row currency candidate | Currency Code, CCY |

A transaction date and at least one transaction amount role are required.
A value date alone does not satisfy the transaction date requirement.

## 5. Automatic and manual mapping

The shared alias registry is defined in `core.extractor.COLUMN_ALIASES`.
Matching uses normalized labels and recognized currency-token removal,
not fuzzy matching or bank-specific presets. Multiple available candidates
for the same role raise `MappingError` rather than selecting one arbitrarily.

Manual overrides use standard target names and exact extracted source
column names (not necessarily the original CSV header). A `None` value
suppresses automatic mapping of that target. One source cannot be assigned
to multiple targets. Manual selections take precedence over automatic ones;
users are responsible for the meaning of manually selected fields.

```python
from core.extractor import extract_csv
from core.mapper import map_columns

sample = b"Date,Posting Date,Debit\n01-12-2026,02-12-2026,100\n"
result = map_columns(extract_csv(sample), {
    "transaction_date": "posting date",
})
```

The unused date column remains in `unmapped_dataframe`.

## 6. Amount representations

| amount_format | Structural requirement |
|---|---|
| separate | Debit and/or credit, without a mapped amount column |
| combined | Amount and transaction_type, without debit or credit |
| amount_only | Amount without transaction_type, debit or credit |

Mapping both a single amount and separate debit/credit roles is rejected.
An amount-only layout requires a downstream direction convention. A mapped
transaction_type always generates a verification warning: it may describe
a payment channel or qualify a balance instead of indicating direction.
No row values are interpreted to establish these meanings.

## 7. Currency handling

The extractor and mapper share 21 recognized codes: AED, AUD, BHD, CAD,
CHF, CNY, EUR, GBP, HKD, INR, JPY, KWD, MYR, NZD, OMR, QAR, SAR, SGD,
THB, USD and ZAR. The mapper also recognizes ₹, € and £, and treats Rs
as INR by convention (not a universally reliable currency identifier).

Original financial headers are inspected for currency metadata. Conflicting
recognized currencies within a field or across mapped financial fields
raise `MappingError`. `currency_by_field` retains recognized per-field
metadata. `currency` is the single recognized header currency when available
and no unresolved indicators are flagged; it is not proof that every row
or every unlabeled column uses that currency.

Unknown currency symbols such as `$` and unrecognized mapped financial
labels without a known currency can trigger a field-specific warning and
clear the statement-wide currency. A custom manually mapped label can
therefore produce a conservative warning even without a currency suffix.

An unmapped header with a recognizable financial base and an unsupported
trailing parenthesized/bracketed qualifier or three-letter suffix requires
manual resolution unless the corresponding target was explicitly configured.
For example, `Credit (BRL)` is not silently treated as an absent credit
column when another recognized financial column allows extraction.

This guard is heuristic. It does not recognize all possible qualifiers or
units, and explicit overrides can suppress it. The reported column position
is the retained column order, not necessarily the original CSV position.
Row-level currency values are preserved and require downstream validation.
Never aggregate amounts until currency and units are verified.

## 8. MappingResult contract

| Attribute | Meaning |
|---|---|
| dataframe | Mapped raw values in standard field order |
| mapping | Standard target to extracted source label |
| amount_format | Structural amount representation |
| currency | Recognized header currency or None |
| currency_by_field | Recognized currencies by mapped financial field |
| unmapped_columns | Unused extracted labels in source order |
| unmapped_dataframe | Raw values from unused columns |
| missing_optional_fields | All absent standard fields except transaction_date, including alternative amount roles |
| source_records | Copy of accepted logical source record numbers |
| warnings | Extraction warnings plus mapping warnings |
| manual_fields | Explicitly configured targets, including suppressed targets |
| has_extraction_data_loss | Propagated extraction rejected-record flag |

Both output DataFrames use a named integer index, `source_record`, containing
one-based logical CSV record numbers. The extraction DataFrame is not modified.
The index preserves row identity after filtering; the parallel source_records
list describes the original mapping result and is not automatically updated
when a caller filters a DataFrame.

```python
sample = b"Date,Debit,Extra\n01-12-2026,100,A\n\n02-12-2026,50,B\n"
result = map_columns(extract_csv(sample))
assert list(result.dataframe.index) == [2, 4]
assert result.unmapped_dataframe.loc[4, "extra"] == "B"
```

Original labels are reconstructed using extractor normalization and placeholder
naming rules. Keep the ExtractionResult for original labels, preamble and
rejected records; MappingResult does not duplicate all extraction metadata.

## 9. Errors, warnings and privacy

Handle `ExtractionError` and `MappingError` separately. Mapping errors include
invalid inputs, inconsistent metadata, invalid manual selections, ambiguous
roles, missing required roles, conflicting amount layouts, conflicting known
currencies and unresolved unmapped financial qualifiers.

Warnings include extraction data loss, unmapped columns, missing description
or balance, missing debit/credit in separate layouts, unknown currency,
unverified type semantics and unverified amount direction conventions.
A successful mapping is not a guarantee of financial validity.

Raw DataFrames, mappings, unmapped labels, source record lists and warnings
are excluded from the default MappingResult representation. Selected errors
use standard role names and structural positions rather than arbitrary source
labels. These safeguards reduce accidental disclosure but are not encryption,
anonymization or protection against explicit logging and all tracebacks.
Use only synthetic data for tests and external reviews.

## 10. Testing and development history

V1 implemented exact alias mapping, manual overrides, raw value preservation,
amount layouts and currency metadata. Independent review identified MAP-01
through MAP-07. The baseline was 175 passed and 9 expected failures across
the full suite. V2 added unresolved currency warnings, qualifier guards,
shared vocabulary, amount abbreviations, type warnings, source record indexes
and strengthened regression assertions.

| Suite | Cases |
|---|---:|
| Existing extraction tests | 95 |
| tests/test_mapper.py | 45 |
| tests/test_mapper_review.py | 71 |
| Total | 211 |

Run from the project root:

```powershell
python -m pytest -q
```

Verified local Windows result: `211 passed in 2.24s`. No expected failures
remain in the reported run. Runtime varies by environment. Coverage includes
manual selection, privacy, ambiguity, raw value preservation, currency codes,
placeholder collisions, rejected records, empty statements and row alignment.

## 11. Known limitations and downstream responsibilities

Header matching is heuristic and English-oriented; unsupported bank formats
may require manual configuration. There is no universal currency registry,
unit detection, row-level currency reconciliation, bank preset or confidence
score. Explicit manual overrides may contradict automatic role candidates.
Original column positions are not exposed as a dedicated mapping contract.
Correct-width non-transaction records can survive extraction and mapping.
The data-loss flag indicates rejected records, not complete financial validity.

Cleaning and validation must establish date formats, amount parsing, sign and
direction conventions, currency consistency, transaction validity and balance
reconciliation before analytics. They must preserve source traceability and
handle rejected records and unresolved warnings explicitly.

## 12. Completion status

- [x] V1 implementation and original tests.
- [x] Independent review and regression baseline.
- [x] V2 corrections and 211 passing local tests.
- [x] Technical documentation prepared.
- [ ] Feature commit, push, pull request and merge.
