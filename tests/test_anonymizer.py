import pytest
from core.anonymizer import anonymize_transactions
from core.mapper import STANDARD_FIELDS
import pandas as pd

@pytest.fixture
def frame():
    df = pd.DataFrame([{k:None for k in STANDARD_FIELDS}]*2)
    df['description'] = 'Private name'
    df['reference_number'] = 'Private name'
    df['extra'] = 'secret'
    df.attrs['secret'] = 'private'
    return df

def test_redaction(frame):
    result = anonymize_transactions(frame)
    assert list(result.description)==['[REDACTED]']*2
    assert list(result.reference_number)==['[REDACTED]']*2
    assert 'extra' not in result and not result.attrs
    assert frame.description.iloc[0]=='Private name'

def test_tokens(frame):
    a = anonymize_transactions(frame,key=b'a'*32,pseudonymize=True)
    b = anonymize_transactions(frame,key=b'a'*32,pseudonymize=True)
    assert a.equals(b)
    assert a.description.iloc[0]==a.description.iloc[1]
    assert a.description.iloc[0]!=a.reference_number.iloc[0]
    assert a.description.iloc[0]!=anonymize_transactions(frame,key=b'b'*32,pseudonymize=True).description.iloc[0]

def test_bad_key(frame):
    with pytest.raises(ValueError): anonymize_transactions(frame,key=b'short')
