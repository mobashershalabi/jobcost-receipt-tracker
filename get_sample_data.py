"""Downloads the real sample data in data/ and the city's own totals in tests/city_totals.json.

Source: City of Austin Open Data Portal (public domain), Financial Services Department.
  Purchases: https://data.austintexas.gov/d/qtgj-aaqy  (City Purchasing Card Transactions)
  Budgets:   https://data.austintexas.gov/d/yeeq-kk6v  (Expense Open Budget)

You don't need to run this: the files are already in the repo. The city keeps only the
current budget year online, so after September 2027 it will no longer return these rows.
"""

import csv
import json
import os
import urllib.parse
import urllib.request

here = os.path.dirname(os.path.abspath(__file__))
last_day = "2026-11-10"
budget_year = "2027"  # the city's year runs from October 2026 to September 2027

# Every building, pool and golf course in Austin Parks with 8 or more upkeep purchases by the last day
properties = {
    "7108": "Clay/Kizer Pro Shop",
    "6503": "Nature & Science Center",
    "3318": "Oakwood Chapel",
    "7102": "Lions Golf Course",
    "7104": "Jimmy Clay Golf Course",
    "5292": "Turner/Roberts Rec Center",
    "8303": "Barton Springs Pool",
}

# The city's own cost labels that mean upkeep and repairs ("Contracutal" is the city's spelling)
upkeep = ["Building material", "Paint/painting supplies", "Electrical/lighting", "Pipes and fittings",
          "Hardware/wire/steel", "Small tools/minor equipment", "Household/cleaning supplies",
          "Maintenance-buildings", "Services-construction contr", "Services - Contracutal HVAC",
          "Services - Contractual Electrical"]


def ask_city(dataset, **query):
    options = urllib.parse.urlencode({"$" + key: value for key, value in query.items()})
    with urllib.request.urlopen(f"https://data.austintexas.gov/resource/{dataset}.json?{options}", timeout=60) as reply:
        return json.load(reply)


def in_list(values):
    return "(" + ", ".join(f"'{value}'" for value in values) + ")"


def main():
    # 8600 is Parks and Recreation. Other departments reuse some of the same unit codes
    places = f"dept_cd = '8600' and unit_cd in {in_list(properties)}"
    bought = f"{places} and obj_nm in {in_list(upkeep)} and purchase_date <= '{last_day}'"

    # The cardholder's name is in the city's file too. It is not downloaded.
    rows = ask_city("qtgj-aaqy", where=bought, limit=5000, order="purchase_date, txn_number, doc_actg_ln_no",
                    select="txn_number, doc_actg_ln_no, purchase_date, vendor_name, item_total, obj_nm, unit_cd")
    budgets = ask_city("yeeq-kk6v", where=f"{places} and fy = '{budget_year}' and obj_desc in {in_list(upkeep)}",
                       select="unit_cd, sum(bud) as budget", group="unit_cd")
    # The city's server adds up the same purchases, so the tracker has something to be compared with
    totals = ask_city("qtgj-aaqy", where=bought, group="unit_cd",
                      select="unit_cd, sum(item_total) as spent, count(*) as receipts")

    with open(os.path.join(here, "data", "new_receipts.csv"), "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["receipt_id", "date", "vendor", "amount", "category", "project", "payment_method", "notes"])
        for row in rows:
            # One card purchase can be split into several lines, so the line number is part of the ID
            receipt_id = f"R-{int(row['txn_number'][3:])}{int(row['doc_actg_ln_no']):02d}"
            writer.writerow([receipt_id, row["purchase_date"][:10], row["vendor_name"], row["item_total"], "",
                             properties[row["unit_cd"]], "City card", row["obj_nm"]])

    budget = {row["unit_cd"]: float(row["budget"]) for row in budgets}
    with open(os.path.join(here, "data", "projects.json"), "w", encoding="utf-8", newline="\n") as file:
        json.dump([{"name": name, "client": "City of Austin", "budget": budget[code]}
                   for code, name in properties.items()], file, indent=4)

    with open(os.path.join(here, "tests", "city_totals.json"), "w", encoding="utf-8", newline="\n") as file:
        json.dump({properties[row["unit_cd"]]: {"spent": float(row["spent"]), "receipts": int(row["receipts"])}
                   for row in totals}, file, indent=4)
    print(f"{len(rows)} purchases, {len(budget)} budgets")


if __name__ == "__main__":
    main()
