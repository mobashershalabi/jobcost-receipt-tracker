"""JobCost Receipt Tracker: an expense organizer for one person
who runs repair jobs on several properties.

Imports and validates receipts, auto-categorizes them, compares each job's
cost to its budget, flags duplicates and writes a report with recommendations.

Author: Mobasher Shalabi. Started as my MINS 325 (Business Programming)
final project at CSU Chico, Fall 2026.
"""

import argparse
import csv
import json
import os
import re
import sys
import textwrap
from datetime import date

# Default data folder (the "data" folder next to this program)
default_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

field_names = ["receipt_id", "date", "vendor", "amount", "category", "project", "payment_method", "notes"]

# Vendor keywords and their categories
category_map = {
    "home depot": "Materials",
    "lowes": "Materials",
    "84 lumber": "Materials",
    "ace hardware": "Materials",
    "ferguson": "Materials",
    "sherwin-williams": "Materials",
    "ewing irrigation": "Materials",
    "horizon dist": "Materials",
    "act pipe": "Materials",
    "american fence": "Materials",
    "mccoys": "Materials",
    "harbor freight": "Tools",
    "grainger": "Tools",
    "amazon": "Supplies",
    "trash cans warehouse": "Supplies",
    "paradigm contracti": "Subcontractors",
    "sunbelt rentals": "Equipment Rental",
    "united rentals": "Equipment Rental",
    "shell": "Fuel",
    "chevron": "Fuel",
    "arco": "Fuel",
    "city of chico": "Permits & Fees",
    "butte county": "Permits & Fees",
    "staples": "Office",
}


# Helper functions
def get_text(row, key):
    value = row.get(key)
    if value is None:
        value = ""
    # Line breaks and other control characters could scramble the report or the screen
    return re.sub(r"[\x00-\x1f\x7f]", " ", value).strip()


def clean_vendor(vendor):
    vendor = re.sub(r"#\s*\d+", "", vendor.strip())
    # Card statements add codes: "SQ  " or "IN *" in front, and an order number after Amazon
    vendor = re.sub(r"^(SQ|IN)(\s{2,}|\s*\*\s*)", "", vendor)
    vendor = re.sub(r"^amazon (mktpl|mark|reta)\b.*", "Amazon", vendor, flags=re.IGNORECASE)
    vendor = re.sub(r"(\s|(?<=[A-Za-z]{2}))\d{3,}$", "", vendor.strip())
    vendor = re.sub(r"\s+", " ", vendor)
    vendor = vendor.lstrip("=+-@' ")  # a leading = could run as a formula in Excel
    return vendor.strip().title().replace("'S", "'s")


def clean_amount(amount_text):
    amount_text = amount_text.replace("$", "")
    amount_text = amount_text.replace(",", "")
    return amount_text.strip()


def is_real_date(date_text):
    try:
        date.fromisoformat(date_text)
        return True
    except ValueError:
        return False


def safe_cell(text):
    # A cell that starts like a formula could run when the file is opened in Excel
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def save_file(filename, write_rows):
    # Write a temporary copy first, so a crash can't leave a half-written file
    temp_name = filename + ".tmp"
    with open(temp_name, "w", encoding="utf-8", newline="") as file:
        write_rows(file)
    os.replace(temp_name, filename)


def check_receipt_row(row, budgets):
    problems = []
    receipt_id = get_text(row, "receipt_id").upper()
    date_text = get_text(row, "date")
    amount_text = clean_amount(get_text(row, "amount"))

    if not re.fullmatch(r"R-\d{4,}", receipt_id):
        problems.append("receipt ID must look like R-1234")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text):
        problems.append("date must be YYYY-MM-DD")
    elif not is_real_date(date_text):
        problems.append("date is not on the calendar")
    elif date.fromisoformat(date_text) > date.today():
        problems.append("date is in the future")
    if not re.fullmatch(r"-?\d{1,9}(\.\d{1,2})?", amount_text):  # a refund starts with a minus
        problems.append("amount must be a dollar amount like 125.50")
    elif float(amount_text) == 0:
        problems.append("amount can't be $0.00")
    if clean_vendor(get_text(row, "vendor")) == "":
        problems.append("vendor is missing")
    if get_text(row, "project") not in budgets:
        problems.append("project is not in projects.json")
    return problems


def add_line(report_lines, text=""):
    print(text)
    report_lines.append(text)


# Receipt class
class Receipt:
    def __init__(self, receipt_id, date, vendor, amount, category, project, payment_method, notes=""):
        self.receipt_id = receipt_id.strip().upper()
        self.date = date.strip()
        self.vendor = clean_vendor(vendor)
        self.amount = amount
        self.category = category.strip().title()
        self.project = project.strip()
        self.payment_method = payment_method.strip().title()
        self.notes = notes.strip()

    def assign_category(self, category_map):
        if self.category != "":
            return self.category
        self.category = "Uncategorized"
        vendor = self.vendor.lower().replace("'", "")  # so "Lowe's" matches "lowes"
        for keyword, category in category_map.items():
            # Whole words only, so "Marco's Pizza" is not filed under "arco"
            if re.search(rf"\b{re.escape(keyword)}\b", vendor):
                self.category = category
        return self.category

    def get_month(self):
        return self.date[0:7]

    def get_year(self):
        return self.date[0:4]

    def to_dict(self):
        return {
            "receipt_id": self.receipt_id,
            "date": self.date,
            "vendor": self.vendor,
            "amount": f"{self.amount:.2f}",
            "category": safe_cell(self.category),
            "project": self.project,
            "payment_method": safe_cell(self.payment_method),
            "notes": safe_cell(self.notes),
        }


# Expense ledger class
class ExpenseLedger:
    def __init__(self, budgets, category_map):
        self.receipts = []
        self.receipts_by_id = {}
        self.budgets = budgets
        self.category_map = category_map
        self.invalid_rows = []

    def add_receipt(self, row, source="typed in"):
        receipt_id = get_text(row, "receipt_id").upper()
        problems = check_receipt_row(row, self.budgets)
        saved = self.receipts_by_id.get(receipt_id)
        if saved is not None and len(problems) == 0:
            same = (saved.vendor == clean_vendor(get_text(row, "vendor")) and saved.date == get_text(row, "date")
                    and saved.amount == float(clean_amount(get_text(row, "amount"))))
            if same:
                return "skipped"
            problems.append("receipt ID is already used by a different receipt")

        if len(problems) > 0:
            self.invalid_rows.append(f"{source} ({receipt_id}): {', '.join(problems)}")
            return "invalid"

        amount = float(clean_amount(get_text(row, "amount")))
        receipt = Receipt(receipt_id, get_text(row, "date"), get_text(row, "vendor"), amount,
                          get_text(row, "category"), get_text(row, "project"),
                          get_text(row, "payment_method"), get_text(row, "notes"))
        receipt.assign_category(self.category_map)
        self.receipts.append(receipt)
        self.receipts_by_id[receipt_id] = receipt
        return "added"

    def load_csv(self, filename):
        counts = {"added": 0, "skipped": 0, "invalid": 0}
        if not os.path.exists(filename):
            return counts

        with open(filename, "r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            for row in reader:
                source = f"{os.path.basename(filename)} line {reader.line_num}"
                result = self.add_receipt(row, source)
                counts[result] += 1
        return counts

    def save_csv(self, filename):
        def write_rows(file):
            writer = csv.DictWriter(file, fieldnames=field_names)
            writer.writeheader()
            for receipt in self.receipts:
                writer.writerow(receipt.to_dict())
        save_file(filename, write_rows)

    def total_by_category(self, period):
        totals = {}
        for receipt in self.receipts:
            if receipt.get_month() == period or receipt.get_year() == period:
                totals[receipt.category] = totals.get(receipt.category, 0) + receipt.amount
        return totals

    def project_summary(self):
        summary = []
        for project_name, project in self.budgets.items():
            spent = 0
            for receipt in self.receipts:
                if receipt.project == project_name:
                    spent += receipt.amount
            spent = round(spent, 2)

            percent_used = 0
            if project["budget"] > 0:
                percent_used = spent / project["budget"] * 100

            if spent > project["budget"]:
                status = "OVER BUDGET"
            elif percent_used >= 90:
                status = "Warning - close to budget"
            else:
                status = "On track"

            summary.append({
                "name": project_name,
                "client": project["client"],
                "budget": project["budget"],
                "spent": spent,
                "remaining": project["budget"] - spent,
                "percent_used": percent_used,
                "status": status,
            })
        return summary

    def find_duplicates(self):
        duplicates = []
        first_seen = {}
        for receipt in self.receipts:
            key = (receipt.vendor, receipt.date, receipt.amount)
            if key in first_seen:
                duplicates.append([first_seen[key], receipt])
            else:
                first_seen[key] = receipt
        return duplicates

    def latest_month(self):
        latest = ""
        for receipt in self.receipts:
            if receipt.get_month() > latest:
                latest = receipt.get_month()
        return latest

    def next_receipt_id(self):
        highest = 1000
        for receipt in self.receipts:
            number = int(receipt.receipt_id[2:])
            if number > highest:
                highest = number
        return f"R-{highest + 1}"


def main():
    parser = argparse.ArgumentParser(description="JobCost Receipt Tracker")
    parser.add_argument("--data-dir", default=default_folder,
                        help="folder with receipts.csv, new_receipts.csv and projects.json")
    parser.add_argument("--report", action="store_true",
                        help="skip the menu and go straight to the report")
    args = parser.parse_args()

    folder = args.data_dir
    receipts_file = os.path.join(folder, "receipts.csv")
    import_file = os.path.join(folder, "new_receipts.csv")
    projects_file = os.path.join(folder, "projects.json")
    report_file = os.path.join(folder, "expense_report.txt")

    # Inputs
    with open(projects_file, "r", encoding="utf-8-sig") as file:
        projects = json.load(file)

    budgets = {}
    for project in projects:
        budgets[project["name"]] = project

    ledger = ExpenseLedger(budgets, category_map)
    ledger_counts = ledger.load_csv(receipts_file)
    if ledger_counts["invalid"] + ledger_counts["skipped"] > 0:
        # Saving now would delete the rows that could not be read, so stop first
        for problem in ledger.invalid_rows:
            print(f"- {problem}")
        sys.exit(f"Stopped: receipts.csv has {ledger_counts['invalid']} row(s) with a problem and "
                 f"{ledger_counts['skipped']} repeated row(s). Nothing was changed. Fix them and run again.")
    import_counts = ledger.load_csv(import_file)

    # Menu of actions
    print("\nJobCost Receipt Tracker")
    print("-" * 45)
    choice = "3" if args.report else ""
    while choice != "3":
        print(f"\nProjects: {', '.join(budgets.keys())}")
        print("1. Type in a new receipt")
        print("2. Add a new project")
        print("3. Show the report")
        choice = input("Choose an action (1-3): ").strip()

        if choice == "1":
            print("\nNew Receipt")
            new_row = {}
            new_row["receipt_id"] = ledger.next_receipt_id()
            print(f"Receipt ID: {new_row['receipt_id']}")
            new_row["date"] = input("Date (YYYY-MM-DD): ")
            new_row["vendor"] = input("Vendor: ")
            new_row["amount"] = input("Amount: ")
            new_row["project"] = input("Project: ")
            new_row["payment_method"] = input("Payment method: ")
            new_row["category"] = input("Category (press Enter to auto-categorize): ")
            new_row["notes"] = input("Notes: ")
            result = ledger.add_receipt(new_row, "typed in")
            if result == "added":
                ledger.save_csv(receipts_file)
                print("Receipt saved.")
            else:
                print(f"Receipt not saved: {ledger.invalid_rows[-1]}")

        elif choice == "2":
            print("\nNew Project")
            name = input("Project name: ").strip()
            client = input("Client: ").strip()
            budget_text = clean_amount(input("Budget: "))
            if name == "" or client == "":
                print("Project not saved: name and client are required.")
            elif name in budgets:
                print("That project is already in projects.json.")
            elif not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", budget_text):
                print("Project not saved: budget must be a dollar amount like 5000.00")
            else:
                new_project = {"name": name, "client": client, "budget": float(budget_text)}
                projects.append(new_project)
                budgets[name] = new_project
                save_file(projects_file, lambda file: json.dump(projects, file, indent=4))
                print("Project saved.")

        elif choice != "3":
            print("Please choose 1, 2, or 3.")

    # Process
    ledger.save_csv(receipts_file)
    report_month = ledger.latest_month()
    report_year = report_month[0:4]
    month_totals = ledger.total_by_category(report_month)
    year_totals = ledger.total_by_category(report_year)
    summary = ledger.project_summary()
    duplicates = ledger.find_duplicates()

    month_total = 0
    largest_category = ""
    largest_amount = 0
    for category, amount in month_totals.items():
        month_total += amount
        if amount > largest_amount:
            largest_amount = amount
            largest_category = category

    year_total = 0
    for amount in year_totals.values():
        year_total += amount

    # Business recommendations
    recommendations = []
    for project in summary:
        if project["status"] == "OVER BUDGET":
            recommendations.append(f"{project['name']} ({project['client']}) is over budget by ${-project['remaining']:,.2f}. "
                                   f"Look at what was bought and talk to the owner before buying more.")
        elif project["status"] == "Warning - close to budget":
            recommendations.append(f"{project['name']} ({project['client']}) has only ${project['remaining']:,.2f} left. "
                                   f"Approve every new purchase on this job before ordering.")

    if month_total > 0:
        largest_percent = largest_amount / month_total * 100
        recommendations.append(f"{largest_category} was {largest_percent:.0f}% of {report_month} spending. "
                               f"Compare supplier prices there first to save the most money.")

    if len(duplicates) > 0:
        duplicate_total = 0
        for pair in duplicates:
            duplicate_total += pair[1].amount
        recommendations.append(f"Check {len(duplicates)} possible duplicate receipt(s) worth ${duplicate_total:,.2f} and remove any double entries before paying or filing taxes.")

    if len(ledger.invalid_rows) > 0:
        recommendations.append(f"Fix {len(ledger.invalid_rows)} invalid receipt row(s) and run the program again so no expenses are missed.")

    if year_totals.get("Uncategorized", 0) > 0:
        recommendations.append(f"Give a category to ${year_totals['Uncategorized']:,.2f} of uncategorized receipts so the tax totals are complete.")

    if len(recommendations) == 0:
        recommendations.append("All jobs are within budget. Keep logging receipts every week.")

    # Report Output
    report_lines = []
    add_line(report_lines, "\nJobCost Receipt Tracker - Expense Report")
    add_line(report_lines, "=" * 45)

    add_line(report_lines, "\nReceipt Import Summary")
    add_line(report_lines, "-" * 45)
    add_line(report_lines, f"Receipts in ledger file:\t{ledger_counts['added']:,}")
    add_line(report_lines, f"New receipts imported:\t\t{import_counts['added']:,}")
    add_line(report_lines, f"Already in ledger (skipped):\t{import_counts['skipped']:,}")
    add_line(report_lines, f"Invalid rows (not saved):\t{len(ledger.invalid_rows):,}")
    for problem in ledger.invalid_rows:
        add_line(report_lines, f"\t- {problem}")
    add_line(report_lines, f"Total receipts saved:\t\t{len(ledger.receipts):,}")
    refunds = [receipt.amount for receipt in ledger.receipts if receipt.amount < 0]
    if len(refunds) > 0:
        add_line(report_lines, f"Refunds taken off:\t\t{len(refunds):,} (${-sum(refunds):,.2f})")

    add_line(report_lines, f"\nMonthly Spending by Category ({report_month})")
    add_line(report_lines, "-" * 45)
    for category in sorted(month_totals.keys()):
        # Refunds can cancel out a whole month
        category_percent = month_totals[category] / month_total * 100 if month_total > 0 else 0
        add_line(report_lines, f"{category + ':':<20}{'$' + format(month_totals[category], ',.2f'):>14}  ({category_percent:.0f}%)")
    add_line(report_lines, "-" * 45)
    add_line(report_lines, f"{'Month Total:':<20}{'$' + format(month_total, ',.2f'):>14}")
    add_line(report_lines, f"{'Largest Category:':<20}{largest_category} (${largest_amount:,.2f})")

    add_line(report_lines, "\nProject Cost vs. Budget")
    add_line(report_lines, "-" * 45)
    for project in summary:
        add_line(report_lines, f"{project['name']} ({project['client']}): ${project['spent']:,.2f} spent of "
                               f"${project['budget']:,.2f} budget ({project['percent_used']:.0f}%)")
        if project["remaining"] < 0:
            add_line(report_lines, f"\tStatus: {project['status'].upper()}\tOver by: ${-project['remaining']:,.2f}")
        else:
            add_line(report_lines, f"\tStatus: {project['status'].upper()}\tRemaining: ${project['remaining']:,.2f}")
        add_line(report_lines)

    add_line(report_lines, f"Year-to-Date Category Totals for Taxes ({report_year})")
    add_line(report_lines, "-" * 45)
    for category in sorted(year_totals.keys()):
        add_line(report_lines, f"{category + ':':<20}{'$' + format(year_totals[category], ',.2f'):>14}")
    add_line(report_lines, "-" * 45)
    add_line(report_lines, f"{'Year-to-Date Total:':<20}{'$' + format(year_total, ',.2f'):>14}")

    add_line(report_lines, "\nPossible Duplicate Receipts")
    add_line(report_lines, "-" * 45)
    if len(duplicates) == 0:
        add_line(report_lines, "No duplicate receipts found.")
    for pair in duplicates:
        add_line(report_lines, f"{pair[0].receipt_id} and {pair[1].receipt_id}: {pair[0].vendor}, "
                               f"{pair[0].date}, ${pair[0].amount:,.2f}")

    add_line(report_lines, "\nBusiness Recommendations")
    add_line(report_lines, "-" * 45)
    for i in range(len(recommendations)):
        add_line(report_lines, textwrap.fill(f"{i + 1}. {recommendations[i]}", width=80, subsequent_indent="   "))

    add_line(report_lines, "=" * 45)
    add_line(report_lines, "Thank you for using the JobCost Receipt Tracker!\n")

    with open(report_file, "w", encoding="utf-8") as file:
        for line in report_lines:
            file.write(line + "\n")

    print(f"Report saved to {os.path.basename(report_file)} and receipts saved to {os.path.basename(receipts_file)}.\n")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nStopped. Receipts you typed in are already saved.")
    except PermissionError as error:
        sys.exit(f"Could not save {error.filename}. If it is open in Excel, close it and run again.")
    except FileNotFoundError as error:
        sys.exit(f"Could not find {error.filename}.")
    except (UnicodeDecodeError, json.JSONDecodeError, csv.Error) as error:
        sys.exit(f"Could not read a data file: {error}")
