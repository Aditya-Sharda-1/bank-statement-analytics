"""Session-scoped dashboard model. No global cache, disk writes or external APIs."""

from base64 import b64decode, b64encode
from datetime import date
from decimal import Decimal, localcontext
from secrets import token_hex

from core.analytics import analyze_transactions, AnalyticsConfig
from core.dashboard import parse_threshold
from core.evidence import money_context
from core.exporter import export_csv, export_excel
from core.mapper import CURRENCY_CODES, STANDARD_FIELDS
from core.matcher import find_repayment_candidates
from core.spending_review import eligible_pair, pair_page, spending_breakdown
from .imports import import_file
from .sample import sample


def decimal_text(x):
    return None if x is None else format(x, "f")


class Desk:
    def __init__(self, raw=None, settings=None, *, preview=False, excluded=()):
        self.demo = raw is None
        self.categories = {}
        if self.demo:
            raw, self.categories = sample()
            settings = {"balance": "ascending"}
        self.raw = raw
        self.settings = settings or {}
        self.token = token_hex(10)
        self.pairs = []
        self.ignored = set()
        self.pair_filters = {}
        self.fixed = set()
        self.budgets = {}
        self.reveal = False
        self.valid, self.info = import_file(raw, self.settings, preview=preview, excluded=excluded)
        self.candidates = []
        self.match_warning = False
        if self.valid is None:
            return
        dates = list(self.valid.dataframe.transaction_date)
        self.first, self.last = min(dates), max(dates)
        self.filters = AnalyticsConfig(Decimal(200), 10, self.first, self.last)
        try:
            self.candidates = find_repayment_candidates(self.valid)
        except ValueError:
            self.match_warning = True
        self.recompute()

    def recompute(self):
        self.result = analyze_transactions(
            self.valid,
            self.filters,
            confirmed_repayments=self.pairs,
            category_overrides=self.categories,
        )

    @property
    def period(self):
        return self.filters.start_date, self.filters.end_date

    def change(self, event):
        action = event["kind"]
        if action == "demo":
            return Desk(), {}
        if action == "upload":
            if len(event["file"]) > 14_000_000:
                raise ValueError
            raw = b64decode(event["file"], validate=True)
            if len(raw) > 10 * 1024 * 1024:
                raise ValueError
            return Desk(raw), {}
        if action == "settings":
            if self.demo:
                raise ValueError
            settings = event["settings"]
            previous = self.info.get("excluded", [])
            reviewed = {item["record"] for item in self.info.get("preview", [])}
            excluded = event.get("excluded", previous)
            if not isinstance(excluded, list) or any(
                type(n) is not int or (n not in previous and n not in reviewed) for n in excluded
            ):
                raise ValueError
            # Changing which fields the preview refers to requires a fresh review.
            changed = any(
                (settings.get(k) or None) != (self.settings.get(k) or None)
                for k in ("mapping", "header", "delimiter")
            )
            updated = Desk(
                self.raw,
                settings,
                preview=event.get("preview") is True,
                excluded=[] if changed else excluded,
            )
            if changed and excluded:
                updated.info["notes"].append("Columns changed. Previous exclusions were cleared.")
            return updated, {}
        if not self.valid:
            raise ValueError
        if action == "export":
            excel = event["format"] == "xlsx"
            transactions = self.result.transactions
            if self.settings.get("balance") == "descending":
                # The validator confirmed newest-first source order. Reverse
                # by CSV record number so same-day balances stay chronological.
                transactions = transactions.sort_index(ascending=False)
            content = (export_excel if excel else export_csv)(
                transactions, self.result.summary.currency
            )
            return self, dict(
                download=b64encode(content).decode(), extension="xlsx" if excel else "csv"
            )
        if action == "reveal":
            self.reveal = not self.reveal
            return self, {}
        if action == "budget":
            raw = event["funds"].strip()
            funds = parse_threshold(raw) if raw else None
            reserve = parse_threshold(event["reserve"].strip() or "0")
            self.budgets = {**self.budgets, self.period: (funds, reserve)}
            return self, {}
        if action == "fixed-payments":
            selected = event["records"]
            eligible = {
                r.Index for r in self.result.transactions.itertuples() if r.adjusted_debit > 0
            }
            if not isinstance(selected, list) or any(
                type(n) is not int or n not in eligible for n in selected
            ):
                raise ValueError
            self.fixed = self.fixed.difference(eligible).union(selected)
            return self, {}
        if action == "pair-filter":
            value = event.get("amount", "").strip()
            amount = parse_threshold(value) if value else None
            days = event.get("days", "")
            if days not in ("", "0", "1", "7", "30") or amount == 0:
                raise ValueError
            self.pair_filters = dict(
                amount=amount, days=int(days) if days else None, page=int(event.get("page", 0))
            )
            return self, {}
        if action == "restore-ignored":
            self.ignored = set()
            return self, {}
        if action == "filters":
            start, end = date.fromisoformat(event["start"]), date.fromisoformat(event["end"])
            if not self.first <= start <= end <= self.last or not 1 <= int(event["top"]) <= 100:
                raise ValueError
            self.filters = AnalyticsConfig(
                parse_threshold(event["min"]), int(event["top"]), start, end
            )
        elif action in ("confirm", "undo", "dismiss"):
            pair = (int(event["debit"]), int(event["credit"]))
            if action == "undo":
                self.pairs = [p for p in self.pairs if p != pair]
            else:
                if not eligible_pair(
                    self.valid.dataframe, *pair, self.settings.get("balance")
                ) or any(d == pair[0] or c == pair[1] for d, c in self.pairs):
                    raise ValueError
                if action == "dismiss":
                    self.ignored = self.ignored | {pair}
                    return self, {}
                self.ignored = self.ignored - {pair}
                self.pairs = [*self.pairs, pair]
        elif action == "category":
            rid, label = int(event["record"]), event["label"].strip()
            if len(label) > 60 or rid not in self.valid.source_records:
                raise ValueError
            if "fixed" in event:
                if type(event["fixed"]) is not bool or self.valid.dataframe.at[rid, "debit"] <= 0:
                    raise ValueError
                self.fixed = self.fixed | {rid} if event["fixed"] else self.fixed - {rid}
            self.categories = self.categories.copy()
            if label:
                self.categories[rid] = label
            else:
                self.categories.pop(rid, None)
        else:
            raise ValueError
        self.recompute()
        return self, {}

    def view(self):
        data = dict(
            demo=self.demo,
            token=self.token,
            info=self.info,
            fields=STANDARD_FIELDS,
            currencies=sorted(CURRENCY_CODES),
            ready=self.valid is not None,
        )
        if not self.valid:
            return data
        r, f = self.result, self.filters
        s = r.summary
        summary = {k: decimal_text(v) if isinstance(v, Decimal) else v for k, v in vars(s).items()}
        major = set(r.major_expenses.index)
        large = set(r.large_transactions.index)
        rows = []
        df = self.valid.dataframe
        names = df.description.to_dict() if self.demo or self.reveal else {}
        for row in r.transactions.itertuples():
            rows.append(
                dict(
                    id=row.Index,
                    date=row.transaction_date.isoformat(),
                    amount=decimal_text(row.amount),
                    balance=decimal_text(row.balance),
                    category=row.category,
                    name=names.get(row.Index) or "",
                    pair=row.repayment_record,
                    fixed=row.Index in self.fixed and row.adjusted_debit > 0,
                    large=row.Index in large,
                    major=row.Index in major,
                )
            )
        options = [
            dict(
                id=x.Index,
                amount=decimal_text(x.amount),
                date=x.transaction_date.isoformat(),
                name=names.get(x.Index) or "",
            )
            for x in df.itertuples()
            if x.amount
        ]
        matches = pair_page(
            df,
            self.candidates,
            self.pairs,
            self.ignored,
            self.settings.get("balance"),
            **self.pair_filters,
        )
        funds, reserve = self.budgets.get(self.period, (None, Decimal(0)))
        cats = [
            [x.category, decimal_text(x.adjusted_debit)]
            for x in r.category_spending.itertuples()
            if x.adjusted_debit > 0
        ]
        # A balance is a statement observation. Never infer it by adding flows.
        bal = [x for x in rows if x["balance"] is not None]
        order = self.settings.get("balance", "")
        if order == "descending":
            bal.sort(key=lambda x: (x["date"], -x["id"]))
        last_known = None
        if rows and bal and rows[-1]["date"] == bal[-1]["date"]:
            same = [x for x in rows if x["date"] == rows[-1]["date"]]
            if len(same) == 1 or order:
                last_known = (same[0] if order == "descending" else same[-1])["balance"]
        with localcontext(money_context()):
            other = decimal_text(sum((Decimal(v) for _, v in cats[5:]), Decimal(0)))

        def flows(table):
            return [
                [str(row[0]), decimal_text(row[3]), decimal_text(row[2])]
                for row in table.itertuples(index=False)
            ]

        def figures(table):
            return [
                [str(row[0]), int(row[1]), *[decimal_text(x) for x in row[2:]]]
                for row in table.itertuples(index=False)
            ]

        data.update(
            figures=dict(daily=figures(r.daily_cash_flow), monthly=figures(r.monthly_cash_flow)),
            summary=summary,
            rows=rows,
            top=[int(n) for n in r.top_expenses.index],
            balances=[[x["date"], x["balance"]] for x in bal],
            latest=last_known,
            daily=flows(r.daily_cash_flow),
            monthly=flows(r.monthly_cash_flow),
            cats=cats,
            other=other,
            reveal=self.reveal,
            options=options,
            **matches,
            spending=spending_breakdown(r, f.threshold, self.fixed, funds, reserve),
            matchWarning=self.match_warning,
            pairs=self.pairs,
            first=str(self.first),
            last=str(self.last),
            start=str(f.start_date),
            end=str(f.end_date),
            min=decimal_text(f.threshold),
            limit=f.top_n,
        )
        return data
