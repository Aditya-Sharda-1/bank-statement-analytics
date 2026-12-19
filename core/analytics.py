"""Deterministic, Decimal-based analytics over validated statement records."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from collections.abc import Mapping

import pandas as pd

from core.classifier import classify_transactions
from core.evidence import money_context
from core.mapper import STANDARD_FIELDS, CURRENCY_CODES
from core.validator import ValidationResult, valid_money

ZERO = Decimal(0)
FLOW_FIELDS = (
    'total_debit', 'total_credit', 'net_cash_flow',
    'adjusted_debit', 'adjusted_credit', 'adjusted_net_flow',
)
TRANSACTION_FIELDS = (
    'transaction_date', 'debit', 'credit', 'amount', 'balance', 'currency',
    'category', 'adjusted_debit', 'adjusted_credit', 'repayment_record',
)


@dataclass(frozen=True)
class AnalyticsConfig:
    threshold: Decimal = Decimal('200')
    top_n: int = 10
    start_date: date | None = None
    end_date: date | None = None


@dataclass(frozen=True)
class AnalyticsSummary:
    currency: str
    transaction_count: int
    debit_count: int
    credit_count: int
    zero_count: int
    total_debit: Decimal
    total_credit: Decimal
    net_cash_flow: Decimal
    adjusted_debit: Decimal
    adjusted_credit: Decimal
    adjusted_net_flow: Decimal
    highest_debit: Decimal | None
    highest_adjusted_debit: Decimal | None
    repayment_debit: Decimal
    repayment_credit: Decimal


@dataclass
class AnalyticsResult:
    summary: AnalyticsSummary = field(repr=False)
    transactions: pd.DataFrame = field(repr=False)
    top_expenses: pd.DataFrame = field(repr=False)
    major_expenses: pd.DataFrame = field(repr=False)
    large_transactions: pd.DataFrame = field(repr=False)
    daily_cash_flow: pd.DataFrame = field(repr=False)
    monthly_cash_flow: pd.DataFrame = field(repr=False)
    category_spending: pd.DataFrame = field(repr=False)
    balance_history: pd.DataFrame = field(repr=False)
    confirmed_repayments: tuple[tuple[int, int], ...] = field(repr=False)


def _money(value):
    return type(value) is Decimal and valid_money(value)


def _snapshot(validation):
    # The validator's result is mutable. Check financial integrity again before
    # aggregating, preserving the upstream decision to block invalid data.
    if not isinstance(validation, ValidationResult) or not isinstance(validation.dataframe, pd.DataFrame) or not validation.ready_for_analysis:
        raise ValueError('Valid, nonempty statement required.')
    df = validation.dataframe
    ids = validation.source_records
    if (tuple(df.columns) != STANDARD_FIELDS or not isinstance(ids, list)
            or any(type(n) is not int or n <= 0 for n in ids)
            or not df.index.is_unique or any(type(n) is not int for n in df.index)
            or list(df.index) != ids):
        raise ValueError('Invalid statement schema or record identifiers.')
    rows = {}
    currencies = set()
    with localcontext(money_context()):
        for n, row in zip(ids, df.itertuples(index=False)):
            d, c, a = row.debit, row.credit, row.amount
            if (not all(_money(x) for x in (d, c, a)) or d < 0 or c < 0
                    or (d > 0 and c > 0) or c-d != a or type(row.transaction_type) is not str
                    or row.transaction_type != ('credit' if a > 0 else 'debit' if a < 0 else 'zero')
                    or type(row.transaction_date) is not date
                    or (row.value_date is not None and type(row.value_date) is not date)
                    or (row.balance is not None and not _money(row.balance))
                    or type(row.currency) is not str or row.currency not in CURRENCY_CODES
                    or any(x is not None and type(x) is not str for x in (row.description, row.reference_number))):
                raise ValueError('Invalid transaction values; revalidate the statement.')
            currencies.add(row.currency)
            rows[n] = row
    if len(currencies) != 1:
        raise ValueError('A single supported currency is required.')
    return rows, next(iter(currencies))


def _repayments(rows, pairs):
    """Accept only explicit user confirmations; no automatic exclusions."""
    if not isinstance(pairs, (list, tuple)):
        raise ValueError('Repayment confirmations must be an ordered collection.')
    links = {}
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('Invalid repayment confirmation.')
        d, c = pair
        if (type(d) is not int or type(c) is not int or d == c or d not in rows
                or c not in rows or d in links or c in links):
            raise ValueError('Invalid or reused repayment record.')
        debit, credit = rows[d], rows[c]
        if (debit.debit <= 0 or credit.credit <= 0 or debit.debit != credit.credit
                or debit.currency != credit.currency or credit.transaction_date < debit.transaction_date):
            raise ValueError('Only equal-amount debit/credit repayments in date order can be confirmed.')
        links[d], links[c] = c, d
    return links


def _table(records, columns, index_name=None):
    # Build object columns explicitly: missing numeric values stay None.
    if index_name is None:
        return pd.DataFrame(records, columns=list(columns), dtype=object)
    return pd.DataFrame(list(records.values()), columns=list(columns),
                        index=pd.Index(list(records), name=index_name, dtype='int64'), dtype=object)


def _flows(records, month=False):
    groups = defaultdict(lambda: [ZERO, ZERO, ZERO, ZERO, 0])
    for row in records:
        dt = row['transaction_date']
        key = f'{dt.year:04d}-{dt.month:02d}' if month else dt
        bucket = groups[key]
        for i, keyname in enumerate(('debit', 'credit', 'adjusted_debit', 'adjusted_credit')):
            bucket[i] += row[keyname]
        bucket[4] += 1
    output = []
    for period, (d, c, ad, ac, count) in sorted(groups.items()):
        output.append((period, count, d, c, c-d, ad, ac, ac-ad))
    return _table(output, ('month' if month else 'date', 'transaction_count', *FLOW_FIELDS))


def analyze_transactions(validation: ValidationResult, config: AnalyticsConfig | None = None,
                         *, confirmed_repayments=(), category_overrides: Mapping | None = None) -> AnalyticsResult:
    """Summarize a single-currency statement; filters never rewrite the ledger.

    Date bounds are inclusive. Threshold/top_n limit displayed lists only.
    Expense lists and category spending use repayment-adjusted debits.
    Repayments are explicit one-to-one, equal-amount confirmations; the two
    legs affect adjusted totals in their respective transaction periods.
    """
    config = AnalyticsConfig() if config is None else config
    if (not isinstance(config, AnalyticsConfig) or not _money(config.threshold) or config.threshold < 0
            or type(config.top_n) is not int or config.top_n < 1
            or any(x is not None and type(x) is not date for x in (config.start_date, config.end_date))
            or (config.start_date is not None and config.end_date is not None and config.start_date > config.end_date)):
        raise ValueError('Invalid analytics configuration.')
    rows, currency = _snapshot(validation)
    links = _repayments(rows, confirmed_repayments)
    if category_overrides is not None and (not isinstance(category_overrides, Mapping)
            or any(type(n) is not int or n not in rows or type(label) is not str or not label.strip()
                   for n, label in category_overrides.items())):
        raise ValueError('Invalid manual category override.')
    overrides = {} if category_overrides is None else dict(category_overrides)
    # Only validated scalar values are needed; do not propagate free text or attrs.
    inputs = pd.DataFrame([(r.description, r.transaction_type) for r in rows.values()],
                          columns=['description', 'transaction_type'], index=list(rows))
    categories = classify_transactions(inputs)['category'].to_dict()
    records = {}
    with localcontext(money_context()):
        for n, r in sorted(rows.items(), key=lambda item: (item[1].transaction_date, item[0])):
            dt = r.transaction_date
            if (config.start_date is not None and dt < config.start_date) or (config.end_date is not None and dt > config.end_date):
                continue
            records[n] = dict(transaction_date=dt, debit=r.debit, credit=r.credit,
                              amount=r.amount, balance=r.balance, currency=currency,
                              category=overrides.get(n, categories[n]),
                              adjusted_debit=ZERO if n in links else r.debit,
                              adjusted_credit=ZERO if n in links else r.credit,
                              repayment_record=links.get(n))
        vals = list(records.values())
        d, c, ad, ac = (sum((r[k] for r in vals), ZERO) for k in ('debit','credit','adjusted_debit','adjusted_credit'))
        debit_count = sum(r['debit'] > 0 for r in vals)
        credit_count = sum(r['credit'] > 0 for r in vals)
        summary = AnalyticsSummary(currency, len(vals), debit_count, credit_count,
                                   len(vals)-debit_count-credit_count, d, c, c-d,
                                   ad, ac, ac-ad,
                                   max((r['debit'] for r in vals if r['debit'] > 0), default=None),
                                   max((r['adjusted_debit'] for r in vals if r['adjusted_debit'] > 0), default=None),
                                   d-ad, c-ac)
        expenses = [(n, r) for n, r in records.items() if r['adjusted_debit'] > 0]
        expenses.sort(key=lambda item: (-item[1]['adjusted_debit'], item[1]['transaction_date'], item[0]))
        large = [(n,r) for n,r in records.items() if r['amount'] != 0 and abs(r['amount']) >= config.threshold]
        large.sort(key=lambda item: (-abs(item[1]['amount']), item[1]['transaction_date'], item[0]))
        totals = defaultdict(lambda: [ZERO, ZERO, 0])
        for r in vals:
            if r['debit'] > 0:
                t = totals[r['category']]
                t[0] += r['debit']
                t[1] += r['adjusted_debit']
                t[2] += 1
        category = [(label, n, gross, adjusted) for label,(gross,adjusted,n) in totals.items()]
        category.sort(key=lambda item: (-item[3], item[0]))
        balance = {n: r for n,r in records.items() if r['balance'] is not None}
        tables = lambda entries: _table(dict(entries), TRANSACTION_FIELDS, 'source_record')
        return AnalyticsResult(summary, tables(records.items()), tables(expenses[:config.top_n]),
                               tables((n,r) for n,r in expenses if r['adjusted_debit'] >= config.threshold),
                               tables(large), _flows(vals), _flows(vals, month=True),
                               _table(category, ('category','debit_count','total_debit','adjusted_debit')),
                               _table(balance, ('transaction_date','balance','currency'), 'source_record'),
                               tuple((d,c) for d,c in links.items() if rows[d].debit > 0))
