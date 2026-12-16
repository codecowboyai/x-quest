"""Self-contained, request-free X Quest dashboard."""

from __future__ import annotations

import html
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from .resources import read_text


def _rank(level: int) -> str:
    from .ranks import title

    return title(level)


def render(state: dict) -> str:
    challenge = state["challenge"]
    player = state["player"]
    quest = state.get("quest") or {}
    snapshots = state.get("snapshots") or []
    latest = snapshots[-1] if snapshots else None
    followers = latest.get("followers") if latest else None
    goal = player["goal"]

    current_text = html.escape(
        str(followers) if followers is not None else "not checked"
    )
    gap_text = str(max(0, goal - followers)) if followers is not None else "not checked"
    quest_title = html.escape(quest.get("title") or "No quest assigned")
    quest_brief = html.escape(quest.get("brief") or "")
    target = quest.get("target") or {}
    post_id = target.get("postId")
    if post_id and str(post_id).isalnum():
        target_html = (
            f'<a href="https://x.com/i/web/status/{html.escape(post_id, quote=True)}" '
            'rel="noreferrer">Open target conversation</a>'
        )
    else:
        target_html = '<span class="muted">No target selected</span>'

    level = state["level"]
    xp = state["xp"]
    thresholds = json.loads(read_text("config", "ranks.json"))["thresholds"]
    floor = (
        thresholds[level - 1] if level <= len(thresholds) else 500 + 200 * (level - 6)
    )
    next_level = thresholds[level] if level < len(thresholds) else floor + 200
    xp_percent = max(
        0, min(100, round(100 * (xp - floor) / max(1, next_level - floor)))
    )
    follower_percent = (
        min(100, round(100 * followers / goal)) if followers is not None else 0
    )
    follower_aria = (
        f'aria-valuenow="{follower_percent}" aria-valuemin="0" aria-valuemax="100"'
        if followers is not None
        else 'aria-label="Follower progress not checked"'
    )
    beyond = goal > player["followers"] * 2
    milestones = challenge.get("milestones", [])
    next_milestone = next(
        (value for value in milestones if followers is not None and value > followers),
        "goal reached" if followers is not None else "not checked",
    )
    last_sync = state.get("lastSync")
    if last_sync:
        local_sync = datetime.fromisoformat(
            last_sync.replace("Z", "+00:00")
        ).astimezone(ZoneInfo(player["timezone"]))
        synced_text = local_sync.strftime("%b %d, %I:%M %p %Z")
        synced_text = synced_text.replace(" 0", " ").replace(" 0", " ")
    else:
        synced_text = "never"
    synced = html.escape(synced_text)
    source_label = (
        " · manual baseline" if latest and latest.get("source") == "manual" else ""
    )
    streak = state.get("streak") or {}
    authors = state.get("authors") or []
    author_settings = state.get("authorSettings") or {"checks": 0, "times": []}
    local_now = datetime.now(ZoneInfo(player["timezone"]))
    check_times = author_settings.get("times", [])[: author_settings.get("checks", 0)]
    upcoming = [value for value in check_times if value > local_now.strftime("%H:%M")]
    next_check = (upcoming or check_times[:1])
    author_checks = "off" if not check_times else "next at " + (next_check[0] if next_check else "unscheduled")
    completed_checks = [
        row.get("usedAt")
        for row in state.get("readLedger", [])
        if row.get("kind") == "author-check" and row.get("usedAt")
    ]
    last_author_check = max(
        completed_checks + [
            row.get("lastCheckedAt") for row in authors if row.get("lastCheckedAt")
        ],
        default=None,
    )
    opportunity_source = html.escape(target.get("source") or "none")
    badges = state.get("badges") or []
    badge_html = (
        "".join(
            f'<span class="badge">{html.escape(name.replace("-", " ").title())}</span>'
            for name in badges
        )
        or '<span class="muted">No badges yet</span>'
    )
    share = html.escape(
        (state.get("latestShare") or {}).get("text") or "No share draft yet."
    )
    payload = json.dumps(
        {"day": challenge["day"], "goal": goal, "followers": followers},
        separators=(",", ":"),
        ensure_ascii=False,
    ).replace("<", "\\u003c")

    css = """
        * { box-sizing: border-box; }
        body { margin: 0; background: #0b1320; color: #edf4ff; font: 16px/1.5 system-ui, sans-serif; }
        .wrap { max-width: 850px; margin: auto; padding: 24px; }
        .brand { color: #72e3d0; font-weight: 800; letter-spacing: .1em; }
        .hero, .card { border: 1px solid #32465d; border-radius: 18px; background: #152438; padding: 22px; margin: 16px 0; }
        .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
        .stat { background: #0d1928; border-radius: 14px; padding: 16px; }
        .muted { color: #bdc9d8; }
        .bar { height: 10px; background: #283b50; border-radius: 9px; overflow: hidden; }
        .bar i { display: block; height: 100%; background: #5ad8c7; }
        .badge { display: inline-block; border: 1px solid #536b83; border-radius: 30px; padding: 4px 12px; margin: 4px; }
        .share { white-space: pre-wrap; }
        .small { font-size: 13px; }
        .sync-time { white-space: nowrap; }
        button { border: 0; border-radius: 9px; padding: 9px 14px; color: #0b1320; background: #72e3d0; font: inherit; font-weight: 700; }
        @media (max-width: 600px) {
            .wrap { padding: 14px; }
            .grid { grid-template-columns: 1fr; }
            .hero, .card { padding: 17px; }
        }
        @media (prefers-reduced-motion: reduce) {
            * { scroll-behavior: auto !important; transition: none !important; }
        }
    """
    page = f"""<!doctype html>
        <html lang="en">
        <head>
          <meta charset="utf-8">
          <meta name="viewport" content="width=device-width, initial-scale=1">
          <meta name="color-scheme" content="dark">
          <title>X Quest</title>
          <style>{css}</style>
        </head>
        <body>
          <main class="wrap">
            <header>
              <div class="brand">X QUEST · 30 DAY CHALLENGE</div>
              {('<p class="muted">Synthetic sample data · not a player result</p>' if state.get('demoSynthetic') else '')}
              <p class="muted sync-time">Day {challenge['day']}/30 · Last synced {synced}{source_label}</p>
            </header>
            <section class="hero">
              <h1>What do I do today?</h1>
              <h2>{quest_title} — {quest_brief}</h2>
              <p>{target_html}</p>
              <p class="muted">Suggested angle: {html.escape(quest.get('angle') or 'Choose a useful point in your own words.')}</p>
              <span class="badge">{html.escape(quest.get('status') or 'assigned')}</span>
            </section>
            <section class="grid">
              <article class="stat">
                <h2>How far am I from my goal?</h2>
                <strong>{current_text} / {goal}</strong>
                <p>{gap_text} to go</p>
                <div class="bar" role="progressbar" {follower_aria}><i style="width:{follower_percent}%"></i></div>
                <p class="small muted">Next milestone: {next_milestone}{' · beyond this challenge' if beyond else ''}</p>
              </article>
              <article class="stat">
                <h2>Is my streak alive?</h2>
                <strong>{streak.get('current', 0)} days · {html.escape(streak.get('status', 'open'))}</strong>
                <p>Longest: {streak.get('best', 0)} days</p>
              </article>
              <article class="stat">
                <h2>Rank</h2>
                <strong>{html.escape(_rank(level))} · Level {level}</strong>
                <p>{xp} / {next_level} XP</p>
                <div class="bar"><i style="width:{xp_percent}%"></i></div>
              </article>
            </section>
            <section class="card"><h2>Badges</h2>{badge_html}</section>
            <section class="card">
              <h2>Authors & opportunities</h2>
              <p>{len(authors)} approved authors · checks {html.escape(author_checks)}</p>
              <p class="small muted">Last checked: {html.escape(last_author_check or 'never')}</p>
              <p class="small muted">Today's quest source: {opportunity_source}</p>
            </section>
            <section class="card">
              <h2>Share</h2>
              <p class="share">{share}</p>
              <button type="button" onclick="navigator.clipboard.writeText(document.querySelector('.share').innerText)">Copy</button>
              <p class="small muted">Image: download it from chat.</p>
            </section>
            <script type="application/json" id="quest-data">{payload}</script>
          </main>
        </body>
        </html>"""
    return page
