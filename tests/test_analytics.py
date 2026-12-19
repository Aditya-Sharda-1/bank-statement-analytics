"""Fictional ledger for testing cash flow across a year boundary."""
from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext, Overflow
import pandas as pd
import pytest

from core.analytics import AnalyticsConfig, analyze_transactions
from core.cleaner import CleaningConfig, clean_transactions
from core.extractor import extract_csv
from core.mapper import map_columns
from core.validator import validate_transactions

D = Decimal


@pytest.fixture
def validation():
    raw = b"""Date,Description,Debit(INR),Credit(INR),Balance(INR)
2024-12-20,Salary,,24600,24600
2024-12-20,Rent,5650,,18950
2024-12-21,NEFT advance,1750,,17200
2024-12-21,Cafe,200,,17000
2024-12-21,Cafe,200,,16800
2024-12-22,Repayment,,1750,18550
2025-01-01,Book store,925,,17625
2025-01-01,Memo,0,0,17625"""
    result = validate_transactions(clean_transactions(map_columns(extract_csv(raw)), CleaningConfig(blank_separate_is_zero=True)))
    assert result.ready_for_analysis
    return result


def test_raw_totals(validation):
    a = analyze_transactions(validation)
    s = a.summary
    assert (s.total_credit, s.total_debit, s.net_cash_flow) == (D(26350), D(8725), D(17625))
    assert (s.transaction_count, s.debit_count, s.credit_count, s.zero_count) == (8,5,2,1)
    assert s.highest_debit == D(5650)
    assert s.adjusted_debit == s.total_debit


def test_confirmed_repayment(validation):
    a = analyze_transactions(validation, confirmed_repayments=[(4,7)])
    assert a.summary.total_debit == D(8725)
    assert a.summary.total_credit == D(26350)
    assert a.summary.adjusted_debit == D(6975)
    assert a.summary.adjusted_credit == D(24600)
    assert a.summary.repayment_credit == a.summary.repayment_debit == D(1750)
    assert a.summary.adjusted_net_flow == D(17625)
    assert a.transactions.loc[4, 'repayment_record'] == 7
    assert 4 not in a.major_expenses.index
    assert 4 in a.large_transactions.index


def test_threshold_inclusive_and_duplicates_preserved(validation):
    a = analyze_transactions(validation, AnalyticsConfig(threshold=D(200)))
    assert list(a.major_expenses.index) == [3,4,8,5,6]
    assert len(a.top_expenses) == 5
    assert len(a.large_transactions) == 7
    b = analyze_transactions(validation, AnalyticsConfig(threshold=D(201), top_n=1))
    assert list(b.major_expenses.index) == [3,4,8]
    assert list(b.top_expenses.index) == [3]
    assert a.summary == b.summary


def test_month_and_day_rollups(validation):
    a = analyze_transactions(validation, confirmed_repayments=[(4,7)])
    assert list(a.monthly_cash_flow.month) == ['2024-12','2025-01']
    assert list(a.monthly_cash_flow.total_debit) == [D(7800),D(925)]
    assert sum(a.daily_cash_flow.net_cash_flow) == a.summary.net_cash_flow
    assert sum(a.daily_cash_flow.adjusted_debit) == a.summary.adjusted_debit


def test_date_filter_and_cross_boundary_adjustment(validation):
    a = analyze_transactions(validation, AnalyticsConfig(start_date=date(2024,12,21), end_date=date(2024,12,21)),
                             confirmed_repayments=[(4,7)])
    assert a.summary.transaction_count == 3
    assert a.summary.total_debit == D(2150)
    assert a.summary.adjusted_debit == D(400)
    assert a.summary.total_credit == 0
    assert a.summary.adjusted_net_flow == D(-400)


def test_categories_and_overrides(validation):
    a = analyze_transactions(validation, category_overrides={3:'Rent',8:'Books'})
    amounts = a.category_spending.set_index('category').adjusted_debit.to_dict()
    assert amounts == {'Rent':D(5650),'Transfer':D(1750),'Books':D(925),'Food':D(400)}


def test_balance_observed_values(validation):
    before = validation.dataframe.copy(deep=True)
    validation.dataframe.at[5,'balance'] = None
    a = analyze_transactions(validation)
    assert 5 not in a.balance_history.index
    assert a.balance_history.balance.iloc[-1] == D(17625)
    validation.dataframe.at[5,'balance'] = before.at[5,'balance']
    pd.testing.assert_frame_equal(validation.dataframe, before)
    assert 'description' not in a.transactions and 'reference_number' not in a.transactions
    assert '24600' not in repr(a)


def test_empty_date_filter(validation):
    a = analyze_transactions(validation, AnalyticsConfig(start_date=date(2028,1,1)))
    assert a.summary.transaction_count == 0 and a.summary.total_debit == 0
    assert a.summary.highest_debit is None
    assert a.transactions.empty and a.daily_cash_flow.empty and a.category_spending.empty
    assert 'adjusted_debit' in a.major_expenses.columns


@pytest.mark.parametrize('pairs', [[(4,7),(4,7)],[(7,4)],[(4,2)],[(4,99)],[(True,7)],[(5,7)],[(4,4)]])
def test_invalid_confirmations(validation,pairs):
    with pytest.raises(ValueError):
        analyze_transactions(validation, confirmed_repayments=pairs)


@pytest.mark.parametrize('cfg',[AnalyticsConfig(threshold=-D(1)),AnalyticsConfig(threshold=200),
    AnalyticsConfig(top_n=True),AnalyticsConfig(top_n=0),AnalyticsConfig(start_date='2026-01-01'),
    AnalyticsConfig(start_date=date(2027,1,1),end_date=date(2026,1,1))])
def test_invalid_config(validation,cfg):
    with pytest.raises(ValueError): analyze_transactions(validation,cfg)


@pytest.mark.parametrize('field,value',[('debit',D(999)),('currency','USD'),('amount',D('NaN')),('transaction_type','credit'),('balance','xxx')])
def test_stale_validation(validation,field,value):
    validation.dataframe.at[3,field]=value
    with pytest.raises(ValueError): analyze_transactions(validation)


def test_invalid_source_index(validation):
    validation.dataframe.index=[float(n) for n in validation.source_records]
    with pytest.raises(ValueError): analyze_transactions(validation)


def test_restrictive_context(validation):
    with localcontext() as ctx:
        ctx.prec=2
        ctx.Emax=1
        ctx.traps[Overflow]=False
        assert analyze_transactions(validation).summary.total_credit == D(26350)


def test_no_mutation(validation):
    before=validation.dataframe.copy(deep=True)
    analyze_transactions(validation, confirmed_repayments=[(4,7)], category_overrides={3:'Rent'})
    pd.testing.assert_frame_equal(validation.dataframe,before)
