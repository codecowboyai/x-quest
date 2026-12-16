"""Simple, deterministic 30-day goal and milestone math."""

import math
from functools import lru_cache

LIMIT = 10_000_000
FACTORS = (1, 1.25, 1.5, 2, 2.5, 3, 5, 7.5)


def nice_up(value):
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    return int(
        min((f * power for f in FACTORS if f * power >= value), default=10 * power)
    )


def suggestions(baseline):
    if baseline < 0 or baseline >= LIMIT:
        return []
    result = []
    for mult in (1.25, 1.5, 2):
        target = min(LIMIT, max(baseline + 5, nice_up(baseline * mult)))
        if target > baseline and target not in result:
            result.append(target)
    # Near the hard cap, several suggested multiples can collapse to the
    # same value. Fill remaining slots with distinct steps toward the cap.
    gap = LIMIT - baseline
    for fraction in (0.25, 0.5, 0.75, 1):
        if len(result) == 3:
            break
        target = min(LIMIT, max(baseline + 5, round(baseline + gap * fraction)))
        if target > baseline and target not in result:
            result.append(target)
    return sorted(result)


def milestones(baseline, goal, count=4):
    if goal <= baseline:
        raise ValueError("Goal must be above baseline.")
    if goal - baseline < 10:
        return list(range(baseline + 1, goal + 1))
    base = max(1, baseline)
    ratio = (goal / base) ** (1 / count)
    lo, hi = ratio * 0.65, ratio * 1.35

    @lru_cache(maxsize=None)
    def best_suffix(idx, prev):
        if idx == count - 1:
            step_ratio = goal / prev
            if prev < goal and lo - 1e-9 <= step_ratio <= hi + 1e-9:
                return (goal,)
            return None
        ideal = base * ratio ** (idx + 1)
        lower = max(prev + 1, math.ceil(prev * lo))
        upper = min(goal - (count - idx - 1), math.floor(prev * hi))
        if lower > upper:
            return None
        # Keep the search small even when a low growth rate leaves a wide
        # integer interval. Include the nearest integer values to the ideal
        # plus both legal edges so a tight final step remains reachable.
        center = round(ideal)
        candidates = sorted(
            {
                lower,
                upper,
                *(center + d for d in range(-8, 9)),
                nice_up(ideal),
            }
        )
        candidates = [value for value in candidates if lower <= value <= upper]
        best = None
        best_score = float("inf")
        for value in candidates:
            suffix = best_suffix(idx + 1, value)
            if suffix is None:
                continue
            step_ratio = value / prev
            score = abs(math.log(step_ratio / ratio)) + sum(
                abs(math.log((b / a) / ratio))
                for a, b in zip((value, *suffix[:-1]), suffix)
            )
            if score < best_score:
                best, best_score = (value, *suffix), score
        return best

    result = best_suffix(0, base)
    if result is None:
        raise ValueError("Could not create four balanced milestones for this goal.")
    return list(result)
