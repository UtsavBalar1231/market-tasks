"""Chronological paper trades and capital reservations shared by scans and replays."""
from collections import Counter
import math

import config

VERSION = 2
WAIT = 5


def replay(f, i, st, leave, initial_stop, *, trace=True):
    """Replay a call made at the signal close. Daily bars cannot establish intraday order.

    Only opens are eligible entries. A stop wins over a same-bar rally, and
    breakeven becomes effective on the next tradable session. A close-derived
    instruction executes at the next available open, including any gap.
    """
    i = int(i)
    at = f.get("at", range(len(f["close"])))
    close, high = f["close"], f.get("high", f["close"])
    reference, stop = round(float(close[i]), 2), round(float(initial_stop), 2)
    state = dict(status="pending", reason=None, reference=reference, initial_stop=stop,
                 stop=stop, fill=None, fill_index=None, exit=None, exit_index=None,
                 initial_risk=None, events=[], exit_at_open=False)

    def event(j, kind, price, when):
        if trace:
            day = str(f["d"][j]) if "d" in f else str(j)
            state["events"].append(dict(day=day, phase=when, kind=kind, price=price))

    def cancel(reason):
        state.update(status="cancelled", reason=reason)
        return state

    def sell(j, price, reason, opening):
        state.update(status="closed", exit=price, exit_index=j, exit_at_open=opening,
                     reason=reason, realized_r=(price - fill) / state["initial_risk"])
        event(j, reason, price, "open" if opening else "intraday")
        return state

    if not 0 < stop < reference or not math.isfinite(reference):
        return cancel("invalid levels")
    event(i, "call", reference, "close")
    fill = next_exit = None
    raise_stop = False
    for j in range(i + 1, len(close)):
        opening, low = float(f["open"][j]), float(f["low"][j])
        if fill is None and at[j] - at[i] > WAIT:
            return cancel("expired")
        if not (math.isfinite(opening) and opening > 0 and math.isfinite(low) and low > 0):
            return cancel("invalid bar")
        if fill is None:
            if opening <= stop:
                return cancel("opened below stop")
            if opening > round(reference * 1.03, 2):
                if low <= stop:
                    return cancel("stop before entry")
                continue
            fill = opening
            state.update(status="open", fill=fill, fill_index=j, initial_risk=fill - stop)
            event(j, "fill", fill, "open")
        if next_exit:
            return sell(j, opening, next_exit, True)
        if raise_stop:
            stop = state["stop"] = fill
            event(j, "stop revision", stop, "open")
            raise_stop = False
        if low <= stop:
            return sell(j, min(opening, stop), "stop", opening <= stop)
        held = int(at[j] - at[state["fill_index"]]) + 1
        if leave is not None and held >= st["exit_from_day"] and leave[j]:
            next_exit = "rule"
        elif held >= st["max_days"]:
            next_exit = "time"
        if next_exit:
            event(j, "exit queued: " + next_exit, float(close[j]), "close")
        elif stop < fill and high[j] >= fill + 2 * state["initial_risk"]:
            raise_stop = True
            event(j, "raise queued", fill, "close")
    if fill is None:
        if f.get("last_day", at[-1]) - at[i] >= WAIT:
            return cancel("expired")
    else:
        state.update(next_exit=next_exit, next_stop=fill if raise_stop else stop,
                     unrealized_r=(float(close[-1]) - fill) / state["initial_risk"])
    return state


def sized_fill(reference, stop, reserved_pct, fill, capital):
    """Never increase either the reserved exposure or the original loss budget."""
    if not (0 < stop < min(reference, fill) and 0 < reserved_pct <= 100):
        raise ValueError("invalid fill or reservation")
    budget = reserved_pct * (reference - stop) / reference
    size = min(reserved_pct, budget * fill / (fill - stop))
    size = math.floor(size * 100) / 100
    shares = math.floor(capital * size / 100 / fill) if capital else None
    return {"size_pct": size, "shares": shares,
            "initial_risk_pct": budget}


def portfolio_errors(positions):
    """Check all pending reservations and open exposures before rendering."""
    errors, seen = [], set()
    sectors, new = Counter(), Counter()
    risk = exposure = 0.
    for row in positions:
        try:
            status = row["status"].lower()
            if status in ("closed", "cancelled"):
                continue
            name = row["symbol"].strip().upper()
            group = row["bucket"]
            sector = " ".join(row["sector"].casefold().split())
            entry, stop, size = (row[k] for k in ("entry", "stop", "size_pct"))
            if not all(type(x) in (int, float) and math.isfinite(x) for x in (entry, stop, size)):
                raise ValueError
            if not name or sector in ("", "unknown", "n/a", "unclassified") or group not in config.GROUPS:
                raise ValueError
            if status not in ("pending", "open") or not 0 < stop <= entry or size <= 0:
                raise ValueError
            if status == "pending":
                if stop == entry or group not in config.get("buckets"):
                    raise ValueError
                new[group, row["called"]] += 1
            if name in seen:
                errors.append(f"{name}: duplicate position")
            seen.add(name)
            loss = size * (entry - stop) / entry
            if loss > config.get("risk_pct")[group] + 1e-9 or size > config.get("max_position_pct")[group]:
                errors.append(f"{name}: position size or initial risk exceeds limit")
            sectors[sector] += size
            exposure += size
            risk += loss
        except (AttributeError, KeyError, ValueError, TypeError, OverflowError):
            errors.append("Incomplete or invalid position in portfolio")
    if any(n > 3 for n in new.values()):
        errors.append("At most three new calls per size group per day")
    if any(p > config.get("max_sector_pct") + 1e-9 for p in sectors.values()):
        errors.append("Sector concentration exceeds max_sector_pct")
    if exposure > 100 + 1e-9:
        errors.append("Total exposure exceeds 100%")
    if len(seen) > config.get("max_open_calls"):
        errors.append("Too many open and pending calls")
    if risk > config.get("max_open_risk_pct") + 1e-9:
        errors.append("Open and reserved risk exceeds max_open_risk_pct")
    return errors
