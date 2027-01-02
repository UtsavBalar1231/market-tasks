"""Run all three delisting assumptions. Each run gets its own folder.

  python3 research/scenarios.py DATA_FOLDER [--device cpu|cuda] [--daily]
"""
import argparse, csv, os, subprocess, sys, tempfile
from pathlib import Path

import torch
import gpu_test

LOSSES = ("0.3", "0", "1")
KEY = ("idea", "group", "stocks", "months_held", "overlay")


def compare(root, run, device):
    results = {}
    for loss in LOSSES:
        dest = run / loss
        dest.mkdir()
        for row in gpu_test.main(root, device, 10000, float(loss), dest):
            key = tuple(str(row[k]) for k in KEY)
            results.setdefault(key, []).append(row["statistical_pass"])
    with (run / "sensitivity.csv").open("x", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([*KEY, *("statistical_pass_" + v for v in LOSSES), "changed"])
        for key, passed in sorted(results.items()):
            if len(passed) != len(LOSSES): raise ValueError(f"Incomplete results for {key}")
            w.writerow([*key, *passed, len(set(passed)) > 1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--daily", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.daily and not (root / "archive/benchmark.json").is_file():
        parser.error("Build with --export before requesting a daily test")
    run = Path(tempfile.mkdtemp(prefix="study-", dir=root))
    print(run, flush=True)
    with torch.no_grad(): compare(root, run, args.device)
    if args.daily:
        home = run / "home"
        home.mkdir()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CHARTMUNSHI_CONFIG="",
                   CHARTMUNSHI_ARCHIVE=str(root / "archive"))
        script = Path(__file__).resolve().parents[1] / "scripts/strategies.py"
        with (run / "daily.txt").open("x", encoding="utf-8") as fh:
            subprocess.run([sys.executable, script, "backtest", "--full", "--since", "1996-01-01"],
                           cwd=run, env=env, stdout=fh, check=True)
