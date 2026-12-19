"""Conservative, loss-aware conversion of mapped bank statement values."""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, localcontext
from core.evidence import money_context
import re
import pandas as pd
from core.mapper import MappingResult, STANDARD_FIELDS, CURRENCY_CODES, CURRENCY_SYMBOLS

class CleaningError(Exception):
    """Invalid cleaning configuration or input contract."""

@dataclass(frozen=True)
class CleaningConfig:
    date_order: str | None = None  # DMY or MDY; ISO always accepted
    number_format: str = 'western'  # western, indian, european
    currency: str | None = None
    amount_direction: str | None = None  # positive_credit or positive_debit
    combined_direction_confirmed: bool = False
    blank_separate_is_zero: bool = False

@dataclass(frozen=True)
class Issue:
    code: str
    field: str
    source_record: int | None = None
    severity: str = 'error'

@dataclass
class CleaningResult:
    dataframe: pd.DataFrame = field(repr=False)
    raw_dataframe: pd.DataFrame = field(repr=False)
    issues: list[Issue] = field(default_factory=list, repr=False)
    warnings: list[str] = field(default_factory=list, repr=False)
    source_records: list[int] = field(default_factory=list, repr=False)
    has_extraction_data_loss: bool = False


def parse_date(value, order=None):
    """Return a date or None; reject ambiguous or unsupported input."""
    if order not in (None, 'DMY', 'MDY') or not isinstance(value, str):
        raise ValueError('invalid_date')
    value = value.strip()
    if not value:
        return None
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        return date.fromisoformat(value)
    match = re.fullmatch(r'([0-9]{1,2})([-/])([0-9]{1,2})\2([0-9]{4})', value)
    if not match:
        raise ValueError('invalid_date')
    a, b, year = map(int, (match[1], match[3], match[4]))
    if order is None:
        if a <= 12 and b <= 12 and a != b:
            raise ValueError('ambiguous_date')
        order = 'DMY' if a > 12 or a == b else 'MDY'
    return date(year, b, a) if order == 'DMY' else date(year, a, b)


def parse_money(value, number_format='western'):
    """Return (Decimal or None, currency evidence). Never guess dollar currency."""
    if number_format not in ('western', 'indian', 'european') or not isinstance(value, str):
        raise ValueError('invalid_amount')
    text = value.strip()
    if not text:
        return None, None
    negative = text.startswith('(') and text.endswith(')')
    if negative:
        text = text[1:-1].strip()
    sign = ''
    if text[:1] in ('+', '-'):
        if negative:
            raise ValueError('invalid_amount')
        sign, text = text[0], text[1:].strip()
    currency = None
    token = re.match(r'^(?:[A-Za-z]{3}(?=\s|[0-9])|Rs\.?|[₹€£$])', text, re.I)
    suffix = re.search(r'(?<=[0-9\s])(?:[A-Za-z]{3}|[₹€£$])$', text)
    if token and suffix:
        raise ValueError('invalid_amount')
    if token or suffix:
        match = token or suffix
        code = match.group().upper()
        currency = CURRENCY_SYMBOLS.get(code, 'INR' if code in ('RS','RS.') else code)
        if currency not in CURRENCY_CODES:
            raise ValueError('unresolved_currency')
        text = (text[match.end():] if token else text[:match.start()]).strip()
    patterns = {
        'western': r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?',
        'indian': r'(?:[0-9]+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}|[0-9]{1,3},[0-9]{3})(?:\.[0-9]+)?',
        'european': r'(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?',
    }
    if not re.fullmatch(patterns[number_format], text) or sum(c.isdigit() for c in text) > 30:
        raise ValueError('invalid_amount')
    text = text.replace('.', '').replace(',', '.') if number_format == 'european' else text.replace(',', '')
    return Decimal(('-' if negative else sign) + text), currency


def clean_transactions(mapping: MappingResult, config: CleaningConfig | None = None) -> CleaningResult:
    config = CleaningConfig() if config is None else config
    if not isinstance(config, CleaningConfig) or config.date_order not in (None,'DMY','MDY') or config.number_format not in ('western','indian','european') or config.amount_direction not in (None,'positive_credit','positive_debit') or (config.currency is not None and (not isinstance(config.currency, str) or config.currency not in CURRENCY_CODES)) or type(config.combined_direction_confirmed) is not bool or type(config.blank_separate_is_zero) is not bool:
        raise CleaningError('Invalid cleaning configuration.')
    if not isinstance(mapping, MappingResult) or not isinstance(mapping.dataframe, pd.DataFrame):
        raise CleaningError('MappingResult required.')
    raw = mapping.dataframe.copy(deep=True)
    if not raw.columns.is_unique or not raw.index.is_unique or list(raw.index) != mapping.source_records or any(type(n) is not int or n <= 0 for n in mapping.source_records) or 'transaction_date' not in raw or mapping.amount_format not in ('separate','combined','amount_only'):
        raise CleaningError('Invalid mapping contract.')
    required = {'amount','transaction_type'} if mapping.amount_format == 'combined' else {'amount'} if mapping.amount_format == 'amount_only' else set()
    if not required.issubset(raw.columns) or (mapping.amount_format == 'separate' and not {'debit','credit'}.intersection(raw.columns)):
        raise CleaningError('Invalid amount representation.')
    if (not isinstance(mapping.currency_by_field, dict) or any(k not in ('debit','credit','amount','balance') or not isinstance(v,str) or v not in CURRENCY_CODES for k,v in mapping.currency_by_field.items()) or (mapping.currency is not None and (not isinstance(mapping.currency,str) or mapping.currency not in CURRENCY_CODES))):
        raise CleaningError('Invalid currency metadata.')
    issues, rows = [], []
    header_evidence = {k:v for k,v in mapping.currency_by_field.items()}
    if mapping.currency is not None:
        header_evidence['currency'] = mapping.currency
    expected = set(header_evidence.values())
    if config.currency is not None:
        expected.add(config.currency)
    if len(expected) > 1:
        issues.append(Issue('currency_conflict','currency'))
        for name in header_evidence:
            issues.append(Issue('header_currency_conflict',name))
        if config.currency is not None:
            issues.append(Issue('configured_currency_conflict','currency'))
    if mapping.has_extraction_data_loss:
        issues.append(Issue('extraction_data_loss','statement'))
    if any(w.startswith('Unresolved currency indicator') for w in mapping.warnings) and config.currency is None:
        issues.append(Issue('header_currency_unresolved','currency'))
    for record, row in raw.iterrows():
        out = dict.fromkeys(STANDARD_FIELDS)
        def flag(code, field, severity='error'):
            issues.append(Issue(code, field, int(record), severity))
        for name in ('transaction_date','value_date'):
            if name in raw:
                try:
                    out[name] = parse_date(row[name], config.date_order)
                except ValueError as exc:
                    flag('ambiguous_date' if str(exc)=='ambiguous_date' else 'invalid_date', name)
        if out['transaction_date'] is None:
            flag('missing_transaction_date','transaction_date')
        for name in ('description','reference_number'):
            if name in raw:
                if isinstance(row[name], str):
                    out[name] = ' '.join(row[name].split()) if name == 'description' else row[name].strip()
                else:
                    flag('invalid_text',name)
        currencies = set(expected)
        row_evidence = {}
        currency_invalid = False
        if 'currency' in raw:
            c = row['currency'].strip().upper() if isinstance(row['currency'],str) else '?'
            if c:
                if c in CURRENCY_CODES:
                    currencies.add(c)
                    row_evidence['currency'] = c
                else:
                    flag('unsupported_currency','currency')
                    currency_invalid = True
        money_error = False
        for name in ('debit','credit','amount','balance'):
            if name in raw:
                try:
                    out[name], c = parse_money(row[name], config.number_format)
                    if c:
                        currencies.add(c)
                        row_evidence[name] = c
                except ValueError as exc:
                    flag(str(exc),name)
                    if str(exc) == 'unresolved_currency': currency_invalid = True
                    if name != 'balance': money_error = True
        if len(currencies) > 1:
            for name, code in row_evidence.items():
                if not expected or expected != {code}:
                    flag('row_currency_conflict',name)
        if len(currencies) == 1 and not currency_invalid:
            out['currency'] = next(iter(currencies))
        elif len(currencies) > 1:
            flag('currency_conflict','currency')
        elif not currencies:
            flag('currency_unknown','currency')
        with localcontext(money_context()) as ctx:
            if mapping.amount_format == 'separate':
                d,c = out['debit'],out['credit']
                if d is None and c is None:
                    flag('missing_amount','amount')
                elif not money_error:
                    if config.blank_separate_is_zero:
                        d,c = d if d is not None else Decimal(0), c if c is not None else Decimal(0)
                    if d is None or c is None:
                        flag('missing_amount_side','amount')
                    elif d < 0 or c < 0 or (d > 0 and c > 0):
                        flag('invalid_separate_direction','amount')
                    else:
                        out.update(debit=d,credit=c,amount=c-d,transaction_type='credit' if c>d else 'debit' if d>c else 'zero')
            elif not money_error:
                a = out['amount']
                out['amount'] = None
                if a is None:
                    flag('missing_amount','amount')
                elif mapping.amount_format == 'combined':
                    direction = str(row['transaction_type']).strip().casefold()
                    if a < 0:
                        flag('negative_combined_amount','amount')
                    elif not config.combined_direction_confirmed or direction not in ('dr','debit','cr','credit'):
                        flag('unresolved_direction','transaction_type')
                    else:
                        out['amount'] = -a if direction in ('dr','debit') else a
                elif config.amount_direction is None:
                    flag('unresolved_direction','amount')
                else:
                    out['amount'] = a if config.amount_direction == 'positive_credit' else -a
                if out['amount'] is not None:
                    a = out['amount']
                    out.update(debit=max(-a,Decimal(0)),credit=max(a,Decimal(0)),transaction_type='credit' if a>0 else 'debit' if a<0 else 'zero')
        rows.append(out)
    df = pd.DataFrame(rows, columns=STANDARD_FIELDS, index=raw.index.copy(), dtype=object)
    return CleaningResult(df,raw,issues,list(mapping.warnings),list(mapping.source_records),mapping.has_extraction_data_loss)
