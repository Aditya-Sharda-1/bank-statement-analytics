import pandas as pd
import pytest
from core.classifier import classify_transactions, CategoryRule

@pytest.mark.parametrize('description,direction,expected',[('UPI ZOMATO','debit','Food'),('salary','credit','Salary'),('salary','debit','Uncategorized'),('solar','debit','Uncategorized'),('refund','credit','Refund'),(None,'credit','Uncategorized')])
def test_defaults(description,direction,expected):
    df=pd.DataFrame({'description':[description],'transaction_type':[direction]},index=[9])
    result=classify_transactions(df)
    assert result.category.loc[9]==expected
    assert 'category' not in df

def test_priority():
    df=pd.DataFrame({'description':['abc'],'transaction_type':['debit']})
    assert classify_transactions(df,(CategoryRule('First',('abc',)),CategoryRule('Second',('abc',)))).category.iloc[0]=='First'

def test_invalid_rule():
    df=pd.DataFrame({'description':['abc'],'transaction_type':['debit']})
    with pytest.raises(ValueError): classify_transactions(df,(CategoryRule('Bad',('',)),))
