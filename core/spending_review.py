"""Exact spending shares and a paginated review of possible returned payments."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from decimal import Decimal, localcontext

from core.evidence import money_context

ZERO = Decimal(0)
PAGE_SIZE = 12


def _text(amount):
    return format(amount, "f")


def _share(part, total):
    if total <= 0:
        return None
    return _text((part * 100 / total).quantize(Decimal("0.01")))


def spending_breakdown(result, threshold, fixed_ids, funds=None, reserve=ZERO):
    """Use the date-filtered ledger, excluding only confirmed return legs."""
    with localcontext(money_context()):
        base = result.summary.adjusted_credit if funds is None else funds
        payments = [
            (row.Index, row.adjusted_debit)
            for row in result.transactions.itertuples()
            if row.adjusted_debit > 0
        ]
        personal = [(key, value) for key, value in payments if key not in fixed_ids]
        fixed = sum((v for key, v in payments if key in fixed_ids), ZERO)
        available = base - fixed - reserve
        other = result.summary.adjusted_debit - fixed

        def split(entries, budget):
            total = sum((v for _, v in entries), ZERO)
            small = [v for _, v in entries if v < threshold]
            below = sum(small, ZERO)

            def band(amount, count):
                return dict(
                    amount=_text(amount),
                    count=count,
                    ofSpending=_share(amount, total),
                    ofFunds=_share(amount, budget),
                )

            return dict(
                below=band(below, len(small)),
                above=band(total - below, len(entries) - len(small)),
                total=_text(total),
                base=_text(budget),
            )

        return dict(
            custom=None if funds is None else _text(funds),
            funds=_text(base),
            reserve=_text(reserve),
            fixed=_text(fixed),
            fixedCount=len(payments) - len(personal),
            personalBudget=_text(available),
            personalSpent=_text(other),
            remaining=_text(available - other),
            all=split(payments, base),
            personal=split(personal, available),
        )


def _sequence(record, order):
    if order == "ascending":
        return record
    if order == "descending":
        return -record
    return 0


def eligible_pair(frame, debit, credit, order):
    """Require actual opposite legs and respect a confirmed within-day order."""
    if debit not in frame.index or credit not in frame.index:
        return False
    a = frame.loc[debit]
    b = frame.loc[credit]
    return (
        a.debit > 0
        and a.debit == b.credit
        and a.currency == b.currency
        and (a.transaction_date, _sequence(debit, order))
        <= (b.transaction_date, _sequence(credit, order))
    )


def pair_page(frame, evidence, pairs, ignored, order, *, amount=None, days=None, page=0):
    """List all equal payments in date order without materializing a Cartesian product.

    The input is the dashboard's validated, single-currency statement. Each
    debit addresses a slice of the sorted credits with the same exact amount.
    Page counts include overlapping alternatives, never monetary adjustments.
    """
    used = {n for pair in pairs for n in pair}
    debits, credits = defaultdict(list), defaultdict(list)
    positions = {}
    for row in frame.itertuples():
        if row.Index in used or not row.amount:
            continue
        value = row.debit or row.credit
        if amount is not None and value != amount:
            continue
        position = (row.transaction_date.toordinal(), _sequence(row.Index, order), row.Index)
        positions[row.Index] = position
        (debits if row.debit else credits)[value].append(position)

    excluded = defaultdict(set)
    skipped = defaultdict(int)
    for d, c in ignored:
        if d in positions and c in positions:
            if days is None or positions[c][0] - positions[d][0] <= days:
                excluded[d].add(c)
                skipped[c] += 1

    spans = []
    total = 0
    for value in sorted(debits.keys() & credits.keys(), reverse=True):
        incoming = credits[value]
        outgoing = debits[value]
        incoming.sort()
        outgoing.sort()
        group = []
        for dt, seq, d in outgoing:
            lo = bisect_left(incoming, (dt, seq))
            hi = len(incoming) if days is None else bisect_left(incoming, (dt + days + 1,))
            count = hi - lo - len(excluded.get(d, ()))
            if count > 0:
                group.append((incoming[lo][0] - dt, dt, d, lo, hi, count, value))
                total += count
        spans.extend(sorted(group))

    page = min(max(0, page), max(0, (total - 1) // PAGE_SIZE))
    offset = page * PAGE_SIZE
    hints = {(x.debit_record, x.credit_record): x.evidence for x in evidence}
    entries = []
    for _, dt, d, lo, hi, count, value in spans:
        if offset >= count:
            offset -= count
            continue
        incoming, outgoing = credits[value], debits[value]
        start = lo
        if d not in excluded:
            start += offset
            offset = 0
        for idx in range(start, hi):
            end, seq, c = incoming[idx]
            if c in excluded.get(d, ()):
                continue
            if offset:
                offset -= 1
                continue
            # With unknown source order, all same-day options remain visible.
            last = bisect_right(outgoing, (end, seq, float("inf")))
            first = 0 if days is None else bisect_left(outgoing, (end - days,))
            entries.append(
                dict(
                    d=d,
                    c=c,
                    days=end - dt,
                    evidence=hints.get((d, c), "amount_only"),
                    ambiguous=count > 1 or last - first - skipped[c] > 1,
                )
            )
            if len(entries) == PAGE_SIZE:
                break
        if len(entries) == PAGE_SIZE:
            break
    return dict(
        candidates=entries,
        pairTotal=total,
        pairPage=page,
        pairSize=PAGE_SIZE,
        pairDays=days,
        pairAmount="" if amount is None else _text(amount),
        ignoredCount=len(ignored),
    )
