"""Run the three preregistered delisting assumptions without overwriting previous results."""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LOSSES = ("0.3", "0", "1")
KEY = ("idea", "group", "stocks", "months_held", "overlay")


def compare(run):
    records = {}
    for loss in LOSSES:
        with (run / loss / 'results.csv').open(newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                key = tuple(row[k] for k in KEY)
                results = records.setdefault(key, {})
                if loss in results or row['statistical_pass'] not in ('True', 'False'):
                    raise ValueError(f'Invalid or duplicate result at {loss} for {key}')
                results[loss] = row['statistical_pass']
    if not records or any(len(row) != len(LOSSES) for row in records.values()):
        raise ValueError('Missing portfolios across delisting runs')
    with (run / 'sensitivity.csv').open('x', newline='', encoding='utf-8') as f:
        out = csv.writer(f)
        out.writerow([*KEY, *('statistical_pass_' + v for v in LOSSES), 'changed'])
        for key, row in sorted(records.items()):
            out.writerow([*key, *(row[v] for v in LOSSES), len(set(row.values())) > 1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--device', default='cpu', choices=['cpu', 'cuda'])
    parser.add_argument('--daily', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    if args.daily and not (root / 'archive/benchmark.json').is_file():
        parser.error('Build with --export before requesting a daily test')
    run = Path(tempfile.mkdtemp(prefix='study-', dir=root))
    print(run, flush=True)
    for loss in LOSSES:
        dest = run / loss
        dest.mkdir()
        for name in ('panel.npz', 'factors'):
            (dest / name).symlink_to(root / name, target_is_directory=name == 'factors')
        subprocess.run([sys.executable, HERE / 'gpu_test.py', dest, '--device', args.device,
                        '--delist', loss], check=True)
    compare(run)
    if args.daily:
        home = run / 'home'
        home.mkdir()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CHARTMUNSHI_CONFIG='',
                   CHARTMUNSHI_ARCHIVE=str(root / 'archive'))
        with (run / 'daily.txt').open('x', encoding='utf-8') as f:
            subprocess.run([sys.executable, HERE.parent / 'scripts/strategies.py', 'backtest',
                            '--full', '--since', '1996-01-01'], cwd=run, env=env, stdout=f, check=True)


if __name__ == '__main__':
    main()
