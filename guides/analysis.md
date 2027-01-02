# Checking a company

## Flags first
Run `mdata.py flags`. Drop the stock if it is under ASM, GSM or ESM, in the F&O ban, or trading in the BE series, or if more of the promoter's shares are pledged than `max_pledge_pct`. An auditor resigning, a qualified audit opinion or SEBI enforcement in the last 12 months also rules it out. Check pledges again for everything already in the ledger.

## Numbers
`mdata.py fund` prints these. What to look for:

- **Growth.** Compare the last four quarters with the 3-year rate. Growth from volume at steady margins is the good kind. Profit racing ahead of sales on record margins usually doesn't last. Leave out other income, tax effects and one-offs.
- **Cash.** Three-year operating cash flow under 0.7 times profit is a red flag.
- **Returns.** Return on capital above 15%. For lenders, use return on assets, margin, bad loans and credit cost.
- **Balance sheet.** Debt against equity, interest cover, debtor days, cash cycle. Watch for anything that jumped.
- **Ownership.** Promoters, FIIs and DIIs over four quarters, and any new shares.
- **Valuation.** P/E against its own 5-year median and two peers. Use PEG only with six consecutive positive annual EPS observations and both 3- and 5-year EPS growth of at least 10% a year. Use the smaller growth rate. Treat a missing or nonpositive P/E as unknown. The screen also rejects P/E older than seven days and requires at least 20 positive observations spanning 4.5 years for its five-year median. Use P/B for lenders. Don't trust a low P/E on a cyclical at peak margins.

## Filing checks

`strategies.py longterm N` checks up to 2N price-ranked names per screen and shows up to N. All six built-in backtests test the price rules alone. Check `longterm.json` for numbers, filing provenance and unresolved checks. Treat any name with `review_gaps` as research only.

1. Run `mdata.py fund SYM`. Compare the printed quarter, financial year and accounting basis against the exchange filings. The source snapshot identifies the tables seen during this run. It cannot establish when a restatement became public.
2. Run `mdata.py filings SYM`. Open the actual documents and reconcile any restatements. Keep prior versions. If the reporting dates, accounting basis, publication time or revision cannot be confirmed, leave them unknown.
3. After review, append an entry to the local JSON array in `filings.json` next to your configuration. Copy the exact symbol, basis, quarter, year and snapshot from the run. Supply the exchange publication timestamp with timezone, revision identifier and filing URL. Use the latest publication covering the reviewed figures. The example below uses fictional data.

```json
[
  {
    "symbol": "EXAMPLEBANK",
    "basis": "consolidated",
    "quarter": "Mar 2025",
    "year": "Mar 2025",
    "snapshot": "replace-with-the-printed-snapshot",
    "filed_at": "2025-05-02T15:42:00+05:30",
    "revision": "revised-2",
    "url": "https://example.org/filing",
    "gnpa": 2.1,
    "nnpa": 0.7,
    "credit_cost": 1.2,
    "capital_ratio": 16.4
  }
]
```

4. Rerun the shortlist. The latest matching revision available at run time must agree with the snapshot. A changed table requires another review. To limit stale data, the quarter must have ended within six calendar months and the fiscal year must end in that quarter or one of the three preceding quarters. Conflicting revisions at the same time require resolution. The file records manual verification and does not independently authenticate a filing.
5. For lenders, supply gross and net non-performing assets, annualised credit cost and capital adequacy in percentage points from the same reporting period. Compare with peers and the prior period. Leave missing figures absent. Lenders use ROE and separate credit quality checks. Corporate cash conversion, operating margin, leverage and PEG rules cannot establish lender quality. Omit the four lender fields for industrial companies.

## Documents
Read the latest results, presentation and call transcript yourself. You want to know whether guidance went up or down, whether they met the last one, how the order book looks, what moved margins, and which analyst questions management dodged. Note anything new about related parties, auditors or court cases. Copy figures exactly and give the document's date. If you only have a news report about the document, say that.

## News
Without a filing, call it unconfirmed. Make sure it's actually new. Check how far along it is: a letter of intent is not an order, and an MoU is not a contract. Compare an order with yearly revenue before getting excited.

Finish each stock with one of: supports, neutral, against. Say why.
