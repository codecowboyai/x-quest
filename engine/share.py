"""Deterministic, privacy-limited progress text and original trophy cards."""

from __future__ import annotations
from datetime import date, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re
from .resources import read_bytes


def _chars(text):
    import re

    parts = re.split(r"https?://\S+", text)
    return sum(len(x) for x in parts) + 23 * (len(parts) - 1)


def _fit(text, tags):
    tags = list(dict.fromkeys(tags))[:2]
    for tag in tags:
        matches = list(re.finditer(re.escape(tag), text))
        for match in reversed(matches[1:]):
            text = text[: match.start()] + text[match.end() :]
    missing = [tag for tag in tags if tag not in text]
    suffix = " ".join(missing)
    full = (text.strip() + (" " + suffix if suffix else "")).strip()
    if _chars(full) <= 280:
        return full
    while (
        text
        and _chars((text.rstrip() + (" " + suffix if suffix else "")).strip()) > 280
    ):
        text = text.rsplit(" ", 1)[0] if " " in text else ""
    full = (
        text.rstrip(" :·") + ("…" if text else "") + (" " + suffix if suffix else "")
    ).strip()
    if _chars(full) > 280:
        raise ValueError("Share text cannot fit the 280-character limit.")
    return full


def _human_day(value):
    parsed = date.fromisoformat(value)
    return f"{parsed.strftime('%b')} {parsed.day}"


def _fact(name, value, source, observed_at):
    return {
        "name": name,
        "value": value,
        "source": source,
        "observedAt": observed_at or "unknown",
    }


def draft(state, kind, day, event=None):
    p = state["player"]
    current = state["daily"].get(day, {})
    tags = ["#XQuest", "#BuildInPublic"]
    if kind == "daily":
        observed = now_utc(state)
        facts = [
            _fact("day", state["challenge"]["day"], "challenge", observed),
            _fact("challengeDays", 30, "rules", observed),
        ]
        parts = [f"Day {state['challenge']['day']}/30 of #XQuest"]
        status = current.get("status", "assigned")
        status_text = {
            "verified": "quest done ✅",
            "self-reported": "quest done (self-reported)",
            "done-pending": "quest done; checking",
            "rest": "rest day",
            "missed": "quest missed",
            "assigned": "quest ready",
        }.get(status, "quest ready")
        parts.append(status_text)
        facts.append(
            _fact(
                "questStatus", status, "daily", current.get("completedAt") or observed
            )
        )
        streak = state["streak"]["current"]
        if streak in {3, 7, 14, 21, 30}:
            parts.append(f"streak {streak}")
            facts.append(_fact("streak", streak, "daily", observed))
        snaps = [
            snapshot
            for snapshot in state["snapshots"]
            if snapshot.get("source") in {"public", "snapshot", "manual"}
        ]
        now = snaps[-1] if snaps else None
        prior = snaps[-2] if len(snaps) > 1 else None
        if now and prior and now["followers"] != prior["followers"]:
            delta = now["followers"] - prior["followers"]
            prev = date.fromisoformat(prior["localDate"])
            today = date.fromisoformat(now["localDate"])
            compare = (
                "since yesterday"
                if prev == today - timedelta(days=1)
                else f"since {_human_day(prior['localDate'])}"
            )
            parts.append(f"followers {now['followers']} ({delta:+d} {compare})")
            facts.append(
                {
                    "name": "followers",
                    "value": now["followers"],
                    "change": delta,
                    "comparisonDate": _human_day(prior["localDate"]),
                    "source": now.get("source", "snapshots"),
                    "observedAt": now["observedAt"],
                }
            )
        elif now:
            facts.append(
                _fact(
                    "followers",
                    now["followers"],
                    now.get("source", "snapshots"),
                    now["observedAt"],
                )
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
            if s["localDate"] in days
            and s.get("source") in {"public", "snapshot", "manual"}
        ]
        snaps.sort(key=lambda row: row.get("observedAt", ""))
        followers = [s["followers"] for s in snaps]
        respawn = missed >= 2 or (len(followers) > 1 and followers[-1] < followers[0])
        copy = (
            "Took damage. Respawning."
            if respawn
            else "Small quests. Real progress. Keep the streak alive."
        )
        rank = _rank(state)
        labels = (
            f"Week {week}/4: {len(done)} quests done, "
            f"streak {state['streak']['current']}, rank {rank}"
        )
        if len(followers) >= 2:
            labels += f", followers {followers[0]} to {followers[-1]}"
        text = _fit(f"{labels}. {copy}", tags)
        observed = now_utc(state)
        facts = [
            _fact("week", week, "challenge", observed),
            _fact("challengeDays", 30, "rules", observed),
            _fact("questsDone", len(done), "daily", observed),
            _fact("streak", state["streak"]["current"], "daily", observed),
            _fact("rank", rank, "xp", observed),
        ]
        if len(snaps) >= 2:
            facts.extend(
                [
                    _fact(
                        "followersStart",
                        followers[0],
                        snaps[0]["source"],
                        snaps[0]["observedAt"],
                    ),
                    _fact(
                        "followersEnd",
                        followers[-1],
                        snaps[-1]["source"],
                        snaps[-1]["observedAt"],
                    ),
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
            "rank": rank,
            "questsDone": len(done),
            "streak": state["streak"]["current"],
            "copyLine": copy,
            "followersStartEnd": (
                followers[:1] + followers[-1:] if len(followers) >= 2 else None
            ),
        }
    if kind == "moment":
        observed = now_utc(state)
        current_snapshot = state["snapshots"][-1] if state.get("snapshots") else None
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
            current = current_snapshot["followers"] if current_snapshot else None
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
        rank = _rank(state)
        facts = [
            _fact("event", event, "state", observed),
            _fact("name", name, "state", observed),
            _fact("rank", rank, "xp", observed),
            _fact("challengeDays", 30, "rules", observed),
        ]
        result = {
            "type": "moment",
            "event": event,
            "name": name,
            "rank": rank,
            "text": _fit(f"Achievement unlocked: {name}", tags),
            "alt": f"X Quest Lite achievement: {name}.",
            "imagePath": None,
            "hashtags": tags,
            "facts": facts,
        }
        if event == "milestone":
            goal = state["player"]["goal"]
            source = current_snapshot.get("source", "snapshot")
            observed_at = current_snapshot.get("observedAt", observed)
            result.update(
                {
                    "milestoneValue": target,
                    "followers": current,
                    "goal": goal,
                    "progressPct": min(100, round(100 * current / goal)),
                }
            )
            result["facts"].extend(
                [
                    _fact("milestoneValue", target, "milestones", observed_at),
                    _fact("followers", current, source, observed_at),
                    _fact("goal", goal, "player", observed),
                ]
            )
        return result
    raise ValueError("Unknown share type.")


def now_utc(state):
    return state.get("lastSync") or state["player"].get("baselineAt") or ""


def _rank(state):
    from .ranks import title

    return title(state["level"])


@lru_cache(maxsize=64)
def _font(kind, size):
    from PIL import ImageFont

    try:
        filename = "NotoSans.ttf" if kind == "regular" else "Bangers-Regular.ttf"
        return ImageFont.truetype(
            BytesIO(read_bytes("graphics", "fonts", filename)), size
        )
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
                small = _font("regular", small.size - 2)
            lines.append(
                word if draw.textbbox((0, 0), word, font=small)[2] <= width else "…"
            )
            line = ""
    if line:
        lines.append(line)
    return lines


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
    title_font = _font("display", 74)
    body_font = _font("regular", 30)
    small_font = _font("regular", 23)
    draw.text((76, 76), "X QUEST", font=_font("regular", 25), fill=(94, 230, 211))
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
    if kind == "weekly":
        followers = data.get("followersStartEnd")
        follower_label = (
            f"{followers[0]} to {followers[-1]}" if followers else "not checked"
        )
        stats = (
            ("QUESTS DONE", str(data.get("questsDone", 0))),
            ("STREAK", str(data.get("streak", 0))),
            ("FOLLOWERS", follower_label),
            ("RANK", str(data.get("rank", "—"))),
        )
        for index, (label, value) in enumerate(stats):
            col, row = index % 2, index // 2
            left, top = 78 + col * 356, 264 + row * 108
            draw.rounded_rectangle(
                (left, top, left + 330, top + 92),
                radius=16,
                fill=(44, 36, 66),
                outline=(91, 76, 113),
                width=2,
            )
            draw.text(
                (left + 16, top + 10),
                label,
                font=_font("regular", 16),
                fill=(255, 198, 87),
            )
            value_size = 32 if len(value) < 14 else 25
            draw.text(
                (left + 16, top + 38),
                value,
                font=_font("regular", value_size),
                fill=(255, 250, 239),
            )
        for index, line in enumerate(
            _wrap(draw, data.get("copyLine", ""), small_font, 700)[:2]
        ):
            draw.text(
                (82, 496 + index * 31), line, font=small_font, fill=(224, 225, 239)
            )
    elif kind in {"moment", "finale"} and data.get("event") == "milestone":
        value = data.get("milestoneValue", "—")
        current = data.get("followers")
        goal = data.get("goal")
        draw.text(
            (82, y + 38),
            f"{value:,} FOLLOWERS",
            font=_font("display", 58),
            fill=(255, 250, 239),
            stroke_width=1,
            stroke_fill=accent,
        )
        draw.text(
            (84, y + 126),
            "GOAL PROGRESS",
            font=_font("regular", 18),
            fill=(255, 198, 87),
        )
        draw.rounded_rectangle(
            (84, y + 158, 765, y + 180), radius=11, fill=(67, 56, 85)
        )
        draw.rounded_rectangle(
            (84, y + 158, 84 + int(681 * data.get("progressPct", 0) / 100), y + 180),
            radius=11,
            fill=(87, 216, 198),
        )
        draw.text(
            (84, y + 190),
            f"{current:,} / {goal:,} followers",
            font=small_font,
            fill=(224, 225, 239),
        )
        draw.text(
            (84, y + 244),
            f"Rank: {data.get('rank', '—')}",
            font=small_font,
            fill=(255, 198, 87),
        )
    else:
        text = data.get("text", "")
        for line in _wrap(draw, text, body_font, 720)[:5]:
            draw.text((82, y + 30), line, font=body_font, fill=(224, 225, 239))
            y += 47
    display_name = data.get("displayName")
    if display_name:
        name_size = 23
        name_font = _font("regular", name_size)
        while (
            draw.textbbox((0, 0), str(display_name), font=name_font)[2] > 680
            and name_size > 13
        ):
            name_size -= 2
            name_font = _font("regular", name_size)
        if draw.textbbox((0, 0), str(display_name), font=name_font)[2] > 680:
            name_font = _font("regular", 13)
            display_name = "…"
        draw.text((82, 526), str(display_name), font=name_font, fill=(182, 179, 203))
    rank = data.get("rank")
    if (
        rank
        and kind != "weekly"
        and not (kind in {"moment", "finale"} and data.get("event") == "milestone")
    ):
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
                font=_font("regular", 15),
                fill=(255, 237, 184),
            )
    draw.text(
        (800, 574), "30-DAY CHALLENGE", font=_font("regular", 21), fill=(182, 179, 203)
    )
    image.save(out, "PNG", optimize=True)
    return out
