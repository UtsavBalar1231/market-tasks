# Contributing

Thanks for helping. You don't need to code: a good fault report is worth a lot.

## Good first contributions
- **Report a fault.** Every ChartMunshi email ends with a run log. Open an issue and paste the lines that matter.
- **Share a strategy.** Add one JSON file to `strategies/` with its honest backtest. See [strategies/README.md](strategies/README.md).
- **Fix a source.** Sites change. `scripts/mdata.py` has one small function per source.
- **Support another agent or market.**

## Set up
```
git clone https://github.com/UtsavBalar1231/chartmunshi && cd chartmunshi
pip install numpy matplotlib
python3 -m unittest discover tests
claude --plugin-dir .        # try it in Claude Code
claude plugin validate .
```

## Rules
1. **No stock calls.** No real recommendations, target prices or personal ledgers in code, examples, issues or pull requests. Examples use made-up companies.
2. **No personal data or secrets.** No holdings, emails, keys or tokens.
3. **No order placement.** Pull requests that connect a broker's order tools are closed.
4. **No hosted market data.** Read it from the source on the user's machine.
5. **New strategies:** fix the rules before you test, run `strategies.py backtest NAME`, and paste the full result, good or bad. At least 300 trades. It can be included without beating random, but it will be off by default and say so.
6. **Be gentle with sites.** One request a second, no getting around blocks or sign-ins.
7. Keep emails short. The reader has 30 seconds.

One change per pull request, with what you ran to check it. By contributing you agree to the MIT licence and the [disclaimer](DISCLAIMER.md). Be kind.

`main` is where work lands. Scheduled runs use `stable`, which the maintainer moves forward after testing.
