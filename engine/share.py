"""Deterministic, privacy-limited progress text and original trophy cards."""

from __future__ import annotations
from datetime import date, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re
from .resources import read_bytes
from .progress import calculate_streak, streak_explanation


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


def _multiline(text, tags):
    """Keep copy in readable paragraphs and put missing tags on their own line."""
    text = text.strip()
    missing = [tag for tag in dict.fromkeys(tags) if tag not in text]
    if missing:
        text += "\n\n" + " ".join(missing)
    return _fit(text, tags)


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


def _follower_context(state, snapshots, observed):
    player = state.get("player") or {}
    challenge = state.get("challenge") or {}
    baseline = player.get("followers")
    current = snapshots[-1] if snapshots else None
    facts = []
    display = None
    if current and isinstance(current.get("followers"), int):
        count = current["followers"]
        goal = player.get("goal")
        line = f"Followers {count:,}/{goal:,}" if isinstance(goal, int) else f"Followers {count:,}"
        if isinstance(baseline, int):
            total_delta = count - baseline
            change = "no change" if total_delta == 0 else f"{total_delta:+d}"
            line += f", {change} since Day 1."
            facts.append({
                "name": "followersChangeTotal",
                "value": total_delta,
                "source": current.get("source", "snapshots"),
                "observedAt": current.get("observedAt") or "unknown",
                "comparisonDate": challenge.get("startedOn"),
                "comparisonLabel": "since Day 1",
            })
        else:
            line += "."
        display = line

        current_date = current.get("localDate")
        prior = next((item for item in reversed(snapshots[:-1])
                      if item.get("localDate") and item.get("localDate") < (current_date or "")), None)
        if prior and isinstance(prior.get("followers"), int):
            comparison_date = prior["localDate"]
            day_before = (date.fromisoformat(current_date) - timedelta(days=1)).isoformat() if current_date else None
            comparison_label = "since yesterday" if comparison_date == day_before else f"since {_human_day(comparison_date)}"
            facts.append({
                "name": "followersChange",
                "value": count - prior["followers"],
                "source": current.get("source", "snapshots"),
                "observedAt": current.get("observedAt") or "unknown",
                "comparisonDate": _human_day(comparison_date),
                "comparisonLabel": comparison_label,
                "basis": "previous distinct local-day snapshot",
            })
    return display, facts


def _proof_line(quest):
    """Describe only the quest action and source category; omit target data."""
    quest_type = quest.get("type")
    target = quest.get("target") or {}
    source = target.get("source")
    action = {
        "answer-question": "Answered a question",
        "join-conversation": "Joined a relevant conversation",
        "learn-from-problem": "Explored a problem in a conversation",
        "original-idea": "Shared one original idea",
        "follow-up": "Followed up in a previous conversation",
    }.get(quest_type)
    if not action:
        return None
    if source == "author":
        action += " through Author Radar"
    elif source == "connect":
        action += " from a connect search"
    return action + "."


def draft(state, kind, day, event=None):
    p = state["player"]
    current = state["daily"].get(day, {})
    tags = ["#XQuest", "#BuildInPublic"]
    if kind == "daily":
        observed = now_utc(state)
        quest = current.get("quest") or state.get("quest") or {}
        status = current.get("status", "assigned")
        status_text = {
            "verified": "Quest done and verified",
            "self-reported": "Quest done (self-reported)",
            "done-pending": "Quest marked done; verification pending",
            "rest": "Planned rest day; streak protected",
            "missed": "No quest completed today",
            "assigned": "Today's quest is ready",
        }.get(status, "Quest ready")
        xp = current.get("xp") if status in {"verified", "self-reported"} and isinstance(current.get("xp"), int) else None
        xp_fact = xp if xp is not None else 0 if status in {"rest", "missed"} else None
        snapshots = sorted(
            [row for row in (state.get("snapshots") or []) if isinstance(row, dict)
             and row.get("source") in {"public", "snapshot", "manual"}],
            key=lambda row: (row.get("localDate", ""), row.get("observedAt", "")),
        )
        followers = snapshots[-1].get("followers") if snapshots and isinstance(snapshots[-1].get("followers"), int) else None
        goal = p.get("goal")
        follower_text, follower_facts = _follower_context(state, snapshots, observed)
        streak, streak_status = calculate_streak(state, day)
        streak_note = streak_explanation(streak_status)
        quest_title = quest.get("title") or "today's quest"
        proof_line = _proof_line(quest) if status in {"verified", "self-reported"} else None
        facts = [
            _fact("day", state["challenge"]["day"], "challenge", observed),
            _fact("challengeDays", 30, "rules", observed),
            _fact("questTitle", quest_title, "daily quest", quest.get("selectedAt") or observed),
            _fact("questType", quest.get("type"), "daily quest", quest.get("selectedAt") or observed),
            _fact("questStatus", status, "daily", current.get("completedAt") or observed),
            _fact("xp", xp_fact, "daily", current.get("completedAt") or observed),
            _fact("rank", _rank(state), "xp", observed),
            _fact("streak", streak, "daily", observed),
            _fact("streakStatus", streak_status, "daily history", observed),
            _fact("streakExplanation", streak_note, "daily history", observed),
            _fact("followers", followers, "snapshots", snapshots[-1].get("observedAt") if snapshots else observed),
            _fact("goal", goal, "player", observed),
            *follower_facts,
        ]
        if proof_line:
            facts.append(_fact("proofLine", proof_line, "daily quest type and target source category", quest.get("selectedAt") or observed))
        lines = [f"Day {state['challenge']['day']}/30 of #XQuest ✅" if status == "verified" else f"Day {state['challenge']['day']}/30 of #XQuest"]
        body = [f"{status_text}: {quest_title}."]
        if proof_line:
            body.append(proof_line)
        if status == "verified" and streak_status == "restarted":
            body.append("Streak restarted today after a missed day.")
        if follower_text:
            body.append(follower_text)
        else:
            body.append("Followers not checked yet.")
        text = _multiline("\n\n".join([lines[0], "\n".join(body)]), tags)
        xp_alt = f"{xp} XP" if xp is not None else "no XP" if xp_fact == 0 else "XP pending" if status == "done-pending" else "XP unknown"
        badge_art_id, badge_name = _daily_badge_art(state)
        allowed = (
            any(f.get("name") == "followersChangeTotal" and f.get("value") for f in facts)
            or streak in {3, 7, 14, 21, 30}
            or any(earned == day for earned in state.get("badgeEarned", {}).values())
        )
        result = {
            "type": "daily",
            "text": text,
            "day": state["challenge"]["day"],
            "questTitle": quest_title,
            "questStatus": status,
            "proofLine": proof_line,
            "questDone": status in {"verified", "self-reported"},
            "xp": xp,
            "streak": streak,
            "streakStatus": streak_status,
            "streakExplanation": streak_note,
            "followers": followers,
            "goal": goal,
            "level": state.get("level", 1),
            "rank": _rank(state),
            "badgeArtId": badge_art_id,
            "badgeName": badge_name,
            "alt": f"X Quest Day {state['challenge']['day']}/30: {status_text}; {quest_title}; rank {_rank(state)}; {xp_alt}; streak {streak} ({streak_note}); followers {followers if followers is not None else 'not checked'} of {goal}.",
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
        streak_day = (
            date.fromisoformat((state.get("challenge") or {}).get("startedOn", day))
            + timedelta(days=day_index - 1)
        ).isoformat()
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
        followers_label = f"{followers[0]} to {followers[-1]}" if len(followers) >= 2 else "not checked"
        respawn = missed >= 2 or (len(followers) > 1 and followers[-1] < followers[0])
        copy = (
            "Took damage. Respawning."
            if respawn
            else "Small quests. Real progress. Keep moving."
        )
        rank = _rank(state)
        streak, streak_status = calculate_streak(state, streak_day)
        streak_note = streak_explanation(streak_status)
        weekly_follower_line = "Followers not checked yet."
        week_delta = None
        if len(snaps) >= 2:
            week_delta = followers[-1] - followers[0]
            week_change = "no change" if week_delta == 0 else f"{week_delta:+d}"
            weekly_follower_line = f"Followers {followers[0]:,} to {followers[-1]:,} this week ({week_change})."
        elif len(snaps) == 1:
            weekly_follower_line = f"Followers checked: {followers[0]:,} on {_human_day(snaps[0]['localDate'])}."
        lines = [f"Week {week}/4 of #XQuest: {len(done)} quests done.",
                 f"Streak {streak}. {streak_note}", weekly_follower_line, copy]
        text = _multiline("\n".join([lines[0], "", *lines[1:]]), tags)
        observed = now_utc(state)
        facts = [
            _fact("week", week, "challenge", observed),
            _fact("challengeDays", 30, "rules", observed),
            _fact("questsDone", len(done), "daily", observed),
            _fact("streak", streak, "daily", observed),
            _fact("streakStatus", streak_status, "daily history", observed),
            _fact("streakExplanation", streak_note, "daily history", observed),
            _fact("followers", [followers[0], followers[-1]] if len(followers) >= 2 else None, "snapshots", snaps[-1].get("observedAt") if snaps else observed),
            _fact("level", state.get("level", 1), "xp", observed),
            _fact("rank", rank, "xp", observed),
        ]
        if week_delta is not None:
            facts.append(_fact("followersChangeWeek", week_delta, snaps[-1].get("source", "snapshots"), snaps[-1].get("observedAt")))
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
            "alt": f"X Quest Week {week}/4: Level {state.get('level', 1)}, {len(done)} quests done, streak {streak} ({streak_note}), followers {followers_label}, rank {rank}. {copy}",
            "imagePath": None,
            "hashtags": tags,
            "facts": facts,
            "respawn": respawn,
            "rank": rank,
            "level": state.get("level", 1),
            "questsDone": len(done),
            "streak": streak,
            "copyLine": copy,
            "followersStartEnd": (
                followers[:1] + followers[-1:] if len(followers) >= 2 else None
            ),
        }
    if kind == "moment":
        observed = now_utc(state)
        current_snapshot = state["snapshots"][-1] if state.get("snapshots") else None
        if event == "start":
            challenge = state["challenge"]
            quest = state.get("quest") or {}
            key = f"challenge:{state.get('challengeCount', 1)}:start"
            if challenge.get("day") != 1 or quest.get("status") != "assigned":
                raise ValueError("The Day 1 start card is available after onboarding.")
            if key in state["shareEvents"]:
                raise ValueError("The Day 1 start card was already offered this challenge.")
            handle = p["handle"]
            baseline = p["followers"]
            goal = p["goal"]
            quest_title = quest.get("title") or quest.get("type") or "Today's quest"
            quest_type = quest.get("type") or "unknown"
            name = "Challenge Accepted"
            text = _multiline(
                f"Day 1/30 of #XQuest\n\nChallenge started: {baseline:,} to {goal:,} followers.\nToday's quest: {quest_title}. One quest a day.",
                tags,
            )
            facts = [
                _fact("product", "X Quest", "package", observed),
                _fact("cardTitle", "CHALLENGE ACCEPTED", "rules", observed),
                _fact("day", 1, "challenge", observed),
                _fact("challengeDays", 30, "rules", observed),
                _fact("handle", handle, "player", observed),
                _fact("baselineFollowers", baseline, p.get("baselineSource", "player"), p.get("baselineAt") or observed),
                _fact("followerGoal", goal, "player", observed),
                _fact("questTitle", quest_title, "daily quest", quest.get("selectedAt") or observed),
                _fact("questType", quest_type, "daily quest", quest.get("selectedAt") or observed),
                _fact("level", state.get("level", 1), "xp", observed),
            ]
            state["shareEvents"].append(key)
            return {
                "type": "moment",
                "event": "start",
                "name": name,
                "handle": handle,
                "baseline": baseline,
                "goal": goal,
                "questTitle": quest_title,
                "questType": quest_type,
                "level": state.get("level", 1),
                "text": text,
                "alt": f"X Quest Challenge Accepted, Day 1/30 for {handle}, Level {state.get('level', 1)}: baseline {baseline} followers, goal {goal}, quest {quest_title}, one quest a day.",
                "imagePath": None,
                "hashtags": tags,
                "facts": facts,
            }
        elif event == "badge":
            pending = [
                b for b in state["badges"] if f"badge:{b}" not in state["shareEvents"]
            ]
            if not pending:
                raise ValueError("No unshared badge event is available.")
            key = f"badge:{pending[-1]}"
            from .achievements import ALIASES, definitions

            badge_id = ALIASES.get(pending[-1], pending[-1])
            name = definitions().get(
                badge_id, {"name": pending[-1].replace("-", " ").title()}
            )["name"]
            badge_definition = definitions().get(badge_id, {})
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
            "level": state.get("level", 1),
            "text": _multiline(
                f"{'Badge' if event == 'badge' else 'Achievement'} unlocked: {name}\n\nRank {rank}, Level {state.get('level', 1)}.",
                tags,
            ),
            "alt": f"X Quest achievement: {name}.",
            "imagePath": None,
            "hashtags": tags,
            "facts": facts,
        }
        if event == "badge":
            result["badgeId"] = badge_id
            result["rarity"] = badge_definition.get("rarity", "common")
            result["criteria"] = badge_definition.get("description", "")
            result["earnedDate"] = (state.get("badgeEarned") or {}).get(badge_id) or day
            result["alt"] = f"X Quest badge unlocked: {name}, {result['rarity']} rarity. {result['criteria']} Earned {result['earnedDate']}. Rank {rank}."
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
                    "badgeId": ("trailhead", "back-for-more", "steady-hand", "default")[min(ix - 1, 3)],
                    "rank": rank,
                    "level": state.get("level", 1),
                }
            )
            result["alt"] = f"X Quest milestone card: {target:,} followers reached; {current:,} of {goal:,} toward the goal; rank {rank}."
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


def _daily_badge_art(state):
    """Use the latest earned badge, or Trailhead before the first unlock."""
    from .achievements import ALIASES, EXTRA_ART, definitions

    dates = state.get("badgeEarned") or {}
    badge_order = list(state.get("badges") or [])
    earned = set(badge_order) | set(dates)
    order = {badge: index for index, badge in enumerate(badge_order)}
    latest = sorted(earned, key=lambda badge: (str(dates.get(badge) or ""), order.get(badge, -1), badge))
    for badge in reversed(latest):
        canonical = ALIASES.get(badge, badge)
        definition = definitions().get(canonical)
        if definition:
            return EXTRA_ART.get(canonical, canonical), definition["name"]
    return "trailhead", "Trailhead"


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


def _hero_art(art, size=330):
    """Crop transparent padding and scale existing art to its hero slot."""
    from PIL import Image

    bounds = art.getchannel("A").getbbox()
    if bounds:
        art = art.crop(bounds)
    scale = size / max(art.size)
    dimensions = (max(1, round(art.width * scale)), max(1, round(art.height * scale)))
    return art.resize(dimensions, Image.Resampling.LANCZOS)


def _daily_stat_boxes():
    """Return non-overlapping label/value card bounds for the daily card."""
    return [
        ("RANK", (80, 500, 240, 605)),
        ("XP", (250, 500, 410, 605)),
        ("STREAK", (420, 500, 580, 605)),
        ("FOLLOWERS / GOAL", (590, 500, 760, 605)),
    ]


def _draw_stat_cards(draw, values, boxes, accent, panel, *, label_size=15, value_size=24):
    """Draw shared compact stat cards with values fitted to their own bounds."""
    for (label, value), (box_label, (left, top, right, bottom)) in zip(values, boxes):
        draw.rounded_rectangle((left, top, right, bottom), radius=16, fill=panel, outline=accent, width=2)
        draw.text((left + 12, top + 11), box_label, font=_font("regular", label_size), fill=accent)
        available = right - left - 24
        fitted, font = _fit_stat_value(draw, value, available, value_size)
        draw.text((left + 12, top + 48), fitted, font=font, fill=(255, 250, 239))


def _fit_stat_font(draw, value, width, size):
    font = _font("regular", size)
    while draw.textbbox((0, 0), str(value), font=font)[2] > width and size > 13:
        size -= 1
        font = _font("regular", size)
    return font


def _fit_stat_value(draw, value, width, size):
    text = str(value)
    font = _fit_stat_font(draw, text, width, size)
    if draw.textbbox((0, 0), text, font=font)[2] <= width:
        return text, font
    words = text.split()
    while len(words) > 1:
        words.pop()
        candidate = " ".join(words).rstrip(" ,:;—-") + "…"
        if draw.textbbox((0, 0), candidate, font=font)[2] <= width:
            return candidate, font
    candidate = text
    while candidate and draw.textbbox((0, 0), candidate + "…", font=font)[2] > width:
        candidate = candidate[:-1]
    return (candidate + "…") if candidate else "—", font


def _compact_count(value):
    if not isinstance(value, int):
        return "—"
    if value >= 1_000_000:
        rendered = f"{value / 1_000_000:.2f}".rstrip("0").rstrip(".")
        return f"{rendered}M"
    if value >= 10_000:
        return f"{value / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    return f"{value:,}"


def render_card(data, out, kind):
    from PIL import Image, ImageDraw

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    badge_event = kind in {"moment", "finale"} and data.get("event") == "badge"
    milestone_event = kind in {"moment", "finale"} and data.get("event") == "milestone"
    if badge_event or kind == "weekly" or milestone_event or kind == "start" or (kind == "moment" and data.get("event") == "start"):
        background_name = "knight-report.png" if badge_event else "knight-share.png" if kind == "weekly" else "knight-quest.png"
        bg = Image.open(
            BytesIO(read_bytes("graphics", "share-cards", "backgrounds", background_name))
        ).convert("RGBA").convert("RGB")
        scale = max(1200 / bg.width, 675 / bg.height)
        bg = bg.resize(
            (round(bg.width * scale), round(bg.height * scale)), Image.Resampling.LANCZOS
        )
        left, top = (bg.width - 1200) // 2, (bg.height - 675) // 2
        image = bg.crop((left, top, left + 1200, top + 675))
        if kind == "weekly":
            # The source share background has a cyan strip along the top edge;
            # cover only that bleed with the card's existing navy frame color.
            ImageDraw.Draw(image).rectangle((0, 0, 1199, 15), fill=(10, 14, 28))
    else:
        image = Image.new("RGB", (1200, 675), (10, 14, 28))
    draw = ImageDraw.Draw(image)
    is_start = kind == "start" or (
        kind in {"moment", "finale"} and data.get("event") == "start"
    )
    quest_style = kind in {"quest", "start", "daily"} or is_start
    panel = (18, 39, 56) if quest_style else (31, 24, 52)
    accent = (94, 228, 211) if quest_style else (255, 198, 87)
    draw.rounded_rectangle(
        (28, 28, 1172, 647), radius=38,
        fill=None if badge_event else panel, outline=accent, width=5
    )
    if is_start:
        art = Image.open(BytesIO(read_bytes("graphics", "share-cards", "badges", "trailhead.png"))).convert("RGBA")
        art = _hero_art(art)
        image.paste(art, (810 + (330 - art.width) // 2, 150 + (330 - art.height) // 2), art)
    elif kind == "daily":
        badge_id = data.get("badgeArtId") or "trailhead"
        meme_badges = {"certified-yapper", "ghost-busted", "main-character-briefly", "mom-liked-it", "they-replied", "touched-grass"}
        art_folder = "meme" if badge_id in meme_badges else None
        parts = ("graphics", "share-cards", "badges", *((art_folder,) if art_folder else ()), str(badge_id) + ".png")
        try:
            art = Image.open(BytesIO(read_bytes(*parts))).convert("RGBA")
        except (FileNotFoundError, OSError):
            art = Image.open(BytesIO(read_bytes("graphics", "share-cards", "badges", "trailhead.png"))).convert("RGBA")
        art = _hero_art(art)
        image.paste(art, (810 + (330 - art.width) // 2, 150 + (330 - art.height) // 2), art)
    elif quest_style:
        level = max(1, min(5, int(data.get("level", 1) or 1)))
        art = Image.open(BytesIO(read_bytes("graphics", "share-cards", "levels", "knight", f"level-{level}.png"))).convert("RGBA")
        art = _hero_art(art)
        image.paste(art, (810 + (330 - art.width) // 2, 150 + (330 - art.height) // 2), art)
    if badge_event or milestone_event or kind == "weekly":
        if kind == "weekly":
            level = max(1, min(5, int(data.get("level", 1) or 1)))
            art = Image.open(BytesIO(read_bytes("graphics", "share-cards", "levels", "knight", f"level-{level}.png"))).convert("RGBA")
        else:
            badge_id = data.get("badgeId") or "default"
            badge_id = {"first-quest": "trailhead", "three-days": "back-for-more", "four-in-seven": "steady-hand", "connect": "bridge-builder", "author-radar": "conversation-starter", "comeback": "back-for-more", "goal-reached": "default", "30-day-finisher": "steady-hand"}.get(badge_id, badge_id)
            try:
                art_folder = "meme" if badge_id in {"certified-yapper", "ghost-busted", "main-character-briefly", "mom-liked-it", "they-replied", "touched-grass"} else None
                parts = ("graphics", "share-cards", "badges", *((art_folder,) if art_folder else ()), str(badge_id) + ".png")
                art = Image.open(BytesIO(read_bytes(*parts))).convert("RGBA")
            except (FileNotFoundError, OSError):
                art = Image.open(BytesIO(read_bytes("graphics", "share-cards", "badges", "default.png"))).convert("RGBA")
        art = _hero_art(art, size=248 if kind == "weekly" else 330)
        image.paste(art, (810 + (330 - art.width) // 2, 150 + (330 - art.height) // 2), art)
    title = (
        "CHALLENGE ACCEPTED"
        if is_start
        else (
        "TODAY'S QUEST"
        if kind == "quest"
        else "DAILY CHECK-IN"
        if kind == "daily"
        else (
            "RESPAWN"
            if data.get("respawn")
            else (
                "MILESTONE REACHED" if data.get("event") == "milestone" else
                "BADGE UNLOCKED" if data.get("event") == "badge" else
                "CHALLENGE MOMENT" if kind in {"moment", "finale"} else
                f"WEEK {data.get('week',1)}/4"
            )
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
    if is_start:
        def fitted(text, width, size, family="regular"):
            current = size
            while current > 15:
                font = _font(family, current)
                if draw.textbbox((0, 0), text, font=font)[2] <= width:
                    return font
                current -= 2
            return _font(family, 15)

        draw.text((82, 265), "DAY 1 / 30", font=_font("display", 36), fill=(94, 228, 211))
        handle = str(data.get("handle") or "@player")
        draw.text((82, 320), handle, font=fitted(handle, 650, 36), fill=(255, 250, 239))
        baseline = data.get("baseline")
        goal = data.get("goal")
        numbers = f"{baseline:,} -> {goal:,} followers"
        draw.text((82, 385), numbers, font=fitted(numbers, 680, 32), fill=(197, 222, 238))
        draw.text((82, 456), "TODAY'S QUEST", font=_font("regular", 18), fill=(94, 228, 211))
        quest_title = str(data.get("questTitle") or "Today's quest")
        quest_lines = _wrap(draw, quest_title, _font("regular", 28), 700)
        for line_index, line in enumerate(quest_lines[:2]):
            draw.text((82, 488 + line_index * 37), line, font=_font("regular", 28), fill=(255, 250, 239))
        draw.rounded_rectangle((75, 573, 420, 626), radius=20, fill=(22, 111, 140), outline=(94, 228, 211), width=3)
        draw.text((111, 582), "ONE QUEST A DAY", font=_font("display", 27), fill=(255, 250, 239))
    if kind == "daily":
        draw.text((82, 270), f"DAY {data.get('day', '—')} / 30", font=_font("display", 36), fill=accent)
        state_text = {
            "verified": "Quest done · verified",
            "self-reported": "Quest done · self-reported",
            "done-pending": "Quest done · checking",
            "rest": "Planned rest day",
            "missed": "Quest missed",
            "assigned": "Quest ready",
        }.get(data.get("questStatus"), "Quest status unknown")
        draw.text((82, 326), state_text, font=_font("regular", 27), fill=(255, 250, 239))
        for index, line in enumerate(_wrap(draw, data.get("questTitle") or "Today's quest", _font("regular", 24), 700)[:2]):
            draw.text((82, 374 + index * 32), line, font=_font("regular", 24), fill=(197, 222, 238))
        if data.get("streakStatus") == "restarted":
            draw.text((82, 452), "STREAK RESTARTED TODAY", font=_font("regular", 16), fill=accent)
        elif data.get("streakStatus") == "provisional":
            draw.text((82, 452), "STREAK PROVISIONAL", font=_font("regular", 16), fill=accent)
        followers = data.get("followers")
        goal = data.get("goal")
        status = data.get("questStatus")
        xp_value = f"{data['xp']} XP" if status in {"verified", "self-reported"} and isinstance(data.get("xp"), int) else "No XP" if status in {"rest", "missed"} else "Pending" if status == "done-pending" else "—"
        values = (("RANK", str(data.get("rank") or "—")), ("XP", xp_value), ("STREAK", str(data.get("streak") if data.get("streak") is not None else "—")), ("FOLLOWERS / GOAL", f"{_compact_count(followers)} / {_compact_count(goal)}" if followers is not None and goal is not None else "—"))
        _draw_stat_cards(draw, values, _daily_stat_boxes(), accent, (25, 54, 72), label_size=13, value_size=24)
    elif kind == "weekly":
        followers = data.get("followersStartEnd")
        follower_label = (
            f"{followers[0]} to {followers[-1]}" if followers else "not checked"
        )
        stats = (("QUESTS DONE", str(data.get("questsDone", 0))), ("STREAK", str(data.get("streak", 0))), ("FOLLOWERS", follower_label), ("RANK", str(data.get("rank", "—"))))
        boxes = [(stats[i][0], (78 + (i % 2) * 356, 264 + (i // 2) * 108, 408 + (i % 2) * 356, 356 + (i // 2) * 108)) for i in range(4)]
        _draw_stat_cards(draw, stats, boxes, (255, 198, 87), (44, 36, 66), label_size=16, value_size=32)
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
    elif not is_start:
        text = data.get("name", "") if kind == "moment" else data.get("text", "")
        text_width = 620 if badge_event or milestone_event or kind == "weekly" else 720
        for line in _wrap(draw, text, body_font, text_width)[:5]:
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
        and kind not in {"weekly", "daily"}
        and not (kind in {"moment", "finale"} and data.get("event") == "milestone")
    ):
        draw.text((82, 566), f"RANK: {rank}", font=small_font, fill=(255, 198, 87))
    if badge_event:
        rarity = str(data.get("rarity") or "common").upper()
        earned_date = str(data.get("earnedDate") or "—")
        criteria = str(data.get("criteria") or "A verified milestone in your X Quest run.")
        draw.text((82, 465), f"{rarity} BADGE · EARNED {earned_date}", font=_font("regular", 18), fill=(255, 198, 87))
        for index, line in enumerate(_wrap(draw, criteria, _font("regular", 19), 620)[:2]):
            draw.text((82, 500 + index * 25), line, font=_font("regular", 19), fill=(224, 225, 239))
    draw.text(
        (800, 574), "30-DAY CHALLENGE", font=_font("regular", 21), fill=(182, 179, 203)
    )
    image.save(out, "PNG", optimize=True)
    return out
