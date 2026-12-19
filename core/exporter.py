"""Allowlisted local exports of the original financial columns."""
from datetime import date
from decimal import Decimal
import csv
import io

import pandas as pd
from openpyxl import Workbook

from core.mapper import CURRENCY_CODES
from core.validator import valid_money


def _rows(frame, currency):
    required = ('transaction_date', 'debit', 'credit', 'balance', 'currency')
    if (type(currency) is not str or currency not in CURRENCY_CODES
            or not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique
            or not set(required).issubset(frame.columns)):
        raise ValueError('Invalid export schema or currency.')
    yield ('Transaction Date', f'Debit({currency})', f'Credit({currency})', f'Balance({currency})')
    for dt, debit, credit, balance, code in frame.loc[:, list(required)].itertuples(index=False, name=None):
        if (type(dt) is not date or type(code) is not str or code != currency
                or any(type(x) is not Decimal or not valid_money(x) for x in (debit, credit))
                or debit < 0 or credit < 0 or (debit > 0 and credit > 0)
                or (balance is not None and (type(balance) is not Decimal or not valid_money(balance)))):
            raise ValueError('Invalid financial export row.')
        yield (dt.isoformat(), format(debit, 'f'), format(credit, 'f'),
               '' if balance is None else format(balance, 'f'))


def export_csv(frame, currency):
    """UTF-8 CSV with exact amounts, ISO dates and no free text."""
    output = io.StringIO(newline='')
    csv.writer(output).writerows(_rows(frame, currency))
    return output.getvalue().encode('utf-8-sig')


def export_excel(frame, currency):
    """Exact decimal strings, not Excel's lossy double-precision numbers."""
    book = Workbook(write_only=True)
    sheet = book.create_sheet('Statement')
    for row in _rows(frame, currency):
        sheet.append(row)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
