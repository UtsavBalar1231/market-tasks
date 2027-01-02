"""The ideas to test. Each gives every stock a score per day, highest = buy. Prices and volumes only, and nothing after that day.

The list, the directions and the settings in gpu_test.py were fixed on 2 January 2027, before any long test was run. If you add one
later, write the date next to it, because every extra try makes a lucky winner more likely.
"""
import torch

DAY = {"1m": 21, "3m": 63, "6m": 126, "9m": 189, "12m": 252}


class Data:
    """Price tables on the GPU (days x stocks) with rolling sums that cope with missing days."""
    def __init__(self, p, device, dtype=torch.float32):
        T = lambda k: torch.as_tensor(p[k], device=device, dtype=dtype); self.raw = T("close"); self.traded = ~torch.isnan(self.raw)
        self.close, self.open, self.high, self.low = self.fill(self.raw), T("open"), T("high"), T("low"); self.value, self.delivered, self.volume = torch.nan_to_num(T("value")), T("delivered"), T("volume")
        self.ret = torch.nan_to_num(self.close / self.lag(self.close, 1) - 1).clamp(-.6, 1.5); w = torch.log1p(self.median_value()); ok = self.traded & torch.isfinite(w)
        self.market = (self.ret * ok).sum(1) / ok.sum(1).clamp(min=1)

    def fill(self, x):
        """Carries the last price over days without a trade."""
        i = torch.where(torch.isnan(x), 0, torch.arange(len(x), device=x.device)[:, None]).cummax(0).values
        return x.gather(0, i)

    def lag(self, x, n):
        return torch.cat([torch.full_like(x[:n], float("nan")), x[:-n]]) if n else x

    def sum(self, x, n):
        # Bound double precision scratch space on wide panels.
        out = torch.empty_like(x)
        for a in range(0, x.shape[1], 512):
            cols = slice(a, a + 512)
            c = torch.nan_to_num(x[:, cols]).cumsum(0, dtype=torch.float64)
            out[:n - 1, cols] = torch.nan
            if n <= len(x):
                out[n - 1, cols] = c[n - 1]
                out[n:, cols] = c[n:] - c[:-n]
        return out

    def mean(self, x, n): return self.sum(x, n) / n

    def std(self, x, n): return (self.mean(x * x, n) - self.mean(x, n) ** 2).clamp(min=1e-10).sqrt()

    def roll(self, x, n, how):
        """Rolling max or min, in blocks so that it fits in memory."""
        x = torch.nan_to_num(x, nan=float("-inf") if how == "max" else float("inf")); out = torch.full_like(x, float("nan"))
        for a in range(0, x.shape[1], 1000):
            w = x[:, a:a + 1000].T[:, None]; y = torch.nn.functional.max_pool1d(w if how == "max" else -w, n, 1)[:, 0].T; out[n - 1:, a:a + 1000] = y if how == "max" else -y
        return torch.where(torch.isinf(out), float("nan"), out)

    def median_value(self, n=126):
        """Typical rupees traded a day. A mean of logs stands in for the median, which is slow to roll."""
        if not hasattr(self, "_mv"): self._mv = torch.expm1(self.mean(torch.log1p(self.value), n))
        return self._mv

    def past(self, a, b): return self.lag(self.close, b) / self.lag(self.close, a) - 1

    def beta(self, n=252):
        m = self.market[:, None].expand_as(self.ret); cov = self.mean(self.ret * m, n) - self.mean(self.ret, n) * self.mean(m, n)
        return cov / (self.std(m, n) ** 2)


def rank(x):
    """0 to 1 across the stocks that have a score that day."""
    ok = ~torch.isnan(x); r = torch.where(ok, x, float("inf")).argsort(dim=1, stable=True).argsort(1).to(x.dtype)
    return torch.where(ok, r / (ok.sum(1, keepdim=True) - 1).clamp(min=1), float("nan"))


def own(d, a=252, b=21):
    """Return that the market does not explain, per unit of its own noise."""
    e = d.ret - d.beta() * d.market[:, None]; s = torch.nan_to_num(e)
    return d.lag(d.sum(s, a - b), b) / d.lag(d.std(s, a - b), b)


def smooth(d):
    """Share of up days minus down days in the direction of the year's move: high when the gain came in many small steps."""
    return d.lag(d.mean(torch.sign(d.ret), 231), 21)


def season(d):
    """Average return in the coming calendar month over the last 5 years."""
    return torch.stack([d.past(252 * y, 252 * y - 21) for y in range(1, 6)]).nanmean(0)


def delivery_up(d):
    """Compare observed delivery shares only. Missing files are not zero delivery."""
    valid = (d.volume > 0) & (d.delivered >= 0) & (d.delivered <= d.volume) & torch.isfinite(d.volume)
    share = torch.where(valid, d.delivered / d.volume, 0.)
    def average(n):
        count = d.sum(valid.to(share.dtype), n)
        return (d.sum(share, n) / count).masked_fill(count * 5 < n * 4, torch.nan)
    return average(21) / average(252).clamp(min=1e-3)


SIGNALS = {  # name: (score, the idea, where it comes from)
    "mom_6_1": (lambda d: d.past(126, 21), "6-month return, last month left out", "Jegadeesh and Titman 1993"),
    "mom_9_1": (lambda d: d.past(189, 21), "9-month return, last month left out", "Jegadeesh and Titman 1993"),
    "mom_12_1": (lambda d: d.past(252, 21), "12-month return, last month left out", "Jegadeesh and Titman 1993; Agarwalla, Jacob and Varma 2013"),
    "mom_12_7": (lambda d: d.past(252, 126), "the older half of the year only", "Novy-Marx 2012"),
    "mom_risk": (lambda d: (d.past(126, 0) + d.past(252, 0)) / d.std(d.ret, 126), "6 and 12-month return per unit of risk, what ChartMunshi uses now", "the recipe behind NSE's momentum indices"),
    "mom_own": (own, "the part of 12-month momentum the market doesn't explain", "Blitz, Huij and Martens 2011, with one factor"),
    "mom_smooth": (lambda d: rank(d.past(252, 21)) + rank(smooth(d)), "momentum that came in small steps", "Da, Gurun and Warachka 2014"),
    "high_52w": (lambda d: d.close / d.roll(d.high, 252, "max"), "close to its 52-week high", "George and Hwang 2004"),
    "trend_200": (lambda d: d.close / d.mean(d.close, 200), "distance above its 200-day average", "Brock, Lakonishok and LeBaron 1992"),
    "low_vol": (lambda d: -d.std(d.ret, 252), "moves least", "Ang, Hodrick, Xing and Zhang 2006; Joshipura and Joshipura 2016 for India"),
    "low_beta": (lambda d: -d.beta(), "least tied to the market", "Frazzini and Pedersen 2014"),
    "low_own_vol": (lambda d: -d.std(torch.nan_to_num(d.ret - d.beta() * d.market[:, None]), 126), "least noise of its own", "Ang and others 2006"),
    "no_lottery": (lambda d: -d.roll(d.ret, 21, "max"), "no huge day last month", "Bali, Cakici and Whitelaw 2011"),
    "illiquid": (lambda d: torch.log(d.mean(d.ret.abs() / d.value.clamp(min=1e3), 252)), "price moves a lot per rupee traded", "Amihud 2002"),
    "quiet_trading": (lambda d: -d.mean(d.value, 21) / d.mean(d.value, 252), "less traded than usual", "Datar, Naik and Radcliffe 1998"),
    "volume_shock": (lambda d: d.mean(d.value, 5) / d.mean(d.value, 63), "suddenly traded more than usual", "Gervais, Kaniel and Mingelgrin 2001"),
    "reversal_1m": (lambda d: -d.past(21, 0), "last month's losers", "Jegadeesh 1990"),
    "reversal_1w": (lambda d: -d.past(5, 0), "last week's losers", "Lehmann 1990; costs ate it in Avramov, Chordia and Goyal 2006"),
    "reversal_3y": (lambda d: -d.past(756, 252), "losers of the last 3 years, latest year left out", "De Bondt and Thaler 1985"),
    "same_month": (season, "did well in the coming calendar month in past years", "Heston and Sadka 2008"),
    "overnight": (lambda d: d.mean(torch.nan_to_num(d.open / d.lag(d.close, 1) - 1).clamp(-.3, .3), 21), "gained overnight last month", "Lou, Polk and Skouras 2019"),
    "delivery_up": (delivery_up, "more shares kept overnight than usual", "no good study found; data from 2003"),
    "mom_calm": (lambda d: rank(d.past(252, 21)) + rank(-d.std(d.ret, 252)), "momentum and low volatility together", "the idea behind NSE's Alpha Low-Volatility 30 index"),
    "mom_high": (lambda d: rank(d.past(252, 21)) + rank(d.close / d.roll(d.high, 252, "max")), "momentum and nearness to the high together", "George and Hwang 2004"),
    "mom_no_lottery": (lambda d: rank(d.past(252, 21)) + rank(-d.roll(d.ret, 21, "max")), "momentum without last month's spikes", "Bali and others 2011"),
    "calm_trend": (lambda d: torch.where(d.close > d.mean(d.close, 200), -d.std(d.ret, 126), float("nan")), "calmest stocks above their 200-day average, ChartMunshi's calm climber", "our own, see strategies/quiet.json"),
}
