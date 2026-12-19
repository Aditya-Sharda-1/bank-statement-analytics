# Statement Analytics dashboard

Run `python -m streamlit run app.py` from the repository root in the existing
environment. The redesign was tested on Streamlit 1.68.0 and pandas 3.1.2.
The interface uses a local Streamlit component, with its own JavaScript, CSS
and Inter font in `statement_ui/`. No frontend build or external API is required.
Keep the loopback configuration in `.streamlit/config.toml`. Use synthetic
data if you deploy a public demo.

## Getting started

The default view uses a fictional May statement. Choose **Upload CSV** to
replace it with a local bank file up to 10 MB. Use **Clear statement** to
remove the active statement and return to the demo. Processing runs on the
computer hosting Streamlit. Avoid putting real records or exports in Git.

- **Overview** shows original credits, debits, net cash flow and the last
  balance when it can be determined. If unavailable, the fourth tile shows
  the largest debit. The balance chart plots available observations in
  sequence, with equal spacing per record. For dates with multiple transactions,
  verify source order under CSV settings before treating a balance as final.
  Switch to **Cash flow** for daily or monthly totals and **View figures**
  for full values. Charts use display approximations. Python calculates the
  totals using Decimal.
- **Filters** changes the date range, minimum amount (200 by default), and
  expense list length. The threshold also splits spending by amount. It
  never changes bank totals. The top expense count only limits the ranked list.
- **Transactions** supports search, sorting and category filters. Click any
  row to edit its category. Personal descriptions start hidden and can be
  revealed locally. Custom labels are visible in the app.
- **Review** lets you confirm or undo repayment suggestions or choose a
  matching debit and credit manually. Adjusted figures exclude the confirmed
  legs on their respective dates. Gross bank figures stay intact. Suggestions
  and category labels are estimates. Confirm only known repayments.
- **Export** downloads CSV or Excel for the selected date range, regardless of
  search text, threshold, category or repayment edits. Files include original
  transaction date, debit, credit and balance only. Excel stores exact numbers
  as text. Amounts and dates remain sensitive.

## Spending by amount

The two rows include every positive debit in the selected period after
confirmed repayment adjustments. The first row includes payments below the
threshold, the second includes the threshold itself and larger payments.
Select either row to see its transactions.

- **Of funds** divides the row total by adjusted credits in the period, or
  by the amount you enter under **Set funds**. The custom amount replaces
  adjusted credits. It models a budget and cannot trace the source of each
  particular payment.
- **Of spending** divides the row total by total adjusted spending for
  the displayed group. The two percentages sum to about 100% after rounding
  when spending is positive.
- **Personal only** excludes marked fixed payments from both rows. **Of
  budget** uses the personal budget as its denominator.
- A dash means the denominator is zero or negative. A share of funds can
  exceed 100% if spending exceeds the amount available.

## Personal budget

1. Choose the date range first. In **Set funds**, enter starting funds
   before any expenses, using plain digits such as 20000. Leave it blank
   to use adjusted credits. Set aside only bills that remain unpaid.
2. Select **Mark fixed payments** to choose rent and bills already paid.
   You can also mark a payment as fixed from its transaction details.
   If a bill has now been paid, remove it from unpaid bills before marking it.
3. **Available for personal use** is starting funds less fixed payments
   and unpaid bills. **Left to spend** is that amount less all other
   adjusted payments. A negative result appears as **Over budget**.
   Marking a paid expense as fixed reclassifies it and never deducts it twice.

The budget is a planning calculation. The bank balance is a separate
observation. Starting funds and reserves apply to the exact selected dates.
Fixed flags follow their transactions across date filters. Reloading,
replacing the file or applying import settings clears these choices.

## Reviewing repayments

**Possible pairs** lists each unconfirmed payment alongside eligible credits
of exactly the same amount, across the full statement. A return can arrive
on the same date or later. If the statement order is confirmed, the app
checks the order of same-day transactions. Otherwise check it yourself.
Use **Exact amount** and **Time between payments** to narrow the results.
All date limits are inclusive. The list shows 12 options per page.
The count includes overlapping alternatives.

The original matcher supplies shared-reference and return-wording hints
within its 30-day window. An amount-only option has no such hint. An equal
amount alone cannot establish repayment. Choose **Show descriptions** locally
to check both sides. **Dismiss** hides one combination and **Restore dismissed**
brings them back. Neither changes any totals.

**Confirm pair** removes both records from other options. Only adjusted
figures change, with each side applied on its own transaction date. **Undo**
reverses confirmation. Split payments and cross-file matches require separate
review. Exports always retain the original transactions for the selected dates.

## Import behavior

The interface tries to resolve headers, dates, number formats and currency
using the existing processing pipeline. It also recognizes day-first English
month names, dotted numeric dates, and simple 24-hour timestamps. It asks you
to confirm two-digit years and unresolved date order. A consistent numeric
date with a day above 12 can establish the order for the file. Blank amounts
are treated as zero automatically when both opposite-side patterns exist
and no row has two empty sides. See the import report for these assumptions.

Open **CSV settings** for manual column mapping, a one-based header record,
currency, numeric formatting, blank handling and balance reconciliation.
Errors block analysis and are summarized by type. Correct rejected rows in
the source file before trying again. The app expects one currency per file.
Changing import settings, replacing the file or reloading clears session
edits. Save any required output first.

### Reviewing bank totals and notes

The rejected count covers CSV structure. A row with the right number of
columns can still fail the date or payment checks. Record numbers refer to
CSV records, including the header and any blank records counted by the reader.

If **Review the last records** appears, choose **Show rows locally**. This
shows selected fields from the flagged records and can reveal private text.
Compare with the source if a preview is truncated. Tick only rows you can
identify as totals or bank notes, then choose **Check statement**. For a
genuine payment, correct a copy of the CSV and import it again. The app
never edits the original file.

The panel looks for up to ten consecutive records at the end of the file
with no usable date and either empty amounts or conflicting debit and credit
values. It requires at least one parsed transaction date elsewhere in the file.
The app rechecks the remaining records and preserves their original numbers.
The import report lists exclusions, which also apply to totals and exports.
To restore a row, open **CSV settings**, uncheck it and choose **Apply settings**.
Uploading a file starts a new review.

### Checking a statement against the bank

In **Import settings → Check balances**, choose the actual row order, including
the order within each day. Use **Oldest record first** when the first row
is the earliest payment. Choose **Newest record first** when it is the
latest. If the order is unknown, leave reconciliation off. A successful
import with this option off does not verify the running balance.

Open **Review → Import report** after import. Each balance check compares
the previous recorded balance plus credits minus debits with the next
balance. A file with 20 transactions and all balances can have 19 checks.
A missing balance can leave gaps. Verify the first transaction separately
against the bank's opening balance, and compare total credits, total debits
and the closing balance with the full statement before filtering dates.

Both exports sort by date, oldest first. When you confirm newest-first
source order, the app also reverses the within-day order to keep each
running balance with the correct transaction. Without a confirmed order,
the app preserves the source sequence within each day.

## Verification

Run `python -m pytest -q`. The UI tests use fictional records and exercise
the presentation model, file-level parsing, filters, categories, repayment
confirmation and exports. To check the interface manually, load the demo,
verify 34 transactions, credits of ₹79,530, debits of ₹50,642 and net flow of
₹28,888. Confirm the ₹3,500 pair under Review. Adjusted spending becomes
₹47,142 while the gross debit total remains ₹50,642. Undo to restore.
