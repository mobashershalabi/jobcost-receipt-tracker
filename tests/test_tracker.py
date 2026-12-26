import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import jobcost_tracker as jt

budgets = {
    "Kitchen Remodel": {"name": "Kitchen Remodel", "client": "Smith", "budget": 1000.0},
    "Deck Build": {"name": "Deck Build", "client": "Lee", "budget": 500.0},
}


def row(**changes):
    base = {"receipt_id": "R-1001", "date": "2026-11-18", "vendor": "HOME DEPOT #4521",
            "amount": "$1,250.00", "category": "", "project": "Kitchen Remodel",
            "payment_method": "company card", "notes": ""}
    base.update(changes)
    return base


def test_clean_vendor_removes_store_numbers():
    assert jt.clean_vendor("HOME DEPOT #4521") == "Home Depot"
    assert jt.clean_vendor("84 LUMBER 0317") == "84 Lumber"


def test_valid_row_has_no_problems():
    assert jt.check_receipt_row(row(), budgets) == []


def test_bad_rows_are_caught():
    problems = jt.check_receipt_row(row(receipt_id="1001", date="11/18/2026", amount="abc",
                                        vendor="", project="Pool"), budgets)
    assert len(problems) == 5


def test_auto_category_and_override():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row())
    ledger.add_receipt(row(receipt_id="R-1002", vendor="Shell", amount="60", category="Meals"))
    assert ledger.receipts[0].category == "Materials"
    assert ledger.receipts[1].category == "Meals"


def test_duplicate_id_is_skipped():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    assert ledger.add_receipt(row()) == "added"
    assert ledger.add_receipt(row()) == "skipped"


def test_budget_status_and_duplicates():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(amount="950"))
    ledger.add_receipt(row(receipt_id="R-1002", project="Deck Build", amount="300"))
    ledger.add_receipt(row(receipt_id="R-1003", project="Deck Build", amount="300"))
    status = {p["name"]: p["status"] for p in ledger.project_summary()}
    assert status["Kitchen Remodel"] == "Warning - close to budget"
    assert status["Deck Build"] == "OVER BUDGET"
    assert len(ledger.find_duplicates()) == 1


def test_next_receipt_id():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(receipt_id="R-1020"))
    assert ledger.next_receipt_id() == "R-1021"


def test_impossible_and_future_dates_are_caught():
    assert jt.check_receipt_row(row(date="2026-02-30"), budgets) == ["date is not on the calendar"]
    assert jt.check_receipt_row(row(date="2999-01-01"), budgets) == ["date is in the future"]


def test_vendor_names_match_whole_words_and_apostrophes():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(vendor="LOWE'S #1187"))
    ledger.add_receipt(row(receipt_id="R-1002", vendor="Marco's Pizza"))
    assert ledger.receipts[0].vendor == "Lowe's"
    assert ledger.receipts[0].category == "Materials"
    assert ledger.receipts[1].category == "Uncategorized"


def test_reused_id_on_a_different_receipt_is_reported():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row())
    assert ledger.add_receipt(row(amount="99.00")) == "invalid"
    assert "already used" in ledger.invalid_rows[0]


def test_budget_limits_are_exact():
    ledger = jt.ExpenseLedger({"Job": {"client": "Lee", "budget": 0.3}, "Zero": {"client": "Lee", "budget": 0.0}}, {})
    for number in range(3):
        ledger.add_receipt(row(receipt_id=f"R-100{number}", amount="0.10", project="Job"))
    ledger.add_receipt(row(receipt_id="R-1009", amount="5", project="Zero"))
    status = {p["name"]: p["status"] for p in ledger.project_summary()}
    assert status == {"Job": "Warning - close to budget", "Zero": "OVER BUDGET"}


def test_formulas_are_made_harmless_when_saved(tmp_path):
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(vendor="=cmd", notes="=HYPERLINK(1)"))
    ledger.save_csv(str(tmp_path / "receipts.csv"))
    text = (tmp_path / "receipts.csv").read_text(encoding="utf-8")
    assert ",=" not in text and "'=HYPERLINK(1)" in text


def run(folder, *options, typed=""):
    program = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jobcost_tracker.py")
    return subprocess.run([sys.executable, program, "--data-dir", str(folder), *options],
                          input=typed, capture_output=True, text=True)


def small_folder(tmp_path, ledger_rows):
    (tmp_path / "projects.json").write_text(json.dumps(list(budgets.values())), encoding="utf-8")
    header = ",".join(jt.field_names) + "\n"
    (tmp_path / "receipts.csv").write_text(header + ledger_rows, encoding="utf-8-sig")
    return tmp_path


def test_unreadable_ledger_row_is_never_deleted(tmp_path):
    folder = small_folder(tmp_path, "R-1001,11/18/2026,Shell,60.00,Fuel,Deck Build,Cash,\n")
    before = (folder / "receipts.csv").read_bytes()
    result = run(folder, "--report")
    assert result.returncode != 0 and "Nothing was changed" in result.stderr
    assert (folder / "receipts.csv").read_bytes() == before


def test_typed_receipt_is_saved_right_away(tmp_path):
    # The ledger was last saved by Excel, which adds a hidden mark at the start of the file
    folder = small_folder(tmp_path, "R-1001,2026-11-17,Home Depot,25.00,Materials,Deck Build,Cash,\n")
    result = run(folder, typed="1\n2026-11-18\nShell\n60\nDeck Build\ncash\n\n\n")  # then the window closes
    assert "Receipt saved." in result.stdout
    text = (folder / "receipts.csv").read_text(encoding="utf-8")
    assert "Home Depot,25.00" in text and "Shell,60.00,Fuel" in text


def test_real_purchases_match_the_citys_own_totals(tmp_path):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for name in ("projects.json", "new_receipts.csv"):
        shutil.copy(os.path.join(root, "data", name), tmp_path)
    with open(os.path.join(root, "tests", "city_totals.json"), encoding="utf-8") as file:
        city = json.load(file)
    with open(tmp_path / "projects.json", encoding="utf-8") as file:
        jobs = {job["name"]: job for job in json.load(file)}

    ledger = jt.ExpenseLedger(jobs, jt.category_map)
    counts = ledger.load_csv(tmp_path / "new_receipts.csv")
    assert counts == {"added": sum(job["receipts"] for job in city.values()), "skipped": 0, "invalid": 0}
    assert {job["name"]: job["spent"] for job in ledger.project_summary()} == {name: job["spent"] for name, job in city.items()}

    # Running the whole program twice must not import anything twice
    assert run(tmp_path, "--report").returncode == 0
    first = (tmp_path / "receipts.csv").read_bytes()
    assert run(tmp_path, "--report").returncode == 0
    assert (tmp_path / "receipts.csv").read_bytes() == first


def test_card_statement_names_are_cleaned():
    assert jt.clean_vendor("AMAZON MKTPL 590R13ZC1") == jt.clean_vendor("AMAZON RETA  5E2L56XD0") == "Amazon"
    assert jt.clean_vendor("SQ  LIMEWORKS.US") == "Limeworks.Us"
    assert jt.clean_vendor("SHERWIN-WILLIAMS707074") == "Sherwin-Williams"
    assert jt.clean_vendor("In-N-Out 1234") == "In-N-Out"


def test_a_refund_lowers_the_job_total(tmp_path):
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(amount="100"))
    ledger.add_receipt(row(receipt_id="R-1002", amount="-$40.50"))
    assert ledger.project_summary()[0]["spent"] == 59.5
    assert ledger.add_receipt(row(receipt_id="R-1003", amount="0")) == "invalid"

    # A month that adds up to nothing must not stop the report
    folder = small_folder(tmp_path, "R-1001,2026-11-17,Home Depot,25.00,Materials,Deck Build,Cash,\n"
                                    "R-1002,2026-11-18,Home Depot,-25.00,Materials,Deck Build,Cash,\n")
    assert run(folder, "--report").returncode == 0


def test_control_characters_and_huge_amounts_are_refused():
    ledger = jt.ExpenseLedger(budgets, jt.category_map)
    ledger.add_receipt(row(vendor="Shell\x1b[2J\nOil"))
    assert "\x1b" not in ledger.receipts[0].vendor and "\n" not in ledger.receipts[0].vendor
    assert ledger.add_receipt(row(receipt_id="R-1002", amount="9" * 400)) == "invalid"
