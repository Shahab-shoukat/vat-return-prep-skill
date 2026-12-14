#!/usr/bin/env python3
"""Build UK VAT return boxes 1-9 from ledger VAT transactions and run tie-out checks.

Usage:
  python vat_boxes.py vat_transactions.csv --from 2026-08-01 --to 2026-10-31 \
      [--tb trial_balance.csv --period 2026-10 --opening-period 2026-07] [--out outdir]

vat_transactions.csv: date, reference, description, type (sale|purchase), vat_code, net, vat
vat_code: S20 standard, R5 reduced, Z zero-rated, E exempt, RC reverse charge (services bought from
overseas, VAT self-assessed), OOS outside the scope of VAT.

GB (non-Northern Ireland) business assumed: boxes 2, 8 and 9 are 0.00. This is preparation only:
the script never submits anything.
"""
import argparse, csv, os, sys
from datetime import date
from decimal import Decimal as D

RATES = {"S20": D("0.20"), "R5": D("0.05"), "Z": D(0), "E": D(0), "OOS": D(0), "RC": D("0.20")}
TWO = D("0.01")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("vat"); ap.add_argument("--from", dest="start", required=True, type=date.fromisoformat)
    ap.add_argument("--to", dest="end", required=True, type=date.fromisoformat)
    ap.add_argument("--tb"); ap.add_argument("--period"); ap.add_argument("--opening-period")
    ap.add_argument("--control-code", default="2100"); ap.add_argument("--out", default="vat_output")
    a = ap.parse_args()

    with open(a.vat, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["d"] = date.fromisoformat(r["date"]); r["n"] = D(r["net"]); r["v"] = D(r["vat"])

    flags, inq = [], []
    for r in rows:
        if not (a.start <= r["d"] <= a.end):
            flags.append([r["reference"] or "(blank)", r["v"], "Dated outside the VAT period", "Exclude or move to correct period"])
        else:
            inq.append(r)
    s = lambda f: sum((r["n"] for r in inq if f(r)), D(0))
    sv = lambda f: sum((r["v"] for r in inq if f(r)), D(0))

    for r in inq:
        exp = (r["n"] * RATES.get(r["vat_code"], D(0))).quantize(TWO)
        if r["vat_code"] not in RATES:
            flags.append([r["reference"], r["v"], f"Unknown VAT code {r['vat_code']}", "Correct the code"])
        elif abs(exp - r["v"]) > TWO:
            flags.append([r["reference"], r["v"] - exp, f"VAT differs from net x rate ({exp:,.2f} expected)", "Check invoice"])
        if r["type"] == "purchase" and r["v"] > 0 and not r["reference"]:
            flags.append(["(blank)", r["v"], f"No supplier invoice reference: {r['description']}",
                          "Obtain a valid VAT invoice before reclaiming"])
    oos = [r for r in inq if r["vat_code"] == "OOS"]
    for r in oos:
        flags.append([r["reference"], r["n"], f"Outside scope, excluded from boxes 6/7: {r['description']}", "Confirm treatment"])
    rc = [r for r in inq if r["vat_code"] == "RC"]
    for r in rc:
        flags.append([r["reference"], r["v"], f"Reverse charge, in box 1 and box 4: {r['description']}", "Confirm supplier is overseas and service is B2B"])

    sales = lambda r: r["type"] == "sale" and r["vat_code"] != "OOS"
    purch = lambda r: r["type"] == "purchase" and r["vat_code"] != "OOS"
    exempt_sales = s(lambda r: r["type"] == "sale" and r["vat_code"] == "E")
    exempt_purch = s(lambda r: r["type"] == "purchase" and r["vat_code"] == "E")
    total_sales = s(sales)
    if exempt_sales > 0:
        flags.append(["Partial exemption", exempt_sales,
                      f"Exempt supplies are {exempt_sales / total_sales * 100:.2f}% of supplies; input tax may need apportioning",
                      "Run the de minimis test before filing"])

    rc_vat = sv(lambda r: r["vat_code"] == "RC")
    box1 = sv(lambda r: r["type"] == "sale") + rc_vat
    box2 = D(0)
    box3 = box1 + box2
    box4 = sv(lambda r: r["type"] == "purchase")
    box5 = abs(box3 - box4)
    box6 = s(sales) + s(lambda r: r["vat_code"] == "RC")
    box7 = s(purch)
    boxes = [("1", "VAT due on sales (incl. reverse charge)", box1), ("2", "VAT due on EU acquisitions (NI only)", box2),
             ("3", "Total VAT due", box3), ("4", "VAT reclaimed on purchases", box4),
             ("5", "Net VAT to pay HMRC" if box3 >= box4 else "Net VAT to reclaim from HMRC", box5),
             ("6", "Net sales (excl. VAT)", box6), ("7", "Net purchases (excl. VAT)", box7),
             ("8", "Supplies to EU (NI only)", D(0)), ("9", "Acquisitions from EU (NI only)", D(0))]

    checks = []
    if a.tb:
        with open(a.tb, newline="", encoding="utf-8-sig") as f:
            tb = list(csv.DictReader(f))
        def bal(period, code=None, cat=None):
            return sum((D(r["credit"]) - D(r["debit"]) for r in tb if r["period"] == period
                        and (code is None or r["account_code"] == code) and (cat is None or r["category"] == cat)), D(0))
        ctrl = bal(a.period, code=a.control_code)
        checks.append(("VAT control account vs Box 5", ctrl, box5))
        if a.opening_period:
            tb_rev = bal(a.period, cat="Revenue") - bal(a.opening_period, cat="Revenue")
            checks.append(("TB revenue for the quarter vs Box 6 (excl. reverse charge)", tb_rev, box6 - s(lambda r: r["vat_code"] == "RC")))
    checks.append(("Box 3 = Box 1 + Box 2", box3, box1 + box2))

    os.makedirs(a.out, exist_ok=True)
    md = [f"# VAT return build-up {a.start} to {a.end}", "", "| Box | Description | £ |", "|---|---|---:|"]
    md += [f"| {n} | {d} | {v:,.2f} |" for n, d, v in boxes]
    md += ["", "## Tie-outs", "", "| Check | Value A | Value B | Result |", "|---|---:|---:|---|"]
    for name, x, y in checks:
        md.append(f"| {name} | {x:,.2f} | {y:,.2f} | {'OK' if x == y else f'MISMATCH {x - y:,.2f}'} |")
    md += ["", "## Flags", "", "| Item | Amount | Reason | Suggested action |", "|---|---:|---|---|"]
    md += [f"| {i} | {am:,.2f} | {rsn} | {act} |" for i, am, rsn, act in flags] or ["| none | | | |"]
    md += ["", "STOP: not submitted. The user reviews and approves, then files through MTD software."]
    text = "\n".join(md) + "\n"
    with open(f"{a.out}/vat_boxes.md", "w", encoding="utf-8") as f:
        f.write(text)
    with open(f"{a.out}/vat_boxes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["box", "description", "amount"])
        w.writerows([[n, d, f"{v:.2f}"] for n, d, v in boxes])
    print(text)
    sys.exit(0 if all(x == y for _, x, y in checks) else 2)


if __name__ == "__main__":
    main()
