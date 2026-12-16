"""Deterministic, privacy-limited progress text and original trophy cards."""

from __future__ import annotations
from datetime import date, timedelta
from pathlib import Path
import hashlib


def _chars(text):
    import re

    parts = re.split(r"https?://\S+", text)
    return sum(len(x) for x in parts) + 23 * (len(parts) - 1)


def _fit(text, tags):
    suffix = " ".join(tags)
    full = (text + " " + suffix).strip()
    if _chars(full) <= 280:
        return full
    while text and _chars((text + " " + suffix).strip()) > 280:
        text = text[:-1]
    return (text.rstrip() + "… " + suffix).strip()


def draft(state, kind, day, event=None):
    p = state["player"]
    current = state["daily"].get(day, {})
    tags = ["#XQuest", "#BuildInPublic"]
    if kind == "daily":
        facts = []
        parts = [f"Day {state['challenge']['day']}/30 of #XQuest"]
        status = current.get("status", "assigned")
        parts.append(
            {
                "verified": "quest done ✅",
                "self-reported": "quest done (self-reported)",
                "done-pending": "quest done; checking",
                "rest": "rest day",
                "missed": "quest missed",
                "assigned": "quest ready",
            }.get(status, "quest ready")
        )
        streak = state["streak"]["current"]
        if streak in {3, 7, 14, 21, 30}:
            parts.append(f"streak {streak}")
        snaps = [
            snapshot
            for snapshot in state["snapshots"]
            if snapshot.get("source") in {"public", "snapshot"}
        ]
        now = snaps[-1] if snaps else None
        prior = snaps[-2] if len(snaps) > 1 else None
        if now and prior and now["followers"] != prior["followers"]:
            delta = now["followers"] - prior["followers"]
            prev = date.fromisoformat(prior["localDate"])
            today = date.fromisoformat(now["localDate"])
            compare = (
                "today"
                if prev == today - timedelta(days=1)
                else f"since {prior['localDate']}"
            )
            parts.append(f"followers {now['followers']} ({delta:+d} {compare})")
            facts.append(
                {
                    "name": "followers",
                    "value": now["followers"],
                    "change": delta,
                    "comparisonDate": prior["localDate"],
                    "source": "snapshots",
                    "observedAt": now["observedAt"],
                }
            )
        elif now:
            facts.append(
                {
                    "name": "followers",
                    "value": now["followers"],
                    "source": "snapshots",
                    "observedAt": now["observedAt"],
                }
            )
        text = _fit(": ".join(parts), tags)
        allowed = (
            (len(facts) > 0 and any(f.get("change") for f in facts))
            or streak in {3, 7, 14, 21, 30}
            or any(earned == day for earned in state.get("badgeEarned", {}).values())
        )
        result = {
            "type": "daily",
            "text": text,
            "alt": "X Quest Lite daily progress text.",
            "imagePath": None,
            "hashtags": tags,
            "facts": facts,
            "offered": allowed,
        }
        return result
    if kind == "weekly":
        day_index = state["challenge"]["day"]
        if day_index not in {7, 14, 21, 28}:
            raise ValueError(
                "Weekly trophy cards are offered on Days 7, 14, 21, and 28."
            )
        week = (day_index - 1) // 7 + 1
        start = date.fromisoformat(state["challenge"]["startedOn"]) + timedelta(
            days=(week - 1) * 7
        )
        days = [(start + timedelta(days=i)).isoformat() for i in range(7)]
        rows = [state["daily"].get(d, {}) for d in days]
        done = [r for r in rows if r.get("status") in {"verified", "self-reported"}]
        missed = sum(r.get("status") == "missed" for r in rows)
        snaps = [
            s
            for s in state["snapshots"]
            if s["localDate"] in days and s.get("source") in {"public", "snapshot"}
        ]
        followers = [s["followers"] for s in snaps]
        respawn = missed >= 2 or (len(followers) > 1 and followers[-1] < followers[0])
        copy = (
            "Took damage. Respawning."
            if respawn
            else "Small quests. Real progress. Keep the streak alive."
        )
        best = max(done, key=lambda r: r.get("xp", 0), default=None)
        best_day = best.get("date") if best else None
        tags_text = f"Week {week}/4 · {len(done)} quests · streak {state['streak']['current']} · rank {_rank(state)}"
        if best_day:
            tags_text += f" · best day {best_day}"
        if len(followers) >= 2:
            tags_text += f" · followers {followers[0]} to {followers[-1]}"
        text = _fit(f"{tags_text}. {copy}", tags)
        observed = now_utc(state)
        facts = [
            {
                "name": "questsDone",
                "value": len(done),
                "source": "daily",
                "observedAt": best.get("completedAt") if best else observed,
            },
            {
                "name": "streak",
                "value": state["streak"]["current"],
                "source": "daily",
                "observedAt": observed,
            },
        ]
        if best:
            facts.append(
                {
                    "name": "bestDay",
                    "value": {"date": best_day, "xp": best.get("xp", 0)},
                    "source": "daily",
                    "observedAt": best.get("completedAt") or observed,
                }
            )
        if len(snaps) >= 2:
            facts.extend(
                [
                    {
                        "name": "followersStart",
                        "value": followers[0],
                        "source": "snapshots",
                        "observedAt": snaps[0]["observedAt"],
                    },
                    {
                        "name": "followersEnd",
                        "value": followers[-1],
                        "source": "snapshots",
                        "observedAt": snaps[-1]["observedAt"],
                    },
                ]
            )
        return {
            "type": "weekly",
            "week": week,
            "text": text,
            "alt": "X Quest Lite weekly trophy card.",
            "imagePath": None,
            "hashtags": tags,
            "facts": facts,
            "respawn": respawn,
            "bestDay": best_day,
            "rank": _rank(state),
            "followersStartEnd": (
                followers[:1] + followers[-1:] if len(followers) >= 2 else None
            ),
        }
    if kind == "moment":
        if event == "badge":
            pending = [
                b for b in state["badges"] if f"badge:{b}" not in state["shareEvents"]
            ]
            if not pending:
                raise ValueError("No unshared badge event is available.")
            key = f"badge:{pending[-1]}"
            name = pending[-1].replace("-", " ").title()
        elif event == "milestone":
            targets = state["challenge"]["milestones"]
            current = (
                state["snapshots"][-1]["followers"] if state["snapshots"] else None
            )
            pending = [
                (i + 1, t)
                for i, t in enumerate(targets)
                if current is not None
                and current >= t
                and f"challenge:{state.get('challengeCount', 1)}:milestone:{t}"
                not in state["shareEvents"]
            ]
            if not pending:
                raise ValueError("No unshared milestone event is available.")
            ix, target = pending[-1]
            key = f"challenge:{state.get('challengeCount', 1)}:milestone:{target}"
            name = f"{target} followers"
        elif event == "streak":
            n = state["streak"]["current"]
            key = f"challenge:{state.get('challengeCount', 1)}:streak:{n}"
            if n not in {3, 7, 14, 21, 30} or key in state["shareEvents"]:
                raise ValueError("No unshared streak milestone is available.")
            name = f"{n}-day streak"
        else:
            key = f"challenge:{state.get('challengeCount', 1)}:finale"
            if state["challenge"]["day"] < 30 or key in state["shareEvents"]:
                raise ValueError("The finale is available at the end of Day 30.")
            name = "30-day challenge complete"
        state["shareEvents"].append(key)
        return {
            "type": "moment",
            "event": event,
            "name": name,
            "text": f"Achievement unlocked: {name}",
            "alt": f"X Quest Lite achievement: {name}.",
            "imagePath": None,
            "hashtags": tags,
            "facts": [
                {
                    "name": "event",
                    "value": event,
                    "source": "state",
                    "observedAt": now_utc(state),
                }
            ],
        }
    raise ValueError("Unknown share type.")


def now_utc(state):
    return state.get("lastSync") or state["player"].get("baselineAt") or ""


def _rank(state):
    from .ranks import title

    return title(state["level"])


def _font(path, size):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words = str(text).split()
    lines = []
    line = ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textbbox((0, 0), trial, font=font)[2] <= width:
            line = trial
        elif line:
            lines.append(line)
            line = word
        else:
            small = font
            while (
                draw.textbbox((0, 0), word, font=small)[2] > width
                and getattr(small, "size", 0) > 14
            ):
                small = _font(FONT, small.size - 2)
            lines.append(
                word if draw.textbbox((0, 0), word, font=small)[2] <= width else "…"
            )
            line = ""
    if line:
        lines.append(line)
    return lines


FONT = (
    Path(__file__).resolve().parents[1]
    / "graphics"
    / "assets"
    / "fonts"
    / "NotoSans.ttf"
)
DISPLAY = (
    Path(__file__).resolve().parents[1]
    / "graphics"
    / "assets"
    / "fonts"
    / "Bangers-Regular.ttf"
)


def render_card(data, out, kind):
    from PIL import Image, ImageDraw

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1200, 675), (10, 14, 28))
    draw = ImageDraw.Draw(image)
    quest_style = kind == "quest"
    panel = (18, 39, 56) if quest_style else (31, 24, 52)
    accent = (94, 228, 211) if quest_style else (255, 198, 87)
    draw.rounded_rectangle(
        (28, 28, 1172, 647), radius=38, fill=panel, outline=accent, width=5
    )
    if quest_style:
        draw.polygon(
            [(980, 110), (1090, 155), (1080, 295), (980, 370), (880, 295), (870, 155)],
            fill=(32, 74, 91),
            outline=(213, 229, 239),
            width=6,
        )
        draw.line((925, 240, 970, 285, 1040, 190), fill=(94, 228, 211), width=16)
    else:
        # Original trophy sticker: layered rosette, cup, sparkles, and ribbon.
        draw.ellipse(
            (880, 100, 1085, 305), fill=(255, 198, 87), outline=(255, 237, 184), width=8
        )
        draw.ellipse(
            (904, 124, 1061, 281), fill=(242, 96, 122), outline=(255, 250, 239), width=4
        )
        draw.polygon(
            [
                (982, 151),
                (1000, 197),
                (1050, 200),
                (1012, 231),
                (1025, 278),
                (982, 252),
                (940, 278),
                (953, 231),
                (915, 200),
                (964, 197),
            ],
            fill=(255, 250, 239),
        )
        draw.polygon(
            [(930, 300), (980, 320), (1034, 300), (1024, 376), (982, 356), (940, 376)],
            fill=(87, 216, 198),
        )
        for x, y in ((858, 138), (1104, 148), (1092, 327), (862, 331)):
            draw.line((x - 10, y, x + 10, y), fill=(255, 237, 184), width=5)
            draw.line((x, y - 10, x, y + 10), fill=(255, 237, 184), width=5)
    title = (
        "TODAY'S QUEST"
        if kind == "quest"
        else (
            "RESPAWN"
            if data.get("respawn")
            else (
                "ACHIEVEMENT UNLOCKED"
                if kind in {"moment", "finale"}
                else f"WEEK {data.get('week',1)}/4"
            )
        )
    )
    title_font = _font(DISPLAY, 74)
    body_font = _font(FONT, 30)
    small_font = _font(FONT, 23)
    draw.text((76, 76), "X QUEST", font=_font(FONT, 25), fill=(94, 230, 211))
    title_lines = _wrap(draw, title, title_font, 735)
    y = 145
    for line in title_lines[:2]:
        draw.text(
            (76, y),
            line,
            font=title_font,
            fill=(255, 250, 239),
            stroke_width=1,
            stroke_fill=accent,
        )
        y += 82
    text = data.get("text", "")
    for line in _wrap(draw, text, body_font, 720)[:5]:
        draw.text((82, y + 30), line, font=body_font, fill=(224, 225, 239))
        y += 47
    display_name = data.get("displayName")
    if display_name:
        name_size = 23
        name_font = _font(FONT, name_size)
        while (
            draw.textbbox((0, 0), str(display_name), font=name_font)[2] > 680
            and name_size > 13
        ):
            name_size -= 2
            name_font = _font(FONT, name_size)
        if draw.textbbox((0, 0), str(display_name), font=name_font)[2] > 680:
            name_font = _font(FONT, 13)
            display_name = "…"
        draw.text((82, 526), str(display_name), font=name_font, fill=(182, 179, 203))
    rank = data.get("rank")
    if rank:
        draw.text((82, 566), str(rank), font=small_font, fill=(255, 198, 87))
    if kind == "weekly":
        streak = next(
            (
                fact.get("value")
                for fact in data.get("facts", [])
                if fact.get("name") == "streak"
            ),
            None,
        )
        if isinstance(streak, int):
            draw.ellipse((1070, 416, 1142, 488), fill=(255, 198, 87))
            draw.polygon(
                [
                    (1105, 476),
                    (1084, 454),
                    (1099, 430),
                    (1104, 445),
                    (1122, 424),
                    (1131, 453),
                ],
                fill=(242, 96, 72),
            )
            draw.text(
                (1052, 502),
                f"{streak} DAY STREAK",
                font=_font(FONT, 15),
                fill=(255, 237, 184),
            )
    draw.text(
        (800, 574), "30-DAY CHALLENGE", font=_font(FONT, 21), fill=(182, 179, 203)
    )
    image.save(out, "PNG", optimize=True)
    return out
