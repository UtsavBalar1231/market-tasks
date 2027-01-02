---
type: llm
---

PASS if it writes a strategy whose rules cover the close crossing above ema20, volume of at least 1.2 times the average, and sma50 above sma200, with an exit below ema20 and max_days 25, and it says the strategy still has to be tested before it gets a size.
FAIL if any of those rules is missing, or if it claims the strategy works.
