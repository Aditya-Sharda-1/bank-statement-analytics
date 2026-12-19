from decimal import Decimal
import pytest
from core.extractor import extract_csv
from core.mapper import map_columns
from core.cleaner import clean_transactions, CleaningConfig
from core.validator import validate_transactions, ValidationConfig, ValidationError

HEADER='Date,Description,Debit (INR),Credit (INR),Balance (INR)\n'
ROWS='2026-12-01,Shop,100,,900\n2026-12-02,Deposit,,200,1100\n'


def cleaned(text=HEADER+ROWS):
    return clean_transactions(map_columns(extract_csv(text.encode())),CleaningConfig(blank_separate_is_zero=True))


def test_valid():
    r=validate_transactions(cleaned(),ValidationConfig('ascending'))
    assert r.ready_for_analysis and r.balance_pairs_checked==1


def test_reverse():
    r=validate_transactions(cleaned(HEADER+'\n'.join(reversed(ROWS.strip().splitlines()))+'\n'),ValidationConfig('descending'))
    assert r.ready_for_analysis and r.balance_pairs_checked==1


def test_mismatch():
    r=validate_transactions(cleaned((HEADER+ROWS).replace('1100','1101')),ValidationConfig('ascending'))
    assert not r.ready_for_analysis and any(i.code=='balance_mismatch' for i in r.issues)


def test_tolerance():
    r=validate_transactions(cleaned((HEADER+ROWS).replace('1100','1101')),ValidationConfig('ascending',Decimal(1)))
    assert r.ready_for_analysis


def test_duplicate_retained():
    r=validate_transactions(cleaned(HEADER+ROWS+ROWS.splitlines()[0]+'\n'))
    assert len(r.dataframe)==3 and any(i.code=='potential_duplicate' for i in r.issues)


def test_data_loss():
    r=validate_transactions(cleaned(HEADER+ROWS+'bad,row\n'),ValidationConfig('ascending'))
    assert not r.ready_for_analysis and r.balance_pairs_checked==0


def test_empty():
    assert not validate_transactions(cleaned(HEADER)).ready_for_analysis


def test_tampered_amount():
    c=cleaned(); c.dataframe.loc[2,'amount']=Decimal(100)
    assert not validate_transactions(c).is_valid


def test_unknown_order():
    r=validate_transactions(cleaned())
    assert r.balance_pairs_checked==0 and any(i.code=='balance_order_unconfirmed' for i in r.issues)


def test_invalid_config():
    with pytest.raises(ValidationError): validate_transactions(cleaned(),ValidationConfig(balance_tolerance=Decimal('NaN')))


def test_no_mutation():
    c=cleaned(); r=validate_transactions(c); r.dataframe.loc[2,'amount']=Decimal(0)
    assert c.dataframe.loc[2,'amount']==Decimal(-100)
