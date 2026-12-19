from decimal import Decimal
from datetime import date
import pytest
from core.extractor import extract_csv
from core.mapper import map_columns
from core.cleaner import CleaningConfig, CleaningError, clean_transactions, parse_money, parse_date


def mapped(text):
    return map_columns(extract_csv(text.encode()))


def clean(text, **kwargs):
    return clean_transactions(mapped(text), CleaningConfig(**kwargs))


@pytest.mark.parametrize('text,fmt,expected,currency', [
    ('1,200.50','western','1200.50',None), ('₹1,200.50','western','1200.50','INR'),
    ('1,23,456.78','indian','123456.78',None), ('1.234,56','european','1234.56',None),
    ('(500.00)','western','-500.00',None), ('USD 12','western','12','USD'),
    ('12 EUR','western','12','EUR'), ('0','western','0',None), ('-12','western','-12',None),
])
def test_money(text,fmt,expected,currency):
    assert parse_money(text,fmt)==(Decimal(expected),currency)


@pytest.mark.parametrize('text',['NaN','Infinity','1e3','12,34','--2','$12','BRL 12','( -2 )','1.2.3','1'*31])
def test_bad_money(text):
    with pytest.raises(ValueError): parse_money(text)


def test_blank():
    assert parse_money(' ')==(None,None)


@pytest.mark.parametrize('text,order,expected',[('2026-12-01',None,date(2026,12,1)),('13/12/2026',None,date(2026,12,13)),('12/13/2026',None,date(2026,12,13)),('01/12/2026','DMY',date(2026,12,1)),('01/12/2026','MDY',date(2026,1,12))])
def test_dates(text,order,expected):
    assert parse_date(text,order)==expected


@pytest.mark.parametrize('text',['01/12/2026','31/02/2026','2026-02-30','01/02/26','today'])
def test_bad_dates(text):
    with pytest.raises(ValueError): parse_date(text)


BASE='Date,Description,Debit (INR),Credit (INR),Balance (INR)\n2026-12-01, Sample  Shop ,100,,900\n'


def test_separate():
    m=mapped(BASE); result=clean_transactions(m,CleaningConfig(blank_separate_is_zero=True))
    assert not result.issues
    assert result.dataframe.loc[2,'amount']==Decimal(-100)
    assert result.dataframe.loc[2,'description']=='Sample Shop'
    assert result.raw_dataframe.equals(m.dataframe)
    assert list(result.dataframe.index)==[2]
    assert m.dataframe.loc[2,'debit']=='100'


def test_blank_requires_policy():
    assert any(i.code=='missing_amount_side' for i in clean(BASE).issues)


def test_invalid_not_zero():
    result=clean(BASE.replace('100,,','bad,10,'),blank_separate_is_zero=True)
    assert result.dataframe.loc[2,'debit'] is None
    assert result.dataframe.loc[2,'amount'] is None
    assert any(i.code=='invalid_amount' for i in result.issues)


@pytest.mark.parametrize('direction,expected',[('positive_credit',Decimal(100)),('positive_debit',Decimal(-100))])
def test_amount_only(direction,expected):
    r=clean('Date,Amount (INR)\n2026-12-01,100\n',amount_direction=direction)
    assert r.dataframe.loc[2,'amount']==expected


@pytest.mark.parametrize('kind,confirmed,expected',[('DR',True,Decimal(-100)),('CR',True,Decimal(100)),('UPI',True,None),('DR',False,None)])
def test_combined(kind,confirmed,expected):
    r=clean(f'Date,Amount (INR),Type\n2026-12-01,100,{kind}\n',combined_direction_confirmed=confirmed)
    assert r.dataframe.loc[2,'amount']==expected


def test_currency_conflict():
    r=clean(BASE.replace('100,,','USD 100,,'),blank_separate_is_zero=True)
    assert any(i.code=='currency_conflict' for i in r.issues)


def test_config():
    with pytest.raises(CleaningError): clean(BASE,date_order='bad')
