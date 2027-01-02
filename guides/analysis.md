# Checking a company

**Flags first** (`mdata.py flags`). Drop a name that is in ASM, GSM, ESM or the F&O ban, trades in the BE series, or has more promoter pledge than `max_pledge_pct`. Also drop it for an auditor resignation, a qualified audit opinion or SEBI enforcement in the last 12 months. Check every idea already in the ledger for pledge too.

**Numbers** (`mdata.py fund`)
- Growth: are sales and profit speeding up or slowing over the last 4 quarters against the 3-year rate? Volume-led growth with steady margins is good. Profit growing far faster than sales on record margins is fragile. Other income, tax and one-offs don't count.
- Cash: 3-year operating cash flow under 0.7 times profit is a red flag.
- Returns: return on capital above 15%. Lenders: return on assets, margin, bad loans and credit cost instead.
- Balance sheet: debt against equity, interest cover, debtor days and the cash cycle. A sharp rise is a flag.
- Ownership: promoter, FII and DII over 4 quarters; new shares issued.
- Valuation: P/E against its own 5-year median and two peers. PEG only when EPS grew 10% a year with no loss year. If the tool notes a weak base year, use 5-year growth. Not for lenders (use P/B) or cyclicals at peak margins.

**Documents.** Read the latest results, presentation and call transcript themselves, not headlines: guidance raised, held or cut; whether the last guidance was met; order book; what drove margins; working capital; capacity; the awkward analyst questions; anything new on related parties, auditors or litigation. Quote figures exactly, with the document's date. A news write-up is second-hand: say so.

**News.** No filing means "unconfirmed". Check it is new. Check its stage: LoI or firm order, MoU or contract, approval or award. Size an order against yearly revenue.

Verdict per stock: supports, neutral or against, with the reason.
