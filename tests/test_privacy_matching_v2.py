from decimal import Decimal, localcontext, Overflow
from unittest.mock import patch
import pandas as pd
import pytest
from core.anonymizer import anonymize_transactions
from core.classifier import CategoryRule, classify_transactions
from core.mapper import STANDARD_FIELDS
from core.matcher import find_repayment_candidates
from core.validator import validate_transactions
from core.cleaner import clean_transactions, CleaningConfig
from core.extractor import extract_csv
from core.mapper import map_columns


def test_redaction_without_entropy():
    frame = pd.DataFrame([{k: None for k in STANDARD_FIELDS}])
    with patch('core.anonymizer.secrets.token_bytes', side_effect=AssertionError):
        anonymize_transactions(frame)


def test_fee_and_private_rule_repr():
    assert 'private' not in repr(CategoryRule('private', ('private',)))
    frame = pd.DataFrame({'description':['UPI BANK CHARGES'], 'transaction_type':['debit']})
    assert classify_transactions(frame).category.iloc[0] == 'Bank fees'


def test_pipeline_restricted_context():
    raw = b'Date,Description,Debit(INR),Credit(INR)\n2026-12-01,Buy,1000,\n2026-12-02,Refund,,1000'
    with localcontext() as ctx:
        ctx.Emax = 1
        ctx.traps[Overflow] = False
        result = validate_transactions(clean_transactions(map_columns(extract_csv(raw)), CleaningConfig(blank_separate_is_zero=True)))
        assert result.ready_for_analysis
        assert result.dataframe.amount.tolist() == [Decimal('-1000'), Decimal('1000')]
        assert len(find_repayment_candidates(result)) == 1
