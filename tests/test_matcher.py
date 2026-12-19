from decimal import Decimal
import pytest
from core.extractor import extract_csv
from core.mapper import map_columns
from core.cleaner import clean_transactions, CleaningConfig
from core.validator import validate_transactions
from core.matcher import find_repayment_candidates, MatchConfig


def validated(rows):
    text='Date,Description,Debit(INR),Credit(INR)\n'+rows
    return validate_transactions(clean_transactions(map_columns(extract_csv(text.encode())),CleaningConfig(blank_separate_is_zero=True)))

def test_candidate():
    v=validated('2026-12-01,Purchase,100,\n2026-12-02,Refund,,100')
    m=find_repayment_candidates(v)
    assert len(m)==1 and not m[0].ambiguous and m[0].amount_difference==0
    assert m[0].debit_record==2 and m[0].credit_record==3

def test_ambiguous():
    v=validated('2026-12-01,Purchase,100,\n2026-12-02,Other,100,\n2026-12-03,Refund,,100')
    assert len(find_repayment_candidates(v))==2
    assert all(m.ambiguous for m in find_repayment_candidates(v))

@pytest.mark.parametrize('credit',['2026-12-02,Salary,,100','2026-12-02,Refund,,101','2026-11-30,Refund,,100','2027-02-01,Refund,,100'])
def test_no_candidate(credit):
    assert not find_repayment_candidates(validated('2026-12-01,Purchase,100,\n'+credit))

def test_tolerance():
    v=validated('2026-12-01,Purchase,100,\n2026-12-02,Refund,,100.01')
    assert len(find_repayment_candidates(v,MatchConfig(amount_tolerance=Decimal('.01'))))==1

def test_bad_config():
    with pytest.raises(ValueError): find_repayment_candidates(None,MatchConfig(max_days=-1))
