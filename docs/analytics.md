# Analytics engine (Phase 12)

The analytics engine accepts a nonempty, valid, single-currency
ValidationResult. It does not mutate the statement or replace bank
transactions with inferred data. It rechecks current record identifiers,
financial consistency, dates, currency and scalar text values. This is
structural validation, not proof that transactions have never been edited;
revalidate any modified source data.

## API

```python
from decimal import Decimal
from core.analytics import AnalyticsConfig, analyze_transactions

result = analyze_transactions(
    validated,
    AnalyticsConfig(threshold=Decimal("200"), top_n=10),
    confirmed_repayments=(),  # explicit (debit_record, credit_record) pairs
    category_overrides={},   # source_record: manual label
)
```

The default threshold is 200 in the statement currency, inclusive.
top_n only limits the ranked expense list. Optional start_date and end_date
are inclusive Python dates. Date limits affect all reported results, but the
threshold does not affect totals, balance history or rollups.

## Output contract

- summary: counts, gross debits/credits, net cash flow, adjusted debits and
  credits, adjusted net flow, largest gross and adjusted debit, amounts
  excluded as confirmed repayment legs within the selected dates.
- transactions: selected transactions with gross amounts, category, adjusted
  amounts and linked repayment record, indexed by original source record.
  Dates and record IDs determine display order. Descriptions and references
  are not included.
- top_expenses: largest positive adjusted debits, limited by top_n.
- major_expenses: positive adjusted debits at or above threshold.
- large_transactions: gross nonzero debits and credits with absolute amount
  at or above threshold (including repayment legs).
- daily_cash_flow / monthly_cash_flow: gross and adjusted debits, credits,
  net flow and transaction counts. Only observed periods are included.
- category_spending: gross and adjusted debits and gross debit count by
  category. Categories are heuristic unless explicitly overridden.
- balance_history: observed nonmissing bank balances by date and source
  record. No artificial balances, interpolation or inferred opening/closing
  balances. Same-day order is record order, not a confirmed timestamp order.
- confirmed_repayments: the approved debit/credit pairs for the whole
  statement, including any that fall outside the date filter.

Debits and credits are positive magnitudes; net cash flow = credits - debits.
Bank credits are not necessarily income; debits are not necessarily expenses.
All money values use Decimal and independent monetary arithmetic context.
An empty date selection returns zero totals, empty tables with stable columns,
and None for highest-debit metrics. Ranking ties are broken by date, then
source record.

## Repayment confirmations

Every excluded pair must be explicitly selected by the user. A confirmation
can originate from a matcher suggestion or from independent user knowledge
of a repayment without matching description/reference evidence. The engine
requires equal positive amounts, opposite sides, unique existing record
IDs, and a credit date no earlier than the debit date. Duplicate use of a
source record, invalid pairs, partial repayments and split repayments are
rejected. Same-day pairs are permitted.

Both legs are removed only from adjusted totals, never gross bank totals.
When a date filter includes just one leg, only that leg is removed from
adjusted totals for that period. Adjusted net flow is therefore not the same
as bank cash flow over every filtered interval. A returned loan, a refund
and an ordinary payment should not be conflated automatically.

In a fictional statement, consider a ₹1,380 debit on February 17 and ₹1,380 credit on February 18.
Gross outflow and inflow are unchanged. Confirming that pair excludes
₹1,380 from each adjusted side in the full period. If the user filters to
February 17 only, adjusted debit excludes ₹1,380 but no credit is removed.

Identical same-day amounts are preserved, because they can be legitimate
separate transactions. The validator flags potential duplicates; the engine
does not automatically remove them.

## Tests and privacy

Run `python -m pytest -q` after installation. Phase 12 adds 29 synthetic
tests covering raw totals, inclusive threshold, deterministic rankings,
duplicate preservation, category overrides, repayment validation, date
selection, balance history, malformed and edited records, nonmutation
and restrictive Decimal context.

AnalyticsResult suppresses its financial data from its default repr.
Explicit summaries, tables and exported values are still sensitive financial
data (including manually named categories). Keep them local and use
synthetic samples in public demos. Dashboard and file exports are separate
phases.
