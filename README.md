<h1 align="center">JobCost Receipt Tracker</h1>

<p align="center"><b>Know which property is over budget while there is still time to do something about it.</b></p>

<p align="center">
  <a href="#explainer"><img src="docs/media/explainer-preview.webp" width="860" alt="Animated preview: a real estate agent who works alone looks after seven properties. The receipts add up to 61 percent of the total budget, which looks fine, but three properties are already over. The tracker cleans up store names, takes a refund off the total and shows where every property stands"></a>
</p>

<p align="center" id="explainer">
  <b>▶ Watch the two-minute explainer with sound</b>
</p>

https://github.com/user-attachments/assets/e08985fa-c796-4179-92fb-22c60250669c

<p align="center">
  <img alt="Python 3.9 or newer" src="https://img.shields.io/badge/Python-3.9%2B-3776AB">
  <img alt="Nothing to install" src="https://img.shields.io/badge/dependencies-none-1F9D67">
  <img alt="Tested on real public data" src="https://img.shields.io/badge/data-real%20public%20records-1F9D67">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-lightgrey">
</p>

## Watch it work

A file of 91 real receipts goes in, and one command gives the report. This is the program's real output.

<p align="center">
  <img src="docs/media/demo.webp" width="100%" alt="Looping clip of the program in a terminal. First the raw receipts, with store numbers and order codes in the names. Then the report: 91 receipts imported, one refund taken off, three of seven properties over budget, and a next step for each.">
</p>

## The business problem

Picture a real estate agent who works alone and looks after several properties. Something always needs fixing: a Home Depot run in
the morning, an Amazon order at lunch, a contractor's invoice at the end of the day. Each property has its own budget, and nobody
else is keeping track.

| Option | What goes wrong |
|---|---|
| Add up everything | The total can look fine while single properties are over |
| Go through it by hand | Slow, so it happens after the money is spent |
| Pay for accounting software | More than one person with a few properties may need |

This tracker reads the receipts, checks every one, adds each to its property, and writes a report with a next step for every property
in trouble.

## See it on real spending

The example is **91 real purchases at seven places the City of Austin looks after**, with the city's own budgets. They stand in for
an agent's properties.

Add everything up and it says **$53,755 spent, 61% of the budget.** Looks fine. The tracker's report:

| Property | Spent | Budget | |
|---|---:|---:|---|
| Nature & Science Center | $36,165.02 | $16,475 | **Over by $19,690.02** |
| Clay/Kizer Pro Shop | $3,999.84 | $1,950 | **Over by $2,049.84** |
| Oakwood Chapel | $507.50 | $385 | **Over by $122.50** |
| Lions Golf Course | $4,334.70 | $11,650 | 37% used |
| Barton Springs Pool | $4,276.30 | $24,627 | 17% used |
| Jimmy Clay Golf Course | $3,076.48 | $18,400 | 17% used |
| Turner/Roberts Rec Center | $1,395.01 | $14,500 | 10% used |

[Read the full report](docs/sample-report.txt)

### What real receipts look like

| Trap | In the city's file | What the tracker does |
|---|---|---|
| **Store numbers** | Home Depot under six store numbers, like `THE HOME DEPOT #6542` | Removes the number |
| **Order codes** | 47 Amazon lines with 45 different names, like `AMAZON MKTPL 590R13ZC1` | Files them all as Amazon |
| **Refunds** | `-223.25` | Takes it off the property's total and says so |
| **Unknown stores** | Six receipts from stores it has no rule for | Leaves them uncategorized and asks you to pick |

The refund was a real find. The first version refused any amount below zero, so it would have left a refund out.

It also sets aside rows with an impossible date, a broken amount or an unknown property, and lists purchases that look entered twice.
The city's file had none of those, so they are covered by tests instead.

## How do I know it's right?

The city's own server added up the same purchases, and I compared its answers with the tracker's:

| Check | Result |
|---|---|
| Property totals | 7 of 7 match, to the cent |
| Receipts read | 91 of 91 |
| Running the program a second time | Nothing is imported twice |

An automated test repeats this check against the city's saved totals on every change.

### Where the data comes from

[City of Austin Open Data Portal](https://data.austintexas.gov/), Financial Services Department:
[card purchases](https://data.austintexas.gov/d/qtgj-aaqy) and [budgets](https://data.austintexas.gov/d/yeeq-kk6v). The city's
[terms](https://data.austintexas.gov/stories/s/ranj-cccq) put its data in the public domain and ask for credit.

- **Real and unchanged:** every date, store name, amount and refund, and the budgets for the city's year from October 2026 to September 2027.
- **What I picked:** repair and upkeep purchases from September 30 to November 9, 2026, for every Parks building, pool and golf course with at least eight of them.
- **What I changed:** receipt numbers are built from the city's transaction numbers, some place names are shortened, and the cardholder names are left out.
- **What it doesn't show:** these are card purchases only, and each budget covers only the repair and upkeep lines. "Over budget" here means over those lines, not that the city did something wrong.

## Is it safe with my records?

- **It never deletes a saved receipt it can't read.** If your saved file has a problem, it stops and changes nothing.
- **A receipt you type in is saved right away**, so closing the window doesn't lose it.
- **Everything stays on your computer.** No account, no internet, no AI in the program.

**What it doesn't do:** it can't read a photo of a receipt. Receipts are typed in or imported from a spreadsheet file (CSV). It
compares costs with budgets, so it doesn't track rent or income.

> By [Mobasher Shalabi](https://github.com/mobashershalabi). It started as my final project for Business Programming (MINS 325)
> at Chico State in Fall 2026. Built with AI assistance (Claude).

---

# For developers

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/how-it-works-dark.svg">
    <img src="docs/media/how-it-works-light.svg" width="100%" alt="Looping animation. Receipts are read one row at a time and checked for date, amount, store and property. An example row with the amount 12.5.0 is set aside with the reason. Good rows are added to their property. One Amazon order pushes Oakwood Chapel to 109 percent of its budget, and the report says what to do next.">
  </picture>
</p>

The two good rows and the totals are from the city's data, as of October 28. The typing mistake is an example.

| Part | What it does |
|---|---|
| `check_receipt_row` | Checks the receipt number, date, amount, store and job, and returns every problem it finds |
| `clean_vendor` | Removes store numbers, order codes and extra spaces from a store name |
| `Receipt` | One receipt. Picks its cost type from a list of store names |
| `ExpenseLedger` | All receipts. Imports, saves, totals each job, finds double entries |
| `main` | The menu and the report |

## Run it

You need Python 3.9 or newer and nothing else.

```bash
python jobcost_tracker.py                       # menu: add a receipt, add a job, or show the report
python jobcost_tracker.py --report              # straight to the report
python jobcost_tracker.py --data-dir my-folder  # use your own files
```

In the code and files, a property or a repair job is called a project. `python get_sample_data.py` downloads the example data again
from the city. You don't need it to run the program.

A data folder holds three files. The report is saved next to them as `expense_report.txt`.

| File | What is in it |
|---|---|
| `projects.json` | Each property's name, client and budget |
| `new_receipts.csv` | Receipts to import: the 91 purchases |
| `receipts.csv` | The saved receipts. The program updates this file |

Stores and cost types are set in `category_map` at the top of `jobcost_tracker.py`. A category typed in the file wins over the
automatic one.

## Tests

```bash
pip install pytest
python -m pytest
```

18 tests cover the checks, name clean-up, refunds, budget limits, double entries, saving, and the real purchases against the city's totals.
GitHub runs them on Windows and Linux with Python 3.9 and 3.13.

## Security notes

Receipt files can come from other people, so the program treats them as untrusted:

- Text that starts like a spreadsheet formula is made harmless before it is saved, so it can't run when the file is opened in Excel.
- Control characters are removed, so a file can't scramble the screen or the report.
- Files are written to a temporary copy first and then swapped in, so a crash can't leave half a file.

## License

The code is [MIT](LICENSE). The example data belongs to the City of Austin and is [free to use](#where-the-data-comes-from).
