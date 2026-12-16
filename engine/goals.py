"""Personal follower goals and deterministic milestone scaling."""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_GOAL = 10_000_000
NICE_FACTORS = (1, 1.5, 2, 3, 5, 7.5)


def config():
    return json.loads((ROOT / "config/goals.json").read_text())


def _rate_range(baseline):
    base = max(10, int(baseline))
    for tier in config()["growthAssumptionsByBaseline"]:
        if tier["belowFollowers"] is None or base < tier["belowFollowers"]:
            return tuple(map(float, tier["monthlyRateRange"]))
    return tuple(map(float, config()["growthAssumptionsByBaseline"][-1]["monthlyRateRange"]))


def estimate_range(baseline, target):
    low, high = _rate_range(baseline)
    base = max(10, int(baseline))
    if target <= base:
        return (0.0, 0.0)
    # Higher monthly rates produce the shorter end of the range.
    return (math.log(target / base) / math.log1p(high), math.log(target / base) / math.log1p(low))


def _nice_values(low, high):
    if high < low or high <= 0:
        return []
    first = math.floor(math.log10(max(low, 1))) - 1
    last = math.ceil(math.log10(high)) + 1
    rows = {int(round(factor * 10**power)) for power in range(first, last + 1) for factor in NICE_FACTORS}
    return sorted(value for value in rows if low <= value <= high)


def _nice(value):
    if value <= 0:
        return 1
    power = 10**math.floor(math.log10(value))
    candidates = [factor * power for factor in NICE_FACTORS]
    candidates += [factor * power / 10 for factor in NICE_FACTORS]
    return int(round(min(candidates, key=lambda candidate: abs(math.log(candidate / value)))))


def suggestions(baseline):
    base = max(10, int(baseline))
    result = []
    for multiplier in (3, 10, 50, 500):
        target = max(int(baseline) + 1, _nice(base * multiplier))
        if target > MAX_GOAL:
            continue
        low, high = estimate_range(base, target)
        result.append({
            "multiplier": multiplier,
            "target": target,
            "months": round((low + high) / 2, 1),
            "estimatedMonthsRange": [round(low, 1), round(high, 1)],
            "warning": "strong" if (low + high) / 2 > 36 else "long" if (low + high) / 2 > 12 else None,
            "selectable": True,
        })
    return result


def milestones(baseline, target, count=None):
    cfg = config()
    n = int(count or cfg["levelCount"])
    baseline = int(baseline)
    target = int(target)
    # Use the actual positive baseline for every ratio; only a zero baseline
    # needs a positive mathematical seed while keeping the real first threshold.
    scale_base = max(1, baseline)
    # Milestones must strictly exceed a zero baseline, but ratio checks for
    # positive baselines always use the player's actual starting count.
    if count is None and not 3 <= n <= 10:
        raise ValueError("Configured levelCount must be between 3 and 10.")
    if n < 1 or n > 10 or target <= baseline:
        raise ValueError("Milestones need 1–10 levels and a target above baseline.")
    if target - baseline < n:
        raise ValueError("Target range is too small for the configured number of distinct milestones.")
    avg_ratio = (target / scale_base) ** (1 / n)
    lower_ratio, upper_ratio = avg_ratio * 0.65, avg_ratio * 1.35
    targets = [scale_base * avg_ratio**i for i in range(1, n)]
    candidates = _nice_values(scale_base + 1, target - 1)

    @lru_cache(None)
    def solve(index, previous):
        if index == n - 1:
            ratio = target / previous
            return (0.0, ()) if lower_ratio - 1e-9 <= ratio <= upper_ratio + 1e-9 else None
        remaining_after = n - index - 2
        min_value = max(previous + 1, math.ceil(previous * lower_ratio - 1e-9))
        max_value = min(target - remaining_after - 1, math.floor(previous * upper_ratio + 1e-9))
        # Leave a feasible geometric ratio for each remaining interval.
        min_value = max(min_value, math.ceil(target / (upper_ratio**(remaining_after + 1)) - 1e-9))
        max_value = min(max_value, math.floor(target / (lower_ratio**(remaining_after + 1)) + 1e-9))
        eligible = {value for value in candidates if min_value <= value <= max_value}
        ideal = scale_base * avg_ratio ** (index + 1)
        center = int(round(ideal))
        eligible.update(value for value in (min_value, max_value, center-2, center-1, center, center+1, center+2) if min_value <= value <= max_value)
        if max_value - min_value <= 512:
            # Small integer windows may have no conventional nice values, yet
            # still admit a balanced integer ladder.
            eligible.update(range(min_value, max_value + 1))
        eligible = sorted(eligible)
        best = None
        for value in eligible:
            suffix = solve(index + 1, value)
            if suffix is None:
                continue
            cost = abs(math.log(value / targets[index])) + suffix[0]
            if best is None or cost < best[0]:
                best = (cost, (value, *suffix[1]))
        return best

    result = solve(0, scale_base)
    if result is None:
        raise ValueError("Could not create evenly spaced nice milestones for this goal.")
    values = [*result[1], target]
    if any(a >= b for a, b in zip([baseline, *values[:-1]], values)):
        raise ValueError("Target is too close to create strictly increasing milestones.")
    return values


def estimated_months(baseline, target):
    low, high = estimate_range(baseline, target)
    return (low + high) / 2


def season_one_target(baseline, target):
    base = max(10, int(baseline))
    rates = _rate_range(base)
    aim = base * (1 + sum(rates) / 2) ** 12
    nice = max((factor * 10**math.floor(math.log10(aim)) for factor in NICE_FACTORS if factor * 10**math.floor(math.log10(aim)) <= aim), default=base + 1)
    return min(int(target), MAX_GOAL, max(int(baseline) + 1, int(nice)))


def recalibrated_milestones(baseline, target, current, previous):
    count = len(previous) if previous else int(config()["levelCount"])
    frozen = [int(value) for value in previous if int(value) <= current and int(value) < target]
    remaining = count - len(frozen)
    lower = max([int(baseline), *frozen])
    fresh = milestones(lower, target, remaining) if remaining else []
    return frozen + fresh


def recalibration(snapshots, baseline, target):
    rows = sorted((row for row in snapshots if isinstance(row.get("followers"), int)), key=lambda row: (row.get("localDate", ""), row.get("observedAt", "")))
    if not rows:
        return {"ready": False}
    last = rows[-1]
    end = date.fromisoformat(last["localDate"])
    start = end - timedelta(days=14)
    prior = [row for row in rows if date.fromisoformat(row["localDate"]) <= start]
    if not prior:
        return {"ready": False}
    first = prior[-1]
    elapsed = (end - date.fromisoformat(first["localDate"])).days
    if elapsed < 14:
        return {"ready": False}
    gain = last["followers"] - first["followers"]
    daily = gain / elapsed
    at_pace = (end + timedelta(days=max(0, math.ceil((target - last["followers"]) / daily)))).isoformat() if daily > 0 and target > last["followers"] else None
    plan_days = estimated_months(baseline, target) * 30.4375
    remaining_days = (date.fromisoformat(at_pace) - end).days if at_pace else None
    ratio = remaining_days / plan_days if remaining_days is not None and plan_days > 0 else None
    return {"ready": True, "atCurrentPace": at_pace, "gain14d": gain, "offerAdjustment": ratio is not None and (ratio > 3 or ratio < 1 / 3), "paceVsPlanRatio": round(ratio, 2) if ratio is not None else None}


def projection(snapshots, days=7):
    rows = sorted((row for row in snapshots if isinstance(row.get("followers"), int)), key=lambda row: (row.get("localDate", ""), row.get("observedAt", "")))
    if len(rows) < 3:
        return {"gain7d": None, "projectedDate": None, "averageDaily": None}
    last = rows[-1]
    cutoff = date.fromisoformat(last["localDate"]) - timedelta(days=days)
    prior = [row for row in rows if date.fromisoformat(row["localDate"]) <= cutoff]
    first = prior[-1] if prior else rows[max(0, len(rows) - days - 1)]
    elapsed = (date.fromisoformat(last["localDate"]) - date.fromisoformat(first["localDate"])).days
    if elapsed <= 0:
        return {"gain7d": None, "projectedDate": None, "averageDaily": None}
    gain = last["followers"] - first["followers"]
    average = gain / elapsed
    if average <= 0:
        return {"gain7d": gain, "projectedDate": None, "averageDaily": average}
    target = last.get("target")
    projected = (date.fromisoformat(last["localDate"]) + timedelta(days=math.ceil((target - last["followers"]) / average))).isoformat() if isinstance(target, int) and target > last["followers"] else None
    return {"gain7d": round(average * 7), "projectedDate": projected, "averageDaily": average}
