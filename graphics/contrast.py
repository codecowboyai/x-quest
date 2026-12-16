"""Accessible color checks for Lite dashboards and share cards."""

PAIRS = {
    "knight": {
        "ink": "#edf4ff",
        "muted": "#bdc9d8",
        "accent": "#72e3d0",
        "brand": "#72e3d0",
        "buttonInk": "#0b1320",
        "buttonSurface": "#72e3d0",
        "surfaces": ("#0b1320", "#152438", "#0d1928"),
    },
    "trophy": {
        "ink": "#fffaf0",
        "muted": "#e8d8be",
        "accent": "#ffc857",
        "brand": "#5ee6d3",
        "buttonInk": "#0b1320",
        "buttonSurface": "#72e3d0",
        "surfaces": ("#1f1834",),
    },
}

CARD_PAIRS = {
    "knight-card": {
        "surface": "#122738",
        "ink": "#e0e1ef",
        "muted": "#b6b3cb",
        "brand": "#5ee6d3",
        "accent": "#ffc657",
    },
    "trophy-card": {
        "surface": "#1f1834",
        "ink": "#e0e1ef",
        "muted": "#b6b3cb",
        "brand": "#5ee6d3",
        "accent": "#ffc657",
    },
}


def _luminance(value):
    rgb = [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def ratio(a, b):
    x, y = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def all_contrasts():
    rows = [
        {
            "theme": theme,
            "slot": slot,
            "surface": surface,
            "ratio": ratio(colors[slot], surface),
        }
        for theme, colors in PAIRS.items()
        for slot in ("ink", "muted", "accent")
        for surface in colors["surfaces"]
    ]
    rows.extend(
        {
            "theme": theme,
            "slot": "brand",
            "surface": surface,
            "ratio": ratio(colors["brand"], surface),
        }
        for theme, colors in PAIRS.items()
        for surface in colors["surfaces"]
    )
    rows.extend(
        {
            "theme": theme,
            "slot": "buttonInk",
            "surface": colors["buttonSurface"],
            "ratio": ratio(colors["buttonInk"], colors["buttonSurface"]),
        }
        for theme, colors in PAIRS.items()
    )
    rows.extend(
        {
            "theme": theme,
            "slot": slot,
            "surface": colors["surface"],
            "ratio": ratio(colors[slot], colors["surface"]),
        }
        for theme, colors in CARD_PAIRS.items()
        for slot in ("ink", "muted", "brand", "accent")
    )
    return rows


def main():
    rows = all_contrasts()
    failed = [row for row in rows if row["ratio"] < 4.5]
    for row in rows:
        print(
            f"{row['theme']:12} {row['slot']:10} on {row['surface']} "
            f"{row['ratio']:.2f}:1"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
