# Changelog

## 1.1.0 (2 January 2027)

**The old backtest was too kind.** It used today's index members, which are the companies that did well. The new one rebuilds the list of stocks as it stood on each day, and most of the edge I reported in 1.0.0 disappeared. Breakouts went from +0.8% a trade over the market to almost nothing. Sizes now follow the new results.

- Every strategy and screen has a risk, reward and proof label from that test. Three profiles (careful, balanced, bold) choose between them, and you can override any part.
- New strategies: six-month momentum, calm climber, runaway leader, back from the dead. New screens: sleep-well stock, rising star. Not all of them did well, and the strategies page says which.
- Long-term screens are now editable files like the strategies, and you can write your own.
- Microcaps, extra stocks, sectors to avoid, and share counts from your capital.
- The stock list comes from NSE on every run. It used to be a file that went out of date at each rebalance.
- Demergers no longer look like crashes. Vedanta, Siemens and Tata Motors all did.
- A mistake in the settings no longer stops a run. It gets logged and the default is used.
- Works on Windows, installs in Codex through the shared plugin format, and no longer runs anything when a session starts.

## 1.0.0 (2 January 2027)

First version.
