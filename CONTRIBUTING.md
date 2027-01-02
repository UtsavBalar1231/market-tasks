# Contributing

Thanks for looking. You don't need to write code to help: the most useful thing is a bug report with the run log from the bottom of your email.

Other things that would help:
- a strategy of yours, as a JSON file with its full test result ([how](strategies/README.md))
- a fix when a site changes its pages. Each source has its own small function in `scripts/mdata.py`
- running it in an agent other than Claude and telling me what broke

```
git clone https://github.com/UtsavBalar1231/chartmunshi && cd chartmunshi
pip install numpy matplotlib
python3 -m unittest discover tests
claude plugin validate . --strict
claude --plugin-dir .
```

`claude plugin eval .` runs the skill tests in `evals/`. They use your Claude account, so they cost a little.

A few things I have to insist on:

- Keep real stock calls, target prices, holdings, email addresses and keys out of code, examples, issues and pull requests. Use made-up companies.
- I won't merge anything that can place an order.
- Market data stays at its source. Don't commit price files.
- Decide a strategy's rules before you test it, then paste the whole result, even if it's bad. A strategy that fails can still go in; it will be switched off and labelled.
- Go easy on the sites: one request a second, and if a page refuses, leave it.

Please keep a pull request to one change and say what you ran to check it. Work lands on `main`. Scheduled runs use `stable`, which I move forward once things have been tested. Contributions are under the MIT licence.
