"""Deterministic, bounded follower goal suggestions and milestone ladders."""

import math

LIMIT = 10_000_000


def beyond_challenge(goal, baseline):
    """A goal is beyond the starter challenge only when both cutoffs are crossed."""
    return goal > baseline * 2 and goal > baseline + 15


def nice_nearest(value):
    """Round to three significant figures for readable but close goals."""
    if value <= 0:
        return 1
    digits = 2 - math.floor(math.log10(value))
    return int(round(value, digits))


def suggestions(baseline):
    """Suggest up to three distinct goals, filling the remaining cap gap evenly."""
    if not isinstance(baseline, int) or baseline < 0 or baseline >= LIMIT:
        return []
    gap = LIMIT - baseline
    count = min(3, gap)
    if count == 1:
        return [LIMIT]
    if baseline < 20:
        desired = [baseline + 5, baseline + 10, baseline + 15]
    elif gap / baseline < 0.25:
        desired = [baseline + round(gap * .25), baseline + round(gap * .50), LIMIT]
    else:
        desired = [nice_nearest(baseline * factor) for factor in (1.25, 1.5, 2)]
    result = []
    for index, target in enumerate(desired[:count]):
        target = min(LIMIT, max(baseline + 1, int(target)))
        remaining_slots = count - index - 1
        target = min(target, LIMIT - remaining_slots)
        if target not in result:
            result.append(target)
    if len(result) < count:
        for step in range(1, gap + 1):
            target = baseline + step
            if target not in result:
                result.append(target)
                if len(result) == count:
                    break
    return sorted(result)


def milestones(baseline, goal, count=4):
    """Return balanced distinct milestones, using fewer when the gap is tiny."""
    if not isinstance(goal, int) or not isinstance(baseline, int) or goal <= baseline:
        raise ValueError("Goal must be above baseline.")
    if not isinstance(count, int) or count < 1:
        raise ValueError("Milestone count must be positive.")
    gap = goal - baseline
    count = min(count, gap)

    # For tiny accounts, multiplicative spacing is undefined or unstable. Use
    # near-equal additive gaps; distributing the remainder keeps steps within
    # one follower of one another.
    if baseline < 100 or gap < count * 3:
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
