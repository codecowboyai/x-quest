"""Argument parsing for the X Quest command line."""

import argparse

COMMANDS = "welcome, start, profile show|set, authors list|candidates|approve --handles|--numbers|--all|radar|add|remove|mute|unmute|check, quest today|candidates|set-angle|swap|reject|done|undo, ingest, sync [--authors|--check-authors|--opportunities], status, wrapup, rest-day, goal suggest --followers N|show|set, badges, share daily|weekly|moment --event start, challenge new, dashboard, export, import, reset --confirm, feedback draft|prompt (draft: --kind bug|idea|praise|question --message TEXT), demo, help [--raw]"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"x-quest: {message}\n")


def parser():
    p = Parser(prog="x-quest", description="A 30-day public challenge companion.")
    p.add_argument(
        "--debug", action="store_true", help="show an unexpected error traceback"
    )
    subs = p.add_subparsers(dest="command", required=True)
    s = subs.add_parser("start")
    s.add_argument("--handle", required=True)
    s.add_argument("--followers", required=True, type=int)
    s.add_argument("--baseline-source", required=True, choices=["public", "manual"])
    s.add_argument("--timezone", required=True)
    s.add_argument("--topics", required=True)
    s.add_argument("--minutes", required=True, type=int, choices=[5, 15, 30])
    s.add_argument("--goal", required=True)
    s.add_argument("--player-id")
    s.add_argument("--lang", default="en")
    s.add_argument("--read-cap", type=int, default=12)
    s.add_argument("--onboarding-reads", type=int, default=1, help="number of X reads already made during onboarding")
    s.add_argument("--state")
    profile = subs.add_parser("profile").add_subparsers(dest="action", required=True)
    profile.add_parser("show")
    q = profile.add_parser("set")
    q.add_argument("--timezone")
    q.add_argument("--topics")
    q.add_argument("--minutes", type=int, choices=[5, 15, 30])
    q.add_argument("--lang")
    q.add_argument("--read-cap", type=int)
    q.add_argument("--player-id")
    q.add_argument("--skip-add")
    q.add_argument("--skip-remove")
    q.add_argument("--author-checks", choices=["off", "1", "2", "3"])
    q.add_argument("--author-check-times")
    q.add_argument("--quiet-hours")
    quest_parser = subs.add_parser("quest")
    quest_parser.add_argument("--state")
    quest = quest_parser.add_subparsers(dest="action")
    quest.add_parser("today")
    c = quest.add_parser("candidates")
    c.add_argument("--plan-id", required=True)
    c.add_argument("--used", required=True)
    c.add_argument("--file", required=True)
    a = quest.add_parser("set-angle")
    a.add_argument("text")
    quest.add_parser("swap")
    r = quest.add_parser("reject")
    r.add_argument(
        "--reason", required=True, choices=["inappropriate", "off-topic", "other"]
    )
    d = quest.add_parser("done")
    d.add_argument("--self-reported", action="store_true")
    d.add_argument("--post-url", help="URL of the post to verify, if available")
    quest.add_parser("undo")
    ing = subs.add_parser("ingest")
    ing.add_argument("--plan-id", required=True)
    ing.add_argument("--used", required=True)
    ing.add_argument("--file", required=True)
    ing.add_argument("--followers", type=int)
    ing.add_argument("--observed-at")
    ing.add_argument("--player-id")
    ing.add_argument("--player-handle")
    sync = subs.add_parser("sync")
    sync.add_argument("--read-cap", type=int)
    sync.add_argument("--authors", action="store_true", help="plan an author discovery read")
    sync.add_argument("--check-authors", action="store_true", help="plan one immediate author check")
    sync.add_argument("--opportunities", action="store_true", help="plan one connect-intent search outside the morning window")
    subs.add_parser("status")
    subs.add_parser("wrapup")
    subs.add_parser("badges")
    subs.add_parser("rest-day")
    goal = subs.add_parser("goal").add_subparsers(dest="action", required=True)
    gs = goal.add_parser("suggest")
    gs.add_argument("--followers", required=True, type=int)
    goal.add_parser("show")
    g = goal.add_parser("set")
    g.add_argument("target", type=int)
    share = subs.add_parser("share").add_subparsers(dest="action", required=True)
    daily = share.add_parser("daily")
    daily.add_argument("--out")
    w = share.add_parser("weekly")
    w.add_argument("--out")
    m = share.add_parser("moment")
    m.add_argument(
        "--event", required=True, choices=["badge", "milestone", "streak", "finale", "start"]
    )
    m.add_argument("--out")
    ch = subs.add_parser("challenge").add_subparsers(dest="action", required=True)
    cn = ch.add_parser("new")
    cn.add_argument("--goal", required=True, type=int)
    dashboard = subs.add_parser("dashboard")
    dashboard.add_argument("--out", help="write dashboard.html at this path")
    ex = subs.add_parser("export")
    ex.add_argument("--out", required=True)
    im = subs.add_parser("import")
    im.add_argument("--file", required=True)
    im.add_argument("--confirm", action="store_true")
    reset = subs.add_parser("reset")
    reset.add_argument("--confirm", action="store_true")
    demo = subs.add_parser("demo")
    demo.add_argument("--out")
    feedback = subs.add_parser("feedback").add_subparsers(dest="action")
    fd = feedback.add_parser("draft")
    fd.add_argument(
        "--kind", required=True, choices=["bug", "idea", "praise", "question"]
    )
    fd.add_argument("--message", required=True)
    fd.add_argument("--include-diagnostics", action="store_true")
    fd.add_argument("--command", dest="diagnostic_command")
    fd.add_argument("--error")
    fd.add_argument("--state")
    welcome = subs.add_parser("welcome")
    welcome.add_argument("--out")
    welcome.add_argument("--mark-shown", action="store_true")
    welcome.add_argument("--state")
    authors = subs.add_parser("authors").add_subparsers(dest="action", required=True)
    authors.add_parser("list")
    radar = authors.add_parser("radar")
    radar.add_argument("setting", choices=["on", "off", "1", "2", "3"])
    ac = authors.add_parser("candidates")
    ac.add_argument("--plan-id", required=True)
    ac.add_argument("--used", required=True)
    ac.add_argument("--file", required=True)
    aa = authors.add_parser("approve")
    aa.add_argument("--handles")
    aa.add_argument("--numbers")
    aa.add_argument("--all", action="store_true")
    add_author = authors.add_parser("add")
    add_author.add_argument("handle")
    add_author.add_argument("--tier", choices=["peer", "rising", "large"])
    for action in ("remove", "mute", "unmute"):
        authors.add_parser(action).add_argument("handle")
    check = authors.add_parser("check")
    check.add_argument("--plan-id", required=True)
    check.add_argument("--used", required=True)
    check.add_argument("--file", required=True)
    h = subs.add_parser("help")
    h.add_argument("--state")
    h.add_argument("--raw", action="store_true")
    h.set_defaults(_help=True)
    for sub in (
        profile.choices["show"],
        profile.choices["set"],
        quest.choices["today"],
        quest.choices["candidates"],
        quest.choices["set-angle"],
        quest.choices["swap"],
        quest.choices["reject"],
        quest.choices["done"],
        quest.choices["undo"],
        ing,
        sync,
        authors.choices["list"],
        authors.choices["radar"],
        authors.choices["candidates"],
        authors.choices["approve"],
        authors.choices["add"],
        *[authors.choices[k] for k in ("remove", "mute", "unmute", "check")],
        *[subs.choices[k] for k in ("status", "wrapup", "badges", "rest-day")],
        goal.choices["show"],
        goal.choices["set"],
        share.choices["daily"],
        share.choices["weekly"],
        share.choices["moment"],
        ch.choices["new"],
        dashboard,
        ex,
        im,
        reset,
    ):
        sub.add_argument("--state")
    quest_parser.set_defaults(action="today")
    return p
