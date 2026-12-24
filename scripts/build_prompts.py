"""Build prompts/A.txt ... D.txt from the shared blocks in prompts/src. Run after editing any block, then update the scheduled tasks."""
import os

SRC = os.path.join(os.path.dirname(__file__), "..", "prompts", "src")
OUT = os.path.join(os.path.dirname(__file__), "..", "prompts")


def read(name):
    return open(os.path.join(SRC, name + ".md"), encoding="utf-8").read()


for task in "ABCD":
    text = read(task)
    for block in ("rules", "setup", "ladder", "docs", "email", "peg"):
        text = text.replace("{%s}" % block.upper(), read(block).rstrip("\n"))
    text = text.replace("{HOLDINGS_EXCEPTION}", ", except get_equity_portfolio_holdings in step 10" if task == "D" else "")
    open(os.path.join(OUT, task + ".txt"), "w", encoding="utf-8").write(text)
    print(task, len(text))
