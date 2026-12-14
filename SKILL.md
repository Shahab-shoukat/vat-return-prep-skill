---
name: vat-return-prep
description: Use to prepare a UK VAT (MTD) return: build boxes 1-9 from the ledger, check reverse charge, partial exemption and out-of-scope items, and stop before submission.
---

# VAT return prep (UK, Making Tax Digital)

## 1. Purpose
Build the nine VAT boxes from ledger transactions, prove them against the ledger, and list every judgement for the user to approve. This skill prepares; it never submits. It assumes a Great Britain business (boxes 2, 8 and 9 are nil). Northern Ireland goods and other special schemes need separate handling and professional advice.

## 2. Inputs
- `vat_transactions.csv`: `date, reference, description, type (sale|purchase), vat_code, net, vat`.
- VAT codes: `S20` standard, `R5` reduced, `Z` zero-rated, `E` exempt, `RC` reverse charge (overseas services, VAT self-assessed), `OOS` outside scope.
- VAT period start and end dates.
- Trial balance with the VAT control account (optional but recommended for the tie-out).
- Last return's figures and any VAT payments made since.

## 3. Steps
1. Confirm the period and that every sales and purchase invoice dated in it is in the ledger (cut-off).
2. Run the script to build the boxes.
3. Box build-up:
   - Box 1: VAT on sales, plus VAT self-assessed on reverse charge purchases.
   - Box 2: VAT on acquisitions from the EU (Northern Ireland only), otherwise 0.
   - Box 3: Box 1 + Box 2.
   - Box 4: VAT reclaimed on purchases, including the reverse charge VAT.
   - Box 5: difference between Box 3 and Box 4 (pay if 3 is larger, reclaim if 4 is larger).
   - Box 6: net sales excluding VAT (standard, zero-rated, exempt, plus reverse charge services received). Not outside-scope items.
   - Box 7: net purchases excluding VAT, same basis.
   - Boxes 8 and 9: supplies to and acquisitions from the EU (Northern Ireland only).
4. Review special items:
   - **Reverse charge:** confirm the supplier is overseas and the service is business-to-business; the same VAT appears in boxes 1 and 4 and net amounts in boxes 6 and 7.
   - **Partial exemption:** if there are exempt supplies, compute exempt sales as a share of total supplies and run the de minimis test before reclaiming all input VAT.
   - **Out-of-scope:** (capital introduced, dividends, wages) must be excluded from boxes 6 and 7. List each one.
   - Purchases with no valid invoice reference must not be reclaimed until a VAT invoice is obtained.
5. Tie Box 5 to the VAT control account and Box 6 to ledger revenue for the same months.
6. Prepare the figures for the user to key into their MTD software.

```
python scripts/vat_boxes.py vat_transactions.csv --from 2026-08-01 --to 2026-10-31 --tb trial_balance.csv --period 2026-10 --opening-period 2026-07 --out vat_output
```

## 4. Checks
- Each line's VAT equals net × rate for its code (within 1p).
- Box 3 = Box 1 + Box 2.
- Box 5 = VAT control account balance for the period (after adjusting for any payments).
- Box 6 less reverse charge net = ledger revenue for the period (differences must be explained).
- No transaction dated outside the period; none with an unknown VAT code.
- Anything not equal is a **mismatch** to report, not to adjust.

## 5. Flags

| Item | Amount | Reason | Suggested action |
|---|---:|---|---|
| Reference | Net or VAT | Missing invoice, wrong rate, unknown code | Obtain document or correct code after approval |
| Reverse charge line | VAT | Self-assessed | Confirm supplier and service type |
| Out-of-scope line | Net | Excluded from boxes 6/7 | Confirm treatment |
| Partial exemption | Exempt £ | Exempt supplies exist | Run de minimis test |
| Control account | Difference | Box 5 differs from ledger | Investigate before filing |

## 6. Sign-off point
Stop before submission. Present boxes, tie-outs and flags. The user approves each judgement (reverse charge, exemption, anything excluded) and then submits through their own MTD software. Never submit, pay HMRC or sign the declaration.

## 7. Output
- `vat_boxes.md`: boxes 1-9, tie-outs and flags.
- `vat_boxes.csv`: the nine boxes for keying or upload.
- A one-paragraph note of every judgement made, for the VAT file.
