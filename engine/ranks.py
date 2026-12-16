"""Shared XP thresholds and rank names."""

from functools import lru_cache
import json
from pathlib import Path


@lru_cache(maxsize=1)
def config():
    path = Path(__file__).resolve().parents[1] / "config" / "ranks.json"
    return json.loads(path.read_text(encoding="utf8"))


def _roman(number):
    values = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    result = []
    for value, numeral in values:
        while number >= value:
            result.append(numeral)
            number -= value
    return "".join(result)


def title(level):
    settings = config()
    names = settings["titles"]
    if level <= len(names):
        return names[max(0, level - 1)]
    return f"{settings['after']} {_roman(level - len(names) + 1)}"


def level_for_xp(xp):
    thresholds = config()["thresholds"]
    level = next(
        index + 1
        for index in range(len(thresholds) - 1, -1, -1)
        if xp >= thresholds[index]
    )
    if level == len(thresholds):
        level += (xp - thresholds[-1]) // 200
    return level
