"""A reviewer's notice to its worker when the reviewer is done or gone (ticket 34): herdr-core's own note about a finished
child can be lost (a worker sat idle for its reviewer, which had finished). Each tick, once per reviewer."""

import json
import os

from .base import hc_json, STORE
from .agents import status_word

# Tracked per address in its own file, kept apart from every other state file of herdr-task.
NOTICES = os.path.join(STORE, ".reviewer-notices.json")


def _notices():
    try:
        with open(NOTICES) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_notices(d):
    os.makedirs(os.path.dirname(NOTICES), exist_ok=True)
    tmp = NOTICES + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, NOTICES)


def notice_words(name, why):
    """What the worker hears about its reviewer: its findings are its last message, or there are none."""
    if why == "done":
        return (f"Herdr: your reviewer {name} finished: its findings are its last message. Read them with "
                f"`hc read {name} --lines 400`, then end it with `hc kill {name}`.")
    return (f"Herdr: your reviewer {name} ended without its findings, so this round has none to read. Don't record it "
            "with reviewed; start it once more if you still need a review.")


def reviewer_notice_pass(report):
    """Each tick, for every reviewer of a worker (labelled herdr.role=reviewer, with its parent here): one that is done
    after its first turn, or that ended after it was seen live, tells its worker once. A notice hc refuses is tried
    again on the next tick; one whose reviewer is gone with it is dropped."""
    from .news import send_or_hold
    d = hc_json("ls", "--all", "--label", "herdr.role=reviewer")
    if d is None:
        return  # hc failed: nothing is known about the reviewers, so nothing is sent or forgotten
    rows = {r.get("address"): r for r in d.get("terminals") or []
            if "/" not in str(r.get("address")) and r.get("parent")}
    state, keep = _notices(), {}
    for addr in sorted(set(state) | set(rows)):
        seen, row = dict(state.get(addr) or {}), rows.get(addr)
        if not seen.get("told"):
            why = None
            if row is not None and row.get("state") == "live":
                k = hc_json("get", addr) or row
                seen.update(live=True, name=k.get("name") or addr, parent=row["parent"],
                            task=(k.get("labels") or {}).get("herdr.task"))
                if (k.get("turn") or 0) > 0 and status_word(k) == "done":
                    why = "done"
            elif seen.get("live"):
                why = "ended"
            if why and send_or_hold(seen["parent"], notice_words(seen["name"], why)):
                seen["told"] = why
                report.setdefault("reviewer_notices", []).append({"reviewer": seen["name"], "why": why, "task": seen.get("task")})
        # kept while its terminal is listed: a told one stays told, one still to tell is tried again
        if row is not None and (seen.get("live") or seen.get("told")):
            keep[addr] = seen
    if keep != state:
        _save_notices(keep)
