"""Integration checks for the UI-independent dashboard and exports."""
from datetime import date
from decimal import Decimal as D
import csv
import io

import pandas as pd
import pytest
from openpyxl import load_workbook

from core.analytics import AnalyticsConfig, analyze_transactions
from core.cleaner import CleaningConfig
from core.dashboard import DEMO_CSV, parse_threshold, parse_pairs, parse_overrides, validate_statement
from core.exporter import export_csv, export_excel
from core.matcher import find_repayment_candidates
from core.validator import ValidationConfig


@pytest.fixture
def demo():
    return validate_statement(DEMO_CSV, cleaning=CleaningConfig(blank_separate_is_zero=True),
                              validation=ValidationConfig(balance_order='ascending'))


def test_demo_pipeline(demo):
    assert demo.ready_for_analysis
    assert demo.balance_pairs_checked == 14
    candidates = find_repayment_candidates(demo)
    assert [(c.debit_record,c.credit_record) for c in candidates] == [(9,10)]
    result = analyze_transactions(demo, confirmed_repayments=[(9,10)],category_overrides={4:'Previous month settlement'})
    assert result.summary.total_credit == D('33050')
    assert result.summary.total_debit == D('12510')
    assert result.summary.adjusted_debit == D('11160')
    assert result.summary.net_cash_flow == D('20540')


def test_csv_roundtrip(demo):
    result = analyze_transactions(demo, AnalyticsConfig(start_date=date(2026,5,7),end_date=date(2026,5,8)),
                                  confirmed_repayments=[(9,10)])
    exported = export_csv(result.transactions,'INR')
    lines = list(csv.reader(io.StringIO(exported.decode('utf-8-sig'))))
    assert lines == [['Transaction Date','Debit(INR)','Credit(INR)','Balance(INR)'],
                     ['2026-05-07','1350','0','14095'],['2026-05-08','0','1350','15445']]
    retrieved = validate_statement(exported)
    assert retrieved.ready_for_analysis
    assert analyze_transactions(retrieved).summary.total_debit == D(1350)


def test_excel_allowlist_and_exact_values(demo):
    frame = analyze_transactions(demo).transactions
    frame['description'] = '=PRIVATE_TEXT()'
    frame['category'] = '@secret'
    frame.at[2,'credit'] = D('1234567890123456789.00100')
    frame.at[2,'balance'] = None
    blob = export_excel(frame,'INR')
    wb = load_workbook(io.BytesIO(blob),read_only=True)
    rows=list(wb.active.values)
    wb.close()
    assert rows[0] == ('Transaction Date','Debit(INR)','Credit(INR)','Balance(INR)')
    assert rows[1] == ('2026-04-28','0','1234567890123456789.00100',None)
    assert all('PRIVATE' not in str(r) and 'secret' not in str(r) for r in rows)


@pytest.mark.parametrize('column,value',[('credit','=2+2'),('balance',D('NaN')),('currency','USD'),('transaction_date','2026-01-01')])
def test_export_rejects_invalid_cells(demo,column,value):
    frame=analyze_transactions(demo).transactions
    frame.at[2,column]=value
    with pytest.raises(ValueError): export_csv(frame,'INR')


def test_export_empty(demo):
    frame=analyze_transactions(demo,AnalyticsConfig(start_date=date(2029,1,1))).transactions
    assert len(export_csv(frame,'INR').decode('utf-8-sig').splitlines())==1


@pytest.mark.parametrize('value',['-1','NaN','1e999','abc','Infinity'])
def test_threshold_guard(value):
    with pytest.raises(ValueError): parse_threshold(value)


def test_parse_review_inputs():
    assert parse_threshold('200.01')==D('200.01')
    assert parse_pairs('9, 10\n\n')==[(9,10)]
    assert parse_overrides('4, Previous month settlement')=={4:'Previous month settlement'}


@pytest.mark.parametrize('text',['1','1, two','0x2,3','1,2,3'])
def test_pair_syntax(text):
    with pytest.raises(ValueError): parse_pairs(text)


def test_duplicate_override():
    with pytest.raises(ValueError): parse_overrides('1,Rent\n1,Food')


def test_upload_validation_blocks_invalid():
    bad=b'Date,Debit(INR),Credit(INR)\n2026-12-01,not-money,0'
    assert not validate_statement(bad).ready_for_analysis
