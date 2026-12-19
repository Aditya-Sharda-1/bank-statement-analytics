"""Privacy-reduced export, not irreversible anonymization."""
import hashlib
import hmac
import secrets
from datetime import date
import pandas as pd
from core.mapper import STANDARD_FIELDS, CURRENCY_CODES
from core.validator import valid_money
from core.evidence import reference


def anonymize_transactions(dataframe: pd.DataFrame, *, key: bytes | None = None, pseudonymize: bool = False) -> pd.DataFrame:
    if not isinstance(dataframe, pd.DataFrame) or not dataframe.columns.is_unique or not set(STANDARD_FIELDS).issubset(dataframe.columns):
        raise ValueError('Invalid transaction schema.')
    if key is not None and (type(key) is not bytes or len(key) < 32):
        raise ValueError('Key must contain at least 32 bytes.')
    if type(pseudonymize) is not bool:
        raise ValueError('Invalid privacy mode.')
    ids = list(dataframe.index)
    if not dataframe.index.is_unique or any(type(n) is not int or n < 0 for n in ids) or (0 in ids and not isinstance(dataframe.index, pd.RangeIndex)):
        raise ValueError('Invalid export record identifiers.')
    if pseudonymize and key is None:
        key = secrets.token_bytes(32)
    def mask(value, field):
        if type(value) is not str or not value.strip() or (field == 'reference_number' and not reference(value)):
            return ''
        if not pseudonymize:
            return '[REDACTED]'
        encoded = None
        try:
            encoded = (field + '\0' + value).encode('utf-8')
        except UnicodeEncodeError:
            pass
        if encoded is None:
            raise ValueError('Invalid text encoding.')
        return '[TOKEN:' + hmac.new(key, encoded, hashlib.sha256).hexdigest() + ']'
    safe = {}
    for field in STANDARD_FIELDS:
        values = []
        for value in dataframe[field].tolist():
            if field in ('description', 'reference_number'):
                value = mask(value, field)
            elif value is not None:
                if field in ('transaction_date', 'value_date'):
                    ok = type(value) is date
                elif field == 'currency':
                    ok = type(value) is str and value in CURRENCY_CODES
                elif field == 'transaction_type':
                    ok = type(value) is str and value in ('debit', 'credit', 'zero')
                else:
                    ok = valid_money(value)
                if not ok:
                    raise ValueError('Invalid retained transaction value.')
            values.append(value)
        safe[field] = values
    return pd.DataFrame(safe, columns=list(STANDARD_FIELDS), index=pd.Index(ids, name='source_record' if dataframe.index.name == 'source_record' else None), dtype=object)
