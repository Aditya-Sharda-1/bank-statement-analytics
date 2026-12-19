# Statement Analytics

A local dashboard for bank statement CSVs. Find the largest expenses, compare
money in and money out, and see how much spending remains after confirmed
repayments. Every transaction keeps its source record number for review.

![Overview of a fictional May statement with a balance chart, category breakdown and three largest expenses](docs/images/overview.png)

## Run locally

From the repository root in Windows PowerShell, create a virtual environment
once and install the dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Start the dashboard from the same folder.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open [the local dashboard](http://127.0.0.1:8501) if the browser does not open
automatically. The first screen uses fictional data with example categories.
No bank file or API key is required.

## Try the demo

1. In **Overview**, compare ₹79,530 in credits with ₹50,642 in debits. The
   difference is ₹28,888 across 34 transactions.
2. Under **Spending by amount**, the three payments below ₹200 total ₹505.
   They use 0.63% of adjusted credits and 1% of spending. Select a row to
   inspect its payments or change the threshold under **Filters**.
3. In **Review**, confirm the suggested ₹3,500 repayment. Adjusted outflow
   falls to ₹47,142. Gross debits stay at ₹50,642. Choose **Undo** to reverse it.
4. Use **Set funds** to enter a budget, then **Mark fixed payments** to
   select paid commitments. **Personal only** shows spending against the
   amount available after those commitments and any unpaid bills set aside.
5. In **Transactions**, select a payment to edit its category for this session.
6. **Export** downloads dates, debits, credits and balances for the selected
   period as CSV or Excel. The export includes payments below the minimum.

## Using your own statement

Choose **Upload CSV**. The importer looks for the header and maps columns
automatically. It supports separate debit and credit columns, a single signed
amount, or an amount with a direction column. Confirm uncertain dates, currency
and payment direction when prompted. Files must contain a single currency.

- Review flagged rows before excluding totals or bank notes. Genuine transactions
  with errors need correction in a copy of the source.
- If the file has running balances, set **Check balances** to the order in the
  original file. Open **Review → Import report** to see how many consecutive
  balances were checked. Compare the totals with your statement.
- Repeated amounts can represent different payments. The app keeps duplicate
  candidates and requires confirmation before adjusting repayment pairs.
  **Review** lists equal amounts across the statement with dates, record
  numbers and any supporting evidence. Filter by amount or days between
  payments. Dismiss unrelated combinations without changing bank totals.

## How it works

The Streamlit interface uses a local JavaScript component. Python and pandas
process the statement, and decimal arithmetic preserves monetary precision.
The charts use approximate display coordinates. The underlying amounts remain
available in the tables and exports.

| Processing stage | What it checks |
| --- | --- |
| [CSV extraction](docs/extraction.md) | Encoding, separator, header and record width |
| [Column mapping](docs/mapping.md) | Source fields, currency hints and amount layout |
| [Cleaning and validation](docs/cleaning-validation.md) | Date order, amounts, directions and running balances |
| [Privacy and matching](docs/privacy-classification-matching.md) | Field selection, category rules and repayment evidence |
| [Analytics](docs/analytics.md) | Gross and adjusted totals, thresholds and daily or monthly cash flow |
| [Dashboard and exports](docs/dashboard-export.md) | Import settings, review controls and output columns |

## Privacy and limits

Run the app on your own computer with the included loopback configuration.
A hosted Streamlit instance receives the uploaded file on its server.
Keep real statements, exports and personal screenshots outside the repository.
Dates, amounts and balances can still identify someone even after descriptions
and reference numbers are removed.

The app accepts CSVs up to 10 MB. Category rules can miss unfamiliar merchants.
Repayment matching covers equal amounts within one statement. Budget settings, category edits
and repayment confirmations are temporary. Save any required export before
reloading, replacing a file or changing its import settings.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The tests use synthetic data. They cover import failures, source record
numbers, amount precision, privacy, repayment confirmation, balance checks
and the order of same-day transactions in CSV and Excel exports.
