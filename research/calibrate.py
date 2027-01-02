"""Measure family-wise false positives on independent null simulations."""
import argparse
import math
import torch
from gpu_test import luck


def calibrate(trials, width, draws, seed):
    rng = torch.Generator().manual_seed(seed)
    hits = 0
    for i in range(trials):
        x = torch.randn(144, width, generator=rng, dtype=torch.float64)
        x[:50, ::3] = torch.nan
        x[-25:, 1::3] = torch.nan
        p = luck(x, draws, seed=seed + i + 1)
        hits += int((p < .05).any())
    rate = hits / trials
    return hits, rate, math.sqrt(rate * (1-rate) / trials)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trials', type=int, default=200)
    parser.add_argument('--width', type=int, default=50)
    parser.add_argument('--draws', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args()
    if min(args.trials, args.width, args.draws) < 1:
        parser.error('positive counts required')
    hits, rate, error = calibrate(**vars(args))
    print(f'{hits}/{args.trials} null families with p < .05 ({rate:.2%}, Monte Carlo SE {error:.2%})')
