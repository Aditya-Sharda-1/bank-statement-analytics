"""Suggest one-to-one repayment candidates without modifying transactions."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
import re
import pandas as pd
from bisect import bisect_left, bisect_right
from core.mapper import STANDARD_FIELDS, CURRENCY_CODES
from core.evidence import reference, unsuccessful, money_context
from core.validator import ValidationResult, valid_money

@dataclass(frozen=True)
class MatchConfig:
    max_days: int = 30
    amount_tolerance: Decimal = Decimal('0')
    max_candidates: int = 10000

@dataclass(frozen=True)
class MatchCandidate:
    debit_record: int
    credit_record: int
    amount_difference: Decimal
    days_elapsed: int
    evidence: str
    ambiguous: bool


def find_repayment_candidates(validation: ValidationResult, config: MatchConfig | None = None) -> list[MatchCandidate]:
    """Require matching currency, amount, date window and textual evidence.

    All results require user confirmation, including unambiguous candidates.
    No split repayments or cross-statement matching is attempted.
    """
    config = MatchConfig() if config is None else config
    if not isinstance(config,MatchConfig) or type(config.max_days) is not int or not 0 <= config.max_days <= 366 or not valid_money(config.amount_tolerance) or config.amount_tolerance < 0 or type(config.max_candidates) is not int or config.max_candidates < 1:
        raise ValueError('Invalid match configuration.')
    if not isinstance(validation,ValidationResult) or not validation.ready_for_analysis:
        raise ValueError('Validated transactions required.')
    df = validation.dataframe
    if not isinstance(df, pd.DataFrame) or tuple(df.columns) != STANDARD_FIELDS:
        raise ValueError('Invalid transaction schema.')
    ids = validation.source_records
    if not isinstance(ids, list) or any(type(n) is not int or n <= 0 for n in ids) or not df.index.is_unique or any(type(n) is not int for n in df.index) or list(df.index) != ids:
        raise ValueError('Invalid source records.')
    debits, credits = [], []
    currencies = set()
    with localcontext(money_context()):
        for n, row in zip(ids, df.itertuples(index=False)):
            d, c, a = row.debit, row.credit, row.amount
            if (not all(valid_money(x) for x in (d,c,a)) or d < 0 or c < 0 or (d and c) or c-d != a
                or type(row.transaction_type) is not str or row.transaction_type != ('credit' if a>0 else 'debit' if a<0 else 'zero')
                or type(row.transaction_date) is not date or (row.value_date is not None and type(row.value_date) is not date)
                or (row.balance is not None and not valid_money(row.balance))
                or type(row.currency) is not str or row.currency not in CURRENCY_CODES):
                raise ValueError('Invalid transaction values; revalidate.')
            currencies.add(row.currency)
            for text in (row.description, row.reference_number):
                if isinstance(text,str) and (text == '[REDACTED]' or text.startswith('[TOKEN:')):
                    raise ValueError('Privacy-reduced data is not analysis input.')
            if a < 0: debits.append((n,row))
            elif a > 0: credits.append((n,row))
        if len(currencies)>1:
            raise ValueError('Mixed currencies.')
        # Index by amount; retain original credit order for deterministic output.
        ordered = sorted(enumerate(credits), key=lambda item: item[1][1].amount)
        amounts = [item[1][1].amount for item in ordered]
        matches, counts = [], {}
        work = 0
        for d, debit in debits:
            target = -debit.amount
            lo = bisect_left(amounts, target-config.amount_tolerance)
            hi = bisect_right(amounts, target+config.amount_tolerance)
            work += hi-lo
            if work > 2_000_000:
                raise ValueError('Matching work limit exceeded; narrow input or tolerance.')
            for _, (c, credit) in sorted(ordered[lo:hi], key=lambda item: item[0]):
                days = (credit.transaction_date-debit.transaction_date).days
                if not 0 <= days <= config.max_days:
                    continue
                ref = reference(debit.reference_number)
                if ref and ref == reference(credit.reference_number):
                    evidence = 'shared_reference'
                elif isinstance(credit.description,str) and not unsuccessful(credit.description) and re.search(r'\b(refund|reversal|repayment|reimbursement)\b',credit.description,re.I):
                    evidence = 'credit_description'
                else:
                    continue
                if len(matches) >= config.max_candidates:
                    raise ValueError('Candidate limit exceeded; narrow matching settings.')
                matches.append((d,c,abs(debit.amount+credit.amount),days,evidence))
                counts[d] = counts.get(d,0)+1
                counts[c] = counts.get(c,0)+1
    return [MatchCandidate(d,c,diff,days,evidence,counts[d]>1 or counts[c]>1) for d,c,diff,days,evidence in matches]
