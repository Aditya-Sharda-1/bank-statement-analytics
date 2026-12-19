"""Shared conservative text and monetary policies."""
import re
from decimal import Context


def money_context():
    return Context(prec=256, Emin=-999999, Emax=999999)


def reference(value):
    if type(value) is not str:
        return ''
    value = value.strip().casefold()
    if value in ('', 'na', 'n/a', 'none', 'null', '-', '[redacted]') or re.fullmatch('0+', value) or value.startswith('[token:'):
        return ''
    return value


def unsuccessful(text):
    return isinstance(text, str) and bool(re.search(r'\b(?:no\s+(?:refund|reversal|repayment|reimbursement)|(?:refund|reversal|repayment|reimbursement)\s+(?:failed|not\s+issued|unsuccessful|pending|declined)|failed\s+(?:refund|reversal|repayment|reimbursement))\b', text, re.I))
