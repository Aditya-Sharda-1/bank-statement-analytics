# Cleaning and Validation Engines — Phase 9 V2

## Pipeline and contracts

`extract_csv` → `map_columns` → `clean_transactions` → `validate_transactions`.
Cleaning accepts a `MappingResult`; validation accepts a `CleaningResult`.
Invalid configuration or structural contracts raise `CleaningError` or
`ValidationError`. Transaction problems are represented by `Issue` objects
(code, field, source_record, severity). Statement-level issues have no source record.
Both engines copy their input frames; neither deletes transactions. Cleaning
retains a raw mapped frame, warnings, source record identifiers and extraction
loss status. Validation retains issues, warnings and source record identifiers.

## Cleaning configuration

| Option | Default | Meaning |
|---|---|---|
| date_order | None | DMY or MDY for non-ISO dates; ambiguous dates otherwise rejected |
| number_format | western | western, indian or european grouping and decimal conventions |
| currency | None | Explicit recognized currency evidence, not a conflict override |
| amount_direction | None | positive_credit or positive_debit for amount-only layouts |
| combined_direction_confirmed | False | Confirm DR/CR semantics before interpreting combined amounts |
| blank_separate_is_zero | False | Explicitly allow one missing debit/credit side to become zero |

ISO YYYY-MM-DD and numeric day/month/year or month/day/year with slash or hyphen
are supported. Dates are Python date objects. Invalid dates are flagged.
Monetary parsing uses Decimal, supports accounting parentheses and recognized
currency prefixes/suffixes, and limits input to 30 digits. Western `1,234.56`,
Indian `1,23,456.78` and European `1.234,56` require their corresponding format.
No automatic rounding to two decimal places occurs. Unknown dollar currency is
not guessed. Description whitespace is normalized; reference edges are trimmed.

Separate debit/credit values must be nonnegative, with at most one positive side.
Combined amounts must be nonnegative and use confirmed DR/debit or CR/credit
labels. Amount-only layouts require a confirmed sign convention. Canonical net
amount is credit minus debit; transaction_type is credit, debit or zero.
Missing or invalid values may remain unresolved; consumers must validate first.

## Currency evidence

Header metadata, configured currency, row currency and monetary tokens contribute
evidence. Conflicts produce `currency_conflict` plus applicable field diagnostics
(`header_currency_conflict`, `configured_currency_conflict`, `row_currency_conflict`).
Conflicting evidence does not produce a resolved row currency. Unknown header
indicators require explicit configuration; unsupported or unknown row evidence
can block readiness. Mixed resolved currencies across rows are rejected by validation.

## Validation and reconciliation

`ValidationConfig(balance_order=None, balance_tolerance=Decimal('0'))` defaults
to no reconciliation. Set ascending or descending only after confirming the
source order, including ordering within the same date. Descending reverses the
frame for checking; the returned frame retains source order. The tolerance must
be finite, nonnegative Decimal. Monetary validation bounds coefficient length
and absolute exponent to 64. Validation checks dates, monetary consistency,
direction, currency, balance type and potential duplicates. Duplicate warnings
use date, net amount, currency, description and reference; no rows are removed.

For adjacent chronological records with post-transaction balances, the check is:

`abs(current_balance - previous_balance - current_amount) <= balance_tolerance`

A mismatch is an error. Date reversals are errors. Extraction data loss and
statement-level errors block reconciliation; row errors block affected adjacent
pairs. Missing balances or incompatible evidence can also prevent checks.
`balance_pairs_checked` counts attempted comparisons, including mismatches.
Skip warnings distinguish extraction loss and validation errors where applicable.
No confirmed order produces a warning, not an error. The first balance has no
preceding balance to verify. No sorting or automatic balance repair occurs.

`is_valid` means no error-severity issues; `ready_for_analysis` additionally
requires a nonempty frame. Neither guarantees complete reconciliation.

## Example (synthetic input)

```python
from decimal import Decimal
from core.extractor import extract_csv
from core.mapper import map_columns
from core.cleaner import CleaningConfig, clean_transactions
from core.validator import ValidationConfig, validate_transactions

raw = b"Date,Debit(INR),Credit(INR),Balance(INR)\n2026-12-01,100,,900\n2026-12-02,,250,1150\n"
cleaned = clean_transactions(map_columns(extract_csv(raw)),
    CleaningConfig(blank_separate_is_zero=True))
validated = validate_transactions(cleaned,
    ValidationConfig(balance_order="ascending", balance_tolerance=Decimal("0")))
if validated.ready_for_analysis:
    transactions = validated.dataframe
```

## Testing and limitations

Run `python -m pytest -q` from the repository root. The user's local Phase 9 V2
run reported 284 passing tests in 3.18 seconds: 95 extraction, 116 mapping,
52 original cleaning/validation and 21 additional regression cases. The review
corrections cover currency attribution, negative combined amounts, reconciliation
skip reporting and Decimal boundaries. This is not a financial audit or proof
of compatibility with every bank. Date/number conventions and balance semantics
require user confirmation. Missing balances and duplicate warnings may coexist
with readiness. Raw frames still contain sensitive information; repr suppression
is not anonymization, encryption or secure deletion. Use synthetic test data.
