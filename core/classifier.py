"""Deterministic, configurable description-based categorization."""
from dataclasses import dataclass, field
from core.evidence import unsuccessful
import re
import pandas as pd

@dataclass(frozen=True)
class CategoryRule:
    category: str = field(repr=False)
    keywords: tuple[str, ...] = field(repr=False)
    direction: str | None = None

DEFAULT_RULES = (
    CategoryRule('Refund', ('refund', 'reversal'), 'credit'),
    CategoryRule('Salary', ('salary', 'payroll'), 'credit'),
    CategoryRule('Bank fees', ('bank charge', 'bank charges', 'bank fee', 'bank fees', 'service charge', 'service charges'), 'debit'),
    CategoryRule('Food', ('restaurant', 'swiggy', 'zomato', 'cafe'), 'debit'),
    CategoryRule('Transport', ('uber', 'ola', 'metro', 'fuel'), 'debit'),
    CategoryRule('Groceries', ('grocery', 'supermarket'), 'debit'),
    CategoryRule('Utilities', ('electricity', 'water bill', 'recharge'), 'debit'),
    CategoryRule('Shopping', ('amazon', 'flipkart'), 'debit'),
    CategoryRule('Transfer', ('upi', 'neft', 'imps', 'rtgs')),
)


def classify_transactions(dataframe: pd.DataFrame, rules=DEFAULT_RULES) -> pd.DataFrame:
    """First matching rule wins; direction and whole-word phrases are respected."""
    if not isinstance(dataframe, pd.DataFrame) or not dataframe.columns.is_unique or not {'description','transaction_type'}.issubset(dataframe.columns):
        raise ValueError('Invalid transaction schema.')
    if not isinstance(rules, (list, tuple)):
        raise ValueError("Ordered category rules required.")
    compiled = []
    for rule in rules:
        if not isinstance(rule, CategoryRule) or not isinstance(rule.category,str) or not rule.category.strip() or (rule.direction is not None and (type(rule.direction) is not str or rule.direction not in ('credit','debit','zero'))) or not isinstance(rule.keywords,tuple) or not rule.keywords or any(not isinstance(k,str) or not k.strip() for k in rule.keywords):
            raise ValueError('Invalid category rule.')
        compiled.append((rule, re.compile('|'.join(r'(?<!\w)'+re.escape(k.strip())+r'(?!\w)' for k in rule.keywords), re.IGNORECASE)))
    result = dataframe.copy(deep=True)
    categories = []
    for description, direction in zip(result.description, result.transaction_type):
        category = 'Uncategorized'
        if isinstance(description,str) and isinstance(direction,str) and direction in ('credit', 'debit', 'zero'):
            for rule, pattern in compiled:
                if rule.category.casefold() == "refund" and unsuccessful(description):
                    continue
                if (rule.direction is None or rule.direction == direction) and pattern.search(description):
                    category = rule.category
                    break
        categories.append(category)
    result['category'] = categories
    return result
