"""UI-independent orchestration helpers and a fictional demonstration."""
from decimal import Decimal, InvalidOperation
from core.extractor import extract_csv
from core.mapper import map_columns
from core.cleaner import clean_transactions, CleaningConfig
from core.validator import validate_transactions, ValidationConfig
from core.analytics import analyze_transactions, AnalyticsConfig

DEMO_CSV = b"""Transaction Date,Description/Narration,Cheque/Reference No.,Debit(INR),Credit(INR),Balance(INR)
2026-04-28,Opening transfer,DEMO01,,23500,23500
2026-05-01,Rent,DEMO02,5700,,17800
2026-05-01,Previous month settlement,DEMO03,320,,17480
2026-05-02,Electricity,DEMO04,760,,16720
2026-05-03,Swiggy,DEMO05,245,,16475
2026-05-04,Amazon,DEMO06,945,,15530
2026-05-06,Metro,DEMO07,85,,15445
2026-05-07,Loan to friend,DEMO08,1350,,14095
2026-05-08,Repayment,DEMO08,,1350,15445
2026-05-09,Grocery,DEMO09,680,,14765
2026-05-09,Restaurant,DEMO10,410,,14355
2026-05-10,Salary,DEMO11,,8200,22555
2026-05-11,UPI recharge,DEMO12,560,,21995
2026-05-12,Shopping,DEMO13,1260,,20735
2026-05-13,Restaurant,DEMO14,195,,20540
"""


def validate_statement(data, *, delimiter=None, header_row=None, manual_mapping=None,
                       cleaning=None, validation=None):
    extraction = extract_csv(data, delimiter=delimiter, header_row=header_row)
    mapped = map_columns(extraction, manual_mapping)
    cleaned = clean_transactions(mapped, cleaning or CleaningConfig())
    return validate_transactions(cleaned, validation or ValidationConfig())


def parse_threshold(text):
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        raise ValueError('Enter a nonnegative decimal threshold.') from None
    from core.validator import valid_money
    if not valid_money(value) or value < 0:
        raise ValueError('Enter a nonnegative decimal threshold.')
    return value


def parse_pairs(text):
    pairs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = [p.strip() for p in line.split(',')]
        if len(parts) != 2 or any(not p.isascii() or not p.isdecimal() or len(p) > 12 for p in parts):
            raise ValueError('Enter one debit-record, credit-record pair per line.')
        pairs.append(tuple(int(p) for p in parts))
    return pairs


def parse_overrides(text):
    overrides = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split(',', 1)
        if len(parts) != 2:
            raise ValueError('Enter one record, category per line.')
        record, label = (p.strip() for p in parts)
        if not record.isascii() or not record.isdecimal() or len(record) > 12 or not label or int(record) in overrides:
            raise ValueError('Invalid or duplicate category override.')
        overrides[int(record)] = label
    return overrides
