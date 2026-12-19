# CSV Extraction Engine

## 1. Overview

The CSV Extraction Engine is the first processing component of
Statement Analytics.

It converts raw bank statement CSV files into structured pandas
DataFrames while preserving financial values, source record
traceability and extraction metadata.

The engine is designed for local-first financial data processing.

| Property | Value |
|---|---|
| Module | core/extractor.py |
| Version | 2.2 (mapping integration) |
| Development status | Implemented and tested |
| Automated tests | 95 |
| Supported file format | CSV |
| External dependency | pandas |

## 2. Design Objectives

- Support multiple bank statement CSV formats.
- Automatically detect delimiters and transaction headers.
- Preserve raw financial values without numerical conversion.
- Prevent silent merging of recognizable conflicting headers.
- Retain structurally rejected records.
- Maintain logical source record traceability.
- Provide predictable error handling.
- Reduce accidental disclosure of financial information.
- Support manual configuration when automatic detection is insufficient.

## 3. Processing Architecture

```text
Raw CSV bytes
      |
      v
Configuration validation
      |
      v
File-size validation
      |
      v
Encoding detection
      |
      v
Delimiter and header detection
      |
      v
Strict CSV parsing
      |
      v
Header consistency validation
      |
      v
Record classification
      |
      v
Record accounting verification
      |
      v
Column preparation
      |
      v
DataFrame construction
      |
      v
ExtractionResult
```

## 4. Supported Formats

### 4.1 Delimiters

| Delimiter | Supported |
|---|---|
| Comma | Yes |
| Semicolon | Yes |
| Tab | Yes |
| Pipe | Yes |

Automatic delimiter detection is enabled by default.

Users may explicitly specify a supported delimiter.

### 4.2 Encodings

| Encoding | Support |
|---|---|
| UTF-8 | Supported |
| UTF-8 with BOM | Supported |
| UTF-16 with BOM | Supported |
| UTF-16 LE without BOM | Heuristic detection |
| UTF-16 BE without BOM | Heuristic detection |
| UTF-32 with BOM | Supported |
| Windows-1252 | Fallback |

Encoding inference is not guaranteed to identify every possible
source encoding correctly.

Warnings are generated when Windows-1252 fallback or BOM-less
UTF-16 inference is used.

### 4.3 CSV Structures

The engine supports:

- Metadata preceding transaction headers.
- Quoted fields containing delimiters.
- Quoted multiline fields.
- LF, CRLF and CR line endings.
- Repeated identical transaction headers.
- Empty transaction statements.
- Unnamed columns.
- Separate debit and credit columns.
- Combined amount and transaction-type columns.
- Manual delimiter and header selection.

## 5. Public Interface

The primary public function is:

```python
extract_csv(
    file_bytes: bytes,
    delimiter: str | None = None,
    header_row: int | None = None,
    max_scan_rows: int = 100,
    max_file_size: int = 25 * 1024 * 1024,
) -> ExtractionResult
```

### 5.1 Input Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| file_bytes | bytes | Required | Raw CSV file contents |
| delimiter | str or None | None | Manual delimiter override |
| header_row | int or None | None | Zero-based logical header index |
| max_scan_rows | int | 100 | Maximum records scanned for automatic header detection |
| max_file_size | int | 26214400 | Maximum input size in bytes |

### 5.2 Configuration Rules

- File contents must be supplied as bytes.
- The delimiter must be supported or None.
- The header index must be a non-negative integer or None.
- The header scan limit must be a positive integer.
- The maximum file size must be a positive integer.
- Boolean values are not accepted as integer configuration values.
- Files exceeding the configured size limit are rejected.
- Files exactly equal to the configured size limit are permitted.

The default file-size limit is 25 MiB.

## 6. ExtractionResult Contract

The extraction function returns an ExtractionResult dataclass.

| Attribute | Type | Description |
|---|---|---|
| dataframe | pandas.DataFrame | Accepted raw records |
| encoding | str | Encoding used to decode the file |
| delimiter | str | Selected delimiter |
| header_row | int | Zero-based logical header index |
| original_columns | list[str] | Source column labels with surrounding whitespace trimmed |
| warnings | list[str] | Extraction warnings |
| rejected_records | list[tuple[int, list[str]]] | Structurally rejected records |
| source_records | list[int] | Source record numbers for DataFrame rows |
| preamble_records | list[tuple[int, list[str]]] | Records preceding the selected header |
| repeated_header_records | list[int] | Skipped identical header positions |
| ignored_blank_records | list[int] | Ignored blank records after the selected header |
| has_data_loss | bool | Property indicating whether rejected records exist |

### 6.1 DataFrame Guarantees

- Accepted field values are preserved as parsed strings.
- Financial amounts are not converted to numerical values.
- Dates are not parsed or reformatted.
- Accepted record ordering is preserved.
- Column labels are normalized.
- Duplicate normalized source column labels are rejected.
- Unnamed columns are conservatively preserved when necessary.

CSV quoting syntax is interpreted by the parser. The DataFrame
does not preserve the original byte-level representation.

Empty fields remain empty strings.

### 6.2 Source Traceability

For each accepted DataFrame row:

```python
result.source_records[i]
```

identifies the one-based logical CSV record corresponding to:

```python
result.dataframe.iloc[i]
```

The two collections maintain positional alignment.

## 7. Record Numbering

Two numbering conventions are used.

| Attribute | Numbering |
|---|---|
| header_row | Zero-based logical record index |
| source_records | One-based logical record number |
| rejected_records | One-based logical record number |
| preamble_records | One-based logical record number |
| repeated_header_records | One-based logical record number |
| ignored_blank_records | One-based logical record number |

Logical CSV records are not necessarily equivalent to physical
file lines.

For example:

```csv
Date,Description,Debit,Balance
01-12-2026,"Sample Shop
Branch 5",100,900
02-12-2026,Sample Cafe,50,850
```

The file contains four physical lines but three logical records.

The accepted transaction record numbers are:

```python
[2, 3]
```

Malformed CSV diagnostics report the physical line reached
by the parser when an error is detected.

## 8. Header Detection

Automatic header detection uses recognized financial column
aliases.

Supported column roles include:

- Date
- Debit
- Credit
- Balance
- Description
- Amount
- Transaction type

A recognized automatic header must contain a date-related
column and at least one financial column.

Candidate headers are scored according to the number of
recognized financial column groups.

Ambiguous highest-scoring header candidates are rejected.

Manual header selection is available for formats that cannot
be detected automatically.

## 9. Header Identity and Currency Protection

Column normalization and header identity are separate operations.

### 9.1 Column Normalization

Column normalization prepares labels for downstream mapping.

Examples:

| Original label | Normalized label |
|---|---|
| Transaction Date | transaction date |
| Debit(INR) | debit |
| Debit_USD | debit |
| Closing_Balance | closing balance |
| Description/Narration | description narration |

The extractor now owns the shared `COLUMN_ALIASES` and
`CURRENCY_CODES` registries used by the mapper. Header scoring groups
transaction and value dates together; mapping keeps these roles distinct.
Recognized aliases include `Txn Dt`, `Value Dt`, `Withdrawal Amt`,
`Deposit Amt`, `Debit Amt`, `Credit Amt`, `Dr Amt` and `Cr Amt`.

Normalization removes standalone recognized currency-code tokens and `Rs`
from labels, in addition to punctuation and whitespace normalization.
The supported codes are AED, AUD, BHD, CAD, CHF, CNY, EUR, GBP, HKD,
INR, JPY, KWD, MYR, NZD, OMR, QAR, SAR, SGD, THB, USD and ZAR.
For example, `Debit (AUD)` normalizes to `debit`. Original labels remain
available for currency inspection. This vocabulary is not a complete ISO
currency registry; unsupported formats may require manual configuration.

### 9.2 Header Identity

Header identity preserves:

- Currency indicators.
- Punctuation.
- Column ordering.
- Empty header fields.

Surrounding whitespace and letter-case differences are ignored.
Unicode canonical normalization is applied.

This prevents headers such as:

```text
Date,Debit(INR),Balance(INR)
```

and:

```text
Date,Debit(USD),Balance(USD)
```

from being treated as identical repeated headers.

### 9.3 Conflicting Transaction Sections

The engine checks records throughout the parsed file, including
records outside the initial header detection window.

Recognizable conflicting transaction headers cause extraction
to fail.

An earlier matching header also causes extraction to fail if a
later header has been selected.

Identical headers appearing after the selected header are skipped
and recorded.

This protection applies to automatic and manual header selection.

The engine does not perform currency conversion or guarantee
detection of every possible mixed-currency statement.

## 10. Record Classification

Every successfully parsed logical record belongs to one of the
following categories:

| Category | Handling |
|---|---|
| Preamble | Retained separately |
| Selected header | Used to establish the schema |
| Accepted record | Included in the DataFrame |
| Rejected record | Retained separately |
| Repeated header | Skipped and tracked |
| Blank record after header | Ignored and tracked |

Blank records preceding the selected header are retained as
preamble records.

### 10.1 Record Accounting

The following relationship must hold:

```text
Total logical CSV records
    =
Preamble records
    + Selected header
    + Accepted records
    + Rejected records
    + Repeated headers
    + Ignored blank records
```

The extraction engine verifies this relationship internally.

A record accounting mismatch causes extraction to fail.

### 10.2 Rejected Records

Records containing an unexpected number of fields are retained
in rejected_records.

Each rejected record contains:

```python
(record_number, raw_fields)
```

Rejected records are excluded from the DataFrame.

Their presence sets:

```python
result.has_data_loss
```

to True.

The property indicates potential data missing from the DataFrame,
not irreversible deletion of source records.

It does not guarantee financial completeness when False.

## 11. Unnamed Column Handling

Unnamed trailing columns may be removed only when:

- The original header field is empty.
- The column belongs to a trailing group of empty normalized labels.
- Accepted records contain no non-whitespace values in the column.
- No rejected records exist.

Other unnamed columns are preserved using generated labels.

Examples:

```text
unnamed_4
unnamed_4_2
unnamed_5
```

Generated names are checked against reserved normalized labels.

Non-empty original header labels that normalize to empty strings
are preserved using generated labels rather than silently removed.

Original column labels remain available in original_columns.

## 12. Error Handling

Extraction failures raise:

```python
ExtractionError
```

Examples of failure conditions include:

- Empty files.
- Unsupported encodings.
- Unexpected null bytes.
- Invalid configuration.
- Oversized files.
- Unrecognized automatic headers.
- Ambiguous header candidates.
- Recognizable conflicting transaction sections.
- Invalid manual header selection.
- Duplicate normalized column labels.
- Malformed CSV structure.
- Internal record accounting mismatch.

Example:

```python
from core.extractor import ExtractionError, extract_csv

try:
    result = extract_csv(file_bytes)

except ExtractionError as error:
    print(str(error))
```

Applications should handle ExtractionError and present an
appropriate user-facing message.

## 13. Warnings

Warnings describe non-fatal extraction conditions.

Examples include:

- Fallback encoding usage.
- Inferred UTF-16 encoding.
- Structurally rejected records.
- Skipped repeated headers.
- Removed empty trailing columns.
- Preserved unnamed columns.
- Manual header selection excluding preceding records.

Warnings are available through:

```python
result.warnings
```

A successful extraction may still contain warnings or rejected
records.

Applications should inspect these before proceeding to financial
analysis.

## 14. Privacy and Security

The engine is designed for local-first processing.

Sensitive result fields are excluded from the default dataclass
representation, including:

- DataFrame contents.
- Original column labels.
- Preamble records.
- Rejected records.
- Source record metadata.
- Warnings.

Duplicate-column exceptions expose only predefined recognized
labels and structural column positions.

Arbitrary source column names are not included in these errors.

These measures reduce accidental disclosure through default
representations and selected exception messages.

They do not provide:

- Encryption.
- Full anonymization.
- Secure memory erasure.
- Protection against explicit logging of sensitive fields.
- Protection against every possible traceback or diagnostic tool.

Financial information remains accessible through the result
attributes.

Real bank statements must not be committed to version control.

Synthetic statements should be used for testing, documentation
and external code reviews.

## 15. Usage Examples

### 15.1 Automatic Extraction

```python
from core.extractor import extract_csv

sample = (
    "Date,Description,Debit,Credit,Balance\n"
    "01-12-2026,Sample Shop,100,,900\n"
    "02-12-2026,Sample Deposit,,500,1400\n"
)

result = extract_csv(sample.encode("utf-8"))

print(result.dataframe)
```

The example contains synthetic financial data only.

### 15.2 Manual Configuration

```python
result = extract_csv(
    file_bytes,
    delimiter=",",
    header_row=2,
    max_scan_rows=200,
)
```

The selected header is the third logical CSV record.

### 15.3 Inspect Extraction Metadata

```python
print(result.encoding)
print(result.delimiter)
print(result.header_row)
print(len(result.dataframe))
print(len(result.rejected_records))
print(result.has_data_loss)
```

### 15.4 Handle Potential Data Loss

```python
result = extract_csv(file_bytes)

if result.has_data_loss:
    print("Review rejected records before continuing.")
else:
    print("No structurally rejected records detected.")
```

A False value does not establish that every accepted record is
a valid financial transaction.

## 16. Automated Testing

The extraction engine is covered by three automated test files.

| Test file | Test cases |
|---|---:|
| tests/test_extractor.py | 11 |
| tests/test_extractor_review.py | 34 |
| tests/test_extractor_final.py | 50 |
| Total | 95 |

### 16.1 Test Coverage Areas

- Standard CSV extraction.
- Delimiter detection.
- Encoding detection.
- Metadata and preamble handling.
- Raw field preservation.
- Multiline fields.
- Header detection.
- Manual configuration.
- Repeated header handling.
- Conflicting transaction headers.
- Mixed-currency header protection.
- Rejected record retention.
- Source record traceability.
- Logical record accounting.
- Unnamed column preservation.
- File-size limits.
- Configuration validation.
- Exception privacy.
- Result representation privacy.
- Malformed CSV diagnostics.

### 16.2 Running Tests

From the project root:

```powershell
python -m pytest -v
```

### 16.3 Verified Development Result

```text
95 passed in 1.27s
```

Environment:

| Component | Version |
|---|---|
| Operating system | Windows |
| Python | 3.14.3 |
| pytest | 9.2.0 |

This result represents the successful local V2.1 regression run.

Execution time may vary between environments.

Passing the test suite does not establish universal compatibility
with every bank statement format.

## 17. Development History

### Version 1.0

- Initial CSV extraction implementation.
- Automatic delimiter and header detection.
- Column normalization.
- Basic error handling.
- 11 automated tests.

### Version 2.0

- Corrections following an independent Claude code review.
- Rejected record preservation.
- Preamble preservation.
- Source record traceability.
- Improved encoding support.
- Manual extraction configuration.
- Repeated header handling.
- Representation privacy improvements.
- 45 passing automated tests.

### Version 2.1

- Corrections following an independent Gemini static review
  and additional engineering analysis.
- Currency-preserving header identity.
- Full-statement recognizable header consistency checks.
- Strict configuration validation.
- Privacy-safe duplicate-column errors.
- Blank record accounting.
- Conservative unnamed column preservation.
- Improved malformed CSV diagnostics.
- 95 passing automated tests.

### Version 2.2 — Mapping integration

- Shared column aliases and currency vocabulary with the mapping engine.
- Expanded date and amount abbreviation recognition.
- All 95 existing extraction tests retained; combined local regression
  result: 211 passed in 2.24s (Windows).

## 18. Known Limitations

The extraction engine does not currently provide:

- Excel or PDF statement extraction.
- OCR-based statement processing.
- Universal encoding detection.
- Universal bank header recognition.
- Guaranteed detection of every mixed-currency format.
- Automatic splitting of incompatible transaction sections.
- Financial amount parsing.
- Date parsing.
- Currency conversion.
- Transaction direction inference.
- Balance reconciliation.
- Semantic footer identification.
- Duplicate transaction identification.
- Transaction classification.
- Repayment matching.
- Full anonymization.
- Streaming extraction for large files.

Header detection is heuristic and may produce false positives
or fail to recognize proprietary bank formats.

Strict header comparison may reject differently formatted
headers that are otherwise financially compatible.

Correct-width non-transaction records may be accepted into
the DataFrame.

Manual header selection may exclude earlier records that are
not recognized as transaction sections.

Original column labels are retained, but an explicit mapping
from every output column to its original column position is
not currently exposed.

The engine parses the file into memory. The configured input
size limit is not a guaranteed upper bound on memory usage.

## 19. Downstream Integration

The next processing component is the implemented Column Mapping Engine.

```text
CSV Extraction Engine
          |
          v
Column Mapping Engine
          |
          v
Data Cleaning Engine
          |
          v
Data Validation Engine
          |
          v
Financial Analytics
```

The Column Mapping Engine identifies financial column roles
and maps source columns into a standardized transaction schema.
See [Column Mapping Engine](mapping.md) for its contract and limitations.

Downstream modules must not assume that extracted records are
financially valid.

They should inspect extraction warnings, rejected records,
original column labels and source record metadata before
performing financial calculations.

Currency information must be evaluated before amounts are
aggregated.

## 20. Completion Criteria

- [x] Core extraction implementation.
- [x] Original automated tests.
- [x] Independent Claude review.
- [x] V2 regression corrections.
- [x] Independent Gemini static review.
- [x] Final regression corrections.
- [x] V2.1 implementation.
- [x] All 95 automated tests passing.
- [x] Extraction contract documentation.
- [x] Final Git inspection (V2.1).
- [x] Feature branch commit (V2.1).
- [x] Feature branch push (V2.1).
- [x] Pull request (V2.1).
- [x] Merge into main (V2.1).
- [x] Mapping integration regression tests.
- [ ] Mapping integration merge (Phase 8).