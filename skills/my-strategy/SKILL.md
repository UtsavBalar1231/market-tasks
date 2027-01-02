---
name: my-strategy
description: Add, change, test or switch off a personal trading strategy or personal rules without touching the built-in ones. Use when the user wants their own screen, rule, indicator or strategy.
---

# The user's own strategies and rules
Theirs live next to their config file, in `strategies/` and `my-rules.md`. Updates never touch them, and they never replace a built-in one: they get a `my-` name.

1. Ask, in plain words, one thing at a time: what makes them buy, what makes them sell, where the stop goes, how long they hold. Use their words, then turn them into rules.
2. Write a JSON file as `strategies/README.md` in the plugin folder (`${CLAUDE_PLUGIN_ROOT}`) describes. If an idea can't be written as a price rule ("management is honest"), put it in `my-rules.md` as an instruction instead.
3. `python3 scripts/strategies.py add FILE.json`, then `backtest my-NAME`.
4. Tell them the truth about the result: trades, win rate, average against random stocks, the worst trade. An edge with t below 2 is not proven. Under 100 trades is too few. A strategy that does not beat random stays "watch only", and sizing enforces that.
5. Don't tune the numbers over and over until the test looks good; that only fits the past. Try an idea once or twice, as they meant it.

To change a built-in for this user only, use `strategy_settings` in the config, for example `{"breakout": {"max_days": 20}}`, then backtest it. To switch one off, remove it from `swing`. To switch off one of their own, add `-my-NAME` to `swing`.
