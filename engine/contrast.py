"""Check dashboard and share-card text colors against their surfaces."""

PAIRS = {
    "dashboard": {
        "text": "#edf4ff",
        "muted": "#bdc9d8",
        "accent": "#72e3d0",
        "surfaces": ("#0b1320", "#152438", "#0d1928"),
    },
    "weekly-card": {
        "text": "#e0e1ef",
        "muted": "#b6b3cb",
        "accent": "#ffc657",
        "surfaces": ("#1f1834", "#2c2442"),
    },
}


def _luminance(color):
    values = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
    channels = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in values
    ]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first, second):
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def all_contrasts():
    return [
        {
            "theme": theme,
            "slot": slot,
            "surface": surface,
            "ratio": contrast_ratio(colors[slot], surface),
        }
        for theme, colors in PAIRS.items()
        for slot in ("text", "muted", "accent")
        for surface in colors["surfaces"]
    ]


def main():
    rows = all_contrasts()
    for row in rows:
        print(
            f"{row['theme']:12} {row['slot']:8} on {row['surface']} "
            f"{row['ratio']:.2f}:1"
        )
    return int(any(row["ratio"] < 4.5 for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
