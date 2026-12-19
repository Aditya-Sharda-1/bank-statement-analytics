# Privacy reduction, classification and repayment matching

Phase 10/11 V2 introduces three independent engines. Financial calculations
remain Decimal-based. Process and validate the original statement locally,
classify it, suggest repayment candidates, and only then prepare a reduced
export. Classification and matching do not alter the original bank records.

## Privacy reduction

`core.anonymizer.anonymize_transactions(dataframe, *, key=None, pseudonymize=False)`

Accepts a DataFrame containing the standardized transaction fields (extra
columns are discarded). Redaction is the default: free-text descriptions and
non-placeholder reference numbers become `[REDACTED]`. Empty or missing text
and recognized reference placeholders become empty strings.

Pseudonymization uses HMAC-SHA-256 with field separation and a secret key of
at least 32 bytes. A random key is generated if one is not supplied. Tokens
are marked `[TOKEN:...]`; the same field, exact text and key generate the
same token. Case and whitespace differences in nonblank original text can
produce different tokens. No key is returned or stored by this function.

The output is rebuilt from sanitized scalar values, retaining only the
standard schema with clean axes, no input attributes or hidden categorical
metadata. Unique nonnegative integer index labels are required; zero is
allowed only on a RangeIndex. Invalid retained dates, currencies, directions
and money values raise a fixed ValueError. Decimal scale is preserved.
Missing retained values (None) are permitted; this function is not a validator.

**Privacy reduction is not anonymization.** Exact dates, amounts, balances,
currency and source IDs can still identify people or transactions. Keep real
statements, export files, and secret keys out of Git and external reviews.
Do not treat redaction as secure erasure of the original data or memory.
Avoid displaying or logging raw exceptions with local-variable dumps.

## Transaction classification

`core.classifier.classify_transactions(dataframe, rules=DEFAULT_RULES)`

Accepts description and transaction_type columns. Returns a copy with a
category column (overwriting that column if it already exists).
Rules must be an ordered list or tuple of CategoryRule objects. Example:

```python
from core.classifier import CategoryRule, classify_transactions

rules = (
    CategoryRule("Rent", ("rent",), "debit"),
    CategoryRule("Salary", ("salary", "payroll"), "credit"),
)
classified = classify_transactions(validated.dataframe, rules)
```

Rules use case-insensitive literal keyword/phrase matching with word
boundaries. The first applicable rule wins. Allowed directions are debit,
credit, zero, or None (applies to any recognized direction). Missing or
invalid row directions and nontext descriptions remain Uncategorized.
Explicit failed, pending or negated refund wording suppresses Refund rules.

Default categories include Refund, Salary, Bank fees, Food, Transport,
Groceries, Utilities, Shopping and Transfer. Rules are heuristics rather
than verified intent. UPI/NEFT/IMPS/RTGS describe payment channels, not
necessarily the purpose of a transaction. Manual review is still needed.

## Repayment candidate detection

`core.matcher.find_repayment_candidates(validation, config=None)`

Requires a nonempty valid ValidationResult, with the exact standard schema
and unique positive integer source records aligned to its DataFrame.
The matcher rechecks dates, currencies, signed amounts, debit/credit
consistency and transaction direction. Revalidate any edited dataset.
An internally consistent rewrite of validated data cannot be authenticated
by these structural checks; the result is not an immutable snapshot.

MatchConfig defaults:
- max_days = 30 (inclusive, allowed range 0–366)
- amount_tolerance = Decimal("0") (nonnegative Decimal)
- max_candidates = 10000 (positive integer)

A candidate connects one debit and one credit of the same supported currency,
with an absolute amount difference within tolerance. The credit date must
be on or after the debit date and within the configured window. In addition
there must be an equal non-placeholder reference (case-insensitive, trimmed)
or repayment/refund/reversal/reimbursement wording in the credit description.
An explicit unsuccessful-credit phrase suppresses description evidence;
an independent reference can still support a review candidate. Known
redacted/token markers are rejected as matching input. Reference placeholders
include empty text, NA, N/A, NULL, NONE, hyphen and all-zero strings.

Each candidate contains debit_record, credit_record, amount_difference,
days_elapsed, evidence and ambiguous. An edge is ambiguous if either record
has more than one candidate. All candidates, including unambiguous ones,
require human confirmation. Same-day same-amount transactions are not
automatically duplicates. Split repayments and cross-statement matching
are outside scope; amount/date alone is not sufficient evidence.

Credits are sorted by amount and searched with binary search for the
tolerance interval. Results retain original debit and credit order. The
matcher fails explicitly if either the candidate cap or the two-million
eligible-amount pair inspection cap is exceeded; it never silently truncates.

## Verification

Phase 10/11 V1 introduced 19 tests. Independent synthetic audit cases added
83 tests; 43 initially failed. V2 addressed the reported defects and added
three further regression tests, including a restrictive Decimal context
test across cleaning, validation and matching. The local Windows project
reported 389 passing tests in 3.37 seconds after V2 installation.

Run the complete regression suite from the project root:

```powershell
python -m pytest -q
```

The audit checks cover output metadata and retained values, text encoding,
rule priority and directions, reference placeholders, edited financial rows,
record IDs, Decimal precision, sparse matching and failed refund wording.
Passing synthetic tests does not establish universal bank CSV compatibility,
irreversible anonymity, or accurate classification on real statements.
