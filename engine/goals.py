"""Deterministic, bounded follower goal suggestions and milestone ladders."""

import math

LIMIT = 10_000_000
def nice_nearest(value):
    """Round to three significant figures for readable but close goals."""
    if value <= 0:
        return 1
    digits = 2 - math.floor(math.log10(value))
    return int(round(value, digits))


def suggestions(baseline):
    """Suggest up to three reachable goals without filling toward the hard cap."""
    if not isinstance(baseline, int) or baseline < 0 or baseline >= LIMIT:
        return []
    gap = LIMIT - baseline
    # Four distinct milestones need at least eight followers of headroom to
    # keep the smallest additive step sizes reasonably even.
    if gap < 8:
        return []
    if baseline < 20:
        targets = [baseline + 5, baseline + 10, baseline + 15]
        return [target for target in targets if target <= LIMIT]

    desired = [nice_nearest(baseline * factor) for factor in (1.25, 1.5, 2)]
    desired = [min(LIMIT, max(baseline + 5, value)) for value in desired]
    result = []
    for target in desired:
        if target <= (result[-1] if result else baseline):
            increment = 5 if baseline < 100 else max(1, 10 ** (len(str(target)) - 2))
            target = (result[-1] if result else baseline) + increment
            if baseline >= 100:
                target = nice_nearest(target)
        if target > baseline and target not in result and target <= LIMIT:
            result.append(target)

    # Cap collisions intentionally produce fewer choices; never pad by
    # inventing targets that are unrelated to the requested multipliers.
    return sorted(result[:3])


def milestones(baseline, goal, count=4):
    """Return exactly ``count`` even, distinct integer milestones ending at goal."""
    if not isinstance(goal, int) or not isinstance(baseline, int) or goal <= baseline:
        raise ValueError("Goal must be above baseline.")
    if not isinstance(count, int) or count < 1:
        raise ValueError("Milestone count must be positive.")
    gap = goal - baseline
    if gap < count:
        raise ValueError("This goal is too close to create distinct milestones.")

    # For tiny accounts, multiplicative spacing is undefined or unstable. Use
    # near-equal additive gaps; distributing the remainder keeps steps within
    # one follower of one another.
    if baseline < 100:
        q, r = divmod(gap, count)
        steps = [q + (1 if index < r else 0) for index in range(count)]
        result, current = [], baseline
        for step in steps:
            current += step
            result.append(current)
        return result

    ratio = (goal / baseline) ** (1 / count)
    low, high = ratio * 0.65, ratio * 1.35
    result = []
    previous = baseline
    for index in range(1, count):
        ideal = baseline * ratio**index
        lower = max(previous + 1, math.ceil(previous * low))
        upper = min(goal - (count - index), math.floor(previous * high))
        if lower > upper:
            raise ValueError("Could not create four balanced milestones for this goal.")
        value = min(max(round(ideal), lower), upper)
        result.append(value)
        previous = value
    result.append(goal)
    if any(not low <= b / a <= high for a, b in zip((baseline, *result[:-1]), result)):
        raise ValueError("Could not create four balanced milestones for this goal.")
    return result
