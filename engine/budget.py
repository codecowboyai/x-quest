"""Application-level read planning and accounting; this module makes no calls."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOFT = 8
DEFAULT_HARD = 12


class BudgetError(RuntimeError):
    pass


def new_budget(local_day: str, soft: int = DEFAULT_SOFT, hard: int = DEFAULT_HARD) -> dict:
    return {
        "localDay": local_day,
        "attempted": 0,
        "softLimit": soft,
        "hardLimit": hard,
        "attempts": [],
        "cooldownUntil": None,
        "lastSuccessAt": None,
        "deferred": [],
        "cachedProfiles": {},
        "completedScheduledSyncs": [],
    }


def _optional_plan(budget: dict, read_id: str, purpose: str, *, capability_available: bool = True) -> dict:
    attempted = int(budget.get("attempted", 0))
    hard = int(budget.get("hardLimit", DEFAULT_HARD))
    soft = int(budget.get("softLimit", DEFAULT_SOFT))
    completed = set(budget.get("completedScheduledSyncs", []))
    scheduled_reserve = 2 * (2 - len(completed & {"morning", "evening"}))
    remaining = max(0, hard - attempted)
    if not capability_available:
        return {"reads": [], "deferred": [f"{read_id}: required public-read capability is unavailable"], "scheduledReserveReads": scheduled_reserve}
    if attempted >= soft or remaining <= scheduled_reserve:
        return {"reads": [], "deferred": [f"{read_id}: deferred to preserve scheduled syncs and the soft budget"], "scheduledReserveReads": scheduled_reserve}
    return {"reads": [{"id": read_id, "purpose": purpose, "priority": "optional"}], "deferred": [], "scheduledReserveReads": scheduled_reserve}


def plan_sync(
    budget: dict,
    *,
    extra_requested: bool = False,
    check_kind: str = "full",
    batch_search_supported: bool = False,
) -> dict:
    """Return a read plan for the adapter; this function never performs reads."""
    if check_kind not in {"full", "fast-update", "author-watchlist"}:
        raise ValueError("Unknown sync check kind.")
    attempted = int(budget.get("attempted", 0))
    hard = int(budget.get("hardLimit", DEFAULT_HARD))
    soft = int(budget.get("softLimit", DEFAULT_SOFT))
    remaining = max(0, hard - attempted)
    deferred = []
    if check_kind == "fast-update":
        optional = _optional_plan(budget, "local-day-activity-refresh", "one opted-in exact-day activity refresh", capability_available=True)
        actions = optional["reads"]
        deferred.extend(optional["deferred"])
        reserve = optional["scheduledReserveReads"]
    elif check_kind == "author-watchlist":
        optional = _optional_plan(budget, "author-watchlist-batch", "one batched public search across up to 15 approved authors", capability_available=batch_search_supported)
        actions = optional["reads"]
        deferred.extend(optional["deferred"])
        reserve = optional["scheduledReserveReads"]
    else:
        reserve = 0
        actions = []
        if remaining:
            actions.append({"id": "player-profile", "purpose": "timestamped follower snapshot", "priority": "core"})
        if remaining > len(actions):
            actions.append({"id": "local-day-activity", "purpose": "deduplicated activity for the exact local date", "priority": "core"})
        if len(actions) < 2:
            deferred.append("full scheduled sync is incomplete; retry when budget and cooldown allow")
        if extra_requested:
            optional = _optional_plan(budget, "focused-extra", "player-requested evidence check", capability_available=True)
            actions.extend(optional["reads"])
            deferred.extend(optional["deferred"])
    if remaining <= 2:
        deferred.extend(["recommendation enrichment", "reply-recipient classification", "nonessential refresh"])
    return {
        "schemaVersion": 1,
        "reads": actions,
        "remainingBefore": remaining,
        "softLimit": soft,
        "hardLimit": hard,
        "scheduledReserveReads": reserve,
        "deferred": deferred,
        "networkCallsMade": 0,
    }


def mark_scheduled_sync_complete(budget: dict, slot: str, *, succeeded: bool) -> dict:
    """Release one optional-read reservation only after its full sync succeeds."""
    if slot not in {"morning", "evening"}:
        raise ValueError("Scheduled sync slot must be morning or evening.")
    if succeeded:
        completed = set(budget.setdefault("completedScheduledSyncs", []))
        completed.add(slot)
        budget["completedScheduledSyncs"] = sorted(completed)
    return budget


def record_attempt(
    budget: dict,
    read_id: str,
    *,
    succeeded: bool,
    attempted_at: str,
    retry_after: str | None = None,
) -> dict:
    """Count the attempt before interpreting result, including failures."""
    cooldown = budget.get("cooldownUntil")
    now = datetime.fromisoformat(attempted_at.replace("Z", "+00:00"))
    if cooldown:
        retry = datetime.fromisoformat(cooldown.replace("Z", "+00:00"))
        if now < retry:
            raise BudgetError(f"Reads are in cooldown until {cooldown}.")
    if budget.get("attempted", 0) >= budget.get("hardLimit", DEFAULT_HARD):
        raise BudgetError("Hard daily read budget exhausted.")
    budget["attempted"] = budget.get("attempted", 0) + 1
    budget.setdefault("attempts", []).append({
        "id": read_id,
        "attemptedAt": attempted_at,
        "succeeded": bool(succeeded),
    })
    if succeeded:
        budget["lastSuccessAt"] = attempted_at
        budget["cooldownUntil"] = None
    elif retry_after:
        retry = datetime.fromisoformat(retry_after.replace("Z", "+00:00"))
        budget["cooldownUntil"] = retry.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return budget


def cache_profile(budget: dict, account_id: str, profile: dict, observed_at: str) -> None:
    budget.setdefault("cachedProfiles", {})[account_id] = {"profile": profile, "observedAt": observed_at}


def cached_profile(budget: dict, account_id: str, now: str, max_age_days: int = 7) -> dict | None:
    row = budget.get("cachedProfiles", {}).get(account_id)
    if not row:
        return None
    observed = datetime.fromisoformat(row["observedAt"].replace("Z", "+00:00"))
    current = datetime.fromisoformat(now.replace("Z", "+00:00"))
    if (current - observed).total_seconds() > max_age_days * 86400:
        return None
    return row["profile"]
