"""Fictional bank records for the import review flow."""

import base64
import json

import pytest

from statement_ui.session import Desk

HEADER = (
    "Transaction Date,Value Date,Description/Narration,Cheque/Reference No.,"
    "Debit(INR),Credit(INR),Balance(INR)"
)
START = "01/12/2026,01/12/2026,Private deposit,R1,,1000,1000"
END = "15/12/2026,15/12/2026,Private purchase,R2,1,,999"
TOTAL = ",,Example total,DoNotDisplay,74,1000,926"
FOOTER = "End,End,Closing note,,,,End"
SETTINGS = {"order": "DMY", "currency": "INR", "blanks": "zero", "number": "indian"}
IDS = [77, 79, 80]


def statement(*records):
    return "\r\n".join((HEADER, *records)).encode("utf-8-sig")


def example():
    payments = [
        f"15/12/2026,15/12/2026,Private purchase,R{n + 1},1,,{1000 - n}" for n in range(1, 75)
    ]
    return statement(START, *payments, TOTAL, "", "---,---,Bank message,,,,-", FOOTER)


def change(desk, **changes):
    return desk.change({"kind": "settings", "settings": desk.settings, **changes})[0]


def review():
    return change(Desk(example(), SETTINGS), preview=True)


def test_original_record_numbers_and_private_by_default():
    d = Desk(example(), SETTINGS)
    assert d.info["count"] == 78 and d.info["header"] == 1 and d.info["rejected"] == 0
    assert d.info["needs"] == ["footer"] and d.info["pending"] == IDS
    assert not d.info["excluded"] and not d.view()["ready"]
    assert "Example total" not in json.dumps(d.view())
    assert "Closing note" not in json.dumps(d.view())
    issues = {i["code"]: i["records"] for i in d.info["issues"]}
    assert issues["missing_transaction_date"] == IDS
    assert issues["invalid_separate_direction"] == [77]
    assert issues["missing_amount"] == [79, 80]


def test_preview_only_shows_flagged_records_without_references():
    d = review()
    shown = json.dumps(d.view())
    assert "Example total" in shown and "Closing note" in shown
    assert "Private" not in shown and "DoNotDisplay" not in shown
    assert [i["record"] for i in d.info["preview"]] == IDS
    assert not d.view()["ready"]
    assert "Closing note" not in json.dumps(change(d).view())


def test_reviewed_exclusions_revalidate_original_ids_and_export():
    d = change(review(), excluded=IDS, settings={**SETTINGS, "balance": "ascending"})
    assert d.valid.balance_pairs_checked == 74
    assert d.valid.source_records == list(range(2, 77))
    assert d.view()["ready"] and d.raw == example()
    assert d.view()["summary"]["net_cash_flow"] == "926"
    assert "Example total" not in json.dumps(d.view())
    assert d.info["excluded"] == IDS and not d.info["pending"]
    _, download = d.change({"kind": "export", "format": "csv"})
    data = base64.b64decode(download["download"]).decode("utf-8-sig")
    assert len(data.splitlines()) == 76 and "note" not in data
    restored = change(d, excluded=[])
    assert restored.info["pending"] == IDS and not restored.view()["ready"]


def test_partial_selection_does_not_unlock_dashboard():
    d = change(review(), excluded=[79, 80])
    assert not d.view()["ready"]
    assert d.info["pending"] == [77] and d.info["excluded"] == [79, 80]
    assert "preview" not in d.info
    assert change(change(d, preview=True), excluded=IDS).view()["ready"]


def test_unreviewed_and_invalid_selections_rejected():
    with pytest.raises(ValueError):
        change(Desk(example(), SETTINGS), excluded=IDS)
    d = review()
    for ids in ([2], [77, 78], [77.0], ["77"], True):
        with pytest.raises(ValueError):
            change(d, excluded=ids)
    assert d.info["excluded"] == []


def test_column_change_and_new_upload_clear_exclusions():
    d = change(review(), excluded=IDS)
    updated = change(d, settings={**SETTINGS, "header": "1"})
    assert updated.info["excluded"] == [] and not updated.view()["ready"]
    uploaded, _ = d.change({"kind": "upload", "file": base64.b64encode(example()).decode()})
    assert uploaded.info["excluded"] == [] and "preview" not in uploaded.info
    assert not uploaded.view()["ready"]


@pytest.mark.parametrize(
    "bad",
    [
        ",,Undated payment,R3,20,,979",
        ",,Undated reversal,R3,-20,,1019",
        "31/02/2026,,Bad date,R3,,,",
        ",15/12/2026,Dated entry,R3,,,",
        "15-Dec-26,,Needs century,R3,,,",
        ",,Unparsed amount,R3,unknown,,",
    ],
)
def test_ordinary_errors_always_require_correction(bad):
    d = Desk(statement(START, END, bad), SETTINGS)
    assert not d.info["pending"] and not d.view()["ready"]


def test_error_between_transactions_is_never_excluded():
    d = Desk(statement(START, TOTAL, END, FOOTER), SETTINGS)
    assert "dates" in d.info["needs"] and d.info["pending"] == [5]
    d = change(change(d, preview=True), excluded=[5])
    assert "dates" in d.info["needs"] and not d.view()["ready"]
    assert any(i["records"] == [3] for i in d.info["issues"])


def test_no_dated_transactions_or_long_tail():
    for raw in (statement(TOTAL, FOOTER), statement(START, *([FOOTER] * 11))):
        d = Desk(raw, SETTINGS)
        assert not d.info["pending"] and not d.view()["ready"]


def test_extraction_rejections_still_block():
    d = Desk(statement(START, END, "short,row", FOOTER), SETTINGS)
    assert d.info["needs"] == ["rejected"] and "preview" not in d.info
    assert not d.view()["ready"]


def test_balance_mismatch_cannot_be_bypassed():
    d = Desk(
        statement(START, END.replace("999", "998"), FOOTER), {**SETTINGS, "balance": "ascending"}
    )
    d = change(change(d, preview=True), excluded=[4])
    assert not d.view()["ready"]
    assert "balance_mismatch" in {i["code"] for i in d.info["issues"]}
