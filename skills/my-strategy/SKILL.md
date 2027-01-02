---
name: my-strategy
description: Adds, changes, tests or switches off the user's own trading strategies, long-term screens and rules, and changes which built-in ones are used. Use when the user has their own screen, rule or strategy, or asks which strategies suit their risk.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# The user's own strategies, screens and rules

These live next to the settings file, in `strategies/`, `screens/` and `my-rules.md`. Updates don't touch them. They get a `my-` in front of the name, so they can't clash with a built-in one. Scripts are in `${CLAUDE_PLUGIN_ROOT}/scripts`.

## Choosing among the built-in ones
Run `strategies.py list` and `charts.py map`. Ask how big a fall they could sit through without selling, and how long they want to hold. Then set `max_risk`, `min_reward` and `experimental`, or name strategies in `swing` and `long_term`. Tell them that high risk here has often come with low reward, and that a plain Nifty 500 fund made 12% a year in the same test with a 38% worst fall.

## Adding one
1. Ask one thing at a time, in plain words: what makes them buy, what makes them sell, where the stop goes, how long they hold. For a long-term screen, ask which numbers matter to them.
2. Write the JSON file as `${CLAUDE_PLUGIN_ROOT}/strategies/README.md` describes. If an idea can't be a price or accounts rule ("the management is honest"), put it in `my-rules.md` as an instruction.
3. Run `strategies.py add FILE.json`, then `strategies.py backtest --full my-NAME`. The first full test downloads about 450 MB, so ask before starting. Without `--full` it is quick but flattering, and you have to say so.
4. Give them the result straight: risk, reward, proof, how many trades, how many won, the worst one, and the spread between the best and worst of the 200 portfolios. Under 100 trades tells you nothing. If proof is weak or failed, the tools won't give it a size.
5. Try an idea once or twice the way they meant it. If you keep adjusting numbers until the test looks good, you have only described the past.

To change a built-in one for this user, use `strategy_settings` or `screen_settings`, for example `{"breakout": {"max_days": 20}}`, and test it again. To switch something off, add `-NAME` to `swing` or `long_term`.

If they use the settings email, offer to send a new one afterwards.
