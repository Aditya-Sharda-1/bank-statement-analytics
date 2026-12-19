"""Validate cleaned transactions without deleting or repairing records."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from core.evidence import money_context
import pandas as pd
from core.cleaner import CleaningResult, Issue
from core.mapper import STANDARD_FIELDS, CURRENCY_CODES

class ValidationError(Exception):
    pass

@dataclass(frozen=True)
class ValidationConfig:
    balance_order: str | None = None  # ascending or descending, confirmed source order
    balance_tolerance: Decimal = Decimal('0')

@dataclass
class ValidationResult:
    dataframe: pd.DataFrame = field(repr=False)
    issues: list[Issue] = field(repr=False)
    warnings: list[str] = field(repr=False)
    source_records: list[int] = field(repr=False)
    balance_pairs_checked: int = 0

    @property
    def is_valid(self):
        return not any(i.severity == 'error' for i in self.issues)

    @property
    def ready_for_analysis(self):
        return self.is_valid and not self.dataframe.empty


def valid_money(x):
    return isinstance(x, Decimal) and x.is_finite() and len(x.as_tuple().digits)<=64 and abs(x.as_tuple().exponent)<=64


def validate_transactions(cleaning: CleaningResult, config: ValidationConfig | None = None) -> ValidationResult:
    config = ValidationConfig() if config is None else config
    if not isinstance(config,ValidationConfig) or config.balance_order not in (None,'ascending','descending') or not valid_money(config.balance_tolerance) or config.balance_tolerance < 0:
        raise ValidationError('Invalid validation configuration.')
    if not isinstance(cleaning,CleaningResult) or not isinstance(cleaning.dataframe,pd.DataFrame):
        raise ValidationError('CleaningResult required.')
    df = cleaning.dataframe.copy(deep=True)
    if tuple(df.columns)!=STANDARD_FIELDS or not df.index.is_unique or list(df.index)!=cleaning.source_records or any(type(n) is not int or n <= 0 for n in cleaning.source_records):
        raise ValidationError('Invalid cleaned schema or source records.')
    if not isinstance(cleaning.issues,list) or any(not isinstance(i,Issue) or i.severity not in ('error','warning') or (i.source_record is not None and i.source_record not in cleaning.source_records) for i in cleaning.issues):
        raise ValidationError('Invalid cleaning issues.')
    issues = list(cleaning.issues)
    if cleaning.has_extraction_data_loss and not any(i.code=='extraction_data_loss' for i in issues):
        issues.append(Issue('extraction_data_loss','statement'))
    seen, currencies = set(), set()
    checked = 0
    if df.empty: issues.append(Issue('no_transactions','statement'))
    with localcontext(money_context()) as ctx:
        for n,row in df.iterrows():
            def flag(code,field,severity='error'):
                issues.append(Issue(code,field,int(n),severity))
            if type(row.transaction_date) is not date: flag('invalid_transaction_date','transaction_date')
            if row.value_date is not None and type(row.value_date) is not date: flag('invalid_value_date','value_date')
            d,c,a = row.debit,row.credit,row.amount
            if not all(valid_money(x) for x in (d,c,a)):
                flag('invalid_transaction_amount','amount')
            elif d<0 or c<0 or (d>0 and c>0) or c-d!=a or row.transaction_type!=('credit' if a>0 else 'debit' if a<0 else 'zero'):
                flag('inconsistent_direction','amount')
            if row.balance is not None and not valid_money(row.balance): flag('invalid_balance','balance')
            if not isinstance(row.currency,str) or row.currency not in CURRENCY_CODES: flag('invalid_currency','currency')
            else: currencies.add(row.currency)
            if type(row.transaction_date) is date and valid_money(a) and isinstance(row.currency,str):
                key = (row.transaction_date,a,row.currency,str(row.description),str(row.reference_number))
                if key in seen: flag('potential_duplicate','transaction','warning')
                seen.add(key)
        if len(currencies)>1: issues.append(Issue('mixed_currencies','currency'))
        if config.balance_order is None:
            issues.append(Issue('balance_order_unconfirmed','balance',severity='warning'))
        else:
            ordered = df if config.balance_order=='ascending' else df.iloc[::-1]
            previous = None
            skipped = False
            blocked = {i.source_record for i in issues if i.severity=='error'}
            for n,row in ordered.iterrows():
                if previous is not None:
                    pn,pr = previous
                    if type(pr.transaction_date) is date and type(row.transaction_date) is date and row.transaction_date < pr.transaction_date:
                        issues.append(Issue('date_order_conflict','transaction_date',int(n)))
                    elif not cleaning.has_extraction_data_loss and n not in blocked and pn not in blocked and None not in blocked and row.currency==pr.currency and all(valid_money(x) for x in (row.balance,pr.balance,row.amount)):
                        checked += 1
                        if abs(row.balance-pr.balance-row.amount)>config.balance_tolerance:
                            issues.append(Issue('balance_mismatch','balance',int(n)))
                    else:
                        skipped = True
                previous = (n,row)
            if skipped or cleaning.has_extraction_data_loss or blocked:
                issues.append(Issue('balance_reconciliation_skipped','balance',severity='warning'))
                if cleaning.has_extraction_data_loss:
                    issues.append(Issue('balance_skipped_data_loss','balance',severity='warning'))
                if blocked:
                    issues.append(Issue('balance_skipped_validation_errors','balance',severity='warning'))
            if checked == 0: issues.append(Issue('balance_not_reconciled','balance',severity='warning'))
    return ValidationResult(df,issues,list(cleaning.warnings),list(cleaning.source_records),checked)
