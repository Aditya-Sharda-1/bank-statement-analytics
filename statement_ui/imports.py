"""Import assistance. Normalize a copy, then run the existing financial checks."""

import re
from collections import Counter
from dataclasses import replace
from datetime import date

from core.cleaner import CleaningConfig, clean_transactions
from core.extractor import extract_csv, ExtractionError
from core.mapper import map_columns, MappingError
from core.validator import ValidationConfig, validate_transactions

MONTHS = {
    name: n
    for n, name in enumerate(
        "january february march april may june july august september october november december".split(),
        1,
    )
}
MONTHS.update({m[:3]: n for m, n in list(MONTHS.items())})
MONTHS["sept"] = 9
SHORT = re.compile(r"(\d{1,2})[-./ ]+([a-zA-Z]+|\d{1,2})[-./ ]+(\d{2}|\d{4})")
YEARMONTH = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
TIME = re.compile(r"[ T](?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?$")


def normalize_dates(frame, settings, report):
    """Require explicit confirmation of ambiguous numeric dates and short years."""
    evidence = set()
    century = settings.get("century", "")
    needs_century = False
    ambiguous = False
    for column in ("transaction_date", "value_date"):
        if column not in frame:
            continue
        parsed = []
        for raw in frame[column]:
            value = TIME.sub("", raw.strip()) if isinstance(raw, str) else ""
            iso = YEARMONTH.fullmatch(value)
            fields = SHORT.fullmatch(value)
            if iso:
                try:
                    value = date(*map(int, iso.groups())).isoformat()
                except ValueError:
                    pass
            elif fields:
                first, middle, year = fields.groups()
                if len(year) == 2:
                    if century not in ("19", "20"):
                        needs_century = True
                    else:
                        year = century + year
                if middle.isdecimal():
                    a, b = int(first), int(middle)
                    if 0 < a <= 12 and 0 < b <= 12 and a != b:
                        ambiguous = True
                    if a > 12 and 0 < b <= 12:
                        evidence.add("DMY")
                    if b > 12 and 0 < a <= 12:
                        evidence.add("MDY")
                    value = f"{first}/{middle}/{year}"
                elif middle.lower() in MONTHS and len(year) == 4:
                    try:
                        value = date(int(year), MONTHS[middle.lower()], int(first)).isoformat()
                    except ValueError:
                        pass
            parsed.append(value)
        frame[column] = parsed
    if needs_century:
        report["needs"].append("century")
    order = settings.get("order") or None
    if not order and len(evidence) == 1:
        order = next(iter(evidence))
        report["notes"].append(
            "Numeric dates follow " + ("day/month/year." if order == "DMY" else "month/day/year.")
        )
    if (len(evidence) > 1 or ambiguous) and not order:
        report["needs"].append("order")
    return order


def _possible_footers(mapped, checked):
    """Offer only a short, uninterrupted tail of undated, unusable payments."""
    errors = {}
    for issue in checked.issues:
        if issue.severity == "error":
            errors.setdefault(issue.source_record, set()).add(issue.code)
    tail = []
    for record in reversed(mapped.source_records):
        codes = errors.get(record, set())
        if "missing_transaction_date" not in codes:
            break
        row = mapped.dataframe.loc[record]
        # Never suggest treating a date-format problem as a footer.
        dates = [TIME.sub("", row.get(k, "").strip()) for k in ("transaction_date", "value_date")]
        if any(SHORT.fullmatch(v) or YEARMONTH.fullmatch(v) or v.isdecimal() for v in dates):
            break
        if "missing_amount" in codes:
            if any(row.get(k, "").strip() for k in ("amount", "debit", "credit")):
                break
        elif "invalid_separate_direction" in codes:
            # Both sides filled is common for the totals line. A single payment
            # or reversal with no date needs correction in the source instead.
            if not all(row.get(k, "").strip() for k in ("debit", "credit")):
                break
        else:
            break
        tail.append(record)
        if len(tail) > 10:
            return []
    if not tail or not any(type(v) is date for v in checked.dataframe.transaction_date):
        return []
    return tail[::-1]


def _preview(frame, records):
    """Send only requested fields from the flagged records, never references."""
    fields = (
        "transaction_date",
        "value_date",
        "description",
        "debit",
        "credit",
        "amount",
        "balance",
    )
    result = []
    for record in records:
        cells = {}
        for key in fields:
            if key in frame:
                value = frame.at[record, key].strip()
                if value:
                    cells[key] = value if len(value) <= 180 else value[:180] + "…"
        result.append(dict(record=record, cells=cells))
    return result


def import_file(raw, settings, *, preview=False, excluded=()):
    info = dict(needs=[], notes=[], columns=[], issues=[], mapped={}, settings=settings)
    try:
        header = int(settings["header"]) - 1 if settings.get("header") else None
        ex = extract_csv(raw, header_row=header, delimiter=settings.get("delimiter") or None)
    except (ExtractionError, ValueError):
        info["needs"].append("structure")
        return None, info
    info.update(
        columns=list(ex.dataframe.columns),
        count=len(ex.source_records),
        rejected=len(ex.rejected_records),
        encoding=ex.encoding,
        header=ex.header_row + 1,
    )
    if ex.has_data_loss:
        info["needs"].append("rejected")
        info["badRows"] = [int(row[0]) for row in ex.rejected_records[:10]]
        return None, info
    if not ex.source_records:
        info["needs"].append("empty")
        return None, info
    try:
        mapped = map_columns(ex, settings.get("mapping", {}))
    except MappingError:
        info["needs"].append("mapping")
        return None, info
    info.update(mapped=mapped.mapping, layout=mapped.amount_format)
    checked = _validate_rows(mapped, settings, info)
    candidates = _possible_footers(mapped, checked)
    if any(type(n) is not int or n not in candidates for n in excluded):
        # Recheck against the current mapping and file, even for previously
        # confirmed records. An obsolete selection cannot remove any data.
        info["notes"].append("Import settings changed. Previous exclusions were cleared.")
        excluded = ()
    removed = [n for n in candidates if n in excluded]
    pending = [n for n in candidates if n not in removed]
    if removed:
        keep = [n for n in mapped.source_records if n not in removed]
        retained = replace(
            mapped,
            dataframe=mapped.dataframe.loc[keep].copy(),
            unmapped_dataframe=mapped.unmapped_dataframe.loc[keep].copy(),
            source_records=keep,
        )
        info.update(needs=[], notes=[])
        info["notes"].append(
            f"Kept {len(keep)} of {info['count']} records. Excluded by you: "
            + ", ".join(map(str, removed))
            + "."
        )
        checked = _validate_rows(retained, settings, info)
    info.update(excluded=removed, pending=pending)
    if pending and preview:
        info["preview"] = _preview(mapped.dataframe, pending)
    _report(checked, mapped.amount_format, info)
    return (None if info["needs"] else checked), info


def _validate_rows(mapped, settings, info):
    frame = mapped.dataframe.copy(deep=True)
    order = normalize_dates(frame, settings, info)
    blanks = settings.get("blanks", "")
    if not blanks and {"debit", "credit"} <= set(frame.columns):
        sides = [(bool(d.strip()), bool(c.strip())) for d, c in zip(frame.debit, frame.credit)]
        # Infer only when both debit and credit patterns are represented.
        if all(d or c for d, c in sides) and (True, False) in sides and (False, True) in sides:
            blanks = "zero"
            info["notes"].append("Blank opposite-side amounts were treated as zero.")
    number = settings.get("number") or "western"
    if not settings.get("number") and any(
        re.search(r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.|$)", str(x))
        for k in ("debit", "credit", "balance", "amount")
        if k in frame
        for x in frame[k]
    ):
        number = "indian"
        info["notes"].append("Indian digit grouping detected.")
    config = CleaningConfig(
        date_order=order,
        number_format=number,
        currency=settings.get("currency") or None,
        amount_direction=settings.get("sign") or None,
        combined_direction_confirmed=settings.get("direction") == "yes",
        blank_separate_is_zero=blanks == "zero",
    )
    cleaned = clean_transactions(replace(mapped, dataframe=frame), config)
    return validate_transactions(
        cleaned, ValidationConfig(balance_order=settings.get("balance") or None)
    )


def _report(checked, amount_format, info):
    counts = Counter((i.code, i.field, i.severity) for i in checked.issues)
    if info["settings"].get("balance"):
        possible = max(0, len(checked.source_records) - 1)
        compared = checked.balance_pairs_checked
        mismatches = counts["balance_mismatch", "balance", "error"]
        info["notes"].append(
            f"Checked {compared} of {possible} consecutive balance changes. "
            f"{compared - mismatches} matched."
            if compared
            else "No consecutive balances could be checked."
        )
    examples = {}
    for issue in checked.issues:
        ids = examples.setdefault((issue.code, issue.field, issue.severity), [])
        if issue.source_record and len(ids) < 4:
            ids.append(issue.source_record)
    for (code, field, severity), count in counts.items():
        info["issues"].append(
            dict(
                code=code,
                field=field,
                count=count,
                severity=severity,
                records=examples[code, field, severity],
            )
        )
    # Still list every issue in the report. Only show a general date/number
    # prompt if a record outside the review panel has that problem too.
    if info["pending"]:
        info["needs"].append("footer")
    errors = {
        i.code
        for i in checked.issues
        if i.severity == "error" and i.source_record not in info["pending"]
    }
    for codes, need in [
        ({"ambiguous_date"}, "order"),
        ({"invalid_date", "missing_transaction_date", "invalid_transaction_date"}, "dates"),
        (
            {
                "currency_unknown",
                "header_currency_unresolved",
                "unsupported_currency",
                "unresolved_currency",
            },
            "currency",
        ),
        ({"missing_amount_side"}, "blanks"),
        ({"unresolved_direction"}, "direction" if amount_format == "combined" else "sign"),
        ({"invalid_amount"}, "number"),
    ]:
        if need == "dates" and ("century" in info["needs"] or "order" in info["needs"]):
            continue
        if codes & errors and need not in info["needs"]:
            info["needs"].append(need)
    if not checked.ready_for_analysis and (
        not info["needs"] or (errors and info["needs"] == ["footer"])
    ):
        info["needs"].append("check")
