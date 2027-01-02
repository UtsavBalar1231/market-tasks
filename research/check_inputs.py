"""Inventory private inputs, flag coverage gaps and prepare the action review queue.

Run before interpreting research results. A gap is a question, not proof of
a missing trading session. Compare weekdays to exchange holiday notices.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np


def inventory(root, start, end):
    files = {}
    for name in ('prices', 'delivery', 'indices', 'lists', 'factors'):
        for path in sorted((root / name).rglob('*')):
            if path.is_file() and path.suffix != '.part':
                files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    sessions = {name: {dt.date.fromisoformat(Path(p).stem) for p in files
                       if p.startswith(name + '/') and p.endswith('.csv')}
                for name in ('prices', 'delivery', 'indices')}
    prices = sessions['prices']
    days = {start + dt.timedelta(days=i) for i in range((end-start).days+1)}
    return dict(sha256=files, counts={k: len(v) for k, v in sessions.items()},
                outside_range=sorted(prices-days),
                weekdays_to_verify=sorted(d for d in days-prices if d.weekday()<5),
                missing_delivery=sorted(d for d in prices-sessions['delivery'] if d.year>=2003),
                missing_indices=sorted(d for d in prices-sessions['indices'] if d>=dt.date(2012,2,21)))


def queue(root):
    """Rank by mean traded value over the preceding 126 sessions, excluding event day."""
    with np.load(root / 'panel.npz', allow_pickle=False) as panel:
        days, names, value = panel['days'], panel['names'], panel['value']
    with (root / 'adjustments.csv').open() as f:
        rows = list(csv.DictReader(f))
    by_day = {}
    for row in rows:
        if row['why'].startswith(('inferred', 'unexplained')):
            by_day.setdefault(row['date'], []).append(row)
    inferred, unexplained = [], []
    for day, events in sorted(by_day.items()):
        i = np.searchsorted(days, np.datetime64(day))
        turnover = np.nansum(value[max(0,i-126):i], axis=0, dtype=np.float64)
        liquid = set(names[np.argsort(-turnover, kind='stable')[:250]])
        for row in events:
            if row['why'].startswith('inferred'):
                inferred.append(row)
            elif row['company'] in liquid:
                unexplained.append(row)
    sample = np.random.default_rng(7).choice(len(inferred), min(30,len(inferred)), replace=False)
    return [inferred[i] for i in sorted(sample)] + unexplained


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--start', type=dt.date.fromisoformat, default='1994-11-03')
    parser.add_argument('--end', type=dt.date.fromisoformat, default='2026-12-31')
    parser.add_argument('--actions', action='store_true')
    args = parser.parse_args()
    info = inventory(args.root, args.start, args.end)
    if args.actions:
        info['review'] = queue(args.root)
    print(json.dumps(info, indent=2, default=str))
    if not info['counts']['prices'] or info['outside_range']:
        raise SystemExit('No prices or dates outside the study window')
